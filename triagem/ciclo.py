"""Ciclo de vida do alerta (tarefa 2.3): publicar, atualizar, encerrar, e os efeitos das decisões.

Uma "situação" é a mesma coisa acontecendo na rua (tipo + linha + veículo, ou ponto quando não há
veículo). O detector troca o id_evento a cada 2 min; a situação liga os eventos repetidos ao mesmo
alerta, sem cartão novo e sem chamar o modelo de novo.
"""
from __future__ import annotations

import logging
import re
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from . import db

log = logging.getLogger("triagem.ciclo")

# Alerta encerra se a situação some por 2 minutos seguidos do relógio. O detector reemite a mesma
# situação a cada 2 min (id novo), então "vista há ≤ 120 s" ainda é a mesma situação (não re-tria).
ENCERRAR_APOS_S = 120
MUDANCA_MIN_ONIBUS = 2          # atualiza o alerta se o próximo ônibus mudou ≥ 2 min
AMOSTRA_AUDITORIA = 5           # no autônomo, 1 em cada 5 publicados vai para "revisar"
LIMITE_TEXTO = 200
MAX_PONTOS_ALERTA = 40          # pontos que um alerta acumula enquanto a situação anda pela rota

_contador_auditoria: dict[str, int] = defaultdict(int)
_lock_auditoria = threading.Lock()


# ---------------------------------------------------------------- utilidades

def _ts(iso: str) -> datetime:
    return datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def menos(agora_utc: str, segundos: int) -> str:
    return _iso(_ts(agora_utc) - timedelta(seconds=segundos))


_RE_SENTIDO = re.compile(r"linha \S+ \(([^)]+)\)")


def chave_situacao(evento: dict) -> str:
    tipo = evento.get("tipo")
    alvo = str(evento.get("id_veiculo") or "")
    if not alvo and tipo == "buraco":
        # O buraco anda pela rota: o detector reemite o mesmo buraco a cada minuto com outro ponto
        # (e o par de veículos que o delimita troca quando há comboio na frente). Com o ponto na
        # chave, cada minuto abria triagem, cartão e alerta novos, e o alerta publicado encerrava em
        # 2 min com o buraco ainda lá. A situação é a linha naquele sentido.
        m = _RE_SENTIDO.search(evento.get("descricao") or "")
        if m:
            alvo = "sentido:" + m.group(1).strip()
    alvo = alvo or str(evento.get("stop_id") or "") or "linha"
    return f"{tipo}|{evento.get('servico')}|{alvo}"


def situacao_viva(evento: dict, agora_utc: str) -> Optional[dict]:
    """A situação do evento, se ainda está acontecendo (vista há pouco). Senão None."""
    s = db.get_situacao(chave_situacao(evento))
    if s and s.get("visto_em") and s["visto_em"] >= menos(agora_utc, ENCERRAR_APOS_S):
        return s
    return None


def abrir_situacao(evento: dict, agora_utc: str) -> str:
    chave = chave_situacao(evento)
    db.salvar_situacao(
        chave, id_evento=evento["id_evento"], tipo=evento.get("tipo"), servico=evento.get("servico"),
        stop_id=evento.get("stop_id"), id_alerta=None, destino=None, primeiro_em=agora_utc, visto_em=agora_utc,
    )
    return chave


_RE_PROXIMO = re.compile(r"próximo \S+ em (\d+(?:[.,]\d+)?) min")


def proximo_da_triagem(triagem: dict) -> Optional[int]:
    """Minutos até o próximo ônibus, só se veio da ferramenta de previsão (nunca do modelo)."""
    for f in reversed(triagem.get("ferramentas_usadas") or []):
        if f.get("nome") == "prever_chegadas_no_ponto":
            m = _RE_PROXIMO.search(f.get("resumo") or "")
            if m:
                return round(float(m.group(1).replace(",", ".")))
    return None


_specs = None


