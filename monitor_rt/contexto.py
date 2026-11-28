"""Contexto externo em tempo real do Rio de Janeiro (Alerta Rio + COR Rio + Open-Meteo).

Usado como ferramenta sob demanda pelos agentes (Nível 3 / B2C) para corroborar
alertas de trânsito, atraso ou desvio com chuva/bolsões d'água e boletins oficiais.
"""
from __future__ import annotations

import html
import math
import re
import time
from typing import Any

import httpx

ALERTA_RIO_CHUVAS_URL = "https://websempre.rio.rj.gov.br/json/chuvas"
COR_POSTS_URL = "https://cor.rio/wp-json/wp/v2/posts?per_page=10"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
DADOS_RIO_BASE = "https://api.dados.rio/v2"
DADOS_RIO_ENDPOINTS = {
    "ocorrencias_cor": f"{DADOS_RIO_BASE}/adm_cor_comando/ocorrencias/",
    "alagamento_15min": f"{DADOS_RIO_BASE}/clima/alagamento/alagamento_15min/",
    "alagamento_ia": f"{DADOS_RIO_BASE}/clima/alagamento/alagamento_detectado_ia/",
}

_CACHE: dict[str, tuple[float, Any]] = {}
_HTTP_HEADERS = {"User-Agent": "hack-day-1565-monitor-rt/1.0"}


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def _cache_get(key: str, ttl_s: float) -> Any | None:
    item = _CACHE.get(key)
    if item and (time.time() - item[0]) < ttl_s:
        return item[1]
    return None


def _cache_set(key: str, value: Any) -> Any:
    _CACHE[key] = (time.time(), value)
    return value


def _strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = html.unescape(clean)
    return re.sub(r"\s+", " ", clean).strip()


def _classifica_chuva(m15: float, h01: float) -> str:
    """Classificação oficial aproximada do Alerta Rio (mm/15min e mm/h)."""
    if m15 >= 12.5 or h01 >= 50.0:
        return "muito_forte"
    if m15 >= 6.25 or h01 >= 25.0:
        return "forte"
    if m15 >= 1.25 or h01 >= 5.0:
        return "moderada"
    if m15 > 0.0 or h01 > 0.0:
        return "fraca"
    return "sem_chuva"


def buscar_chuvas_alerta_rio(
    ttl_s: float = 120.0,
    simular_estacao: str | None = None,
    simular_mm_15min: float | None = None,
) -> dict[str, Any]:
    """Busca as 33 estações pluviométricas do Alerta Rio em tempo real.

    Se simular_estacao e simular_mm_15min forem informados (para testes/demo em dia de sol),
    aplica uma sobreposição explicitamente marcada com ``simulado: True``.
    """
    cached = _cache_get("alerta_rio", ttl_s)
    if cached is None:
        try:
            with httpx.Client(timeout=6.0, headers=_HTTP_HEADERS) as client:
                resp = client.get(ALERTA_RIO_CHUVAS_URL)
                resp.raise_for_status()
                payload = resp.json()
            estacoes = []
            for obj in payload.get("objects", []):
                loc = obj.get("location") or []
                if len(loc) != 2:
                    continue
                data = obj.get("data") or {}
                m05 = float(data.get("m05") or 0.0)
                m15 = float(data.get("m15") or 0.0)
                h01 = float(data.get("h01") or 0.0)
                h04 = float(data.get("h04") or 0.0)
                h24 = float(data.get("h24") or 0.0)
                estacoes.append(
                    {
                        "nome": obj.get("name"),
                        "lat": float(loc[0]),
                        "lon": float(loc[1]),
                        "lido_em": obj.get("read_at"),
                        "m05_mm": m05,
                        "m15_mm": m15,
                        "h01_mm": h01,
                        "h04_mm": h04,
                        "h24_mm": h24,
                        "intensidade": _classifica_chuva(m15, h01),
                        "simulado": False,
                    }
                )
            cached = _cache_set(
                "alerta_rio",
                {"fonte": "Alerta Rio (Geo-Rio/Prefeitura)", "ok": True, "estacoes": estacoes},
            )
        except Exception as exc:
            return {
                "fonte": "Alerta Rio (Geo-Rio/Prefeitura)",
                "ok": False,
                "erro": str(exc),
                "estacoes": [],
                "simulado": False,
            }

    estacoes_out = [dict(e) for e in cached["estacoes"]]
    simulado_aplicado = False
    if simular_estacao and simular_mm_15min is not None and simular_mm_15min > 0:
        alvo = simular_estacao.strip().lower()
        mm15 = float(simular_mm_15min)
        for est in estacoes_out:
            if alvo in (est.get("nome") or "").lower():
                est["m15_mm"] = round(mm15, 2)
                est["m05_mm"] = round(mm15 / 3.0, 2)
                est["h01_mm"] = round(max(est["h01_mm"], mm15 * 2.2), 2)
                est["intensidade"] = _classifica_chuva(est["m15_mm"], est["h01_mm"])
                est["simulado"] = True
                simulado_aplicado = True

    return {
        "fonte": cached["fonte"],
        "ok": True,
        "simulado": simulado_aplicado,
        "estacoes": estacoes_out,
    }


