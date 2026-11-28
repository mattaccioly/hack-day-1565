"""Frente 2 — Triagem e Secretaria.

Ponte do laço (contrato): ``triagem.processar(eventos, agora_utc)``, chamada a cada minuto pela
frente 1. Para cada evento: grava; se é uma situação nova → agente de triagem (2.2) → modo do tipo →
regra de autonomia (modos.decidir_destino) → ciclo.publicar; se a situação já existe →
ciclo.atualizar. No fim do minuto: ciclo.encerrar e modos.reduzir_autonomia.
"""
from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from . import ciclo, criticos, db, modos

log = logging.getLogger("triagem")

__all__ = ["processar"]

PARALELO = int(os.environ.get("TRIAGEM_PARALELO", "4"))
# Teto de situações novas triadas por minuto. Protege o prazo do laço e o gasto com o modelo se a
# fonte for a rede inteira (caso principal: centenas de eventos por minuto). O que passa do teto
# não abre situação: volta como candidato no minuto seguinte, se ainda estiver acontecendo.
MAX_NOVOS = int(os.environ.get("TRIAGEM_MAX_NOVOS", "24"))
# Ao vivo o laço roda o dia todo sobre a rede inteira (centenas de eventos por minuto): teto menor,
# os de maior confiança primeiro. Cada situação triada é uma chamada ao modelo.
MAX_NOVOS_AO_VIVO = int(os.environ.get("TRIAGEM_MAX_NOVOS_AO_VIVO", "6"))


def _triar(evento: dict, agora_utc: str) -> dict:
    try:
        from .agente import triar
    except Exception as exc:  # agente indisponível: triagem de reserva, nada sai sozinho
        log.exception("agente de triagem indisponível")
        conf = float(evento.get("confianca") or 0)
        return {
            "id_evento": str(evento["id_evento"]), "avaliado_em": agora_utc, "modelo_triagem": "sem-triagem",
            "confianca_triagem": conf, "recomendacao": "avisar", "texto_sugerido": evento.get("descricao") or "",
            "justificativa": f"sem triagem: agente indisponível ({type(exc).__name__})", "agrupa": [],
            "prioridade": conf, "ferramentas_usadas": [], "nivel_comunicacao": "generico", "classe": "rotina",
            "qualidade_ok": False, "ferramentas_ok": False, "seguranca": False,
            "simulado": bool(evento.get("simulado")), "sem_triagem": True,
        }
    return triar(evento, agora_utc)


def _triar_seguro(evento: dict, agora_utc: str, lote: list[dict] | None = None):
    try:
        tri = _triar(evento, agora_utc)
    except Exception:
        log.exception("triagem falhou para %s", evento.get("id_evento"))
        return evento, None
    try:  # 2.5: o sinal crítico promove a triagem a "critico" com a solução pronta
        tri = criticos.avaliar(evento, tri, lote or [], agora_utc)
    except Exception:
        log.exception("avaliação de caso crítico falhou para %s", evento.get("id_evento"))
    return evento, tri


_ultimo_agora: str | None = None  # último minuto do relógio que passou por processar()
_ultima_fonte: str | None = None  # fonte do relógio nesse minuto


