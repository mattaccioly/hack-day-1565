"""Casos críticos com solução proposta e casos parecidos (tarefa 2.5).

Sinal implementado: "veículo parado com lentidão no sentido" =
  evento de atraso por retenção (regra-retencao-v1: parado ≥ 3,5 min no meio do trajeto)
  + na mesma linha e sentido, índice de lentidão ≥ 1,65 no estado da linha
    (ou um atraso de corredor, regra-engarrafamento-v1, no mesmo minuto).

Com o sinal, a classe vira "critico" mesmo que o modelo tenha dito rotina: o código manda e o modelo
não rebaixa um crítico. O cartão vai para a lista "criticos" em qualquer modo, com solucao_proposta e
casos_parecidos. O operador decide enviar | nao_enviar | outra; a decisão vai para a tabela `acoes`
(acoes.csv), nunca para decisoes.csv. O sistema registra; NÃO despacha nada.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from . import ciclo, db
from .solucoes_padrao import VEICULO_PARADO_COM_LENTIDAO, solucao

log = logging.getLogger("triagem.criticos")

INDICE_MIN = 1.65            # mesmo limiar do detector de corredor (monitor_rt/analisador.py)
PARADO_MIN_S = 210.0         # mesmo limiar do detector de retenção
MAX_CASOS = 5
MIN_CASOS_MESMA_LINHA = 3    # com menos que isso, completa com casos de outras linhas
LIMITE_TEXTO = ciclo.LIMITE_TEXTO

_RE_DESTINO = re.compile(r"linha \S+ \(([^)]*)\)")
_RE_RITMO = re.compile(r"ritmo mediano (\d+(?:[.,]\d+)?)x")
_RE_PARADO = re.compile(r"parado há (\d+(?:[.,]\d+)?) min(?: próximo a (.+?))?\.?$")

_specs = None


def _fmt(x: float, casas: int = 2) -> str:
    return f"{x:.{casas}f}".replace(".", ",")


def _destino(ev: dict) -> str:
    m = _RE_DESTINO.search(ev.get("descricao") or "")
    return m.group(1) if m else ""


def eh_retencao(ev: dict) -> bool:
    return (
        ev.get("tipo") == "atraso"
        and bool(ev.get("id_veiculo"))
        and (ev.get("modelo_detector") == "regra-retencao-v1" or "parado há" in (ev.get("descricao") or ""))
    )


def _corredor_no_lote(ev: dict, lote: list[dict]) -> Optional[dict]:
    """Atraso de corredor da mesma linha (e do mesmo sentido, quando dá para saber) no mesmo minuto."""
    destino = _destino(ev)
    for e in lote or []:
        if e.get("modelo_detector") != "regra-engarrafamento-v1":
            continue
        if str(e.get("servico")) != str(ev.get("servico")):
            continue
        if destino and _destino(e) and _destino(e) != destino:
            continue
        return e
    return None


def _fonte_do_relogio() -> Optional[str]:
    """Fonte ativa do /relogio (o evento veio dela). Sem relógio, cai em TRIAGEM_FONTE."""
    try:
        from monitor_rt.api import get_relogio  # import tardio: evita import circular
        return get_relogio().fonte or None
    except Exception:
        return None


def _estado_da_linha(ev: dict, agora_utc: str) -> tuple[Optional[dict], Optional[dict]]:
    """Chama analisar_linha_tempo_real (registrada como ferramenta do evento). Devolve (bruto, uso)."""
    global _specs
    try:
        from . import ferramentas
        if _specs is None:
            _specs = ferramentas.carregar_ferramentas()[1]
        r = ferramentas.executar("analisar_linha_tempo_real", {"servico": str(ev.get("servico"))},
                                 id_evento=str(ev["id_evento"]), agora_utc=agora_utc, fonte=_fonte_do_relogio(),
                                 specs=_specs)
        uso = {"nome": r["nome"], "entrada": r["entrada"], "resumo": r["resumo"]}
        return (r["bruto"] if r["ok"] else None), uso
    except Exception:
        log.exception("estado da linha falhou para %s", ev.get("id_evento"))
        return None, None


def _sentido_do_veiculo(estado: Optional[dict], id_veiculo: str) -> tuple[Optional[dict], Optional[dict]]:
    for s in (estado or {}).get("sentidos") or []:
        for v in s.get("veiculos") or []:
            if str(v.get("id_veiculo")) == str(id_veiculo):
                return s, v
    return None, None


# ---------------------------------------------------------------- casos parecidos

def _desfecho(id_evento: str) -> str:
    sit = db.situacao_do_evento(id_evento)
    if not sit or not sit.get("primeiro_em") or not sit.get("visto_em"):
        return "sem registro de normalização"
    dur = (ciclo._ts(sit["visto_em"]) - ciclo._ts(sit["primeiro_em"])).total_seconds() / 60
    return f"situação durou cerca de {max(1, round(dur + 2))} min até normalizar"  # +2: some depois de 2 min sem ser vista


def casos_parecidos(sinal: str, servico: str, excluir_evento: Optional[str] = None) -> list[dict]:
    """Ações anteriores do mesmo sinal: primeiro da mesma linha; se houver poucas, de qualquer linha."""
    todas = [a for a in reversed(db.listar_acoes()) if a.get("sinal") == sinal
             and str(a.get("id_evento")) != str(excluir_evento or "")]
    mesma = [a for a in todas if str(a.get("servico")) == str(servico)]
    escolhidas = mesma[:MAX_CASOS]
    if len(escolhidas) < MIN_CASOS_MESMA_LINHA:
        escolhidas += [a for a in todas if a not in mesma][: MAX_CASOS - len(escolhidas)]
    return [{
        "id_evento": a.get("id_evento"),
        "servico": a.get("servico"),
        "mesma_linha": str(a.get("servico")) == str(servico),
        "situacao": a.get("situacao"),
        "envio_proposto": a.get("envio_proposto"),
        "decisao": a.get("acao"),
        "operador": a.get("operador"),
        "decidido_em": a.get("decidido_em"),
        "texto_final": a.get("texto_final"),
        "desfecho": _desfecho(str(a.get("id_evento"))),
    } for a in escolhidas]


# ---------------------------------------------------------------- detecção + solução

def montar_solucao(ev: dict, *, destino: str, indice: Optional[float], n_veiculos: Optional[int],
                   veiculo: Optional[dict], parecidos: list[dict], corredor: Optional[dict]) -> dict:
    padrao = solucao(VEICULO_PARADO_COM_LENTIDAO)
    m = _RE_PARADO.search(ev.get("descricao") or "")
    parado_min = (veiculo or {}).get("tempo_parado_s")
    parado_min = round(parado_min / 60, 1) if parado_min else (float(m.group(1).replace(",", ".")) if m else None)
    ponto = ((veiculo or {}).get("ultimo_ponto") or {})
    stop_id = ponto.get("stop_id") or ev.get("stop_id") or ""
    stop_name = ponto.get("stop_name") or (m.group(2) if m and m.group(2) else "") or "trecho intermediário"
    lat, lon = (veiculo or {}).get("lat"), (veiculo or {}).get("lon")

    partes = [f"Veículo {ev.get('id_veiculo')} da linha {ev.get('servico')}"
              + (f" ({destino})" if destino else "")
              + (f" parado há {_fmt(parado_min, 1)} min" if parado_min else " parado")
              + f" perto de {stop_name}"]
    if indice is not None:
        partes.append(f"o sentido está {_fmt(indice)}x mais lento que o típico"
                      + (f" ({n_veiculos} veículos)" if n_veiculos else "")
                      + f", acima do limiar {_fmt(INDICE_MIN)}")
    elif corredor:
        partes.append("o detector de corredor marcou retenção no mesmo minuto")
    situacao = "; ".join(partes) + ". Leitura provável: " + padrao["leitura"].lower() + "."
    if parecidos:
        enviou = sum(1 for c in parecidos if c["decisao"] == "enviar")
        situacao += f" Em {len(parecidos)} caso(s) parecido(s), o operador enviou em {enviou}."

    envio = padrao["envio"]
    if parecidos and parecidos[0]["decisao"] == "outra" and parecidos[0].get("texto_final"):
        envio = f"{envio} (no último caso parecido o operador fez: {parecidos[0]['texto_final'][:80]})"

    alerta = padrao["alerta_publico"].format(servico=ev.get("servico"), destino=destino or "—", ponto=stop_name)
    if ev.get("simulado"):
        alerta = "SIMULADO: " + alerta
    return {
        "sinal": VEICULO_PARADO_COM_LENTIDAO,
        "situacao": situacao,
        "envio": envio,
        "local": {"stop_id": stop_id, "stop_name": stop_name, "lat": lat, "lon": lon,
                  "trecho": f"{stop_name}, sentido {destino}" if destino else stop_name},
        "alerta_publico": alerta[:LIMITE_TEXTO],
        "origem": "casos_parecidos" if parecidos else "tabela_padrao",
        "evidencia": {"indice_lentidao": indice, "tempo_parado_min": parado_min, "veiculos_no_sentido": n_veiculos,
                      "evento_corredor": (corredor or {}).get("id_evento")},
        "sem_casos_anteriores": not parecidos,
    }


def avaliar(ev: dict, triagem: dict, lote: list[dict], agora_utc: str) -> dict:
    """Se o evento tem o sinal crítico, devolve a triagem promovida a crítico com a solução pronta.
    Senão devolve a triagem como veio."""
    if not eh_retencao(ev):
        return triagem
    corredor = _corredor_no_lote(ev, lote)
    if ev.get("estado_simulado"):  # gatilho de demo: estado injetado e rotulado (ver injetar_demo)
        estado, uso = ev["estado_simulado"], {"nome": "analisar_linha_tempo_real", "entrada": {"servico": ev["servico"]},
                                              "resumo": "SIMULADO: estado injetado pelo gatilho de demo"}
    else:
        estado, uso = _estado_da_linha(ev, agora_utc)
    sentido, veiculo = _sentido_do_veiculo(estado, ev.get("id_veiculo"))
    indice = (sentido or {}).get("indice_transito")
    if indice is None and corredor:
        m = _RE_RITMO.search(corredor.get("evidencia") or "")
        indice = float(m.group(1).replace(",", ".")) if m else None
    if not ((indice is not None and indice >= INDICE_MIN) or corredor):
        return triagem  # parado sem lentidão no sentido: segue como rotina

    destino = (sentido or {}).get("destino") or _destino(ev)
    parecidos = casos_parecidos(VEICULO_PARADO_COM_LENTIDAO, str(ev.get("servico")), excluir_evento=ev["id_evento"])
    sol = montar_solucao(ev, destino=destino, indice=indice, n_veiculos=(sentido or {}).get("veiculos_ativos"),
                         veiculo=veiculo, parecidos=parecidos, corredor=corredor)
    ferr = list(triagem.get("ferramentas_usadas") or [])
    if uso:
        ferr.append(uso)
    agrupa = list(triagem.get("agrupa") or [])
    if corredor and corredor["id_evento"] not in agrupa:
        agrupa.append(corredor["id_evento"])  # o atraso do corredor vira parte deste caso
    log.warning("caso crítico %s: %s", ev["id_evento"], sol["situacao"])
    return {
        **triagem,
        "classe": "critico",
        "recomendacao": "avisar",
        "texto_sugerido": sol["alerta_publico"],
        "justificativa": ("Sinal crítico \"veículo parado com lentidão no sentido\" detectado pela regra "
                          "(o modelo não rebaixa um crítico). " + (triagem.get("justificativa") or ""))[:600],
        "solucao_proposta": sol,
        "casos_parecidos": parecidos,
        "ferramentas_usadas": ferr,
        "agrupa": agrupa,
        "prioridade": max(1.0, float(triagem.get("prioridade") or 0)),
    }


# ---------------------------------------------------------------- decisão do operador

def aplicar_decisao(cartao: dict, acao: str, texto_final: Optional[str], operador: str) -> Optional[dict]:
    """enviar | nao_enviar | outra num cartão crítico. Registra em `acoes`; enviar publica o alerta
    público com selo "confirmado". Nada é despachado."""
    sol = cartao.get("solucao_proposta") or {}
    agora = db.agora_utc()
    alerta = None
    if acao == "enviar":
        texto = (texto_final or "").strip() or sol.get("alerta_publico") or cartao.get("texto_sugerido") or ""
        local = sol.get("local") or {}
        evento = db.get_evento(cartao["id_evento"]) or {"id_evento": cartao["id_evento"], "tipo": cartao["tipo"],
                                                         "servico": cartao["servico"]}
        if local.get("stop_id") and not evento.get("stop_id"):
            evento = {**evento, "stop_id": local["stop_id"]}
        triagem = {**(db.get_triagem(cartao["id_evento"]) or {}), "simulado": bool(cartao.get("simulado")),
                   "nivel_comunicacao": "ativo"}
        aid = ciclo._publicar_alerta(evento, texto, "confirmado", triagem, cartao.get("modo"),
                                     f"caso crítico: {operador} decidiu enviar", agora)
        alerta = db.get_alerta(aid)
    db.registrar_acao({
        "id_cartao": cartao["id"], "id_evento": cartao["id_evento"], "tipo": cartao["tipo"],
        "servico": cartao["servico"], "sinal": sol.get("sinal"), "situacao": sol.get("situacao"),
        "envio_proposto": sol.get("envio"), "local": sol.get("local"), "alerta_publico": sol.get("alerta_publico"),
        "origem": sol.get("origem"), "n_casos_parecidos": len(cartao.get("casos_parecidos") or []),
        "acao": acao, "operador": operador, "decidido_em": agora, "texto_final": texto_final,
        "id_alerta": (alerta or {}).get("id"), "simulado": bool(cartao.get("simulado")),
    })
    return alerta


# ---------------------------------------------------------------- gatilho de demo (SIMULADO)

def injetar_demo(agora_utc: Optional[str] = None, servico: str = "371") -> dict:
    """Injeta um caso do sinal com simulado: true (cartão e alerta saem rotulados SIMULADO).
    Só para a demo quando o replay não tem o sinal; nunca apresentar como ao vivo."""
    from . import processar
    agora = agora_utc or db.agora_utc()
    seq = len(db.listar_acoes()) + len(db.listar_fila().get("criticos", [])) + 1
    vid = f"SIM-{seq:03d}"
    destino = "Central do Brasil"
    ev = {
        "id_evento": f"ev-sim-critico-{seq:03d}", "detectado_em": agora, "tipo": "atraso", "servico": servico,
        "id_veiculo": vid, "stop_id": "", "modelo_detector": "regra-retencao-v1", "confianca": 0.85, "simulado": True,
        "descricao": f"SIMULADO: Veículo {vid} da linha {servico} ({destino}) parado há 6.5 min próximo a ponto do trajeto.",
        "evidencia": "SIMULADO: gatilho de demo (triagem/criticos.injetar_demo), não é dado real",
        "estado_simulado": {"sentidos": [{"destino": destino, "indice_transito": 1.9, "veiculos_ativos": 6,
                                          "veiculos": [{"id_veiculo": vid, "tempo_parado_s": 390, "lat": None,
                                                        "lon": None, "ultimo_ponto": {}}]}]},
    }
    processar([ev], agora)
    return db.cartao_do_evento(ev["id_evento"]) or {}