def buscar_dados_rio_resiliente(ttl_ok_s: float = 120.0, ttl_falha_s: float = 180.0) -> dict[str, Any]:
    """Conector resiliente para api.dados.rio/v2 (COR + Alagamentos).

    Usa circuit breaker com cache negativo curto quando o domínio responde 503/timeout,
    para nunca travar a API e permitir fallback automático para Alerta Rio + COR wp-json.
    """
    cached = _cache_get("dados_rio_v2", ttl_ok_s)
    if cached is not None:
        return cached
    cached_fail = _cache_get("dados_rio_v2_fail", ttl_falha_s)
    if cached_fail is not None:
        return cached_fail

    resultado: dict[str, Any] = {
        "fonte": "Escritório de Dados (api.dados.rio/v2)",
        "ok": False,
        "fallback_ativo": False,
        "ocorrencias_cor": [],
        "alagamento_15min": [],
        "alagamento_ia": [],
        "status_endpoints": {},
    }

    algum_ok = False
    with httpx.Client(timeout=2.5, headers=_HTTP_HEADERS) as client:
        for chave, url in DADOS_RIO_ENDPOINTS.items():
            try:
                resp = client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    itens = data if isinstance(data, list) else data.get("data", data.get("results", []))
                    resultado[chave] = itens[:30] if isinstance(itens, list) else []
                    resultado["status_endpoints"][chave] = {"http": 200, "ok": True, "qtd": len(resultado[chave])}
                    algum_ok = True
                else:
                    resultado["status_endpoints"][chave] = {"http": resp.status_code, "ok": False}
            except Exception as exc:
                resultado["status_endpoints"][chave] = {"http": None, "ok": False, "erro": str(exc)[:120]}

    resultado["ok"] = algum_ok
    resultado["fallback_ativo"] = not algum_ok
    if algum_ok:
        return _cache_set("dados_rio_v2", resultado)
    return _cache_set("dados_rio_v2_fail", resultado)


