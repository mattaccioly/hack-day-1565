"""Contexto externo em tempo real do Rio de Janeiro (Alerta Rio + COR Rio + Open-Meteo).

Usado como ferramenta sob demanda pelos agentes (Nível 3 / B2C) para corroborar
alertas de trânsito, atraso ou desvio com chuva/bolsões d'água e boletins oficiais.
"""
from __future__ import annotations

import datetime as _dt
import html
import math
import os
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

FOGO_CRUZADO_BASE = "https://api-service.fogocruzado.org.br/api/v2"
MOTIVO_REPLAY = (
    "Contexto externo só existe ao vivo. Em replay as datas dos casos foram trocadas, "
    "então a chuva ou a ocorrência de hoje não explica um evento de outro dia."
)
ROTULO_SIMULADO = "SIMULADO: chuva injetada para demonstração. Não é dado real."


def _carregar_env() -> None:
    """Lê o .env da raiz do repositório (sem dependência extra). Não sobrescreve o ambiente."""
    caminho = os.path.join(os.path.dirname(__file__), "..", ".env")
    try:
        with open(caminho, encoding="utf-8") as f:
            for linha in f:
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))
    except OSError:
        pass


_carregar_env()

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


# ---------------------------------------------------------------- replay
def eh_replay(fonte: str | None) -> bool:
    """Qualquer fonte diferente de 'ao_vivo' é um arquivo do desafio (datas trocadas)."""
    return bool(fonte) and fonte != "ao_vivo"


def so_estacoes_simuladas(chuva: dict[str, Any]) -> dict[str, Any]:
    """Em replay, mantém apenas a chuva simulada e rotulada (nunca a chuva real de hoje)."""
    ordem = {"sem_chuva": 0, "fraca": 1, "moderada": 2, "forte": 3, "muito_forte": 4}
    estacoes = [e for e in chuva.get("estacoes", []) if e.get("simulado")]
    intensidade = max((e["intensidade"] for e in estacoes), key=lambda i: ordem.get(i, 0), default="sem_chuva")
    saida = dict(chuva)
    saida["estacoes"] = estacoes
    saida["simulado"] = bool(estacoes)
    if "intensidade_max" in chuva:
        saida["intensidade_max"] = intensidade
        saida["alerta_chuva"] = ordem.get(intensidade, 0) >= 2
    return saida


# ---------------------------------------------------------------- Fogo Cruzado (segurança)
def _fogo_indisponivel(motivo: str) -> dict[str, Any]:
    return {
        "fonte": "Fogo Cruzado (API v2)",
        "ok": False,
        "disponivel": False,
        "motivo": motivo,
        "ocorrencias": [],
    }


def _fogo_token(client: httpx.Client, forcar: bool = False) -> str | None:
    """Login com e-mail e senha do .env. O token (cerca de 1 h) fica em cache e é renovado antes de vencer."""
    item = _CACHE.get("fogo_token")
    agora = time.time()
    if item and not forcar:
        obtido_em, (token, validade_s) = item
        if agora - obtido_em < validade_s - 300:
            return token
        try:  # perto de vencer: renova sem novo login
            r = client.post(f"{FOGO_CRUZADO_BASE}/auth/refresh", headers={"Authorization": f"Bearer {token}"})
            if r.status_code in (200, 201):
                d = r.json().get("data") or {}
                if d.get("accessToken"):
                    _cache_set("fogo_token", (d["accessToken"], float(d.get("expiresIn") or 3600)))
                    return d["accessToken"]
        except Exception:
            pass
    email = os.environ.get("FOGO_CRUZADO_EMAIL", "").strip()
    senha = os.environ.get("FOGO_CRUZADO_PASSWORD", "").strip()
    if not email or not senha:
        return None
    r = client.post(f"{FOGO_CRUZADO_BASE}/auth/login", json={"email": email, "password": senha})
    r.raise_for_status()
    d = r.json().get("data") or {}
    token = d.get("accessToken")
    if not token:
        return None
    _cache_set("fogo_token", (token, float(d.get("expiresIn") or 3600)))
    return token


def _fogo_ids_rio(client: httpx.Client, token: str) -> tuple[str, str] | None:
    """IDs do estado do RJ e da cidade do Rio (lidos de /states e /cities; cache de 24 h)."""
    cached = _cache_get("fogo_ids", 86400.0)
    if cached is not None:
        return cached
    h = {"Authorization": f"Bearer {token}"}
    r = client.get(f"{FOGO_CRUZADO_BASE}/states", headers=h)
    r.raise_for_status()
    estado = next((e for e in r.json().get("data", []) if (e.get("name") or "").strip().lower() == "rio de janeiro"), None)
    if not estado:
        return None
    r = client.get(f"{FOGO_CRUZADO_BASE}/cities", headers=h, params={"stateId": estado["id"]})
    r.raise_for_status()
    cidade = next((c for c in r.json().get("data", []) if (c.get("name") or "").strip().lower() == "rio de janeiro"), None)
    if not cidade:
        return None
    return _cache_set("fogo_ids", (estado["id"], cidade["id"]))