def processar(eventos: list[dict], agora_utc: str) -> None:
    global _ultimo_agora, _ultima_fonte
    t0 = time.perf_counter()
    # 0. o relógio voltou (replay recomeçado) ou trocou de fonte (outro cenário): nova rodada
    try:
        fonte = criticos._fonte_do_relogio()
        anterior = _ultimo_agora or db.ultimo_recebido()
        voltou = bool(anterior and agora_utc < anterior)
        trocou = bool(fonte and _ultima_fonte and fonte != _ultima_fonte)
        if voltou or trocou:
            ciclo.nova_rodada(agora_utc)
        _ultima_fonte = fonte or _ultima_fonte
    except Exception:
        log.exception("falha ao abrir nova rodada em %s", agora_utc)
    _ultimo_agora = agora_utc
    db.definir_agora(agora_utc)
    db.definir_inicio_ciclo(time.time())  # cartões deste minuto guardam o tempo real da triagem

    # 1. separa situações novas das que já estão acontecendo
    candidatos: list[tuple[str, dict]] = []
    chaves_do_lote: set[str] = set()
    for ev in eventos or []:
        try:
            if not ev.get("id_evento"):
                continue
            ev = {**ev, "id_evento": str(ev["id_evento"]), "servico": str(ev.get("servico") or "")}
            id_novo = db.salvar_evento(ev)
            chave = ciclo.chave_situacao(ev)
            viva = ciclo.situacao_viva(ev, agora_utc)
            if viva:
                ciclo.atualizar(ev, viva, agora_utc)
                continue
            if not id_novo or chave in chaves_do_lote:
                continue
            chaves_do_lote.add(chave)
            candidatos.append((chave, ev))
        except Exception:  # o laço da frente 1 nunca pode cair por causa da triagem
            log.exception("falha ao registrar evento %s", ev.get("id_evento"))

    # os de maior confiança do detector primeiro; o que passa do teto fica para o próximo minuto
    candidatos.sort(key=lambda c: -float(c[1].get("confianca") or 0))
    teto = MAX_NOVOS_AO_VIVO if _ultima_fonte == "ao_vivo" else MAX_NOVOS
    if len(candidatos) > teto:
        log.warning("%d situações novas em %s: triando as %d de maior confiança, o resto fica para o "
                    "próximo minuto", len(candidatos), agora_utc, teto)
    novos: list[dict] = []
    for chave, ev in candidatos[:max(1, teto)]:
        try:
            ciclo.abrir_situacao(ev, agora_utc)
            novos.append(ev)
        except Exception:
            log.exception("falha ao abrir situação de %s", ev.get("id_evento"))

    # 2. triagens das situações novas em paralelo
    resultados = []
    if novos:
        with ThreadPoolExecutor(max_workers=max(1, PARALELO)) as pool:
            resultados = list(pool.map(lambda e: _triar_seguro(e, agora_utc, eventos), novos))

    # 3. regra de autonomia e destino, os mais prioritários primeiro (eles agrupam os outros)
    resultados = [(e, t) for e, t in resultados if t]
    resultados.sort(key=lambda r: -(r[1].get("prioridade") or 0))
    agrupados: dict[str, str | None] = {}  # id_evento agrupado → alerta do evento que agrupou
    triagens_ciclo = []
    for ev, tri in resultados:
        try:
            tipo = ev.get("tipo")
            if ev["id_evento"] in agrupados:
                sit = db.situacao_do_evento(ev["id_evento"])
                if sit:
                    db.salvar_situacao(sit["chave"], destino="agrupado", id_alerta=agrupados[ev["id_evento"]])
                continue
            modo = db.get_modo(tipo)["modo"]
            destino, motivo = modos.decidir_destino(tri, modo)
            tri = {**tri, "tipo": tipo, "modo": modo, "destino": destino, "motivo_destino": motivo}
            db.salvar_triagem(tri)
            triagens_ciclo.append(tri)
            out = ciclo.publicar(tri, destino, evento=ev, modo=modo, motivo=motivo, agora_utc=agora_utc)
            for outro in tri.get("agrupa") or []:
                if str(outro) != ev["id_evento"]:
                    agrupados[str(outro)] = out.get("id_alerta")
            log.info("%s %s (%s) → %s: %s", ev["id_evento"], tipo, modo, destino, motivo)
        except Exception:
            log.exception("falha ao decidir destino de %s", ev.get("id_evento"))

    # 4. fim do minuto: encerra o que sumiu e revê a autonomia
    try:
        ciclo.encerrar(agora_utc)
    except Exception:
        log.exception("falha ao encerrar alertas")
    for tipo in db.TIPOS:
        try:
            modos.reduzir_autonomia(tipo, agora_utc, triagens_ciclo)
        except Exception:
            log.exception("falha ao rever modo de %s", tipo)
    db.definir_inicio_ciclo(None)
    log.info("processar %s: %d eventos, %d novos, %.1f s", agora_utc, len(eventos or []), len(novos),
             time.perf_counter() - t0)