def chuvas_proximas(
    pontos: list[tuple[float, float]],
    limite: int = 3,
    raio_max_m: float = 10000.0,
    simular_estacao: str | None = None,
    simular_mm_15min: float | None = None,
) -> dict[str, Any]:
    """Encontra as estações do Alerta Rio mais próximas de um ponto ou trajeto."""
    dados = buscar_chuvas_alerta_rio(
        simular_estacao=simular_estacao,
        simular_mm_15min=simular_mm_15min,
    )
    if not dados["ok"] or not pontos:
        return {
            "fonte": dados["fonte"],
            "ok": dados["ok"],
            "erro": dados.get("erro"),
            "alerta_chuva": False,
            "intensidade_max": "desconhecida",
            "simulado": False,
            "estacoes": [],
        }

    # Subamostra o trajeto para manter cálculo O(1) em polilinhas longas
    passo = max(1, len(pontos) // 25)
    amostra = pontos[::passo]
    if pontos[-1] != amostra[-1]:
        amostra.append(pontos[-1])

    ranqueadas = []
    for est in dados["estacoes"]:
        d_min = min(_haversine_m(la, lo, est["lat"], est["lon"]) for la, lo in amostra)
        if d_min <= raio_max_m:
            ranqueadas.append({**est, "distancia_m": round(d_min)})

    ranqueadas.sort(key=lambda e: (-e["m15_mm"], -e["h01_mm"], e["distancia_m"]))
    selecionadas = ranqueadas[:limite]
    if not selecionadas:
        for est in dados["estacoes"]:
            d_min = min(_haversine_m(la, lo, est["lat"], est["lon"]) for la, lo in amostra)
            ranqueadas.append({**est, "distancia_m": round(d_min)})
        ranqueadas.sort(key=lambda e: e["distancia_m"])
        selecionadas = ranqueadas[:limite]

    ordem = {"sem_chuva": 0, "fraca": 1, "moderada": 2, "forte": 3, "muito_forte": 4}
    intensidade_max = max(
        (e["intensidade"] for e in selecionadas),
        key=lambda x: ordem.get(x, 0),
        default="sem_chuva",
    )
    return {
        "fonte": dados["fonte"],
        "ok": True,
        "alerta_chuva": ordem.get(intensidade_max, 0) >= 2,
        "intensidade_max": intensidade_max,
        "simulado": any(e.get("simulado") for e in selecionadas),
        "estacoes": selecionadas,
    }


def buscar_boletins_cor(palavras_chave: list[str] | None = None, ttl_s: float = 180.0) -> dict[str, Any]:
    """Busca boletins recentes do Centro de Operações Rio (COR)."""
    cached = _cache_get("cor_posts", ttl_s)
    if cached is None:
        try:
            with httpx.Client(timeout=6.0, headers=_HTTP_HEADERS) as client:
                resp = client.get(COR_POSTS_URL)
                resp.raise_for_status()
                posts = resp.json()
            boletins = []
            for p in posts:
                titulo = _strip_html((p.get("title") or {}).get("rendered", ""))
                resumo = _strip_html((p.get("excerpt") or {}).get("rendered", ""))
                boletins.append(
                    {
                        "id": p.get("id"),
                        "publicado_em": p.get("date"),
                        "titulo": titulo,
                        "resumo": resumo[:260],
                        "link": p.get("link"),
                    }
                )
            cached = _cache_set(
                "cor_posts",
                {"fonte": "COR Rio (Centro de Operações)", "ok": True, "boletins": boletins},
            )
        except Exception as exc:
            return {
                "fonte": "COR Rio (Centro de Operações)",
                "ok": False,
                "erro": str(exc),
                "boletins": [],
            }

    boletins = cached["boletins"]
    if palavras_chave:
        termos = [t.lower().strip() for t in palavras_chave if t and len(t.strip()) >= 3]
        filtrados = [
            b
            for b in boletins
            if any(t in (b["titulo"] + " " + b["resumo"]).lower() for t in termos)
        ]
        return {
            "fonte": cached["fonte"],
            "ok": True,
            "filtrados_por": termos,
            "boletins_relacionados": filtrados[:5],
            "boletins_recentes": boletins[:3],
        }
    return {
        "fonte": cached["fonte"],
        "ok": True,
        "boletins_relacionados": [],
        "boletins_recentes": boletins[:5],
    }


def buscar_clima_open_meteo(lat: float = -22.9068, lon: float = -43.1729, ttl_s: float = 300.0) -> dict[str, Any]:
    """Busca condição climática instantânea via Open-Meteo (zero auth)."""
    key = f"open_meteo:{round(lat, 2)}:{round(lon, 2)}"
    cached = _cache_get(key, ttl_s)
    if cached is not None:
        return cached
    try:
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,precipitation,rain,weather_code,wind_speed_10m",
            "timezone": "America/Sao_Paulo",
        }
        with httpx.Client(timeout=5.0, headers=_HTTP_HEADERS) as client:
            resp = client.get(OPEN_METEO_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        cur = data.get("current") or {}
        return _cache_set(
            key,
            {
                "fonte": "Open-Meteo",
                "ok": True,
                "horario": cur.get("time"),
                "temperatura_c": cur.get("temperature_2m"),
                "chuva_mm": cur.get("rain"),
                "precipitacao_mm": cur.get("precipitation"),
                "vento_kmh": cur.get("wind_speed_10m"),
                "weather_code": cur.get("weather_code"),
            },
        )
    except Exception as exc:
        return {"fonte": "Open-Meteo", "ok": False, "erro": str(exc)}
