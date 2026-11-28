"""Rotas da triagem (frente 2), no formato de docs/CONTRACTS.md.

Incluir no app principal com:
    from triagem.router import router as triagem_router
    app.include_router(triagem_router)
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from . import ciclo, db

router = APIRouter(tags=["Triagem"])


# ---------------------------------------------------------------- corpos dos POST

class DecisaoIn(BaseModel):
    id_cartao: str
    acao: Literal["aceitar", "rejeitar", "ajustar", "manter", "corrigir", "retirar", "enviar", "nao_enviar", "outra"]
    texto_final: Optional[str] = None
    operador: str


class ModoIn(BaseModel):
    tipo: Literal["atraso", "viagem_nao_saiu", "desvio", "comboio", "buraco"]
    modo: Literal["assistido", "supervisionado", "autonomo"]
    operador: str
    motivo: Optional[str] = None


class FeedbackIn(BaseModel):
    servico: str
    stop_id: Optional[str] = None
    tipo: Literal["nao_passou", "peguei", "perdi", "lotado"]
    enviado_em: Optional[str] = None


# ---------------------------------------------------------------- indicadores (a 2.4 completa)

def _taxas(decisoes: list[dict]) -> dict[str, Any]:
    n = len(decisoes)
    concordancia = sum(1 for d in decisoes if d["decisao_humana"] == "aceitou") / n if n else 0.0
    revisadas = [d for d in decisoes if d["lista"] == "revisar"]
    retirada = sum(1 for d in revisadas if d["acao"] == "retirar") / len(revisadas) if revisadas else 0.0
    return {"concordancia": round(concordancia, 3), "retirada": round(retirada, 3), "n": n}


def _modos() -> dict[str, dict]:
    out = {}
    for m in db.listar_modos():
        t = _taxas(db.listar_decisoes(tipo=m["tipo"]))
        out[m["tipo"]] = {
            "modo": m["modo"], "teto": m["teto"], "concordancia": t["concordancia"],
            "retirada": t["retirada"], "n": t["n"], "proposta": m["proposta"],
        }
    return out


# ---------------------------------------------------------------- rotas

@router.get("/avisos")
def get_avisos(
    servico: Optional[str] = Query(None, description="Linha, ex.: 371"),
    stop_id: Optional[str] = Query(None, description="Ponto; casa com qualquer item de stop_ids"),
) -> list[dict]:
    """Alertas publicados com status "ativo"."""
    return db.listar_alertas(servico=servico or None, stop_id=stop_id or None)


@router.get("/fila")
def get_fila() -> dict[str, list]:
    """Cartões sem decisão: criticos, subiram, revisar (mais novos primeiro)."""
    return db.listar_fila()


@router.post("/decisao")
def post_decisao(body: DecisaoIn) -> dict[str, Any]:
    """Decisão do operador sobre um cartão da fila. Devolve o cartão atualizado."""
    cartao = db.get_cartao(body.id_cartao, interno=True)
    if cartao is None:
        raise HTTPException(404, f"cartão {body.id_cartao} não existe")
    if cartao["acao"] is not None:
        raise HTTPException(409, f"cartão {body.id_cartao} já foi decidido ({cartao['acao']})")
    validas = db.ACOES_POR_LISTA[cartao["lista"]]
    if body.acao not in validas:
        raise HTTPException(
            422, f"ação '{body.acao}' não vale para a lista '{cartao['lista']}' (use {', '.join(validas)})"
        )
    decisao = db.registrar_decisao(body.id_cartao, body.acao, body.texto_final, body.operador, db.agora_utc())
    alerta = ciclo.aplicar_decisao(cartao, body.acao, body.texto_final, body.operador)
    return {**db.get_cartao(body.id_cartao), "decisao": decisao, "alerta": alerta}


@router.get("/modos")
def get_modos() -> dict[str, dict]:
    return _modos()


@router.post("/modos")
def post_modos(body: ModoIn) -> dict[str, dict]:
    """Só o operador troca o modo. Pedido acima do teto sobe o teto junto."""
    db.set_modo(body.tipo, body.modo, body.operador, body.motivo or "troca manual pelo operador")
    return _modos()


@router.get("/indicadores")
def get_indicadores() -> dict[str, Any]:
    t = _taxas(db.listar_decisoes())
    return {
        "concordancia": t["concordancia"], "retirada": t["retirada"],
        "tempo_ate_alerta_s": None, "previsao_2min": None, "n_decisoes": t["n"],
    }


@router.post("/feedback")
def post_feedback(body: FeedbackIn) -> dict[str, bool]:
    """Sem identificação: não guarda IP, cabeçalho nem identificador do aparelho."""
    db.registrar_feedback(body.model_dump())
    return {"ok": True}