def consultar_proximo(id_evento: str, stop_id: str, servico: str, agora_utc: str) -> Optional[int]:
    """Chama a ferramenta de previsão direto (sem o modelo) para atualizar o número do alerta.
    A chamada fica registrada em chamadas_ferramenta, como as do agente."""
    global _specs
    if not stop_id:
        return None
    try:
        from . import ferramentas
        if _specs is None:
            _specs = ferramentas.carregar_ferramentas()[1]
        r = ferramentas.executar("prever_chegadas_no_ponto", {"stop_id": stop_id}, id_evento=id_evento,
                                 agora_utc=agora_utc, fonte=None, specs=_specs)
        if not r["ok"]:
            return None
        for c in (r["bruto"] or {}).get("proximas_chegadas", []):
            if str(c.get("servico")) == str(servico) and c.get("eta_min") is not None:
                return round(float(c["eta_min"]))
    except Exception:
        log.exception("previsão para atualizar alerta falhou (%s)", stop_id)
    return None


def texto_com_proximo(texto: str, antigo: Optional[int], novo: int) -> str:
    """Refaz o texto pela regra: troca o número do próximo ônibus, ou acrescenta a frase."""
    if antigo is not None:
        trocado, n = re.subn(rf"\b{antigo}(\s*min)", rf"{novo}\1", texto, count=1)
        if n:
            return trocado[:LIMITE_TEXTO]
    trocado, n = re.subn(r"(Próximo ônibus[^.]*?)\b\d+(\s*min)", rf"\g<1>{novo}\2", texto, count=1)
    if n:
        return trocado[:LIMITE_TEXTO]
    frase = f" Próximo ônibus em cerca de {novo} min."
    return (texto.rstrip()[: LIMITE_TEXTO - len(frase)] + frase).strip()


def _cartao(lista: str, triagem: dict, evento: dict, modo: str, motivo: str, agora_utc: str,
            id_alerta: Optional[str] = None) -> str:
    return db.criar_cartao({
        "lista": lista, "id_alerta": id_alerta,
        "id_evento": str(evento["id_evento"]), "classe": triagem.get("classe") or "rotina",
        "tipo": evento.get("tipo"), "servico": str(evento.get("servico") or ""), "modo": modo,
        "recomendacao": triagem.get("recomendacao") or "avisar",
        "confianca_triagem": triagem.get("confianca_triagem"),
        # Sem texto do modelo, o texto do detector só serve de rascunho quando a recomendação é avisar
        # (triagem de reserva). No "não avisar" ele tem ID de veículo e código de traçado: fica vazio.
        "texto_sugerido": triagem.get("texto_sugerido") or (
            "" if triagem.get("recomendacao") == "nao_avisar" else evento.get("descricao") or ""),
        "justificativa": triagem.get("justificativa") or "",
        "ferramentas_usadas": triagem.get("ferramentas_usadas") or [],
        "solucao_proposta": triagem.get("solucao_proposta"),
        "casos_parecidos": triagem.get("casos_parecidos") or [],
        "simulado": bool(triagem.get("simulado") or evento.get("simulado")),
        "criado_em": agora_utc, "motivo_destino": motivo,
    })


def _publicar_alerta(evento: dict, texto: str, selo: str, triagem: dict, modo: str, motivo: str,
                     agora_utc: str) -> str:
    aid = db.publicar_alerta({
        "id_evento": str(evento["id_evento"]), "tipo": evento.get("tipo"),
        "servico": str(evento.get("servico") or ""),
        "stop_ids": [evento["stop_id"]] if evento.get("stop_id") else [],
        "texto": texto[:LIMITE_TEXTO], "nivel_comunicacao": triagem.get("nivel_comunicacao") or "ativo",
        "selo": selo, "simulado": bool(triagem.get("simulado") or evento.get("simulado")),
        "status": "ativo", "publicado_em": agora_utc, "atualizado_em": agora_utc,
        "proximo_onibus_min": proximo_da_triagem(triagem), "modo": modo, "motivo_destino": motivo,
    })
    sit = db.situacao_do_evento(evento["id_evento"])
    if sit:
        db.salvar_situacao(sit["chave"], id_alerta=aid)
    return aid


def _entra_na_auditoria(tipo: str) -> bool:
    with _lock_auditoria:
        _contador_auditoria[tipo] += 1
        return _contador_auditoria[tipo] % AMOSTRA_AUDITORIA == 1  # o 1º, o 6º, o 11º…


