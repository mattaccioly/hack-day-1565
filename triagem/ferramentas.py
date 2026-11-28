"""Ferramentas do agente de triagem (tarefa 2.2).

- Catálogo: o mesmo de GET /rt/ferramentas/schema?agente=triagem, convertido para o formato
  de tools da API da Anthropic. `fonte` e `hora_simulada` saem do schema que o modelo vê: o
  executor injeta os dois a partir do relógio e da fonte do replay.
- Executor: chama o próprio app FastAPI em processo (TestClient), nunca HTTP para o próprio
  servidor (travaria o laço).
- Duas ferramentas locais, lidas do banco da frente 2: casos_parecidos e feedback_passageiros.
- Cada resposta é compactada (~3 KB no máximo) e ganha um resumo de uma frase para a tela do
  operador. Cada chamada é gravada com db.registrar_ferramenta.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

try:  # db.py é do agente A (tarefa 2.1); até ele existir, usa o stub com a mesma interface
    from triagem import db  # type: ignore
except ImportError:  # pragma: no cover
    from triagem import _stub_db as db  # type: ignore

LIMITE_RESPOSTA = 3000  # caracteres do JSON que volta ao modelo
CAMPOS_DO_RELOGIO = ("fonte", "hora_simulada")
FONTE_PADRAO = "caso-adicional"


def fonte_padrao() -> str:
    """Fonte que as ferramentas consultam: a do /relogio (de onde veio o evento). Assim, trocar o
    replay pelo relógio (ex.: linha-483 no caso crítico) já vale para o agente, sem reiniciar o
    servidor. TRIAGEM_FONTE, se definida, fixa a fonte (teste de mão)."""
    fixa = os.environ.get("TRIAGEM_FONTE")
    if fixa:
        return fixa
    try:
        from monitor_rt.api import get_relogio  # import tardio: evita import circular

        return get_relogio().fonte or FONTE_PADRAO
    except Exception:
        return FONTE_PADRAO


# --------------------------------------------------------------------------- catálogo

FERRAMENTAS_LOCAIS: list[dict[str, Any]] = [
    {
        "name": "casos_parecidos",
        "description": (
            "Decisões anteriores do operador para o mesmo tipo de evento e a mesma linha: o que a "
            "triagem recomendou, o que o operador decidiu, o texto final e se ele concordou. Use para "
            "calibrar a confiança e o texto com base no que o operador já aceitou ou rejeitou."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tipo": {
                    "type": "string",
                    "enum": ["atraso", "viagem_nao_saiu", "desvio", "comboio", "buraco"],
                },
                "servico": {"type": "string", "description": "Linha, ex: '371'"},
            },
            "required": ["tipo", "servico"],
        },
    },
    {
        "name": "feedback_passageiros",
        "description": (
            "Quantos passageiros apertaram 'não passou' nos últimos 30 min do relógio para a linha "
            "(e o ponto, se informado). Corrobora buraco, atraso e viagem que não saiu."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "servico": {"type": "string"},
                "stop_id": {"type": "string", "description": "Opcional: um ponto específico"},
            },
            "required": ["servico"],
        },
    },
]


def _catalogo_triagem() -> list[dict[str, Any]]:
    from monitor_rt.api import _catalogo_ferramentas  # import tardio: evita import circular

    return [t for t in _catalogo_ferramentas()["tools"] if "triagem" in t.get("agentes", [])]


def carregar_ferramentas() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Devolve (tools no formato da Anthropic, especificação de cada ferramenta por nome)."""
    tools: list[dict[str, Any]] = []
    specs: dict[str, dict[str, Any]] = {}
    for t in _catalogo_triagem():
        schema = copy.deepcopy(t.get("parameters") or {"type": "object", "properties": {}})
        props = schema.setdefault("properties", {})
        injeta = [c for c in CAMPOS_DO_RELOGIO if c in props]
        for c in injeta:
            props.pop(c, None)
        if "required" in schema:
            schema["required"] = [r for r in schema["required"] if r not in CAMPOS_DO_RELOGIO]
        tools.append({"name": t["name"], "description": t["description"], "input_schema": schema})
        specs[t["name"]] = {"endpoint": t["endpoint"], "injeta": injeta, "props": set(props)}
    for t in FERRAMENTAS_LOCAIS:
        tools.append(copy.deepcopy(t))
        specs[t["name"]] = {"local": True, "props": set(t["input_schema"]["properties"])}
    return tools, specs


