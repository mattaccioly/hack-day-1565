"""Coletor e saneador unificado de GPS (Modo Ao Vivo SMTR + Modo Replay Desafio).

Etapa 1 do PRD (Saneamento):
  - Remove registros duplicados (mesmo veículo + datetime);
  - Filtra relógio errado (datetime muito distante de minuto_utc);
  - Descarta coordenadas fora dos limites do município do Rio de Janeiro;
  - Filtra velocidades absurdas (> 100 ou negativas);
  - Respeita estritamente a regra de disponibilidade: datetime < T e minuto_utc < T.
"""
from __future__ import annotations

import collections
import datetime as dt
import gzip
import json
import lzma
import os
import time
from typing import Any

import httpx

SMTR_API_URL = "https://its.mobilidade.rio/v1/geolocalizacao/veiculos"
_HTTP_HEADERS = {"User-Agent": "hack-day-1565-monitor-rt/1.0"}

# Bounding box generoso do Município do Rio de Janeiro + acessos imediatos
RIO_LAT_MIN, RIO_LAT_MAX = -23.12, -22.72
RIO_LON_MIN, RIO_LON_MAX = -43.85, -43.05

_LIVE_CACHE: dict[tuple[Any, ...], tuple[float, list[dict[str, Any]]]] = {}
_REPLAY_CACHE: dict[str, tuple[dict[str, list[dict[str, Any]]], float, float]] = {}


