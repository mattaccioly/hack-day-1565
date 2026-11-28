"""Load one immutable network version from PostgreSQL at process startup."""
from __future__ import annotations

import collections
import os

import numpy as np
import psycopg


def carregar(rede, carregar_historico=True):
    from .gtfs_index import xy

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise ValueError("REDE_FONTE=supabase exige DATABASE_URL.")
    with psycopg.connect(url, sslmode="require", connect_timeout=10) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        conn.execute("SET LOCAL extra_float_digits = 3")
        versao = os.getenv("REDE_VERSAO")
        if not versao:
            active = conn.execute("SELECT versao FROM referencia.ativa WHERE singleton = true").fetchone()
            if not active:
                raise ValueError("Nenhuma versão da rede importada no Supabase.")
            versao = active[0]
        metadata = conn.execute("SELECT formato, velocidade_global FROM referencia.versoes WHERE id = %s", (versao,)).fetchone()
        if not metadata or metadata[0] != 1:
            raise ValueError("Versão da rede inexistente ou formato incompatível.")

        def read(table, columns, order):
            # All identifiers are internal constants, never request input.
            from psycopg import sql
            query = sql.SQL("SELECT {} FROM referencia.{} WHERE versao = %s ORDER BY {}").format(
                sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(table),
                sql.SQL(", ").join(map(sql.Identifier, order)),
            )
            return conn.execute(query, (versao,)).fetchall()

        rede.stops = {sid: (nome, lat, lon) for sid, nome, lat, lon in read("pontos", ("stop_id", "nome", "latitude", "longitude"), ("ordem",))}
        rede.servicos_info = {}
        rede.shapes_por_servico = {}
        for svc, nome, operadora, modo, ids in read("linhas", ("servico", "nome_linha", "operadora", "modo", "shape_ids"), ("ordem",)):
            rede.servicos_info[svc] = {"servico": svc, "nome_linha": nome, "operadora": operadora, "modo": modo}
            rede.shapes_por_servico[svc] = ids
        rede.info_shape, rede.shapes, rede.shapes_latlon = {}, {}, {}
        for sid, meta, arrays, mapa in read("tracados", ("shape_id", "metadados", "geometria_xy", "geometria_mapa"), ("ordem",)):
            rede.info_shape[sid] = meta
            rede.shapes[sid] = tuple(np.array(a, dtype=float) for a in arrays)
            rede.shapes_latlon[sid] = mapa
        rede.pts_por_shape = {sid: [] for sid in rede.shapes}
        for sid, seq, stop, dist, tempo in read("paradas_tracado", ("shape_id", "sequencia", "stop_id", "distancia_m", "tempo_gtfs_s"), ("shape_id", "posicao")):
            rede.pts_por_shape[sid].append((seq, stop, rede.stops[stop][0], dist, tempo))
        headways = collections.defaultdict(list)
        for sid, dia, inicio, fim, intervalo in read("frequencias", ("shape_id", "dia", "inicio_s", "fim_s", "intervalo_s"), ("shape_id", "dia", "inicio_s", "fim_s", "intervalo_s")):
            headways[(sid, dia)].append((inicio, fim, intervalo))
        rede.headways = dict(headways)
        rede.med_trecho, rede.vel_servico, rede.vel_global = {}, {}, 4.5
        if carregar_historico:
            rede.med_trecho = {(sid, indice): (mediana, n) for sid, indice, mediana, n in read("tempos_trecho", ("shape_id", "indice", "mediana_s", "amostras"), ("shape_id", "indice"))}
            rede.vel_servico = dict(read("velocidades_linha", ("servico", "velocidade_ms"), ("servico",)))
            rede.vel_global = metadata[1]

    servicos = collections.defaultdict(set)
    shapes = collections.defaultdict(list)
    for sid, pontos in rede.pts_por_shape.items():
        svc = rede.info_shape[sid].get("servico", "")
        for _, stop, *_ in pontos:
            if svc:
                servicos[stop].add(svc)
            shapes[stop].append(sid)
    rede.servicos_por_stop = {stop: sorted(values) for stop, values in servicos.items()}
    rede.shapes_por_stop = dict(shapes)
    rede.stop_ids = list(rede.stops)
    rede.stop_x, rede.stop_y = xy(
        np.array([rede.stops[s][1] for s in rede.stop_ids]),
        np.array([rede.stops[s][2] for s in rede.stop_ids]),
    )
    rede._perfil_cache = {}
    rede.fonte_rede = "supabase"
    rede.versao_rede = versao