def _fogo_normaliza(o: dict[str, Any]) -> dict[str, Any] | None:
    try:
        lat, lon = float(o.get("latitude")), float(o.get("longitude"))
    except (TypeError, ValueError):
        return None
    ctx = o.get("contextInfo") or {}
    transportes = o.get("transports") or []
    idade_min = None
    try:
        quando = _dt.datetime.fromisoformat(str(o.get("date")).replace("Z", "+00:00"))
        if quando.tzinfo is None:
            quando = quando.replace(tzinfo=_dt.timezone(_dt.timedelta(hours=-3)))
        idade_min = round((_dt.datetime.now(_dt.timezone.utc) - quando).total_seconds() / 60.0)
    except (TypeError, ValueError):
        pass
    return {
        "id": o.get("id"),
        "ocorrido_em": o.get("date"),
        "idade_min": idade_min,
        "lat": lat,
        "lon": lon,
        "endereco": o.get("address"),
        "bairro": (o.get("neighborhood") or {}).get("name"),
        "motivo_principal": (ctx.get("mainReason") or {}).get("name"),
        "acao_policial": bool(o.get("policeAction")),
        "agentes_presentes": bool(o.get("agentPresence")),
        "afeta_transporte": bool(transportes),
        "transporte": [
            {
                "descricao": t.get("transportDescription"),
                "interrompido_em": t.get("dateInterruption"),
                "liberado_em": t.get("releaseDate"),
            }
            for t in transportes
            if isinstance(t, dict)
        ],
        "vitimas": len(o.get("victims") or []),
    }


def buscar_fogo_cruzado(ttl_s: float = 180.0, ttl_falha_s: float = 120.0) -> dict[str, Any]:
    """Tiroteios de hoje e de ontem na cidade do Rio (Fogo Cruzado, API v2).

    Nunca levanta exceção: sem credenciais ou com a API fora do ar devolve
    ``disponivel: False`` com o motivo, e o agente decide sem essa fonte.
    """
    cached = _cache_get("fogo_ocorrencias", ttl_s)
    if cached is not None:
        return cached
    falha = _cache_get("fogo_falha", ttl_falha_s)
    if falha is not None:
        return falha
    if not os.environ.get("FOGO_CRUZADO_EMAIL") or not os.environ.get("FOGO_CRUZADO_PASSWORD"):
        return _fogo_indisponivel("Credenciais ausentes: preencha FOGO_CRUZADO_EMAIL e FOGO_CRUZADO_PASSWORD no .env.")

    hoje = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3))).date()
    try:
        with httpx.Client(timeout=8.0, headers=_HTTP_HEADERS) as client:
            token = _fogo_token(client)
            if not token:
                return _cache_set("fogo_falha", _fogo_indisponivel("Login recusado pela API da Fogo Cruzado."))
            ids = _fogo_ids_rio(client, token)
            if not ids:
                return _cache_set("fogo_falha", _fogo_indisponivel("Não encontrei o estado ou a cidade do Rio em /states e /cities."))
            brutos: list[dict[str, Any]] = []
            for pagina in range(1, 6):
                params = {
                    "idState": ids[0],
                    "idCities": ids[1],
                    "initialdate": (hoje - _dt.timedelta(days=1)).isoformat(),
                    "finaldate": hoje.isoformat(),
                    "order": "DESC",
                    "page": pagina,
                    "take": 100,
                }
                r = client.get(f"{FOGO_CRUZADO_BASE}/occurrences", headers={"Authorization": f"Bearer {token}"}, params=params)
                if r.status_code == 401 and pagina == 1:
                    token = _fogo_token(client, forcar=True)
                    if not token:
                        return _cache_set("fogo_falha", _fogo_indisponivel("Token recusado e novo login falhou."))
                    r = client.get(f"{FOGO_CRUZADO_BASE}/occurrences", headers={"Authorization": f"Bearer {token}"}, params=params)
                r.raise_for_status()
                corpo = r.json()
                brutos.extend(corpo.get("data") or [])
                if not (corpo.get("pageMeta") or {}).get("hasNextPage"):
                    break
    except Exception as exc:
        return _cache_set("fogo_falha", _fogo_indisponivel(f"Falha ao consultar a API: {str(exc)[:160]}"))

    ocorrencias = [n for n in (_fogo_normaliza(o) for o in brutos) if n is not None]
    return _cache_set(
        "fogo_ocorrencias",
        {
            "fonte": "Fogo Cruzado (API v2)",
            "ok": True,
            "disponivel": True,
            "periodo": f"{(hoje - _dt.timedelta(days=1)).isoformat()} a {hoje.isoformat()}",
            "ocorrencias": ocorrencias,
        },
    )


def seguranca_proxima(
    pontos: list[tuple[float, float]],
    raio_m: float = 1000.0,
    janela_h: float = 3.0,
    limite: int = 5,
) -> dict[str, Any]:
    """Tiroteios recentes a até ``raio_m`` de um ponto ou trajeto. Dado sensível: só para o agente de triagem."""
    dados = buscar_fogo_cruzado()
    if not dados["disponivel"]:
        return {**dados, "alerta_seguranca": False}
    if not pontos:
        return {**dados, "ocorrencias": [], "alerta_seguranca": False}
    passo = max(1, len(pontos) // 60)
    amostra = pontos[::passo]
    perto = []
    for o in dados["ocorrencias"]:
        if o["idade_min"] is not None and not (-60 <= o["idade_min"] <= janela_h * 60.0):
            continue
        d_min = min(_haversine_m(la, lo, o["lat"], o["lon"]) for la, lo in amostra)
        if d_min <= raio_m:
            perto.append({**o, "distancia_m": round(d_min)})
    perto.sort(key=lambda o: (not o["afeta_transporte"], o["distancia_m"]))
    return {
        "fonte": dados["fonte"],
        "ok": True,
        "disponivel": True,
        "raio_m": raio_m,
        "janela_h": janela_h,
        "alerta_seguranca": bool(perto),
        "afeta_transporte": any(o["afeta_transporte"] for o in perto),
        "total_na_cidade_no_periodo": len(dados["ocorrencias"]),
        "ocorrencias": perto[:limite],
    }