def parse_iso_utc(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def to_iso_utc(ts_val: float) -> str:
    return dt.datetime.fromtimestamp(round(ts_val), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_iso_rio(ts_val: float) -> str:
    rio = dt.datetime.fromtimestamp(round(ts_val), dt.timezone.utc) - dt.timedelta(hours=3)
    return rio.strftime("%Y-%m-%d %H:%M:%S (BRT)")


def _abrir_jsonl(caminho: str):
    if caminho.endswith(".xz"):
        return lzma.open(caminho, "rt", encoding="utf-8")
    if caminho.endswith(".gz"):
        return gzip.open(caminho, "rt", encoding="utf-8")
    return open(caminho, encoding="utf-8")


def _sanear_registro(r: dict[str, Any], minuto_ts: float) -> dict[str, Any] | None:
    lat = r.get("latitude")
    lon = r.get("longitude")
    dt_str = r.get("datetime")
    vid = r.get("id_veiculo")
    if lat is None or lon is None or not dt_str or not vid:
        return None
    try:
        lat_f = float(lat)
        lon_f = float(lon)
        t_obs = parse_iso_utc(dt_str)
    except (ValueError, TypeError):
        return None

    if not (RIO_LAT_MIN <= lat_f <= RIO_LAT_MAX and RIO_LON_MIN <= lon_f <= RIO_LON_MAX):
        return None
    # Filtra relógio errado (~3h) ou pacotes reenviados muito antigos
    if t_obs < minuto_ts - 600.0 or t_obs > minuto_ts + 120.0:
        return None

    vel = r.get("velocidade")
    vel_limpa: float | None = None
    if vel is not None:
        try:
            vf = float(vel)
            if 0.0 <= vf <= 100.0:
                vel_limpa = vf
        except (ValueError, TypeError):
            pass

    direcao = r.get("direcao")
    dir_limpa: float | None = None
    if direcao is not None:
        try:
            df = float(direcao)
            if 0.0 <= df <= 360.0:
                dir_limpa = df
        except (ValueError, TypeError):
            pass

    return {
        "id_veiculo": str(vid),
        "modo": (r.get("modo") or "onibus").lower(),
        "sistema": r.get("sistema"),
        "servico": str(r.get("servico") or "").strip(),
        "sentido": (r.get("sentido") or "").strip().lower(),
        "latitude": lat_f,
        "longitude": lon_f,
        "velocidade": vel_limpa,
        "direcao": dir_limpa,
        "shape_id": str(r.get("shape_id") or "").strip(),
        "route_id": str(r.get("route_id") or "").strip(),
        "trip_id": str(r.get("trip_id") or "").strip(),
        "direction_id": r.get("direction_id"),
        "t": t_obs,
        "minuto_ts": minuto_ts,
        "qualidade_sinal": r.get("qualidade_sinal"),
    }


def _deduplicar_por_veiculo(registros: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    por_v: dict[str, dict[float, dict[str, Any]]] = collections.defaultdict(dict)
    for r in registros:
        por_v[r["id_veiculo"]][r["t"]] = r
    return {vid: [regs[t] for t in sorted(regs)] for vid, regs in por_v.items()}


def _fetch_minuto_smtr(
    minuto_iso: str | None = None,
    modo: str | None = None,
    servico: str | None = None,
    id_veiculo: str | None = None,
    max_paginas: int = 3,
    limit: int = 500,
) -> tuple[float, list[dict[str, Any]]]:
    """Busca 1 minuto na API ao vivo da SMTR com cache em memória."""
    eh_atual = minuto_iso is None
    ttl = 15.0 if eh_atual else 300.0
    cache_key = (minuto_iso or "NOW", modo or "", servico or "", id_veiculo or "", max_paginas, limit)
    cached = _LIVE_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < ttl:
        regs = cached[1]
        m_ts = regs[0]["minuto_ts"] if regs else time.time()
        return m_ts, regs

    params: dict[str, Any] = {"limit": limit}
    if minuto_iso:
        params["minuto_utc"] = minuto_iso
    if modo:
        params["modo"] = modo
    if servico:
        params["servico"] = servico
    if id_veiculo:
        params["id_veiculo"] = id_veiculo

    brutos: list[dict[str, Any]] = []
    minuto_ts = time.time()
    cursor: str | None = None

    with httpx.Client(timeout=8.0, headers=_HTTP_HEADERS) as client:
        for _ in range(max_paginas):
            req_params = dict(params)
            if cursor:
                req_params["cursor"] = cursor
            resp = client.get(SMTR_API_URL, params=req_params)
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("minuto_utc"):
                minuto_ts = parse_iso_utc(payload["minuto_utc"])
            for item in payload.get("data", []):
                saneado = _sanear_registro(item, minuto_ts)
                if saneado:
                    brutos.append(saneado)
            cursor = payload.get("next_cursor")
            if not cursor:
                break

    _LIVE_CACHE[cache_key] = (time.time(), brutos)
    return minuto_ts, brutos


def coletar_ao_vivo(
    servico: str | None = None,
    modo: str | None = None,
    id_veiculo: str | None = None,
    janela_min: int = 6,
) -> tuple[float, dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Coleta janela deslizante dos últimos N minutos na API ao vivo da SMTR.

    Com a frota ao vivo ligada (padrão), lê da janela em memória que a thread de fundo mantém
    para a rede inteira; só cai na coleta por consulta enquanto a frota ainda não baixou o
    primeiro minuto (ou com FROTA_AO_VIVO=0)."""
    from . import frota_ao_vivo

    if frota_ao_vivo.habilitada():
        fr = frota_ao_vivo.frota()
        if fr.pronta or fr.esperar_pronta(float(os.environ.get("FROTA_ESPERA_S", "2"))):
            return fr.snapshot(servico=servico, modo=modo, id_veiculo=id_veiculo, janela_min=janela_min)

    agora = time.time()
    minuto_base = int(agora // 60) * 60
    todos: list[dict[str, Any]] = []
    erros: list[str] = []
    max_ts = agora

    # Busca minuto atual + minutos anteriores para ter trajetória (velocidade/parado/inferência de shape)
    janela = max(1, min(janela_min, 15))
    max_paginas = 4 if (servico or id_veiculo) else 2

    # O minuto corrente vem vazio na SMTR ("providers pending"): começa pelo último fechado.
    for offset in range(1, janela + 1):
        minuto_iso = to_iso_utc(minuto_base - offset * 60)
        try:
            m_ts, regs = _fetch_minuto_smtr(
                minuto_iso=minuto_iso,
                modo=modo,
                servico=servico,
                id_veiculo=id_veiculo,
                max_paginas=max_paginas,
            )
            if offset == 1:
                max_ts = m_ts + 60.0
            todos.extend(regs)
        except Exception as exc:
            erros.append(f"offset={offset}: {exc}")

    por_veiculo = _deduplicar_por_veiculo(todos)
    meta = {
        "fonte": "ao_vivo",
        "janela_min": janela,
        "registros_saneados": len(todos),
        "veiculos_unicos": len(por_veiculo),
        "erros_coleta": erros,
    }
    return max_ts, por_veiculo, meta


def resumo_modos_ao_vivo() -> dict[str, Any]:
    """Snapshot rápido ao vivo dos 3 modais suportados pela API da SMTR: ônibus, BRT e VLT."""
    from . import frota_ao_vivo

    if frota_ao_vivo.habilitada():
        fr = frota_ao_vivo.frota()
        if fr.pronta:
            t_ref, por_v, meta = fr.snapshot(janela_min=3)
            ref_utc = meta.get("minuto_mais_recente_utc") or to_iso_utc(t_ref)
            por_modo: dict[str, list[dict[str, Any]]] = {"onibus": [], "brt": [], "vlt": []}
            for regs in por_v.values():
                for r in regs:
                    m = r.get("modo") or "onibus"
                    if m in por_modo:
                        por_modo[m].append(r)
            resumo_mem: dict[str, Any] = {}
            for modo in ("onibus", "brt", "vlt"):
                regs = por_modo[modo]
                veiculos = {r["id_veiculo"] for r in regs}
                com_shape = sum(1 for r in regs if r.get("shape_id"))
                linhas = collections.Counter(r["servico"] for r in regs if r.get("servico"))
                resumo_mem[modo] = {
                    "ok": True,
                    "minuto_utc": ref_utc,
                    "registros_amostra": len(regs),
                    "veiculos_amostra": len(veiculos),
                    "pct_com_shape_id": round(100.0 * com_shape / max(1, len(regs)), 1),
                    "top_linhas_ativas": [{"servico": k, "registros": v} for k, v in linhas.most_common(10)],
                }
            return {"referencia_utc": ref_utc, "modos": resumo_mem}

    resumo: dict[str, Any] = {}
    ref_utc = to_iso_utc(time.time())
    for modo in ("onibus", "brt", "vlt"):
        try:
            m_ts, regs = _fetch_minuto_smtr(modo=modo, max_paginas=2, limit=500)
            ref_utc = to_iso_utc(m_ts)
            veiculos = {r["id_veiculo"] for r in regs}
            com_shape = sum(1 for r in regs if r["shape_id"])
            linhas = collections.Counter(r["servico"] for r in regs if r["servico"])
            resumo[modo] = {
                "ok": True,
                "minuto_utc": to_iso_utc(m_ts),
                "registros_amostra": len(regs),
                "veiculos_amostra": len(veiculos),
                "pct_com_shape_id": round(100.0 * com_shape / max(1, len(regs)), 1),
                "top_linhas_ativas": [{"servico": k, "registros": v} for k, v in linhas.most_common(10)],
            }
        except Exception as exc:
            resumo[modo] = {"ok": False, "erro": str(exc)}
    return {"referencia_utc": ref_utc, "modos": resumo}


def _resolver_arquivo_replay(data_dir: str, fonte: str) -> str:
    mapa = {
        "caso-adicional": os.path.join(data_dir, "caso-adicional", "gps.jsonl.gz"),
        "linha-371": os.path.join(data_dir, "caso-adicional", "gps.jsonl.gz"),
        "caso-principal-a": os.path.join(data_dir, "caso-principal", "gps-sabado-a.jsonl.xz"),
        "caso-principal-b": os.path.join(data_dir, "caso-principal", "gps-sabado-b.jsonl.xz"),
        "linha-629": os.path.join(data_dir, "exemplos", "linha-629", "gps.jsonl.gz"),
        "linha-557": os.path.join(data_dir, "exemplos", "linha-557", "gps.jsonl.gz"),
        "linha-483": os.path.join(data_dir, "exemplos", "linha-483", "gps.jsonl.gz"),
        "linha-867": os.path.join(data_dir, "exemplos", "linha-867", "gps.jsonl.gz"),
        "linha-863": os.path.join(data_dir, "exemplos", "linha-863", "gps.jsonl.gz"),
    }
    if fonte in mapa and os.path.exists(mapa[fonte]):
        return mapa[fonte]
    raise FileNotFoundError(
        f"Fonte de replay '{fonte}' não encontrada. Opções: {', '.join(sorted(mapa.keys()))}"
    )


def iterar_janelas_replay(
    data_dir: str,
    fonte: str,
    janela_min: int = 10,
    servico_filtro: str | None = None,
):
    """Itera minuto a minuto em streaming sobre um arquivo de replay (.gz ou .xz).

    Mantém janela deslizante por (servico, id_veiculo) respeitando datetime < T e
    minuto_utc < T, permitindo processar o caso-principal (1,8M registros) com RAM baixa.
    Gera tuplas (t_ref, por_servico_veiculo, meta_base).
    """
    caminho = _resolver_arquivo_replay(data_dir, fonte)
    janela_s = max(1, janela_min) * 60.0
    # servico -> id_veiculo -> dict[t_obs, registro]
    buffer: dict[str, dict[str, dict[float, dict[str, Any]]]] = collections.defaultdict(
        lambda: collections.defaultdict(dict)
    )
    fonte_label = f"replay:{fonte}"

    with _abrir_jsonl(caminho) as f:
        for linha in f:
            if not linha.strip():
                continue
            obj = json.loads(linha)
            m_ts = parse_iso_utc(obj["minuto_utc"])
            t_ref = m_ts + 60.0
            t_cut = t_ref - janela_s

            for item in obj.get("registros", []):
                saneado = _sanear_registro(item, m_ts)
                if not saneado:
                    continue
                svc = saneado["servico"]
                if not svc or (servico_filtro and svc != servico_filtro):
                    continue
                if saneado["t"] < t_ref and saneado["minuto_ts"] < t_ref:
                    buffer[svc][saneado["id_veiculo"]][saneado["t"]] = saneado

            # Expurga registros fora da janela deslizante e monta snapshot do minuto
            snapshot: dict[str, dict[str, list[dict[str, Any]]]] = {}
            for svc in list(buffer.keys()):
                por_v_raw = buffer[svc]
                por_v_limpo: dict[str, list[dict[str, Any]]] = {}
                for vid in list(por_v_raw.keys()):
                    regs_map = por_v_raw[vid]
                    for t_old in [t for t in regs_map if t < t_cut]:
                        del regs_map[t_old]
                    if not regs_map:
                        del por_v_raw[vid]
                        continue
                    por_v_limpo[vid] = [regs_map[t] for t in sorted(regs_map)]
                if not por_v_limpo:
                    del buffer[svc]
                else:
                    snapshot[svc] = por_v_limpo

            meta_base = {
                "fonte": fonte_label,
                "janela_min": janela_min,
            }
            yield t_ref, snapshot, meta_base


def _carregar_arquivo_replay(caminho: str) -> tuple[dict[str, list[dict[str, Any]]], float, float]:
    if caminho in _REPLAY_CACHE:
        return _REPLAY_CACHE[caminho]
    todos: list[dict[str, Any]] = []
    t_min, t_max = float("inf"), 0.0
    with _abrir_jsonl(caminho) as f:
        for linha in f:
            if not linha.strip():
                continue
            obj = json.loads(linha)
            m_ts = parse_iso_utc(obj["minuto_utc"])
            t_min = min(t_min, m_ts)
            t_max = max(t_max, m_ts)
            for item in obj.get("registros", []):
                saneado = _sanear_registro(item, m_ts)
                if saneado:
                    todos.append(saneado)
    por_v = _deduplicar_por_veiculo(todos)
    _REPLAY_CACHE[caminho] = (por_v, t_min, t_max)
    return por_v, t_min, t_max


def coletar_replay(
    data_dir: str,
    fonte: str = "caso-adicional",
    hora_simulada: str | None = None,
    servico: str | None = None,
    id_veiculo: str | None = None,
    janela_min: int = 15,
) -> tuple[float, dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Coleta registros do arquivo de replay respeitando datetime < T e minuto_utc < T."""
    caminho = _resolver_arquivo_replay(data_dir, fonte)
    por_v_total, t_min, t_max = _carregar_arquivo_replay(caminho)

    # Padrão: fim da janela (ex.: 14:10:00Z = 11h10 Rio no caso-adicional)
    t_ref = parse_iso_utc(hora_simulada) if hora_simulada else (t_max + 60.0)
    t_inicio = t_ref - max(1, janela_min) * 60.0

    filtrado: dict[str, list[dict[str, Any]]] = {}
    total_regs = 0
    for vid, regs in por_v_total.items():
        if id_veiculo and vid != id_veiculo:
            continue
        validos = [
            r
            for r in regs
            if r["t"] < t_ref
            and r["minuto_ts"] < t_ref
            and r["t"] >= t_inicio
            and (not servico or r["servico"] == servico)
        ]
        if validos:
            filtrado[vid] = validos
            total_regs += len(validos)

    meta = {
        "fonte": f"replay:{fonte}",
        "janela_min": janela_min,
        "janela_arquivo_utc": [to_iso_utc(t_min), to_iso_utc(t_max + 60.0)],
        "registros_saneados": total_regs,
        "veiculos_unicos": len(filtrado),
    }
    return t_ref, filtrado, meta
