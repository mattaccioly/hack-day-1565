"""Indicadores da triagem (tarefa 2.4): concordância, retirada, tempo até o alerta,
previsão em 2 min e, por tipo de evento, a proposta de subir de modo.

Definições (docs/PIPELINE.md, "6. Operador"):
- concordancia = decisões "aceitou" (aceitar ou manter) ÷ decisões humanas.
- retirada     = alertas automáticos retirados ÷ alertas automáticos revisados (lista "revisar").
- tempo_ate_alerta_s = mediana de (primeiro cartão ou alerta do evento − detectado_em) no relógio
  simulado + os segundos REAIS que o laço levou até o cartão existir (triagem do agente). No replay
  o relógio fica parado durante o minuto, então só o atraso do relógio daria 0 s. É o "alerta
  disponível para triagem" do Anexo; meta ≤ 120 s.
- previsao_2min = métrica MEDIDA no teste cego (arquivo), não é número ao vivo.

Decisão humana = decisão das listas "subiram" e "revisar" de qualquer operador menos "agente".
O operador "ensaio" (simular_operador) conta aqui, para mostrar a proposta no ensaio, mas
nunca entra no decisoes.csv (filtro em exportar.py).
"""
from __future__ import annotations

import json
import logging
import os
import statistics
from datetime import datetime
from typing import Any, Optional

from . import db

log = logging.getLogger("triagem.indicadores")

# Janela da demo para propor subir de modo. Em operação real seria 30.
JANELA_DEMO = 10
JANELA_REAL = 30
CONCORDANCIA_MIN = 0.85
RETIRADA_MAX = 0.05

OPERADORES_NAO_HUMANOS = {"agente"}

# Métrica medida da previsão (frente 4): o teste cego do modelo que está no ar, gravado pelo treino
# em modelagem/artefatos/atual/metricas.json. Sem arquivo, vale o teste cego da v1.
_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METRICAS_PREVISAO = os.environ.get(
    "METRICAS_PREVISAO", os.path.join(_RAIZ, "modelagem", "artefatos", "atual", "metricas.json")
)
PREVISAO_2MIN_RESERVA = 0.771
ORIGEM_RESERVA = "teste cego v1, modelagem/README.md"


# ---------------------------------------------------------------- consultas

def decisoes_humanas(tipo: Optional[str] = None, modo: Optional[str] = None) -> list[dict]:
    """Decisões das listas 2 e 3 (subiram, revisar), em ordem cronológica, com o modo do cartão."""
    sql = (
        "SELECT d.*, c.modo AS modo_cartao FROM decisoes d LEFT JOIN cartoes c ON c.id = d.id_cartao "
        "WHERE d.decisao_humana IS NOT NULL AND d.lista IN ('subiram', 'revisar') "
        f"AND COALESCE(d.operador, '') NOT IN ({', '.join('?' * len(OPERADORES_NAO_HUMANOS))})"
    )
    params: list[Any] = list(OPERADORES_NAO_HUMANOS)
    if tipo:
        sql += " AND d.tipo = ?"
        params.append(tipo)
    if modo:
        sql += " AND c.modo = ?"
        params.append(modo)
    return db._query(sql + " ORDER BY d.seq", params)


def taxas(decisoes: list[dict]) -> dict[str, Any]:
    n = len(decisoes)
    aceitou = sum(1 for d in decisoes if d["decisao_humana"] == "aceitou")
    revisadas = [d for d in decisoes if d["lista"] == "revisar"]
    retiradas = sum(1 for d in revisadas if d["acao"] == "retirar")
    return {
        "concordancia": round(aceitou / n, 3) if n else 0.0,
        "retirada": round(retiradas / len(revisadas), 3) if revisadas else 0.0,
        "n": n,
    }


def _ts(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def tempo_ate_alerta_s() -> Optional[int]:
    """Mediana, no relógio simulado, de detectado_em até o primeiro cartão ou alerta do evento."""
    linhas = db._query(
        "SELECT e.id_evento, e.detectado_em, "
        "(SELECT MIN(criado_em) FROM cartoes c WHERE c.id_evento = e.id_evento) AS cartao_em, "
        "(SELECT MIN(publicado_em) FROM alertas a WHERE a.id_evento = e.id_evento) AS alerta_em, "
        "(SELECT latencia_s FROM cartoes c WHERE c.id_evento = e.id_evento ORDER BY c.seq LIMIT 1) AS latencia_s "
        "FROM eventos e"
    )
    deltas = []
    for r in linhas:
        det = _ts(r["detectado_em"])
        candidatos = [t for t in (_ts(r["cartao_em"]), _ts(r["alerta_em"])) if t]
        if det and candidatos:
            d = (min(candidatos) - det).total_seconds() + float(r["latencia_s"] or 0)
            if d >= 0:
                deltas.append(d)
    return int(round(statistics.median(deltas))) if deltas else None


def previsao_2min() -> float:
    """Lê a métrica medida da previsão. Nunca é número ao vivo."""
    try:
        with open(METRICAS_PREVISAO, encoding="utf-8") as f:
            m = json.load(f)
        for k in ("teste_cego", "previsao_2min", "dentro_2min", "acerto_2min", "pct_2min", "total"):
            v = m.get(k) if isinstance(m, dict) else None
            if isinstance(v, dict):
                v = v.get("pct_2min") or v.get("dentro_2min") or v.get("previsao_2min")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                v = float(v)
                return round(v / 100 if v > 1 else v, 3)
    except (OSError, ValueError):
        pass
    log.info("previsao_2min=%.3f (origem: %s; não é número ao vivo)", PREVISAO_2MIN_RESERVA, ORIGEM_RESERVA)
    return PREVISAO_2MIN_RESERVA


# ---------------------------------------------------------------- rotas

def indicadores() -> dict[str, Any]:
    """Formato de GET /indicadores no CONTRACTS.md."""
    t = taxas(decisoes_humanas())
    return {
        "concordancia": t["concordancia"],
        "retirada": t["retirada"],
        "tempo_ate_alerta_s": tempo_ate_alerta_s(),
        "previsao_2min": previsao_2min(),
        "n_decisoes": t["n"],
    }


def proximo_modo(modo: str) -> Optional[str]:
    i = db.MODOS.index(modo) if modo in db.MODOS else 0
    return db.MODOS[i + 1] if i + 1 < len(db.MODOS) else None


def modo_do_tipo(m: dict) -> dict[str, Any]:
    """Um tipo de evento no formato de GET /modos.

    Janela: as últimas JANELA_DEMO decisões humanas de cartões criados no modo ATUAL do tipo.
    Assim, depois que o operador sobe o modo, a próxima proposta só aparece com mais 10
    decisões tomadas no modo novo. A proposta pode passar do teto (quem sobe o teto é o
    operador); ela só aparece, nunca é aplicada sozinha.
    """
    janela = decisoes_humanas(tipo=m["tipo"], modo=m["modo"])[-JANELA_DEMO:]
    t = taxas(janela)
    proposta = None
    if t["n"] >= JANELA_DEMO and t["concordancia"] >= CONCORDANCIA_MIN and t["retirada"] <= RETIRADA_MAX:
        proposta = proximo_modo(m["modo"])
    if proposta != m.get("proposta"):
        db.set_proposta(m["tipo"], proposta)
    return {
        "modo": m["modo"], "teto": m["teto"], "concordancia": t["concordancia"],
        "retirada": t["retirada"], "n": t["n"], "proposta": proposta,
    }


def modos() -> dict[str, dict]:
    """Formato de GET /modos no CONTRACTS.md."""
    return {m["tipo"]: modo_do_tipo(m) for m in db.listar_modos()}
