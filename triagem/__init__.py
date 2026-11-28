"""Frente 2 — Triagem e Secretaria.

Ponte do laço (contrato): ``triagem.processar(eventos, agora_utc)``, chamada a cada minuto
pela frente 1. Nesta versão (2.1) é um stub: grava o evento e sobe um cartão "sem triagem"
com o texto da regra. A 2.2 (agente) e a 2.3 (modos e ciclo) trocam o miolo.
"""
from __future__ import annotations

import logging

from . import db

log = logging.getLogger("triagem")

__all__ = ["processar"]


def processar(eventos: list[dict], agora_utc: str) -> None:
    db.definir_agora(agora_utc)
    for ev in eventos or []:
        try:
            if not ev.get("id_evento") or not db.salvar_evento(ev):
                continue
            tipo = ev.get("tipo")
            db.criar_cartao({
                "lista": "subiram",
                "id_evento": str(ev["id_evento"]),
                "classe": "rotina",
                "tipo": tipo,
                "servico": str(ev.get("servico") or ""),
                "modo": db.get_modo(tipo)["modo"],
                "recomendacao": "avisar",
                "confianca_triagem": None,
                "texto_sugerido": ev.get("descricao") or "",
                "justificativa": "sem triagem: texto padrão da regra do detector "
                                 f"({ev.get('modelo_detector') or 'detector'}, confiança {ev.get('confianca')}).",
                "ferramentas_usadas": [],
                "solucao_proposta": None,
                "casos_parecidos": [],
                "simulado": bool(ev.get("simulado", False)),
                "criado_em": agora_utc,
            })
        except Exception:  # o laço da frente 1 nunca pode cair por causa da triagem
            log.exception("falha ao processar evento %s", ev.get("id_evento"))
