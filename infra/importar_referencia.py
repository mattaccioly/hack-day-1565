"""Import the operational GTFS index and historical profiles into Supabase.

python -m infra.importar_referencia --planejar
python -m infra.importar_referencia --aplicar

Always rebuild from source files in a temporary cache. No GPS, holdout labels,
sample decisions or prediction submissions are imported into operational tables.
COPY uses client-side STDIN, never server-side files. Imports are transactional
and repeatable; a version is activated only after full readback verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

from monitor_rt import gtfs_index

FORMATO = 1
COLUNAS = {
    "pontos": ("stop_id", "ordem", "nome", "latitude", "longitude"),
    "linhas": ("servico", "ordem", "nome_linha", "operadora", "modo", "shape_ids"),
    "tracados": ("shape_id", "ordem", "metadados", "geometria_xy", "geometria_mapa"),
    "paradas_tracado": ("shape_id", "posicao", "sequencia", "stop_id", "distancia_m", "tempo_gtfs_s"),
    "frequencias": ("shape_id", "dia", "inicio_s", "fim_s", "intervalo_s"),
    "tempos_trecho": ("shape_id", "indice", "mediana_s", "amostras"),
    "velocidades_linha": ("servico", "velocidade_ms"),
}
JSON_COLUNAS = {"shape_ids", "metadados", "geometria_xy", "geometria_mapa"}


def sha_arquivo(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def hash_linhas(rows):
    # Sort serialized rows so database query order doesn't affect integrity checks.
    encoded = sorted(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")) for row in rows)
    return hashlib.sha256("\n".join(encoded).encode()).hexdigest()


def extrair(rede):
    rows = {table: [] for table in COLUNAS}
    for ordem, (sid, (nome, lat, lon)) in enumerate(rede.stops.items()):
        rows["pontos"].append((sid, ordem, nome, lat, lon))
    for ordem, (svc, info) in enumerate(rede.servicos_info.items()):
        rows["linhas"].append((svc, ordem, info["nome_linha"], info["operadora"], info["modo"], rede.shapes_por_servico[svc]))
    for ordem, (sid, arrays) in enumerate(rede.shapes.items()):
        rows["tracados"].append((sid, ordem, rede.info_shape[sid], [a.tolist() for a in arrays], rede.shapes_latlon[sid]))
        for pos, (seq, stop_id, _nome, dist, tempo) in enumerate(rede.pts_por_shape.get(sid, [])):
            rows["paradas_tracado"].append((sid, pos, seq, stop_id, dist, tempo))
    for (sid, dia), faixas in rede.headways.items():
        for inicio, fim, intervalo in faixas:
            rows["frequencias"].append((sid, dia, inicio, fim, intervalo))
    for (sid, indice), (mediana, n) in rede.med_trecho.items():
        rows["tempos_trecho"].append((sid, indice, mediana, n))
    for svc, vel in rede.vel_servico.items():
        rows["velocidades_linha"].append((svc, vel))
    return rows


def preparar(data_dir):
    data_dir = Path(data_dir).resolve()
    sources = [data_dir / "referencias" / "gtfs_schedule.zip", *sorted((data_dir / "historico").glob("chegadas-observadas-*.csv.gz"))]
    if len(sources) < 2 or not sources[0].is_file():
        raise ValueError("GTFS e histórico de chegadas são obrigatórios.")
    origens = [{"arquivo": str(p.relative_to(data_dir)), "sha256": sha_arquivo(p), "bytes": p.stat().st_size} for p in sources]
    codigo_sha = sha_arquivo(gtfs_index.__file__)
    versao = hashlib.sha256(json.dumps({"formato": FORMATO, "origens": origens, "codigo_indice": codigo_sha}, sort_keys=True).encode()).hexdigest()
    cache_anterior = gtfs_index.CACHE_DIR
    with tempfile.TemporaryDirectory(prefix="rede-supabase-") as cache:
        try:
            gtfs_index.CACHE_DIR = cache
            rede = gtfs_index.IndiceRedeRT(data_dir=str(data_dir), carregar_historico=True, fonte="arquivos")
        finally:
            gtfs_index.CACHE_DIR = cache_anterior
    if not rede.med_trecho:
        raise ValueError("Perfil histórico vazio; importação interrompida.")
    if any(sha_arquivo(p) != record["sha256"] for p, record in zip(sources, origens)):
        raise ValueError("As fontes mudaram durante a extração. Repita a importação.")
    rows = extrair(rede)
    return versao, origens, rows, rede.vel_global


def conferir(conn, versao, rows):
    for table, columns in COLUNAS.items():
        query = sql.SQL("SELECT {} FROM referencia.{} WHERE versao = %s").format(
            sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(table),
        )
        fetched = conn.execute(query, (versao,)).fetchall()
        if len(fetched) != len(rows[table]) or hash_linhas(fetched) != hash_linhas(rows[table]):
            expected = {json.dumps(row, ensure_ascii=False, sort_keys=True): row for row in rows[table]}
            actual = {json.dumps(row, ensure_ascii=False, sort_keys=True): row for row in fetched}
            missing = next((row for key, row in expected.items() if key not in actual), None)
            extra = next((row for key, row in actual.items() if key not in expected), None)
            print(f"Diagnóstico {table}: esperado={repr(missing)[:350]}, recebido={repr(extra)[:350]}", flush=True)
            raise ValueError(f"Divergência na leitura de {table}; ativação cancelada.")
        print(f"Conferido {table}: {len(fetched):,} registros", flush=True)


def importar(conn, versao, origens, rows, velocidade_global):
    # Some hosted roles override this to 0, rounding text float output to 15
    # significant digits. Preserve exact IEEE-754 roundtrips for integrity checks.
    conn.execute("SET LOCAL extra_float_digits = 3")
    contagens = {table: len(values) for table, values in rows.items()}
    hashes = {table: hash_linhas(values) for table, values in rows.items()}
    # Serialize imports and activation. Readers retain a consistent previous version.
    conn.execute("SELECT pg_advisory_xact_lock(1565, 1)")
    existing = conn.execute("SELECT id FROM referencia.versoes WHERE id = %s", (versao,)).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO referencia.versoes(id, formato, origens, contagens, hashes, velocidade_global) VALUES (%s,%s,%s,%s,%s,%s)",
            (versao, FORMATO, Jsonb(origens), Jsonb(contagens), Jsonb(hashes), velocidade_global),
        )
        for table, columns in COLUNAS.items():
            query = sql.SQL("COPY referencia.{} ({}) FROM STDIN").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, ("versao", *columns))),
            )
            with conn.cursor().copy(query) as copy:
                for row in rows[table]:
                    copy.write_row((versao, *(Jsonb(v) if c in JSON_COLUNAS else v for c, v in zip(columns, row))))
            print(f"Transferido {table}: {len(rows[table]):,} registros", flush=True)
    else:
        print("Versão já importada; validando sem duplicar registros.", flush=True)
    conferir(conn, versao, rows)
    conn.execute(
        "INSERT INTO referencia.ativa(singleton, versao) VALUES (true, %s) ON CONFLICT(singleton) DO UPDATE SET versao=excluded.versao",
        (versao,),
    )
    return contagens


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--planejar", action="store_true")
    mode.add_argument("--aplicar", action="store_true")
    parser.add_argument("--data-dir", default=os.getenv("DATA_DIR", gtfs_index.DATA_DIR))
    parser.add_argument("--relatorio", type=Path, help="Grava resumo sem credenciais em JSON")
    args = parser.parse_args()
    print("Reconstruindo índice a partir do GTFS e das chegadas históricas…", flush=True)
    versao, origens, rows, vel = preparar(args.data_dir)
    resumo = {"versao": versao, "origens": origens, "contagens": {k: len(v) for k, v in rows.items()}, "velocidade_global_ms": vel}
    if args.aplicar:
        with psycopg.connect(os.environ["DATABASE_URL"], sslmode="require", connect_timeout=10) as conn:
            importar(conn, versao, origens, rows, vel)
        print("Transferência validada e versão ativada.", flush=True)
        resumo["verificado_em"] = datetime.now(timezone.utc).isoformat()
        resumo["hashes"] = {table: hash_linhas(values) for table, values in rows.items()}
        resumo["uso"] = "operacional; não usar este perfil para medir acurácia no holdout de 21/11"
        if args.relatorio:
            args.relatorio.write_text(json.dumps(resumo, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
