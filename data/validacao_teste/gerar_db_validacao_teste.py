#!/usr/bin/env python3
"""Gera banco de dados de validação e teste no padrão oficial do Builders Day Rio (1565)
a partir da API ao vivo da SMTR (Ônibus, BRT e VLT).

Estrutura gerada (idêntica a builders-day-rio/mobilidade/exemplos/*):
  data/validacao_teste/
    validacao/
      gps.jsonl.gz                 # {"minuto_utc": "...", "registros": [...]} (onibus + brt + vlt)
      pedidos-de-previsao.csv      # feita_em,id_veiculo,servico,stop_id,stop_name,chegada_prevista
      chegadas-observadas.csv      # id_veiculo,modo,servico,shape_id,direction_id,destino,stop_sequence,stop_id,stop_name,chegada_observada
    teste/
      gps.jsonl.gz                 # split disjunto (zero vazamento de veículos/linhas)
      pedidos-de-previsao.csv
      chegadas-observadas.csv
    resumo.json                    # metadados e contagens por modal e split

Notas importantes sobre os 3 modais na API SMTR:
  - Ônibus (SPPO): shape_id nativo (~78%) + projeção GTFS oficial (chegadas_observadas.py).
  - BRT (MOBI-Rio): API retorna shape_id vazio; o script infere o shape_id no GTFS da MOBI-Rio
    (agency_id=20001) para gerar pedidos e chegadas-observadas mantendo gps.jsonl.gz fiel à API.
    Retenção na API ao vivo: ~15 minutos (por isso o BRT é baixado primeiro).
  - VLT Carioca: salvo integralmente em gps.jsonl.gz (não existe no gtfs_schedule.zip,
    assim como nos arquivos oficiais do desafio, portanto não entra em pedidos/chegadas GTFS).

Uso:
    python3 data/validacao_teste/gerar_db_validacao_teste.py --minutos 15
    python3 data/validacao_teste/gerar_db_validacao_teste.py --minutos 40 --aguardar
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
import time
from typing import Any

import httpx
import numpy as np

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from monitor_rt.gtfs_index import IndiceRedeRT, projeta, xy  # noqa: E402

SMTR_URL = "https://its.mobilidade.rio/v1/geolocalizacao/veiculos"
HTTP_HEADERS = {"User-Agent": "hack-day-1565-dataset-builder/1.0"}

# Exatamente os 12 campos oficiais de builders-day-rio/mobilidade/scripts/baixar_gps.py
CAMPOS_OFICIAIS = [
    "id_veiculo",
    "modo",
    "servico",
    "sentido",
    "latitude",
    "longitude",
    "velocidade",
    "route_id",
    "trip_id",
    "shape_id",
    "direction_id",
    "datetime",
]


def parse_iso_utc(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def to_iso_utc(t: float) -> str:
    return dt.datetime.fromtimestamp(round(t), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _baixar_minuto_modo(
    client: httpx.Client,
    minuto_iso: str,
    modo: str,
    pausa: float = 0.22,
    max_paginas: int = 12,
    tentativas: int = 3,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Baixa 1 minuto completo de um modal na API SMTR, seguindo paginação."""
    registros: list[dict[str, Any]] = []
    pendentes: set[str] = set()
    cursor: str | None = None

    for _ in range(max_paginas):
        params: dict[str, Any] = {"minuto_utc": minuto_iso, "modo": modo, "limit": 5000}
        if cursor:
            params["cursor"] = cursor

        payload: dict[str, Any] | None = None
        for tent in range(tentativas):
            try:
                resp = client.get(SMTR_URL, params=params)
                resp.raise_for_status()
                payload = resp.json()
                break
            except Exception as exc:
                if tent == tentativas - 1:
                    print(f"  [AVISO] {modo} {minuto_iso} falhou após {tentativas} tentativas: {exc}", file=sys.stderr, flush=True)
                    return registros, sorted(pendentes)
                time.sleep(1.5 * (tent + 1))

        assert payload is not None
        for r in payload.get("data", []):
            registros.append({k: r.get(k) for k in CAMPOS_OFICIAIS})
        pendentes |= {k for k, v in (payload.get("providers_status") or {}).items() if v != "ok"}
        cursor = payload.get("next_cursor")
        if not cursor:
            break
        time.sleep(pausa)

    return registros, sorted(pendentes)


