"""Rota do agente do passageiro (frente 3), no formato de docs/CONTRACTS.md.

O monitor_rt/api.py inclui este roteador automaticamente (tarefa 1.5).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import agente

router = APIRouter(tags=["Passageiro"])


class Rotina(BaseModel):
    servico: str = Field(..., examples=["371"])
    stop_embarque: str = Field(..., examples=["4124O00003C0"])
    stop_destino: Optional[str] = Field(None, examples=["4124O00004C0"])
    caminhada_min: float = 4
    folga_min: float = 2


class PedidoPassageiro(BaseModel):
    rotina: Rotina
    agora_utc: Optional[str] = None


@router.post("/agente/passageiro")
def agente_passageiro(body: PedidoPassageiro) -> dict[str, Any]:
    """Decide avisar ou calar, hora de sair, chance de pegar e alternativa com destino."""
    return agente.responder(body.rotina.model_dump(), body.agora_utc)
