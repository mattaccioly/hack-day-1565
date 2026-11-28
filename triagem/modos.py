"""Modos de autonomia por tipo de evento e a regra que decide o destino de cada triagem (tarefa 2.3).

Destinos: "critico" (lista criticos), "subiu" (operador decide antes), "publicado" (sai sozinho)
e "nao_avisar" (o agente decidiu calar; no supervisionado vai para revisar).

Quem sobe o modo é sempre o operador (POST /modos). O agente só desce, com motivo registrado.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from . import db

log = logging.getLogger("triagem.modos")

# Valores iniciais (a tela do operador diz que são iniciais e serão calibrados com as decisões).
CONFIANCA_MIN = float(os.environ.get("TRIAGEM_CONFIANCA_MIN", "0.80"))  # regra de autonomia por alerta
CONCORDANCIA_MIN = 0.70         # abaixo disso nas últimas N decisões, desce um degrau
RETIRADA_MAX = 0.10             # acima disso nas últimas N decisões, desce um degrau
QUALIDADE_RUIM_MAX = 0.30       # fração de triagens do ciclo com qualidade_ok false
JANELA_DECISOES = 10            # "últimas 10 decisões"
MIN_DECISOES = 5                # com menos que isso não há base para descer
MIN_TRIAGENS_CICLO = 3          # idem para a regra de qualidade

MODOS = db.MODOS  # assistido < supervisionado < autonomo


def _fmt(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def decidir_destino(triagem: dict, modo: str) -> tuple[str, str]:
    """Para onde vai a triagem no modo vigente do tipo. Devolve (destino, motivo_destino)."""
    conf = float(triagem.get("confianca_triagem") or 0)
    justificativa = str(triagem.get("justificativa") or "")

    # a. crítico: sempre para uma pessoa, em qualquer modo
    if triagem.get("classe") == "critico" or triagem.get("seguranca"):
        motivo = "ocorrência de segurança perto da linha" if triagem.get("seguranca") else "caso crítico"
        return "critico", f"{motivo}: sempre decide uma pessoa, em qualquer modo"
    # e. sem triagem do modelo: nunca sai sozinho
    if triagem.get("sem_triagem") or justificativa.lower().startswith("sem triagem"):
        return "subiu", justificativa if justificativa.lower().startswith("sem triagem") else "sem triagem do modelo"
    # b. dado simulado
    if triagem.get("simulado"):
        return "subiu", "dado simulado precisa de uma pessoa"
    # c. assistido: tudo sobe, inclusive o "não avisar" (o operador confirma o silêncio)
    if modo not in ("supervisionado", "autonomo"):
        if triagem.get("recomendacao") == "nao_avisar":
            return "subiu", "modo assistido: o operador confirma o \"não avisar\""
        return "subiu", "modo assistido: toda triagem passa pelo operador"
    # d. supervisionado ou autônomo: regra de autonomia por alerta
    falhas = []
    if conf < CONFIANCA_MIN:
        falhas.append(f"confiança {_fmt(conf)} abaixo de {_fmt(CONFIANCA_MIN)}")
    if not triagem.get("qualidade_ok"):
        falhas.append("menos da metade da frota com traçado (qualidade do dado)")
    if not triagem.get("ferramentas_ok"):
        falhas.append("alguma ferramenta não respondeu")
    if falhas:
        return "subiu", "; ".join(falhas)
    ok = f"modo {modo}: confiança {_fmt(conf)} ≥ {_fmt(CONFIANCA_MIN)}, dado e ferramentas ok"
    if triagem.get("recomendacao") == "nao_avisar":
        return "nao_avisar", ok + "; agente decidiu não avisar"
    return "publicado", ok


def _degrau_abaixo(modo: str) -> Optional[str]:
    i = MODOS.index(modo) if modo in MODOS else 0
    return MODOS[i - 1] if i > 0 else None


def _taxas(decisoes: list[dict]) -> tuple[float, float, int]:
    n = len(decisoes)
    conc = sum(1 for d in decisoes if d["decisao_humana"] == "aceitou") / n if n else 1.0
    rev = [d for d in decisoes if d["lista"] == "revisar"]
    ret = sum(1 for d in rev if d["acao"] == "retirar") / len(rev) if rev else 0.0
    return conc, ret, n


def motivo_reducao(tipo: str, triagens_ciclo: Optional[list[dict]] = None) -> Optional[str]:
    """Motivo para descer o modo do tipo, ou None. Só olha decisões depois da última troca de modo,
    para não descer dois degraus com as mesmas decisões."""
    apos = db.decisao_na_ultima_troca(tipo)
    decisoes = db.listar_decisoes(tipo=tipo, ultimas=JANELA_DECISOES, apos_seq=apos)
    conc, ret, n = _taxas(decisoes)
    if n >= MIN_DECISOES and conc < CONCORDANCIA_MIN:
        return f"concordância {_fmt(conc)} abaixo de {_fmt(CONCORDANCIA_MIN)} nas últimas {n} decisões"
    if n >= MIN_DECISOES and ret > RETIRADA_MAX:
        return f"retirada {_fmt(ret)} acima de {_fmt(RETIRADA_MAX)} nas últimas {n} decisões"
    do_tipo = [t for t in (triagens_ciclo or []) if t.get("tipo") == tipo and not t.get("sem_triagem")]
    if len(do_tipo) >= MIN_TRIAGENS_CICLO:
        ruins = sum(1 for t in do_tipo if not t.get("qualidade_ok")) / len(do_tipo)
        if ruins > QUALIDADE_RUIM_MAX:
            return (f"{round(ruins * 100)}% das triagens do último ciclo com dado ruim "
                    f"(limite {round(QUALIDADE_RUIM_MAX * 100)}%)")
    return None


def reduzir_autonomia(tipo: str, agora_utc: str, triagens_ciclo: Optional[list[dict]] = None) -> Optional[str]:
    """Desce um degrau sozinho quando os indicadores do tipo pioram. Nunca sobe. Devolve o novo modo."""
    atual = db.get_modo(tipo)["modo"]
    novo = _degrau_abaixo(atual)
    if novo is None:
        return None
    motivo = motivo_reducao(tipo, triagens_ciclo)
    if not motivo:
        return None
    db.definir_agora(agora_utc)
    db.set_modo(tipo, novo, "agente", f"reduzido de {atual} para {novo}: {motivo}")
    log.warning("modo de %s reduzido de %s para %s: %s", tipo, atual, novo, motivo)
    return novo
