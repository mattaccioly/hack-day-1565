"""Ponte entre o laço por minuto (Frente 1) e o Agente de Triagem (Frente 2).

Contrato (docs/CONTRACTS.md):
    triagem.processar(eventos: list[dict], agora_utc: str) -> None
    Cada evento tem exatamente as 10 colunas de modelo-eventos.csv.

Enquanto a pasta `triagem/` não existir no repositório (ou não expuser `processar`),
cai automaticamente em um stub que registra os eventos recebidos em memória e no log.
"""
from __future__ import annotations

import collections
import importlib
import logging
from typing import Any, Callable

logger = logging.getLogger("monitor_rt.ponte_triagem")

COLUNAS_EVENTOS_CSV: tuple[str, ...] = (
    "id_evento",
    "detectado_em",
    "tipo",
    "servico",
    "id_veiculo",
    "stop_id",
    "descricao",
    "evidencia",
    "confianca",
    "modelo_detector",
)

_HISTORICO_CHAMADAS: collections.deque[dict[str, Any]] = collections.deque(maxlen=200)
_PROCESSAR_OVERRIDE: Callable[[list[dict[str, Any]], str], Any] | None = None


def normalizar_evento_csv(ev: dict[str, Any]) -> dict[str, Any]:
    """Garante exatamente as 10 colunas de modelo-eventos.csv com tipos seguros (IDs como texto)."""
    conf_raw = ev.get("confianca", 0.0)
    try:
        conf = round(float(conf_raw), 2)
    except (TypeError, ValueError):
        conf = 0.0
    return {
        "id_evento": str(ev.get("id_evento") or ""),
        "detectado_em": str(ev.get("detectado_em") or ""),
        "tipo": str(ev.get("tipo") or ""),
        "servico": str(ev.get("servico") or ""),
        "id_veiculo": str(ev.get("id_veiculo") or ""),
        "stop_id": str(ev.get("stop_id") or ""),
        "descricao": str(ev.get("descricao") or ""),
        "evidencia": str(ev.get("evidencia") or ""),
        "confianca": conf,
        "modelo_detector": str(ev.get("modelo_detector") or ""),
    }


def _resolver_processar() -> tuple[str, Callable[[list[dict[str, Any]], str], Any] | None]:
    if _PROCESSAR_OVERRIDE is not None:
        return "override", _PROCESSAR_OVERRIDE
    try:
        mod = importlib.import_module("triagem")
        fn = getattr(mod, "processar", None)
        if callable(fn):
            return "triagem", fn
    except Exception:
        pass
    return "stub", None


def definir_processar_teste(fn: Callable[[list[dict[str, Any]], str], Any] | None) -> None:
    """Permite injetar um callback nos testes automatizados."""
    global _PROCESSAR_OVERRIDE
    _PROCESSAR_OVERRIDE = fn


def resetar_historico() -> None:
    _HISTORICO_CHAMADAS.clear()


def historico_chamadas() -> list[dict[str, Any]]:
    return list(_HISTORICO_CHAMADAS)


def status_ponte() -> dict[str, Any]:
    destino, _ = _resolver_processar()
    return {
        "destino": destino,
        "chamadas_registradas": len(_HISTORICO_CHAMADAS),
        "ultima_chamada": _HISTORICO_CHAMADAS[-1] if _HISTORICO_CHAMADAS else None,
    }


def notificar_triagem(eventos: list[dict[str, Any]], agora_utc: str) -> dict[str, Any]:
    """Normaliza eventos no formato de modelo-eventos.csv e chama triagem.processar(eventos, agora_utc)."""
    normalizados = [normalizar_evento_csv(ev) for ev in eventos]
    destino, fn = _resolver_processar()
    erro: str | None = None

    if fn is not None:
        try:
            fn(normalizados, agora_utc)
        except Exception as exc:
            erro = f"{type(exc).__name__}: {exc}"
            logger.exception("Falha ao chamar triagem.processar em %s", agora_utc)
    else:
        logger.info(
            "[triagem-stub] agora_utc=%s eventos_novos=%d ids=%s",
            agora_utc,
            len(normalizados),
            [e["id_evento"] for e in normalizados[:5]],
        )

    registro = {
        "agora_utc": agora_utc,
        "destino": destino,
        "qtd_eventos": len(normalizados),
        "ids_eventos": [e["id_evento"] for e in normalizados],
        "erro": erro,
    }
    _HISTORICO_CHAMADAS.append(registro)
    return registro