def coletar_janela_smtr(
    minutos: int = 15,
    aguardar: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Coleta `minutos` minutos contínuos de BRT, VLT e Ônibus.

    Estratégia:
      1. Se aguardar=False: coleta os últimos `minutos` minutos já disponíveis (BRT primeiro,
         pois o fornecedor Sonda retém apenas ~15 min!).
      2. Se aguardar=True e minutos > 15: baixa os últimos 15 min agora e aguarda minuto a minuto
         o restante da janela até completar `minutos` minutos.
    """
    agora = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    retro = min(minutos, 15) if aguardar else minutos
    # Começa em agora - retro minutos até agora - 1 minuto (último minuto fechado)
    inicio = agora - dt.timedelta(minutes=retro)
    minutos_retro = [(inicio + dt.timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(retro)]

    por_minuto: dict[str, list[dict[str, Any]]] = {m: [] for m in minutos_retro}

    with httpx.Client(timeout=25.0, headers=HTTP_HEADERS) as client:
        # Ordem intencional: BRT primeiro (retenção curta ~15 min), depois VLT, depois Ônibus
        for modo in ("brt", "vlt", "onibus"):
            print(f"\n==> Coletando modal '{modo}' ({len(minutos_retro)} minutos: {minutos_retro[0]} .. {minutos_retro[-1]})", flush=True)
            total_modo = 0
            for idx, m_iso in enumerate(minutos_retro, 1):
                regs, pend = _baixar_minuto_modo(client, m_iso, modo)
                por_minuto[m_iso].extend(regs)
                total_modo += len(regs)
                aviso = f" | pendentes={','.join(pend)}" if pend else ""
                print(f"  [{idx:2d}/{len(minutos_retro)}] {modo:6s} {m_iso}: {len(regs):5d} regs{aviso}", flush=True)
                time.sleep(0.22)
            print(f"  Subtotal '{modo}': {total_modo:,} registros", flush=True)

        # Coleta contínua opcional se usuário pedir janela > 15 min com --aguardar
        if aguardar and minutos > retro:
            faltam = minutos - retro
            print(f"\n==> Modo contínuo: aguardando mais {faltam} minutos em tempo real...", flush=True)
            ultimo_dt = dt.datetime.fromisoformat(minutos_retro[-1].replace("Z", "+00:00"))
            for step in range(1, faltam + 1):
                alvo_dt = ultimo_dt + dt.timedelta(minutes=step)
                # Espera até 20s após o fechamento do minuto alvo
                espera = (alvo_dt + dt.timedelta(seconds=80) - dt.datetime.now(dt.timezone.utc)).total_seconds()
                if espera > 0:
                    time.sleep(espera)
                m_iso = alvo_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                por_minuto[m_iso] = []
                conts = []
                for modo in ("brt", "vlt", "onibus"):
                    regs, _ = _baixar_minuto_modo(client, m_iso, modo)
                    por_minuto[m_iso].extend(regs)
                    conts.append(f"{modo}={len(regs)}")
                    time.sleep(0.22)
                print(f"  [+{step}/{faltam}] {m_iso}: {', '.join(conts)}", flush=True)

    return dict(sorted(por_minuto.items()))


def _decidir_splits_disjuntos(
    por_minuto: dict[str, list[dict[str, Any]]],
) -> dict[str, str]:
    """Atribui cada `id_veiculo` a 'validacao' ou 'teste' (50/50 estratificado por modal e linha).

    Regras anti-vazamento:
      - Mesmo veículo nunca aparece nos dois splits.
      - Cada linha (`servico`) fica inteira em apenas um split (preserva frota completa da linha
        para medir intervalos/comboios/buracos e evita vazamento de tráfego do mesmo corredor).
      - Dentro de cada modal (`onibus`, `brt`, `vlt`), as linhas são ordenadas por volume e
        alternadas entre `validacao` e `teste` para balancear perfeitamente os dois conjuntos.
    """
    veic_chave_cnt: dict[str, collections.Counter[tuple[str, str]]] = collections.defaultdict(collections.Counter)
    for regs in por_minuto.values():
        for r in regs:
            vid = str(r.get("id_veiculo") or "").strip()
            if not vid:
                continue
            modo = (r.get("modo") or "onibus").strip().lower()
            svc = str(r.get("servico") or "").strip()
            veic_chave_cnt[vid][(modo, svc)] += 1

    # Cada veículo herda seu (modo, servico) dominante
    veic_dom: dict[str, tuple[str, str]] = {
        vid: cnt.most_common(1)[0][0] for vid, cnt in veic_chave_cnt.items()
    }

    # Conta registros por (modo, servico) para ordenar linhas do maior ao menor volume
    vol_por_modo_svc: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for vid, (modo, svc) in veic_dom.items():
        if svc:
            vol_por_modo_svc[modo][svc] += sum(veic_chave_cnt[vid].values())

    split_por_modo_svc: dict[tuple[str, str], str] = {}
    for modo, cnt in vol_por_modo_svc.items():
        # Ordena por volume decrescente, desempate determinístico por nome do serviço
        ordenadas = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
        for idx, (svc, _) in enumerate(ordenadas):
            split_por_modo_svc[(modo, svc)] = "validacao" if (idx % 2 == 0) else "teste"

    split_por_veiculo: dict[str, str] = {}
    for vid, (modo, svc) in veic_dom.items():
        if svc and (modo, svc) in split_por_modo_svc:
            split_por_veiculo[vid] = split_por_modo_svc[(modo, svc)]
        else:
            h = int(hashlib.sha1(vid.encode("utf-8")).hexdigest()[:8], 16)
            split_por_veiculo[vid] = "validacao" if (h % 2 == 0) else "teste"

    return split_por_veiculo


def _gravar_gps_jsonl_gz(caminho: str, por_minuto: dict[str, list[dict[str, Any]]]) -> None:
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with gzip.open(caminho, "wt", encoding="utf-8") as f:
        for m_iso, regs in sorted(por_minuto.items()):
            f.write(
                json.dumps(
                    {"minuto_utc": m_iso, "registros": regs},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )


def _sanear_trajetorias_para_gtfs(
    por_minuto: dict[str, list[dict[str, Any]]],
) -> dict[str, list[tuple[float, float, float, str, str, str, float, str, float | None]]]:
    """Mesmo saneamento do script oficial chegadas_observadas.py.

    Retorna por veículo lista ordenada/deduplicada de:
      (t, lat, lon, shape_id, servico, modo, minuto_ts, sentido, direcao)
    """
    tr: dict[str, list[tuple[float, float, float, str, str, str, float, str, float | None]]] = collections.defaultdict(list)
    for m_iso, regs in sorted(por_minuto.items()):
        m_ts = parse_iso_utc(m_iso)
        for r in regs:
            lat = r.get("latitude")
            lon = r.get("longitude")
            dt_s = r.get("datetime")
            vid = str(r.get("id_veiculo") or "").strip()
            if lat is None or lon is None or not dt_s or not vid:
                continue
            try:
                lat_f = float(lat)
                lon_f = float(lon)
                t_obs = parse_iso_utc(dt_s)
            except (ValueError, TypeError):
                continue
            # Regra oficial chegadas_observadas.py: relógio errado ou registro muito antigo
            if t_obs < m_ts - 600.0 or t_obs > m_ts + 120.0:
                continue
            if not (-23.12 <= lat_f <= -22.72 and -43.85 <= lon_f <= -43.05):
                continue
            tr[vid].append(
                (
                    t_obs,
                    lat_f,
                    lon_f,
                    str(r.get("shape_id") or "").strip(),
                    str(r.get("servico") or "").strip(),
                    (r.get("modo") or "onibus").strip().lower(),
                    m_ts,
                    (r.get("sentido") or "").strip().lower(),
                    None,
                )
            )

    dedup: dict[str, list[tuple[float, float, float, str, str, str, float, str, float | None]]] = {}
    for vid, regs in tr.items():
        # Deduplica por timestamp mantendo primeiro registro em ordem de recebimento
        por_t: dict[float, tuple[float, float, float, str, str, str, float, str, float | None]] = {}
        for item in sorted(regs, key=lambda x: (x[0], x[6])):
            por_t.setdefault(item[0], item)
        dedup[vid] = [por_t[t] for t in sorted(por_t)]
    return dedup


def _resolver_shape_run(
    rede: IndiceRedeRT,
    run: list[tuple[float, float, float, str, str, str, float, str, float | None]],
) -> str | None:
    """Resolve shape_id: direto do GPS para ônibus; inferido no GTFS MOBI-Rio para BRT."""
    s_raw = run[-1][3]
    if s_raw and s_raw in rede.shapes and s_raw in rede.pts_por_shape:
        return s_raw
    modo = run[-1][5]
    svc = run[-1][4]
    if modo == "brt" and svc and svc in rede.shapes_por_servico:
        pontos_gps = [(r[0], r[1], r[2]) for r in run[-15:]]
        s_inf, off = rede.inferir_shape(svc, pontos_gps, sentido_texto=run[-1][7])
        if s_inf and off <= 80.0 and s_inf in rede.pts_por_shape:
            return s_inf
    return None


def gerar_chegadas_observadas(
    rede: IndiceRedeRT,
    tr: dict[str, list[tuple[float, float, float, str, str, str, float, str, float | None]]],
) -> tuple[list[tuple[Any, ...]], collections.Counter[str]]:
    """Algoritmo oficial de chegadas_observadas.py estendido para inferir shape_id do BRT."""
    out: list[tuple[Any, ...]] = []
    stats: collections.Counter[str] = collections.Counter()

    for vid, regs in tr.items():
        # Quebra em trechos seguidos: para ônibus segue exatamente chegadas_observadas.py (por shape_id);
        # para BRT (shape_id vazio na API), agrupa por (servico, sentido) para inferir o shape no GTFS MOBI-Rio.
        i = 0
        while i < len(regs):
            j = i
            modo_i = regs[i][5]
            if modo_i == "brt":
                chave_run = (modo_i, regs[i][4], regs[i][7])
                while j < len(regs) and (regs[j][5], regs[j][4], regs[j][7]) == chave_run:
                    j += 1
            else:
                chave_run = (modo_i, regs[i][3])
                while j < len(regs) and (regs[j][5], regs[j][3]) == chave_run:
                    j += 1
            run = regs[i:j]
            i = j

            modo = run[0][5]
            if modo == "vlt":
                stats["vlt_sem_gtfs"] += len(run)
                continue

            s = _resolver_shape_run(rede, run)
            if not s:
                stats[f"{modo}_sem_shape_gtfs"] += len(run)
                continue

            pts = rede.pts_por_shape.get(s, [])
            if len(pts) < 2 or len(run) < 2:
                continue

            info_s = rede.info_shape.get(s, {})
            sd = np.array([p[3] for p in pts], float)
            vistos: set[int] = set()
            prev: float | None = None
            pt: float | None = None
            pd_: float | None = None
            xs, ys = xy([r[1] for r in run], [r[2] for r in run])
            tol_off = 60.0

            for k, r in enumerate(run):
                dist, off = projeta(float(xs[k]), float(ys[k]), rede.shapes[s], prev)
                if off > tol_off:
                    stats[f"{modo}_fora_do_trajeto"] += 1
                    pt = None
                    continue
                stats[f"{modo}_no_trajeto"] += 1
                if prev is not None and dist < prev - 400.0:
                    vistos = set()
                    pt = None
                if pt is not None and pd_ is not None and 0 < r[0] - pt <= 90.0 and 0 < dist - pd_ <= 1500.0:
                    for q in np.flatnonzero((sd > pd_) & (sd <= dist)):
                        qi = int(q)
                        if qi in vistos:
                            continue
                        vistos.add(qi)
                        frac = (sd[qi] - pd_) / (dist - pd_)
                        stop_seq, sid, stop_name, _, _ = pts[qi]
                        t_ch = pt + frac * (r[0] - pt)
                        out.append(
                            (
                                vid,
                                modo,
                                r[4] or info_s.get("servico", ""),
                                s,
                                info_s.get("direction_id", ""),
                                info_s.get("destino", ""),
                                stop_seq,
                                sid,
                                stop_name,
                                t_ch,
                            )
                        )
                prev = dist
                pt = r[0]
                pd_ = dist

    out.sort(key=lambda r: (r[1], r[2], r[0], r[9]))
    return out, stats


def gerar_pedidos_previsao(
    rede: IndiceRedeRT,
    tr: dict[str, list[tuple[float, float, float, str, str, str, float, str, float | None]]],
    instantes_ts: list[float],
    k: int = 15,
    janela: float = 300.0,
) -> list[tuple[str, str, str, str, str, str]]:
    """Algoritmo oficial de chegadas_observadas.posicoes(), respeitando estritamente
    datetime < feita_em e minuto_utc < feita_em (sem vazamento temporal).
    """
    out: list[tuple[str, str, str, str, str, str]] = []

    for T in instantes_ts:
        feita_iso = to_iso_utc(T)
        for vid, regs in sorted(tr.items()):
            # Regra estrita de disponibilidade: observado < T e recebido < T
            ant = [r for r in regs if r[0] < T and r[6] < T]
            if not ant or T - ant[-1][0] > janela:
                continue
            modo = ant[-1][5]
            if modo == "vlt":
                continue

            # Último trecho contínuo antes de T (sem olhar nada >= T!)
            j = len(ant)
            if modo == "brt":
                chave_ult = (ant[-1][4], ant[-1][7])
                while j > 0 and (ant[j - 1][4], ant[j - 1][7]) == chave_ult:
                    j -= 1
            else:
                s_ult = ant[-1][3]
                while j > 0 and ant[j - 1][3] == s_ult:
                    j -= 1
            run = ant[j:][-40:]

            s = _resolver_shape_run(rede, run)
            if not s:
                continue
            pts = rede.pts_por_shape.get(s, [])
            if len(pts) < 2:
                continue

            xs, ys = xy([r[1] for r in run], [r[2] for r in run])
            prev: float | None = None
            off = 999.0
            for q in range(len(run)):
                d, off = projeta(float(xs[q]), float(ys[q]), rede.shapes[s], prev)
                if off <= 60.0:
                    prev = d
            if prev is None or off > 60.0:
                continue

            n = 0
            vistos_sid: set[str] = set()
            svc = run[-1][4] or rede.info_shape.get(s, {}).get("servico", "")
            for _, sid, nome, dist, _ in pts:
                if dist > prev + 30.0 and sid not in vistos_sid:
                    vistos_sid.add(sid)
                    out.append((feita_iso, vid, svc, sid, nome, ""))
                    n += 1
                    if n >= k:
                        break

    return out


def _escolher_instantes_feita_em(minutos_ordenados: list[str]) -> list[float]:
    """Escolhe instantes `feita_em` dentro da janela coletada deixando histórico antes
    e futuro depois para observação de chegadas.
    """
    n = len(minutos_ordenados)
    t0 = parse_iso_utc(minutos_ordenados[0])
    if n >= 50:
        # Mesmo padrão dos exemplos oficiais de 90 min: a cada 10 min entre +20m e -20m
        return [t0 + m * 60.0 for m in range(20, n - 19, 10)]
    if n >= 25:
        return [t0 + m * 60.0 for m in range(6, n - 14, 5)]
    # Janela curta (~15 min, limitada pela retenção do BRT na API):
    # deixa 4–6 min de histórico antes e 9–11 min de gabarito depois
    offsets = [m for m in (4, 6) if m < n - 4]
    if not offsets:
        offsets = [max(2, n // 3)]
    return [t0 + m * 60.0 for m in offsets]


def _contar_resumo_gps(por_minuto: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    regs_modo: collections.Counter[str] = collections.Counter()
    veic_modo: dict[str, set[str]] = collections.defaultdict(set)
    svcs_modo: dict[str, set[str]] = collections.defaultdict(set)
    for regs in por_minuto.values():
        for r in regs:
            modo = (r.get("modo") or "onibus").strip().lower()
            regs_modo[modo] += 1
            if r.get("id_veiculo"):
                veic_modo[modo].add(str(r["id_veiculo"]))
            if r.get("servico"):
                svcs_modo[modo].add(str(r["servico"]))
    return {
        modo: {
            "registros": regs_modo[modo],
            "veiculos": len(veic_modo[modo]),
            "linhas": len(svcs_modo[modo]),
        }
        for modo in ("onibus", "brt", "vlt")
    }


def _ler_gps_jsonl_gz(caminho: str) -> dict[str, list[dict[str, Any]]]:
    por_minuto: dict[str, list[dict[str, Any]]] = {}
    with gzip.open(caminho, "rt", encoding="utf-8") as f:
        for linha in f:
            if not linha.strip():
                continue
            obj = json.loads(linha)
            por_minuto[obj["minuto_utc"]] = obj.get("registros", [])
    return dict(sorted(por_minuto.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera DB de validação e teste no padrão oficial Builders Day Rio (Ônibus, BRT e VLT).")
    ap.add_argument("--minutos", type=int, default=15, help="Quantidade de minutos de GPS a coletar (padrão: 15, limite de retenção do BRT na API).")
    ap.add_argument("--aguardar", action="store_true", help="Se --minutos > 15, continua coletando em tempo real após os últimos 15 min.")
    ap.add_argument("--reprocessar", action="store_true", help="Reprocessa chegadas e pedidos a partir dos gps.jsonl.gz já salvos.")
    ap.add_argument("--saida", default=os.path.join(REPO_ROOT, "data", "validacao_teste"), help="Diretório de saída.")
    args = ap.parse_args()

    t_ini = time.time()
    print("Carregando índice GTFS (SPPO + MOBI-Rio BRT)...", flush=True)
    rede = IndiceRedeRT(carregar_historico=False)

    if args.reprocessar:
        gps_por_split = {
            sp: _ler_gps_jsonl_gz(os.path.join(args.saida, sp, "gps.jsonl.gz"))
            for sp in ("validacao", "teste")
        }
        minutos_ordenados = sorted(set(gps_por_split["validacao"]) | set(gps_por_split["teste"]))
        v_val = {str(r.get("id_veiculo") or "") for regs in gps_por_split["validacao"].values() for r in regs if r.get("id_veiculo")}
        v_tst = {str(r.get("id_veiculo") or "") for regs in gps_por_split["teste"].values() for r in regs if r.get("id_veiculo")}
    else:
        por_minuto = coletar_janela_smtr(minutos=args.minutos, aguardar=args.aguardar)
        minutos_ordenados = sorted(por_minuto.keys())
        if len(minutos_ordenados) < 6:
            sys.exit("Janela coletada muito curta (< 6 minutos).")
        split_por_veiculo = _decidir_splits_disjuntos(por_minuto)
        gps_por_split = {
            sp: {
                m_iso: [r for r in regs if split_por_veiculo.get(str(r.get("id_veiculo") or "").strip()) == sp]
                for m_iso, regs in por_minuto.items()
            }
            for sp in ("validacao", "teste")
        }
        v_val = {vid for vid, sp in split_por_veiculo.items() if sp == "validacao"}
        v_tst = {vid for vid, sp in split_por_veiculo.items() if sp == "teste"}

    instantes_ts = _escolher_instantes_feita_em(minutos_ordenados)
    print(
        f"\n==> Janela: {minutos_ordenados[0]} .. {minutos_ordenados[-1]} ({len(minutos_ordenados)} min) | "
        f"feita_em: {[to_iso_utc(t) for t in instantes_ts]}",
        flush=True,
    )

    resumo: dict[str, Any] = {
        "gerado_em_utc": to_iso_utc(time.time()),
        "fonte_api": SMTR_URL,
        "janela_utc": [minutos_ordenados[0], minutos_ordenados[-1]],
        "total_minutos": len(minutos_ordenados),
        "instantes_feita_em_utc": [to_iso_utc(t) for t in instantes_ts],
        "estrategia_split": "disjunto por veículo e linha (50/50 estratificado por modal: onibus, brt, vlt)",
        "splits": {},
    }

    for split_nome in ("validacao", "teste"):
        pasta = os.path.join(args.saida, split_nome)
        os.makedirs(pasta, exist_ok=True)

        gps_split = gps_por_split[split_nome]
        gps_path = os.path.join(pasta, "gps.jsonl.gz")
        if not args.reprocessar:
            _gravar_gps_jsonl_gz(gps_path, gps_split)

        tr = _sanear_trajetorias_para_gtfs(gps_split)
        chegadas, st_ch = gerar_chegadas_observadas(rede, tr)
        pedidos = gerar_pedidos_previsao(rede, tr, instantes_ts)

        ch_path = os.path.join(pasta, "chegadas-observadas.csv")
        with open(ch_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "id_veiculo",
                    "modo",
                    "servico",
                    "shape_id",
                    "direction_id",
                    "destino",
                    "stop_sequence",
                    "stop_id",
                    "stop_name",
                    "chegada_observada",
                ]
            )
            for row in chegadas:
                w.writerow(list(row[:9]) + [to_iso_utc(row[9])])

        ped_path = os.path.join(pasta, "pedidos-de-previsao.csv")
        with open(ped_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["feita_em", "id_veiculo", "servico", "stop_id", "stop_name", "chegada_prevista"])
            w.writerows(pedidos)

        ch_por_modo = collections.Counter(r[1] for r in chegadas)
        modo_por_vid = {vid: regs[-1][5] for vid, regs in tr.items() if regs}
        ped_por_modo = collections.Counter(modo_por_vid.get(p[1], "desconhecido") for p in pedidos)

        resumo["splits"][split_nome] = {
            "gps": _contar_resumo_gps(gps_split),
            "chegadas_observadas_total": len(chegadas),
            "chegadas_observadas_por_modo": dict(ch_por_modo),
            "pedidos_previsao_total": len(pedidos),
            "pedidos_previsao_por_modo": dict(ped_por_modo),
            "stats_projecao": dict(st_ch),
            "arquivos": {
                "gps": os.path.relpath(gps_path, REPO_ROOT),
                "pedidos": os.path.relpath(ped_path, REPO_ROOT),
                "chegadas": os.path.relpath(ch_path, REPO_ROOT),
            },
        }
        print(
            f"\n[{split_nome.upper()}] GPS={resumo['splits'][split_nome]['gps']} | "
            f"chegadas={dict(ch_por_modo)} (total={len(chegadas)}) | "
            f"pedidos={dict(ped_por_modo)} (total={len(pedidos)})",
            flush=True,
        )

    assert not (v_val & v_tst), "Vazamento de veículo detectado entre validação e teste!"
    resumo["veiculos_disjuntos_verificado"] = True

    resumo_path = os.path.join(args.saida, "resumo.json")
    with open(resumo_path, "w", encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2)

    print(f"\nConcluído em {time.time() - t_ini:.1f}s! Resumo salvo em {resumo_path}", flush=True)


if __name__ == "__main__":
    main()
