"""Motor de análise em tempo real (Etapas 2, 3, 4a e 4b do PRD).

Suporta os 3 modais da SMTR:
  - Ônibus (SPPO): projeção via shape_id + fallback por inferência + perfil histórico Igor (77%+);
  - BRT (MOBI-Rio): inferência automática de shape_id sobre o GTFS da MOBI-Rio + stop_times;
  - VLT: rastreamento cinemático por GPS (velocidade real por delta de posição, paradas, espaçamento).
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import threading
from typing import Any

import numpy as np

from .coletor import to_iso_rio, to_iso_utc
from .gtfs_index import IndiceRedeRT, haversine_m, projeta, xy


# Peso do ritmo do próprio veículo na previsão de chegada.
# Medido em 28/11 nos 5 exemplos (4.193 pedidos, perfil aprendido só com 07 e 14/11; ver medir_previsao.py):
#   peso 0,35 -> 75,0% dentro de 2 min (erro médio 1,86 min)
#   peso 0    -> 78,0% dentro de 2 min (erro médio 1,42 min); o v1 de modelagem/eta.py dá 77,1%
# O ritmo continua calculado para o índice de lentidão e os detectores. Só deixa de esticar a previsão,
# até o modelo de resíduo (v2) entrar com essa informação medida.
PESO_RITMO_ETA = 0.0

_CALIBRACAO_INCERTEZA_PATH = os.environ.get(
    "MONITOR_RT_INCERTEZA_PATH",
    os.path.join(os.path.dirname(__file__), "calibracao_incerteza.json"),
)
_CALIBRACAO_INCERTEZA_CACHE: list[dict[str, float]] | None = None


def _carregar_calibracao_incerteza() -> list[dict[str, float]]:
    """Carrega faixa P10/P90 por horizonte (entrega 4.2 do Igor), se o arquivo existir."""
    global _CALIBRACAO_INCERTEZA_CACHE
    if _CALIBRACAO_INCERTEZA_CACHE is not None:
        return _CALIBRACAO_INCERTEZA_CACHE
    faixas: list[dict[str, float]] = []
    if os.path.isfile(_CALIBRACAO_INCERTEZA_PATH):
        try:
            with open(_CALIBRACAO_INCERTEZA_PATH, encoding="utf-8") as f:
                raw = json.load(f)
            itens = raw.get("faixas", raw) if isinstance(raw, dict) else raw
            if isinstance(itens, list):
                for item in itens:
                    if isinstance(item, dict) and "max_eta_min" in item:
                        faixas.append(
                            {
                                "max_eta_min": float(item["max_eta_min"]),
                                "margem_min": float(
                                    item.get("margem_min")
                                    or max(abs(float(item.get("p10_min", 0.0))), abs(float(item.get("p90_min", 0.0))))
                                ),
                            }
                        )
                faixas.sort(key=lambda x: x["max_eta_min"])
        except Exception:
            faixas = []
    _CALIBRACAO_INCERTEZA_CACHE = faixas
    return faixas


_USAR_MODELO = os.environ.get("MONITOR_RT_MODELO", "1") != "0"
_PREVISOR_LOCK = threading.Lock()


def _get_previsor():
    """Carrega o singleton Previsor com lock para evitar corrida de múltiplas threads no boot."""
    if not _USAR_MODELO:
        return None
    try:
        from modelagem import preve
        if preve._PREVISOR is not None or preve._ERRO is not None:
            return preve._PREVISOR
        with _PREVISOR_LOCK:
            return preve.previsor()
    except Exception:
        return None


def _previsao_modelo(servico: str, por_veiculo: dict[str, list[dict[str, Any]]], t_ref: float,
                     alvos: dict[str, list[str]] | None = None) -> dict[str, dict[str, dict[str, Any]]]:
    """Previsão do modelo treinado (modelagem/preve.py, HistGB sobre o perfil por trecho).
    Devolve {} se o modelo não estiver disponível; aí vale a conta v1 abaixo (perfil por trecho)."""
    p = _get_previsor()
    if not p:
        return {}
    try:
        return p.prever(por_veiculo, t_ref, alvos=alvos, chave=servico)
    except Exception:
        return {}


def _faixa_reserva(eta_s: float | None, chegada_ts: float | None) -> dict[str, Any]:
    """Faixa conformal por horizonte (modelagem/artefatos/atual/faixas.json) também para a conta v1,
    para nenhuma previsão chegar à tela sem faixa."""
    if eta_s is None or chegada_ts is None:
        return {}
    try:
        p = _get_previsor()
        if not p:
            return {}
        lo, hi = p.faixa(eta_s)
        a, b = chegada_ts + lo, chegada_ts + hi
        return {"p10_utc": to_iso_utc(a), "p90_utc": to_iso_utc(b), "p10_rio": to_iso_rio(a), "p90_rio": to_iso_rio(b)}
    except Exception:
        return {}


def _com_shape(rede, servico: str, por_veiculo: dict[str, list[dict[str, Any]]], t_ref: float) -> dict[str, list[dict[str, Any]]]:
    """O modelo usa o shape_id gravado em cada registro; no replay e no feed muitos registros vêm sem ele
    ou com um shape de outra versão do GTFS. Nesses casos usa o traçado que o monitor inferiu."""
    try:
        p = _get_previsor()
        if not p:
            return por_veiculo
        conhecidos = p.rede.shapes
    except Exception:
        return por_veiculo
    out = {}
    for vid, regs in por_veiculo.items():
        if regs and all(r.get("shape_id") in conhecidos for r in regs):
            out[vid] = regs; continue
        try:
            v = _analisar_veiculo_no_gtfs(rede, vid, regs, t_ref, servico_hint=servico)
            s = v.get("shape_id") if not v.get("fora_do_tracado") else None
        except Exception:
            s = None
        out[vid] = [r if r.get("shape_id") in conhecidos or not s else {**r, "shape_id": s} for r in regs]
    return out


def _campos_modelo(pm: dict[str, Any] | None, eta_s: float | None = None, chegada_ts: float | None = None) -> dict[str, Any]:
    if not pm:
        return {"fonte_previsao": "perfil_v1", **_faixa_reserva(eta_s, chegada_ts)}
    return {"fonte_previsao": pm["modelo"], "p10_utc": to_iso_utc(pm["p10_ts"]), "p90_utc": to_iso_utc(pm["p90_ts"]),
            "p10_rio": to_iso_rio(pm["p10_ts"]), "p90_rio": to_iso_rio(pm["p90_ts"])}


def _id_evento(tipo: str, servico: str, chave: str, minuto_bucket: int) -> str:
    raw = f"{tipo}|{servico}|{chave}|{minuto_bucket}".encode("utf-8")
    return "ev-" + hashlib.sha1(raw).hexdigest()[:8]


def _classificar_transito(indice: float | None) -> str:
    if indice is None:
        return "sem_referencia"
    if indice >= 2.0:
        return "engarrafado"
    if indice >= 1.45:
        return "lento"
    if indice >= 1.15:
        return "moderado"
    return "livre"


def _margem_incerteza_min(eta_s: float, atraso_gps_s: float, cobertura_hist: float) -> float:
    """Faixa ± em minutos calibrada pelo horizonte (arquivo P10/P90 ou heurística) e qualidade do dado."""
    eta_min = eta_s / 60.0
    base: float | None = None
    for faixa in _carregar_calibracao_incerteza():
        if eta_min <= faixa["max_eta_min"]:
            base = faixa["margem_min"]
            break
    if base is None:
        base = 1.5 if eta_s <= 300 else (2.5 if eta_s <= 600 else 4.0)
    if atraso_gps_s > 90:
        base += 1.0
    if cobertura_hist < 0.3:
        base += 1.0
    return round(base, 1)


def _velocidade_cinematica_gps(regs: list[dict[str, Any]], janela_s: float = 180.0) -> tuple[float | None, float]:
    """Calcula velocidade efetiva (m/s) e tempo parado (s) filtrando ruído/saltos de GPS (ex.: VLT)."""
    if not regs:
        return None, 0.0

    # Filtra saltos fisicamente impossíveis (> 30 m/s = 108 km/h) e subamostra para >= 8s entre pontos
    limpos: list[dict[str, Any]] = [regs[0]]
    for r in regs[1:]:
        ant = limpos[-1]
        dt_s = r["t"] - ant["t"]
        if dt_s < 8.0:
            continue
        dist_m = haversine_m(ant["latitude"], ant["longitude"], r["latitude"], r["longitude"])
        if dist_m / dt_s > 30.0:
            continue
        limpos.append(r)

    t_ult = limpos[-1]["t"]
    lat_ult, lon_ult = limpos[-1]["latitude"], limpos[-1]["longitude"]

    # Tempo parado: há quanto tempo o veículo está num raio de 45 m da última posição válida
    parado_s = 0.0
    for r in reversed(limpos):
        if haversine_m(lat_ult, lon_ult, r["latitude"], r["longitude"]) > 45.0:
            break
        parado_s = t_ult - r["t"]

    recentes = [r for r in limpos if r["t"] >= t_ult - janela_s]
    if len(recentes) < 2:
        vel_tele = regs[-1].get("velocidade")
        return (vel_tele / 3.6 if vel_tele is not None else None), parado_s

    dt_tot = recentes[-1]["t"] - recentes[0]["t"]
    if dt_tot <= 8.0:
        vel_tele = regs[-1].get("velocidade")
        return (vel_tele / 3.6 if vel_tele is not None else None), parado_s

    dist_tot = 0.0
    for a, b in zip(recentes, recentes[1:]):
        dist_tot += haversine_m(a["latitude"], a["longitude"], b["latitude"], b["longitude"])
    # Limita a velocidade efetiva a 25 m/s (90 km/h) para evitar picos residuais de GPS
    return min(25.0, max(0.0, dist_tot / dt_tot)), parado_s


def _analisar_veiculo_no_gtfs(
    rede: IndiceRedeRT,
    vid: str,
    regs: list[dict[str, Any]],
    t_ref: float,
    servico_hint: str | None = None,
    prev_modelo: dict[str, dict[str, Any]] | None = None,
    calcular_proximas: bool = True,
) -> dict[str, Any]:
    ult = regs[-1]
    servico = ult["servico"] or servico_hint or ""
    atraso_gps_s = max(0.0, t_ref - ult["t"])

    shape_raw = ult["shape_id"]
    shape_id: str | None = None
    shape_origem = "sem_gtfs"

    if shape_raw and shape_raw in rede.shapes and shape_raw in rede.pts_por_shape:
        shape_id = shape_raw
        shape_origem = "gps"
    elif servico and servico in rede.shapes_por_servico:
        pontos_gps = [(r["t"], r["latitude"], r["longitude"]) for r in regs[-12:]]
        s_inf, _ = rede.inferir_shape(
            servico,
            pontos_gps,
            sentido_texto=ult.get("sentido"),
            direcao_graus=ult.get("direcao"),
        )
        if s_inf:
            shape_id = s_inf
            shape_origem = "inferido"

    vel_cin, parado_cin = _velocidade_cinematica_gps(regs)

    base = {
        "id_veiculo": vid,
        "modo": ult["modo"],
        "servico": servico,
        "sentido_reportado": ult["sentido"],
        "lat": round(ult["latitude"], 6),
        "lon": round(ult["longitude"], 6),
        "direcao_graus": ult["direcao"],
        "velocidade_api_kmh": ult["velocidade"],
        "ultimo_gps_utc": to_iso_utc(ult["t"]),
        "atraso_gps_s": round(atraso_gps_s, 1),
        "n_registros_janela": len(regs),
        "shape_id": shape_id,
        "shape_origem": shape_origem,
        "fora_do_tracado": False,
        "afastamento_m": None,
        "tempo_parado_s": round(parado_cin, 1),
        "vel_efetiva_kmh": round(vel_cin * 3.6, 1) if vel_cin is not None else None,
        "fator_ritmo_veiculo": None,
        "proximas_paradas": [],
    }

    if not shape_id:
        return base

    # Projeta a sequência recente do veículo no shape
    run = [r for r in regs if (shape_origem == "inferido" or r["shape_id"] == shape_id)][-18:]
    if not run:
        run = regs[-12:]
    xs, ys = xy([r["latitude"] for r in run], [r["longitude"] for r in run])
    shp = rede.shapes[shape_id]
    prev: float | None = None
    hist: list[tuple[float, float]] = []
    offs_consecutivos_fora = 0
    ult_off = 999.0
    ult_dist: float | None = None

    for k, r in enumerate(run):
        d, off = projeta(float(xs[k]), float(ys[k]), shp, prev)
        ult_off = off
        ult_dist = d
        if off <= 80.0:
            prev = d
            hist.append((r["t"], d))
            offs_consecutivos_fora = 0
        else:
            offs_consecutivos_fora += 1

    meta_shape = rede.info_shape.get(shape_id, {})
    base["destino"] = meta_shape.get("destino", "")
    base["direction_id"] = meta_shape.get("direction_id", "")
    base["afastamento_m"] = round(ult_off, 1)
    base["fora_do_tracado"] = ult_off > 120.0
    base["pings_fora_consecutivos"] = offs_consecutivos_fora

    if prev is None and ult_dist is None:
        return base
    d_atual = prev if prev is not None else float(ult_dist)
    pts = rede.pts_por_shape.get(shape_id, [])
    dist_total_shape = float(shp[2][-1]) if len(shp[2]) else 1.0
    base["distancia_no_tracado_m"] = round(d_atual, 1)
    base["progresso_pct"] = round(100.0 * min(max(d_atual / max(dist_total_shape, 1.0), 0.0), 1.0), 1)

    # Velocidade efetiva ao longo do traçado + tempo parado no traçado
    vel_shape_ms: float | None = None
    fator_ritmo: float | None = None
    if len(hist) >= 2:
        t0_last, d0_last = hist[-1]
        h_recente = [x for x in hist if x[0] >= t0_last - 240.0]
        if len(h_recente) >= 2 and h_recente[-1][0] > h_recente[0][0]:
            dt_obs = h_recente[-1][0] - h_recente[0][0]
            dd_obs = max(0.0, h_recente[-1][1] - h_recente[0][1])
            vel_shape_ms = dd_obs / dt_obs
            if dd_obs >= 120.0 and dt_obs >= 25.0:
                t_tip_trecho, _ = rede.tempo_tipico(shape_id, servico, h_recente[0][1], h_recente[-1][1])
                if t_tip_trecho >= 15.0:
                    fator_ritmo = float(np.clip(dt_obs / t_tip_trecho, 0.5, 4.0))

        parado_shp = 0.0
        for tq, dq in reversed(hist):
            if d0_last - dq > 30.0:
                break
            parado_shp = t0_last - tq
        base["tempo_parado_s"] = round(parado_shp, 1)

    if vel_shape_ms is not None:
        base["vel_efetiva_kmh"] = round(vel_shape_ms * 3.6, 1)
    if fator_ritmo is not None:
        base["fator_ritmo_veiculo"] = round(fator_ritmo, 2)

    # Identifica ponto atual e próximos 5 pontos (com ETA)
    if pts:
        # Ponto mais próximo atrás ou igual
        anteriores = [p for p in pts if p[3] <= d_atual + 30.0]
        if anteriores:
            p_ant = anteriores[-1]
            base["ultimo_ponto"] = {"stop_sequence": p_ant[0], "stop_id": p_ant[1], "stop_name": p_ant[2]}

        if calcular_proximas:
            # Fator suave de trânsito do próprio veículo (evita super-reagir a 1 semáforo)
            mult_local = 1.0 + PESO_RITMO_ETA * ((fator_ritmo or 1.0) - 1.0)
            proximas = []
            for n, sid, nome, d_pt, _ in pts:
                if d_pt <= d_atual + 25.0:
                    continue
                t_hist_s, cob = rede.tempo_tipico(shape_id, servico, d_atual, d_pt)
                pm = (prev_modelo or {}).get(sid)
                if pm:
                    eta_s = max(15.0, pm["chegada_ts"] - t_ref)
                else:
                    eta_s = max(15.0, (ult["t"] + t_hist_s * mult_local) - t_ref)
                if eta_s > 3600:
                    break
                chegada_ts = t_ref + eta_s
                proximas.append(
                    {
                        "stop_sequence": n,
                        "stop_id": sid,
                        "stop_name": nome,
                        "distancia_restante_m": round(d_pt - d_atual),
                        "eta_s": round(eta_s),
                        "eta_min": round(eta_s / 60.0, 1),
                        "margem_min": _margem_incerteza_min(eta_s, atraso_gps_s, cob),
                        "chegada_prevista_utc": to_iso_utc(chegada_ts),
                        "chegada_prevista_rio": to_iso_rio(chegada_ts),
                        **_campos_modelo(pm, eta_s, chegada_ts),
                    }
                )
                if len(proximas) >= 5:
                    break
            base["proximas_paradas"] = proximas

    return base


def _detectar_eventos_sentido(
    rede: IndiceRedeRT,
    servico: str,
    modo: str,
    shape_id: str,
    veiculos: list[dict[str, Any]],
    t_ref: float,
    fonte_label: str,
    headway_prog_s: int | None,
    indice_transito: float | None,
) -> tuple[list[dict[str, Any]], list[float]]:
    """Detectores determinísticos (Nível 2 — formato compatível com modelo-eventos.csv)."""
    eventos: list[dict[str, Any]] = []
    headways_obs_s: list[float] = []
    minuto_bucket = int(t_ref // 120)
    detectado_em = to_iso_utc(t_ref)
    destino = rede.info_shape.get(shape_id, {}).get("destino", "")

    # 1. Desvio de itinerário
    for v in veiculos:
        if v["fora_do_tracado"] and (v.get("afastamento_m") or 0) >= 200.0 and v.get("pings_fora_consecutivos", 0) >= 2:
            conf = 0.78 if v.get("pings_fora_consecutivos", 0) >= 4 else 0.55
            eventos.append(
                {
                    "id_evento": _id_evento("desvio", servico, v["id_veiculo"], minuto_bucket),
                    "detectado_em": detectado_em,
                    "tipo": "desvio",
                    "modo": modo,
                    "servico": servico,
                    "id_veiculo": v["id_veiculo"],
                    "stop_id": (v.get("ultimo_ponto") or {}).get("stop_id", ""),
                    "descricao": (
                        f"Veículo {v['id_veiculo']} da linha {servico} ({destino}) a "
                        f"{round(v['afastamento_m'])} m do traçado {shape_id} por "
                        f"{v.get('pings_fora_consecutivos')} registros seguidos."
                    ),
                    "evidencia": (
                        f"{fonte_label}: {v['id_veiculo']} afastado {round(v['afastamento_m'])}m "
                        f"do shape {shape_id} em {v['ultimo_gps_utc']}"
                    ),
                    "confianca": round(conf, 2),
                    "modelo_detector": "regra-distancia-shape-v1",
                }
            )

        # 2. Veículo parado / retenção severa no meio do trajeto
        if (
            not v["fora_do_tracado"]
            and v["tempo_parado_s"] >= 210.0
            and 5.0 < (v.get("progresso_pct") or 0.0) < 95.0
        ):
            ponto_ref = (v.get("ultimo_ponto") or {}).get("stop_name") or "trecho intermediário"
            stop_ref = (v.get("ultimo_ponto") or {}).get("stop_id", "")
            mins = round(v["tempo_parado_s"] / 60.0, 1)
            eventos.append(
                {
                    "id_evento": _id_evento("atraso", servico, v["id_veiculo"], minuto_bucket),
                    "detectado_em": detectado_em,
                    "tipo": "atraso",
                    "modo": modo,
                    "servico": servico,
                    "id_veiculo": v["id_veiculo"],
                    "stop_id": stop_ref,
                    "descricao": (
                        f"Veículo {v['id_veiculo']} da linha {servico} ({destino}) parado há "
                        f"{mins} min próximo a {ponto_ref}."
                    ),
                    "evidencia": (
                        f"{fonte_label}: avanço <30m em {round(v['tempo_parado_s'])}s "
                        f"até {v['ultimo_gps_utc']} ({v['progresso_pct']}% do trajeto)"
                    ),
                    "confianca": round(min(0.9, 0.55 + v["tempo_parado_s"] / 900.0), 2),
                    "modelo_detector": "regra-retencao-v1",
                }
            )

    # Ordena veículos no traçado do mais adiantado para o mais atrasado para medir comboio e buraco
    no_tracado = sorted(
        [v for v in veiculos if not v["fora_do_tracado"] and v.get("distancia_no_tracado_m") is not None],
        key=lambda x: x["distancia_no_tracado_m"],
        reverse=True,
    )

    for v_frente, v_tras in zip(no_tracado, no_tracado[1:]):
        d_f = float(v_frente["distancia_no_tracado_m"])
        d_t = float(v_tras["distancia_no_tracado_m"])
        gap_m = d_f - d_t
        gap_s, _ = rede.tempo_tipico(shape_id, servico, d_t, d_f)
        headways_obs_s.append(gap_s)

        ponto_f = v_frente.get("ultimo_ponto") or {}
        stop_id = ponto_f.get("stop_id", "")
        stop_name = ponto_f.get("stop_name", "trecho")

        # 3. Comboio (bunching)
        if gap_s <= 90.0 or gap_m <= 300.0:
            eventos.append(
                {
                    "id_evento": _id_evento("comboio", servico, f"{v_frente['id_veiculo']}-{v_tras['id_veiculo']}", minuto_bucket),
                    "detectado_em": detectado_em,
                    "tipo": "comboio",
                    "modo": modo,
                    "servico": servico,
                    "id_veiculo": v_tras["id_veiculo"],
                    "stop_id": stop_id,
                    "descricao": (
                        f"Dois veículos da linha {servico} ({destino}) andando juntos "
                        f"({round(gap_m)} m / ~{round(gap_s)} s de separação) perto de {stop_name}."
                    ),
                    "evidencia": (
                        f"{fonte_label}: {v_frente['id_veiculo']} (d={round(d_f)}m) e "
                        f"{v_tras['id_veiculo']} (d={round(d_t)}m) no shape {shape_id}"
                    ),
                    "confianca": 0.82,
                    "modelo_detector": "regra-intervalo-v1",
                }
            )

        # 4. Buraco de intervalo (headway estourado)
        ref_hw = headway_prog_s or 900
        limiar_buraco = max(1200.0, 2.0 * ref_hw)
        if gap_s >= limiar_buraco:
            eventos.append(
                {
                    "id_evento": _id_evento("buraco", servico, f"{v_frente['id_veiculo']}-{v_tras['id_veiculo']}", minuto_bucket),
                    "detectado_em": detectado_em,
                    "tipo": "buraco",
                    "modo": modo,
                    "servico": servico,
                    "id_veiculo": "",
                    "stop_id": stop_id,
                    "descricao": (
                        f"Buraco de ~{round(gap_s / 60.0)} min na linha {servico} ({destino}) "
                        f"próximo a {stop_name} (intervalo referência: {round(ref_hw / 60.0)} min)."
                    ),
                    "evidencia": (
                        f"{fonte_label}: separação estimada de {round(gap_s)}s ({round(gap_m)}m) "
                        f"entre {v_frente['id_veiculo']} e {v_tras['id_veiculo']}"
                    ),
                    "confianca": round(min(0.88, 0.55 + (gap_s / limiar_buraco - 1.0) * 0.25), 2),
                    "modelo_detector": "regra-intervalo-v1",
                }
            )

    # 5. Engarrafamento coletivo no sentido
    if indice_transito is not None and indice_transito >= 1.65 and len(no_tracado) >= 2:
        eventos.append(
            {
                "id_evento": _id_evento("atraso", servico, f"corredor-{shape_id}", minuto_bucket),
                "detectado_em": detectado_em,
                "tipo": "atraso",
                "modo": modo,
                "servico": servico,
                "id_veiculo": "",
                "stop_id": "",
                "descricao": (
                    f"Retenção/engarrafamento detectado na linha {servico} ({destino}): "
                    f"veículos levando {indice_transito:.1f}x o tempo típico histórico."
                ),
                "evidencia": (
                    f"{fonte_label}: ritmo mediano {indice_transito:.2f}x acima do histórico "
                    f"em {len(no_tracado)} veículos ativos no shape {shape_id}"
                ),
                "confianca": round(min(0.88, 0.55 + (indice_transito - 1.5) * 0.3), 2),
                "modelo_detector": "regra-engarrafamento-v1",
            }
        )

    return eventos, headways_obs_s


def analisar_servico(
    rede: IndiceRedeRT,
    servico: str,
    por_veiculo: dict[str, list[dict[str, Any]]],
    t_ref: float,
    meta_coleta: dict[str, Any],
    incluir_tracado: bool = False,
    usar_modelo: bool = True,
) -> dict[str, Any]:
    """Executa análise completa em tempo real (ou replay) de uma linha de ônibus, BRT ou VLT."""
    info_svc = rede.servicos_info.get(servico, {})
    pm_linha = _previsao_modelo(servico, _com_shape(rede, servico, por_veiculo, t_ref), t_ref) if usar_modelo else {}
    veiculos_analisados = [
        _analisar_veiculo_no_gtfs(
            rede,
            vid,
            regs,
            t_ref,
            servico_hint=servico,
            prev_modelo=pm_linha.get(vid),
            calcular_proximas=usar_modelo,
        )
        for vid, regs in por_veiculo.items()
    ]

    # Determina modal (do GTFS ou dos próprios registros GPS — cobre VLT!)
    modo = info_svc.get("modo") or (veiculos_analisados[0]["modo"] if veiculos_analisados else "onibus")
    if servico.upper().startswith("VLT"):
        modo = "vlt"

    n_total = len(veiculos_analisados)
    n_shape_gps = sum(1 for v in veiculos_analisados if v["shape_origem"] == "gps")
    n_shape_inf = sum(1 for v in veiculos_analisados if v["shape_origem"] == "inferido")
    n_no_tracado = sum(1 for v in veiculos_analisados if v["shape_id"] and not v["fora_do_tracado"])
    atraso_medio_gps = (
        round(float(np.mean([v["atraso_gps_s"] for v in veiculos_analisados])), 1) if n_total else None
    )

    # Agrupa por shape_id (ou por sentido_reportado no caso de VLT sem GTFS)
    grupos: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for v in veiculos_analisados:
        chave = v["shape_id"] or f"sem_tracado:{v['sentido_reportado'] or 'indefinido'}"
        grupos[chave].append(v)

    sentidos_out = []
    todos_eventos: list[dict[str, Any]] = []
    todos_fatores: list[float] = []
    todos_headways_obs: list[float] = []
    headways_prog: list[int] = []

    for chave, vlist in grupos.items():
        eh_gtfs = not chave.startswith("sem_tracado:")
        fatores = [v["fator_ritmo_veiculo"] for v in vlist if v["fator_ritmo_veiculo"] is not None]
        indice_sentido = round(float(np.median(fatores)), 2) if fatores else None
        if indice_sentido is not None:
            todos_fatores.extend(fatores)

        if eh_gtfs:
            hw_prog = rede.headway_programado(chave, t_ref)
            if hw_prog:
                headways_prog.append(hw_prog)
            evs, hws_obs = _detectar_eventos_sentido(
                rede, servico, modo, chave, vlist, t_ref, meta_coleta["fonte"], hw_prog, indice_sentido
            )
            todos_eventos.extend(evs)
            todos_headways_obs.extend(hws_obs)
            vlist_ord = sorted(vlist, key=lambda x: x.get("distancia_no_tracado_m") or -1.0, reverse=True)
            s_info = rede.info_shape.get(chave, {})
            bloco = {
                "shape_id": chave,
                "direction_id": s_info.get("direction_id", ""),
                "destino": s_info.get("destino", ""),
                "veiculos_ativos": len(vlist_ord),
                "headway_programado_min": round(hw_prog / 60.0, 1) if hw_prog else None,
                "headway_observado_mediano_min": round(float(np.median(hws_obs)) / 60.0, 1) if hws_obs else None,
                "indice_transito": indice_sentido,
                "status_transito": _classificar_transito(indice_sentido),
                "veiculos": vlist_ord,
            }
            if incluir_tracado:
                bloco["tracado_latlon"] = rede.shapes_latlon.get(chave, [])
                bloco["paradas"] = [
                    {
                        "stop_sequence": n,
                        "stop_id": sid,
                        "stop_name": nome,
                        "lat": round(rede.stops[sid][1], 6),
                        "lon": round(rede.stops[sid][2], 6),
                        "dist_m": round(d_pt),
                    }
                    for n, sid, nome, d_pt, _ in rede.pts_por_shape.get(chave, [])
                    if sid in rede.stops
                ]
            sentidos_out.append(bloco)
        else:
            # VLT ou veículos sem shape_id nem match no GTFS
            sentido_lbl = chave.split(":", 1)[1]
            # Detecta parada prolongada mesmo sem shape (muito útil para VLT!)
            minuto_bucket = int(t_ref // 120)
            for v in vlist:
                if v["tempo_parado_s"] >= 240.0:
                    todos_eventos.append(
                        {
                            "id_evento": _id_evento("atraso", servico, v["id_veiculo"], minuto_bucket),
                            "detectado_em": to_iso_utc(t_ref),
                            "tipo": "atraso",
                            "modo": modo,
                            "servico": servico,
                            "id_veiculo": v["id_veiculo"],
                            "stop_id": "",
                            "descricao": (
                                f"Veículo {v['id_veiculo']} ({modo.upper()} {servico}) parado há "
                                f"{round(v['tempo_parado_s'] / 60.0, 1)} min na posição ({v['lat']}, {v['lon']})."
                            ),
                            "evidencia": f"{meta_coleta['fonte']}: deslocamento <35m em {round(v['tempo_parado_s'])}s",
                            "confianca": 0.65,
                            "modelo_detector": "regra-cinematica-v1",
                        }
                    )
            sentidos_out.append(
                {
                    "shape_id": None,
                    "direction_id": "",
                    "destino": sentido_lbl,
                    "veiculos_ativos": len(vlist),
                    "headway_programado_min": None,
                    "headway_observado_mediano_min": None,
                    "indice_transito": None,
                    "status_transito": "sem_referencia_gtfs",
                    "veiculos": vlist,
                }
            )

    # Candidato de viagem_nao_saiu se a linha deveria estar operando agora mas está com 0 veículos ativos
    if n_total == 0 and servico in rede.shapes_por_servico:
        for s_cand in rede.shapes_por_servico[servico]:
            hw = rede.headway_programado(s_cand, t_ref)
            if hw and hw <= 1800:
                destino = rede.info_shape.get(s_cand, {}).get("destino", "")
                todos_eventos.append(
                    {
                        "id_evento": _id_evento("viagem_nao_saiu", servico, s_cand, int(t_ref // 300)),
                        "detectado_em": to_iso_utc(t_ref),
                        "tipo": "viagem_nao_saiu",
                        "modo": modo,
                        "servico": servico,
                        "id_veiculo": "",
                        "stop_id": "",
                        "descricao": (
                            f"Nenhum veículo ativo detectado na linha {servico} ({destino}) na janela, "
                            f"apesar de intervalo programado de {round(hw / 60.0)} min."
                        ),
                        "evidencia": f"{meta_coleta['fonte']}: 0 registros nos últimos {meta_coleta['janela_min']} min; frequencies.txt prevê {hw}s",
                        "confianca": 0.45,
                        "modelo_detector": "regra-frota-v1",
                    }
                )

    indice_geral = round(float(np.median(todos_fatores)), 2) if todos_fatores else None
    vel_medias = [v["vel_efetiva_kmh"] for v in veiculos_analisados if v["vel_efetiva_kmh"] is not None]

    return {
        "servico": servico,
        "modo": modo,
        "nome_linha": info_svc.get("nome_linha", servico),
        "operadora": info_svc.get("operadora", "VLT Carioca" if modo == "vlt" else ""),
        "referencia_utc": to_iso_utc(t_ref),
        "referencia_rio": to_iso_rio(t_ref),
        "coleta": meta_coleta,
        "resumo": {
            "frota_ativa": n_total,
            "frota_no_tracado": n_no_tracado,
            "velocidade_media_kmh": round(float(np.mean(vel_medias)), 1) if vel_medias else None,
            "indice_transito": indice_geral,
            "status_transito": _classificar_transito(indice_geral),
            "headway_programado_min": round(float(np.median(headways_prog)) / 60.0, 1) if headways_prog else None,
            "headway_observado_mediano_min": round(float(np.median(todos_headways_obs)) / 60.0, 1)
            if todos_headways_obs
            else None,
            "total_eventos_detectados": len(todos_eventos),
        },
        "qualidade_dado": {
            "veiculos_total": n_total,
            "pct_com_shape_id_gps": round(100.0 * n_shape_gps / max(1, n_total), 1) if n_total else 0.0,
            "pct_shape_inferido": round(100.0 * n_shape_inf / max(1, n_total), 1) if n_total else 0.0,
            "atraso_medio_gps_s": atraso_medio_gps,
            "alerta_cobertura_baixa": (n_total > 0 and (n_shape_gps + n_shape_inf) / n_total < 0.5),
        },
        "sentidos": sentidos_out,
        "eventos": todos_eventos,
    }


def prever_chegadas_no_ponto(
    rede: IndiceRedeRT,
    stop_id: str,
    por_veiculo_por_servico: dict[str, dict[str, list[dict[str, Any]]]],
    t_ref: float,
    fonte_label: str,
) -> dict[str, Any]:
    """Calcula os próximos veículos chegando em um stop_id específico."""
    if stop_id not in rede.stops:
        raise KeyError(f"stop_id '{stop_id}' não encontrado no GTFS.")

    nome, lat, lon = rede.stops[stop_id]
    shapes_do_ponto = set(rede.shapes_por_stop.get(stop_id, []))
    chegadas = []

    for svc, por_v in por_veiculo_por_servico.items():
        if not por_v:
            continue
        analisados: dict[str, dict[str, Any]] = {}
        candidatos: list[tuple[str, list[dict[str, Any]], dict[str, Any], str, float, tuple[Any, ...], float, float]] = []
        for vid, regs in por_v.items():
            v = _analisar_veiculo_no_gtfs(rede, vid, regs, t_ref, servico_hint=svc, calcular_proximas=False)
            analisados[vid] = v
            s = v.get("shape_id")
            if not s or s not in shapes_do_ponto or v["fora_do_tracado"]:
                continue
            d_atual = v.get("distancia_no_tracado_m")
            if d_atual is None:
                continue
            pts = rede.pts_por_shape.get(s, [])
            alvo = next((p for p in pts if p[1] == stop_id and p[3] > d_atual + 20.0), None)
            if not alvo:
                continue
            t_hist, cob = rede.tempo_tipico(s, svc, float(d_atual), alvo[3])
            eta_prelim = (regs[-1]["t"] + t_hist) - t_ref
            if eta_prelim > 4200:
                continue
            candidatos.append((vid, regs, v, s, float(d_atual), alvo, t_hist, cob))

        if not candidatos:
            continue

        # Reaproveita o shape_id já inferido em analisados (evita rodar _analisar_veiculo_no_gtfs 2x)
        # e só pede ao modelo os veículos que de fato estão indo para este stop_id.
        por_v_modelo = {}
        for vid, regs in por_v.items():
            v_info = analisados[vid]
            s_inf = v_info.get("shape_id") if not v_info.get("fora_do_tracado") else None
            if s_inf:
                por_v_modelo[vid] = [r if r.get("shape_id") == s_inf else {**r, "shape_id": s_inf} for r in regs]
            else:
                por_v_modelo[vid] = regs
        pm_svc = _previsao_modelo(svc, por_v_modelo, t_ref, alvos={c[0]: [stop_id] for c in candidatos})

        for vid, regs, v, s, d_atual, alvo, t_hist, cob in candidatos:
            mult = 1.0 + PESO_RITMO_ETA * ((v.get("fator_ritmo_veiculo") or 1.0) - 1.0)
            pm = pm_svc.get(vid, {}).get(stop_id)
            if pm:
                eta_s = max(15.0, pm["chegada_ts"] - t_ref)
            else:
                eta_s = max(15.0, (regs[-1]["t"] + t_hist * mult) - t_ref)
            if eta_s > 3600:
                continue
            chegada_ts = t_ref + eta_s
            chegadas.append(
                {
                    "servico": svc,
                    "modo": v["modo"],
                    "destino": v.get("destino", ""),
                    "id_veiculo": vid,
                    "shape_id": s,
                    "shape_origem": v["shape_origem"],
                    "distancia_restante_m": round(alvo[3] - d_atual),
                    "eta_s": round(eta_s),
                    "eta_min": round(eta_s / 60.0, 1),
                    "margem_min": _margem_incerteza_min(eta_s, v["atraso_gps_s"], cob),
                    "chegada_prevista_utc": to_iso_utc(chegada_ts),
                    "chegada_prevista_rio": to_iso_rio(chegada_ts),
                    "vel_efetiva_kmh": v["vel_efetiva_kmh"],
                    "tempo_parado_s": v["tempo_parado_s"],
                    "status_transito": _classificar_transito(v.get("fator_ritmo_veiculo")),
                    **_campos_modelo(pm, eta_s, chegada_ts),
                }
            )

    chegadas.sort(key=lambda x: x["eta_s"])
    return {
        "stop_id": stop_id,
        "stop_name": nome,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "fonte": fonte_label,
        "referencia_utc": to_iso_utc(t_ref),
        "referencia_rio": to_iso_rio(t_ref),
        "linhas_no_ponto": rede.servicos_por_stop.get(stop_id, []),
        "proximas_chegadas": chegadas[:20],
    }