# --------------------------------------------------------------------------- executor

_cliente_local = threading.local()


def _cliente_app():
    cli = getattr(_cliente_local, "cliente", None)
    if cli is None:
        from fastapi.testclient import TestClient
        from monitor_rt.api import app  # import tardio: evita import circular

        cli = TestClient(app)
        _cliente_local.cliente = cli
    return cli


def _chamar_rota(endpoint: str, params: dict[str, Any]) -> tuple[int, Any]:
    metodo, caminho = endpoint.split(" ", 1)
    query = dict(params)
    for nome in re.findall(r"{(\w+)}", caminho):
        valor = query.pop(nome, None)
        if valor in (None, ""):
            return 422, {"erro": f"parâmetro obrigatório ausente: {nome}"}
        caminho = caminho.replace("{" + nome + "}", quote(str(valor), safe=""))
    r = _cliente_app().request(metodo, caminho, params=query)
    try:
        corpo = r.json()
    except ValueError:
        corpo = {"erro": r.text[:300]}
    return r.status_code, corpo


def _menos(iso: str, minutos: int) -> str:
    t = datetime.strptime(iso.replace("Z", "+00:00")[:25], "%Y-%m-%dT%H:%M:%S%z")
    return (t - timedelta(minutes=minutos)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _casos_parecidos(tipo: str, servico: str) -> dict[str, Any]:
    linhas = list(reversed(db.listar_decisoes(tipo=tipo, ultimas=30) or []))  # mais recentes primeiro
    casos = []
    for d in linhas:
        if d.get("servico") not in (None, "", str(servico)):
            continue
        acao = d.get("acao")
        casos.append(
            {
                "decisao": d.get("decisao_humana") or acao,
                "concordou": acao in ("aceitar", "manter", "enviar") or d.get("decisao_humana") == "aceitou",
                "texto_sugerido": (d.get("texto_sugerido") or "")[:200],
                "texto_final": (d.get("texto_final") or "")[:200],
                "decidido_em": d.get("decidido_em"),
            }
        )
        if len(casos) >= 5:
            break
    return {"tipo": tipo, "servico": str(servico), "total": len(casos), "casos": casos}


def _feedback(servico: str, stop_id: str | None, agora_utc: str) -> dict[str, Any]:
    desde = _menos(agora_utc, 30)
    n = db.contar_feedback(str(servico), stop_id or None, desde)
    return {"servico": str(servico), "stop_id": stop_id, "desde_utc": desde, "nao_passou_30min": n}


def executar(
    nome: str, entrada: dict[str, Any], *, id_evento: str, agora_utc: str, fonte: str | None, specs: dict
) -> dict[str, Any]:
    """Executa uma ferramenta e devolve {nome, entrada, resumo, ok, ms, conteudo, bruto}.

    `conteudo` é o texto compacto que volta ao modelo; `bruto` fica só para as checagens do agente.
    """
    fonte = fonte or fonte_padrao()
    t0 = time.perf_counter()
    spec = specs.get(nome)
    params = {k: v for k, v in (entrada or {}).items() if v is not None and k not in CAMPOS_DO_RELOGIO}
    ok, bruto = False, None
    try:
        if spec is None:
            bruto = {"erro": f"ferramenta desconhecida: {nome}"}
        elif spec.get("local"):
            if nome == "casos_parecidos":
                bruto = _casos_parecidos(str(params.get("tipo", "")), str(params.get("servico", "")))
            else:
                bruto = _feedback(str(params.get("servico", "")), params.get("stop_id"), agora_utc)
            ok = True
        else:
            if "fonte" in spec["injeta"]:
                params["fonte"] = fonte
            if "hora_simulada" in spec["injeta"] and fonte != "ao_vivo":
                params["hora_simulada"] = agora_utc
            status, bruto = _chamar_rota(spec["endpoint"], params)
            ok = status < 400
            if not ok:
                bruto = {"erro": f"HTTP {status}", "detalhe": bruto.get("detail", bruto) if isinstance(bruto, dict) else bruto}
    except Exception as exc:  # ferramenta fora do ar não trava o agente
        bruto = {"erro": f"{type(exc).__name__}: {exc}"[:300]}
        ok = False
    ms = int((time.perf_counter() - t0) * 1000)

    if ok:
        compacto, resumo = _compactar(nome, bruto)
    else:
        compacto, resumo = bruto, f"falhou: {json.dumps(bruto, ensure_ascii=False)[:120]}"
    conteudo = json.dumps(compacto, ensure_ascii=False)
    if len(conteudo) > LIMITE_RESPOSTA:
        conteudo = conteudo[: LIMITE_RESPOSTA - 20] + ' ...[cortado]"'

    try:
        db.registrar_ferramenta(id_evento, nome, params, resumo, ok, ms)
    except Exception:
        pass  # registrar não pode derrubar a triagem
    return {"nome": nome, "entrada": params, "resumo": resumo, "ok": ok, "ms": ms, "conteudo": conteudo, "bruto": bruto}


# --------------------------------------------------------------------------- compactação

def _num(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(v)


def _compactar(nome: str, j: Any) -> tuple[Any, str]:
    f = _COMPACTADORES.get(nome)
    if f is None or not isinstance(j, dict):
        return _generico(j), "ok"
    try:
        return f(j)
    except Exception:
        return _generico(j), "ok"


def _generico(j: Any, prof: int = 0) -> Any:
    if isinstance(j, dict):
        return {k: _generico(v, prof + 1) for k, v in list(j.items())[:25]}
    if isinstance(j, list):
        return [_generico(v, prof + 1) for v in j[:5]] + ([f"... +{len(j) - 5}"] if len(j) > 5 else [])
    if isinstance(j, str) and len(j) > 200:
        return j[:200] + "..."
    return j


def _linha(j: dict) -> tuple[dict, str]:
    r = j.get("resumo", {})
    q = j.get("qualidade_dado", {})
    sentidos = [
        {
            "destino": s.get("destino"),
            "veiculos_ativos": s.get("veiculos_ativos"),
            "headway_programado_min": s.get("headway_programado_min"),
            "headway_observado_mediano_min": s.get("headway_observado_mediano_min"),
            "status_transito": s.get("status_transito"),
            "parados_mais_5min": sum(1 for v in s.get("veiculos", []) if (v.get("tempo_parado_s") or 0) >= 300),
            "fora_do_tracado": sum(1 for v in s.get("veiculos", []) if v.get("fora_do_tracado")),
        }
        for s in j.get("sentidos", [])
    ]
    tipos = Counter(e.get("tipo") for e in j.get("eventos", []))
    c = {
        "servico": j.get("servico"),
        "nome_linha": j.get("nome_linha"),
        "referencia_utc": j.get("referencia_utc"),
        "resumo": r,
        "qualidade_dado": q,
        "sentidos": sentidos,
        "eventos_por_tipo": dict(tipos),
    }
    frota, tracado = r.get("frota_ativa") or 0, r.get("frota_no_tracado") or 0
    resumo = f"{tracado} de {frota} com traçado"
    if r.get("headway_observado_mediano_min") is not None:
        resumo += (
            f"; intervalo {_num(r.get('headway_observado_mediano_min'))} min"
            f" (programado {_num(r.get('headway_programado_min'))})"
        )
    resumo += f"; trânsito {r.get('status_transito', '?')}"
    return c, resumo


def _eventos(j: dict) -> tuple[dict, str]:
    evs = j.get("eventos", [])
    c = {
        "referencia_utc": j.get("referencia_utc"),
        "qualidade_dado": j.get("qualidade_dado"),
        "total_eventos": len(evs),
        "eventos": [
            {
                "id_evento": e.get("id_evento"),
                "tipo": e.get("tipo"),
                "id_veiculo": e.get("id_veiculo"),
                "stop_id": e.get("stop_id"),
                "descricao": (e.get("descricao") or "")[:150],
                "confianca": e.get("confianca"),
            }
            for e in evs[:10]
        ],
    }
    tipos = Counter(e.get("tipo") for e in evs)
    resumo = f"{len(evs)} eventos" + (": " + ", ".join(f"{n} {t}" for t, n in tipos.most_common()) if evs else "")
    return c, resumo


def _contexto(j: dict) -> tuple[dict, str]:
    c = {k: j.get(k) for k in ("disponivel", "motivo", "alerta_chuva", "intensidade_chuva_max", "alerta_seguranca", "simulado", "rotulo")}
    fc = j.get("fogo_cruzado") or {}
    if fc.get("disponivel"):
        c["seguranca"] = {
            "alerta_seguranca": fc.get("alerta_seguranca"),
            "ocorrencias": [_generico(o) for o in (fc.get("ocorrencias") or fc.get("proximas") or [])[:3]],
        }
    else:
        c["seguranca"] = {"disponivel": False, "motivo": fc.get("motivo")}
    cor = j.get("cor_rio") or {}
    if cor.get("disponivel", cor.get("ok")):
        c["boletins_cor"] = _generico(cor.get("boletins") or cor.get("relevantes") or [])
    ar = j.get("alerta_rio") or {}
    if ar.get("estacoes"):
        c["estacoes_chuva"] = [
            {k: e.get(k) for k in ("nome", "intensidade", "m15_mm", "distancia_m", "simulado")} for e in ar["estacoes"][:3]
        ]
    if not j.get("disponivel"):
        resumo = "indisponível: " + ("replay (datas trocadas)" if "replay" in (j.get("motivo") or "").lower() else str(j.get("motivo"))[:60])
    else:
        resumo = f"chuva {j.get('intensidade_chuva_max')}; segurança {'SIM' if j.get('alerta_seguranca') else 'não'}"
        if j.get("simulado"):
            resumo = "SIMULADO: " + resumo
    return c, resumo


def _ponto(j: dict) -> tuple[dict, str]:
    ch = j.get("proximas_chegadas", [])
    c = {
        "stop_id": j.get("stop_id"),
        "stop_name": j.get("stop_name"),
        "referencia_utc": j.get("referencia_utc"),
        "proximas_chegadas": [
            {k: x.get(k) for k in ("servico", "destino", "id_veiculo", "eta_min", "margem_min", "status_transito")}
            for x in ch[:5]
        ],
    }
    if ch:
        p = ch[0]
        resumo = f"próximo {p.get('servico')} em {_num(p.get('eta_min'))} min (±{_num(p.get('margem_min'))}) em {j.get('stop_name')}"
    else:
        resumo = f"sem previsão em {j.get('stop_name')}"
    return c, resumo


def _alternativas(j: dict) -> tuple[dict, str]:
    alts = j.get("alternativas", [])
    c = {
        "confere_destino": j.get("confere_destino"),
        "aviso": j.get("aviso"),
        "alternativas": [
            {k: a.get(k) for k in ("servico", "modo", "nome_linha", "stop_name_embarque", "caminhada_min", "confere_destino")}
            for a in alts[:5]
        ],
    }
    resumo = f"{len(alts)} alternativas" + ("" if j.get("confere_destino") else ", destino não conferido")
    return c, resumo


def _impacto(j: dict) -> tuple[dict, str]:
    zonas = j.get("zonas_afetadas", [])
    c = {
        k: j.get(k) for k in ("disponivel", "motivo", "alerta_operacional", "simulado", "rotulo", "total_zonas_criticas")
    }
    c["zonas"] = [
        {
            k: z.get(k)
            for k in ("estacao", "intensidade", "severidade_operacional", "m15_mm", "linhas_onibus_afetadas", "linhas_brt_afetadas", "recomendacoes_cco", "simulado")
        }
        for z in zonas[:3]
    ]
    if not j.get("disponivel"):
        resumo = "indisponível: replay (datas trocadas)" if "replay" in (j.get("motivo") or "").lower() else "indisponível"
    else:
        resumo = f"{len(zonas)} zonas de chuva" + (" (SIMULADO)" if j.get("simulado") else "")
    return c, resumo


def _pontos(j: dict) -> tuple[dict, str]:
    pts = j.get("pontos", [])
    c = {"total": j.get("total"), "pontos": [{k: p.get(k) for k in ("stop_id", "stop_name", "dist_m", "linhas")} for p in pts[:6]]}
    return c, f"{len(pts)} pontos no raio"


def _casos(j: dict) -> tuple[dict, str]:
    n = j.get("total", 0)
    if not n:
        return j, "nenhum caso anterior"
    conc = sum(1 for x in j["casos"] if x.get("concordou"))
    return j, f"{n} casos anteriores, operador concordou em {conc}"


def _fb(j: dict) -> tuple[dict, str]:
    return j, f"{j.get('nao_passou_30min', 0)} 'não passou' em 30 min"


_COMPACTADORES = {
    "analisar_linha_tempo_real": _linha,
    "detectar_eventos_linha": _eventos,
    "consultar_contexto_externo_linha": _contexto,
    "prever_chegadas_no_ponto": _ponto,
    "buscar_linhas_alternativas": _alternativas,
    "avaliar_impacto_clima_cco": _impacto,
    "buscar_pontos_proximos": _pontos,
    "casos_parecidos": _casos,
    "feedback_passageiros": _fb,
}