# ---------------------------------------------------------------- publicar

def publicar(triagem: dict, destino: str, *, evento: dict, modo: str, motivo: str, agora_utc: str) -> dict:
    """Aplica o destino decidido pela regra. Devolve {"id_alerta", "id_cartao"}."""
    out: dict = {"id_alerta": None, "id_cartao": None}
    tipo = evento.get("tipo")
    if destino == "publicado":
        texto = triagem.get("texto_sugerido") or evento.get("descricao") or ""
        out["id_alerta"] = _publicar_alerta(evento, texto, "automatico", triagem, modo, motivo, agora_utc)
        if modo == "supervisionado" or (modo == "autonomo" and _entra_na_auditoria(tipo)):
            m = motivo + ("" if modo == "supervisionado" else f"; amostra de auditoria (1 em {AMOSTRA_AUDITORIA})")
            out["id_cartao"] = _cartao("revisar", triagem, evento, modo, m, agora_utc, id_alerta=out["id_alerta"])
    elif destino == "critico":
        out["id_cartao"] = _cartao("criticos", triagem, evento, modo, motivo, agora_utc)
    elif destino == "nao_avisar":
        if modo == "supervisionado":
            out["id_cartao"] = _cartao("revisar", triagem, evento, modo, motivo, agora_utc)
    else:  # "subiu"
        out["id_cartao"] = _cartao("subiram", triagem, evento, modo, motivo, agora_utc)
    sit = db.situacao_do_evento(evento["id_evento"])
    if sit:
        db.salvar_situacao(sit["chave"], destino=destino)
    return out


# ---------------------------------------------------------------- atualizar

def atualizar(evento: dict, situacao: dict, agora_utc: str) -> Optional[str]:
    """Evento repetido: marca a situação como vista e, se o próximo ônibus mudou ≥ 2 min,
    atualiza o alerta ativo (texto refeito pela regra, sem modelo e sem cartão novo)."""
    db.salvar_situacao(situacao["chave"], visto_em=agora_utc)
    if not situacao.get("id_alerta"):
        return None
    alerta = db.get_alerta(situacao["id_alerta"])
    if not alerta or alerta["status"] != "ativo":
        return None
    # A situação chegou a outro ponto: o alerta passa a valer para ele também (/avisos?stop_id=).
    pontos = list(alerta["stop_ids"] or [])
    ponto_novo = str(evento.get("stop_id") or "")
    if ponto_novo and ponto_novo not in pontos and len(pontos) < MAX_PONTOS_ALERTA:
        pontos.append(ponto_novo)
        db.atualizar_alerta(alerta["id"], stop_ids=pontos, atualizado_em=alerta["atualizado_em"])
    # O número do texto vale para o ponto citado nele: o primeiro do alerta, não o do evento repetido.
    stop_id = (pontos or [None])[0] or ponto_novo
    novo = consultar_proximo(situacao["id_evento"], stop_id, alerta["servico"], agora_utc)
    antigo = alerta.get("proximo_onibus_min")
    if novo is None or (antigo is not None and abs(novo - antigo) < MUDANCA_MIN_ONIBUS):
        return None
    db.atualizar_alerta(alerta["id"], texto=texto_com_proximo(alerta["texto"], antigo, novo),
                        proximo_onibus_min=novo, atualizado_em=agora_utc)
    log.info("alerta %s atualizado: próximo ônibus %s → %s min", alerta["id"], antigo, novo)
    return alerta["id"]


# ---------------------------------------------------------------- encerrar

def encerrar(agora_utc: str) -> list[str]:
    """Alerta ativo cuja situação não aparece há 2 minutos do relógio → "encerrado". Sem esperar ninguém."""
    limite = menos(agora_utc, ENCERRAR_APOS_S)
    fechados = []
    for s in db.situacoes_com_alerta_ativo():
        if s.get("visto_em") and s["visto_em"] <= limite:
            db.atualizar_alerta(s["id_alerta"], status="encerrado", atualizado_em=agora_utc)
            fechados.append(s["id_alerta"])
    if fechados:
        log.info("alertas encerrados: %s", ", ".join(fechados))
    return fechados


# ---------------------------------------------------------------- nova rodada do replay

def nova_rodada(agora_utc: str) -> dict:
    """O relógio voltou no tempo: o replay recomeçou (ele dura cerca de 1 h) ou trocou para uma
    fonte de data anterior. Sem isto, os eventos já vistos não viravam cartão de novo e a fila
    ficava parada. Encerra os alertas e tira da fila os cartões sem decisão da rodada anterior;
    as decisões já tomadas ficam registradas (decisoes.csv usa a última de cada id_evento)."""
    feito = db.nova_rodada(agora_utc, menos(agora_utc, 60))
    with _lock_auditoria:
        _contador_auditoria.clear()
    log.warning("relógio voltou para %s: nova rodada (%s)", agora_utc, feito)
    return feito


# ---------------------------------------------------------------- decisões do operador

def aplicar_decisao(cartao: dict, acao: str, texto_final: Optional[str], operador: str) -> Optional[dict]:
    """Efeitos de POST /decisao sobre o alerta. Devolve o alerta afetado (ou None)."""
    lista = cartao["lista"]
    texto_op = (texto_final or "").strip()
    agora = db.agora_utc()

    if lista == "subiram":
        publicar_texto = None
        if acao == "aceitar" and cartao["recomendacao"] != "nao_avisar":
            publicar_texto = texto_op or cartao["texto_sugerido"]
        elif acao == "ajustar":
            publicar_texto = texto_op or cartao["texto_sugerido"]
        elif acao == "rejeitar" and cartao["recomendacao"] == "nao_avisar" and texto_op:
            publicar_texto = texto_op  # operador discordou do silêncio e escreveu o aviso (ev-0003)
        if not publicar_texto:
            return None
        existente = db.alerta_ativo_do_evento(cartao["id_evento"])
        if existente:
            db.atualizar_alerta(existente["id"], texto=publicar_texto[:LIMITE_TEXTO], selo="confirmado")
            return db.get_alerta(existente["id"])
        evento = db.get_evento(cartao["id_evento"]) or {"id_evento": cartao["id_evento"], "tipo": cartao["tipo"],
                                                         "servico": cartao["servico"]}
        triagem = db.get_triagem(cartao["id_evento"]) or {}
        triagem = {**triagem, "simulado": bool(cartao["simulado"])}
        aid = _publicar_alerta(evento, publicar_texto, "confirmado", triagem, cartao.get("modo"),
                               f"decisão do operador ({operador}: {acao})", agora)
        return db.get_alerta(aid)

    if lista == "revisar":
        aid = cartao.get("id_alerta") or (db.alerta_ativo_do_evento(cartao["id_evento"]) or {}).get("id")
        if not aid:
            # revisão de um "não avisar" do supervisionado: corrigir com texto publica o aviso
            if acao == "corrigir" and texto_op:
                evento = db.get_evento(cartao["id_evento"]) or {"id_evento": cartao["id_evento"],
                                                                 "tipo": cartao["tipo"], "servico": cartao["servico"]}
                triagem = {**(db.get_triagem(cartao["id_evento"]) or {}), "simulado": bool(cartao["simulado"])}
                aid = _publicar_alerta(evento, texto_op, "confirmado", triagem, cartao.get("modo"),
                                       f"decisão do operador ({operador}: corrigir)", agora)
                return db.get_alerta(aid)
            return None
        if acao == "retirar":
            db.atualizar_alerta(aid, status="retirado")
        elif acao == "corrigir":
            db.atualizar_alerta(aid, texto=(texto_op or cartao["texto_sugerido"])[:LIMITE_TEXTO], selo="confirmado")
        elif acao == "manter":
            db.atualizar_alerta(aid, selo="confirmado")
        return db.get_alerta(aid)

    if lista == "criticos":
        db.registrar_acao({
            "id_cartao": cartao["id"], "id_evento": cartao["id_evento"], "tipo": cartao["tipo"],
            "servico": cartao["servico"], "acao": acao, "operador": operador,
            "texto_final": texto_final, "solucao_proposta": cartao.get("solucao_proposta"),
            "decidido_em": agora,
        })
    return None
