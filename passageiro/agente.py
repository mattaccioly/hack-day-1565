"""Agente do passageiro (frente 3, tarefa 3.3).

Recebe a rotina do passageiro (linha, ponto de embarque, destino, caminhada e folga) e decide:
avisar ou calar, a hora de sair de casa, a chance de pegar o ônibus e, se a linha estiver com
problema, uma alternativa que chega ao mesmo destino.

Como funciona:
1. O código consulta as ferramentas do catálogo do passageiro (previsão no ponto e alertas
   publicados) e monta uma decisão de base com regra simples.
2. Um modelo de linguagem recebe essa base e pode chamar mais ferramentas (alternativas com
   destino, previsão no ponto da alternativa, alertas). Ele decide se avisa e escreve o texto.
3. Se o modelo não responder em tempo (ou não houver chave), vale a decisão de base, com o
   motivo dizendo isso. Nada é inventado: todo número vem de uma ferramenta.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

log = logging.getLogger("passageiro")

FUSO_RIO = timezone(timedelta(hours=-3))


def _carregar_env() -> None:
    caminho = os.path.join(os.path.dirname(__file__), "..", ".env")
    if not os.path.exists(caminho):
        return
    for linha in open(caminho, encoding="utf-8"):
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_carregar_env()


def _config() -> dict[str, Any]:
    return {
        "modelo": os.environ.get("PASSAGEIRO_MODELO", os.environ.get("TRIAGEM_MODELO", "claude-haiku-5-5")),
        "timeout_s": float(os.environ.get("PASSAGEIRO_TIMEOUT_S", "8")),
        "max_rodadas": int(os.environ.get("PASSAGEIRO_MAX_RODADAS", "3")),
    }


# ------------------------------------------------------------------ ferramentas (chamadas no mesmo processo)

def _api():
    from monitor_rt import api  # import tardio: o api.py inclui este roteador ao carregar

    return api


def ferramenta_prever_chegadas(
    stop_id: str,
    servico: Optional[str] = None,
    hora_simulada: Optional[str] = None,
) -> dict[str, Any]:
    api = _api()
    try:
        r = api.chegadas_no_ponto(stop_id, servico=servico, fonte=None, hora_simulada=hora_simulada, janela_min=10)
    except Exception as e:  # HTTPException do GTFS (ponto ou linha inexistente)
        return {"erro": getattr(e, "detail", str(e)), "proximas_chegadas": []}
    chegadas = [
        {k: c.get(k) for k in ("servico", "destino", "eta_min", "margem_min", "chegada_prevista_utc", "status_transito", "id_veiculo")}
        for c in r.get("proximas_chegadas", [])
        if servico is None or c.get("servico") == servico
    ]
    return {
        "stop_id": r.get("stop_id"),
        "stop_name": r.get("stop_name"),
        "referencia_utc": r.get("referencia_utc"),
        "fonte": r.get("fonte"),
        "proximas_chegadas": chegadas[:6],
    }


def ferramenta_alternativas(
    servico: str,
    stop_id: str,
    stop_id_destino: Optional[str] = None,
    hora_simulada: Optional[str] = None,
) -> dict[str, Any]:
    api = _api()
    try:
        r = api.alternativas_linha(
            servico, stop_id=stop_id, lat=None, lon=None, raio_m=400.0, limite=6,
            stop_id_destino=stop_id_destino, destino_lat=None, destino_lon=None, raio_destino_m=400.0,
        )
    except Exception as e:
        return {"erro": getattr(e, "detail", str(e)), "alternativas": []}
    alts = [
        {k: a.get(k) for k in ("servico", "modo", "nome_linha", "stop_id_embarque", "stop_name_embarque",
                                "caminhada_min", "stop_name_desembarque", "confere_destino")}
        for a in r.get("alternativas", [])
    ]
    # A chegada de cada alternativa no ponto de embarque dela já vem junto (mesma previsão de
    # prever_chegadas_no_ponto), para o modelo não gastar uma ida por linha. None = sem GPS agora.
    for a in alts:
        a["eta_min"], a["margem_min"] = None, None
        if not a.get("stop_id_embarque") or not a.get("servico"):
            continue
        prox = ferramenta_prever_chegadas(a["stop_id_embarque"], a["servico"], hora_simulada=hora_simulada)
        if prox.get("proximas_chegadas"):
            a["eta_min"] = prox["proximas_chegadas"][0].get("eta_min")
            a["margem_min"] = prox["proximas_chegadas"][0].get("margem_min")
    return {"confere_destino": r.get("confere_destino"), "aviso": r.get("aviso"), "alternativas": alts}


def ferramenta_avisos(servico: Optional[str] = None, stop_id: Optional[str] = None) -> list[dict]:
    try:
        from triagem import db  # frente 2; ausente até o merge da triagem
    except Exception:
        return []
    try:
        avisos = db.listar_alertas(servico=servico or None, stop_id=stop_id or None)
    except Exception:
        log.exception("falha ao ler /avisos")
        return []
    return [
        {k: a.get(k) for k in ("id", "tipo", "servico", "texto", "selo", "simulado", "proximo_onibus_min", "publicado_em")}
        for a in avisos
    ]


FERRAMENTAS_LLM = [
    {
        "name": "prever_chegadas_no_ponto",
        "description": "Próximos veículos chegando num ponto (stop_id), com ETA em minutos e margem de incerteza.",
        "input_schema": {
            "type": "object",
            "properties": {"stop_id": {"type": "string"}, "servico": {"type": "string"}},
            "required": ["stop_id"],
        },
    },
    {
        "name": "buscar_linhas_alternativas",
        "description": "Linhas alternativas a poucos minutos de caminhada que chegam ao destino no sentido certo. Sempre informe stop_id_destino. Cada alternativa já vem com eta_min e margem_min da próxima chegada no ponto de embarque dela (null = nenhum veículo com GPS agora).",
        "input_schema": {
            "type": "object",
            "properties": {
                "servico": {"type": "string"},
                "stop_id": {"type": "string", "description": "Ponto de embarque"},
                "stop_id_destino": {"type": "string"},
            },
            "required": ["servico", "stop_id", "stop_id_destino"],
        },
    },
    {
        "name": "consultar_avisos",
        "description": "Alertas publicados pela Secretaria para a linha ou o ponto.",
        "input_schema": {
            "type": "object",
            "properties": {"servico": {"type": "string"}, "stop_id": {"type": "string"}},
        },
    },
]


def _executar(nome: str, entrada: dict, hora_simulada: Optional[str] = None) -> Any:
    if nome == "prever_chegadas_no_ponto":
        return ferramenta_prever_chegadas(entrada["stop_id"], entrada.get("servico"), hora_simulada=hora_simulada)
    if nome == "buscar_linhas_alternativas":
        return ferramenta_alternativas(entrada["servico"], entrada["stop_id"], entrada.get("stop_id_destino"),
                                       hora_simulada=hora_simulada)
    if nome == "consultar_avisos":
        return ferramenta_avisos(entrada.get("servico"), entrada.get("stop_id"))
    return {"erro": f"ferramenta desconhecida: {nome}"}


def _resumo(nome: str, saida: Any) -> str:
    if nome == "prever_chegadas_no_ponto":
        ch = saida.get("proximas_chegadas", [])
        if not ch:
            return "nenhum veículo previsto"
        return f"{len(ch)} previstos, o primeiro em {ch[0]['eta_min']} min (±{ch[0]['margem_min']})"
    if nome == "buscar_linhas_alternativas":
        alts = saida.get("alternativas", [])
        com_gps = sum(1 for a in alts if a.get("eta_min") is not None)
        return (f"{len(alts)} alternativas, destino conferido: {'sim' if saida.get('confere_destino') else 'não'}, "
                f"{com_gps} com veículo a caminho")
    if nome == "consultar_avisos":
        return f"{len(saida)} alertas ativos"
    return ""


# ------------------------------------------------------------------ regra de base

def _parse_utc(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _hora_rio(dt: datetime) -> str:
    return dt.astimezone(FUSO_RIO).strftime("%H:%M")


def _chance(folga_real_min: float, margem_min: float) -> float:
    """Chance de chegar antes do ônibus, dada a folga entre chegar ao ponto e a chegada prevista."""
    if margem_min <= 0:
        margem_min = 1.0
    z = folga_real_min / (2.0 * margem_min)
    return round(max(0.1, min(0.95, 0.5 + 0.45 * z)), 2)


def decisao_base(rotina: dict, agora: datetime, chegadas: list[dict], avisos: list[dict]) -> dict[str, Any]:
    servico = str(rotina["servico"])
    caminhada = float(rotina.get("caminhada_min") or 0)
    folga = float(rotina.get("folga_min") or 0)
    alvo = None
    for c in chegadas:
        if c.get("servico") != servico or c.get("eta_min") is None:
            continue
        margem = float(c.get("margem_min") or 1.0)
        sair_em = float(c["eta_min"]) - margem - caminhada - folga
        if sair_em >= 0:
            alvo = (c, sair_em, margem)
            break

    aviso = avisos[0] if avisos else None
    if alvo is None:
        texto = f"Nenhum {servico} que dê para pegar agora no seu ponto."
        if aviso:
            texto = aviso["texto"]
        return {
            "avisar": True, "hora_de_sair": None, "texto": texto, "chance_de_pegar": 0.0,
            "sair_em_min": None, "onibus": None, "aviso": aviso,
            "motivo": "regra: nenhum ônibus previsto que dê tempo de pegar",
        }

    c, sair_em, margem = alvo
    hora_sair = agora + timedelta(minutes=sair_em)
    chance = _chance(float(c["eta_min"]) - caminhada - (sair_em), margem)
    avisar = bool(aviso) or sair_em <= 5
    texto = (
        f"Saia às {_hora_rio(hora_sair)} (em {round(sair_em)} min) para pegar o {servico} "
        f"que chega em {round(float(c['eta_min']))} min."
    )
    if aviso:
        texto = f"{aviso['texto']} {texto}"
    return {
        "avisar": avisar,
        "hora_de_sair": hora_sair.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "texto": texto,
        "chance_de_pegar": chance,
        "sair_em_min": round(sair_em, 1),
        "onibus": c,
        "aviso": aviso,
        "motivo": "regra: primeiro ônibus que dá tempo, com a margem de incerteza da previsão"
                  + ("; há alerta publicado na linha" if aviso else ""),
    }


# ------------------------------------------------------------------ agente

PROMPT_SISTEMA = """Você é o agente do passageiro do app Já Chego (ônibus, BRT e VLT do Rio).
Recebe a rotina de uma pessoa e uma decisão de base calculada pelo código. Decida:
- avisar (true) ou calar (false). Cale quando está tudo normal e ainda falta tempo para sair.
- se a linha tem alerta publicado ou o próximo ônibus está longe (mais de 15 min), procure uma
  alternativa com buscar_linhas_alternativas (sempre com stop_id_destino). A resposta já traz a
  próxima chegada de cada alternativa (eta_min); só use prever_chegadas_no_ponto se precisar de
  outro ponto. Alternativa com eta_min null não tem veículo a caminho: não a recomende.
Regras: use só números que vieram das ferramentas ou da decisão de base. Os minutos escritos dentro
de um alerta valem para o ponto do alerta, não para o ponto da rotina: para o ponto da rotina use a
decisão de base (sair_em_min e onibus.eta_min). Nunca prometa alternativa sem destino conferido.
Texto curto (até 200 caracteres), em português, direto, sem emoji. No texto e no motivo, fale como
para o passageiro: sem nome de campo nem de ferramenta ("sem veículo a caminho", não "eta_min null").
Você tem poucas idas às ferramentas: uma ou duas bastam. Depois responda.
Responda no fim SÓ com JSON:
{"avisar": bool, "texto": str, "alternativa": null | {"servico": str, "stop_id_embarque": str,
 "stop_name_embarque": str, "caminhada_min": number, "eta_min": number, "stop_name_desembarque": str},
 "motivo": str}"""


AVISO_FINAL = (
    "Você não pode mais chamar ferramentas. Responda agora SÓ com o objeto JSON final, "
    "sem texto em volta, usando o que já tem."
)


def _com_aviso_final(msgs: list[dict]) -> list[dict]:
    """Cópia das mensagens com o aviso de resposta final no fim da última mensagem do usuário."""
    ult = msgs[-1]
    if isinstance(ult["content"], str):
        conteudo: Any = ult["content"] + "\n\n" + AVISO_FINAL
    else:
        conteudo = list(ult["content"]) + [{"type": "text", "text": AVISO_FINAL}]
    return msgs[:-1] + [{"role": ult["role"], "content": conteudo}]


def _extrair_json(texto: str) -> dict:
    ini = texto.find("{")
    if ini < 0:
        raise ValueError("resposta sem JSON")
    # raw_decode lê o primeiro objeto e ignora texto depois dele (ex.: "{...} Espero ter ajudado {")
    texto = texto[ini:].replace("```json", "").replace("```", "")
    saida, _ = json.JSONDecoder().raw_decode(texto)
    if not isinstance(saida, dict):
        raise ValueError("resposta não é um objeto JSON")
    return saida


def _agente_llm(
    rotina: dict,
    base: dict,
    chamadas: list[dict],
    prazo: float,
    hora_simulada: Optional[str] = None,
) -> Optional[dict]:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    cfg = _config()
    cliente = anthropic.Anthropic(max_retries=0)  # o prazo de 8 s é do pedido inteiro, sem novas tentativas
    base_sem_ruido = {k: v for k, v in base.items() if k != "motivo"}
    msgs: list[dict] = [{
        "role": "user",
        "content": "Rotina: " + json.dumps(rotina, ensure_ascii=False)
        + "\nDecisão de base (código, já consultou previsão no ponto de embarque e avisos): "
        + json.dumps(base_sem_ruido, ensure_ascii=False, default=str),
    }]
    haiku = "haiku" in cfg["modelo"]
    reparos = 0
    for rodada in range(cfg["max_rodadas"] + 2):  # rodadas de ferramenta + resposta final + 1 reparo
        restante = prazo - time.monotonic()
        if restante < 1.0:
            return None
        # Última ida: sem ferramentas, e o modelo é avisado disso (sem o aviso ele responde
        # "vou consultar mais uma" em texto e a resposta final não vem).
        ultima = rodada >= cfg["max_rodadas"] or restante < 2.2 or reparos > 0
        kwargs: dict[str, Any] = {
            "model": cfg["modelo"],
            "max_tokens": 900,
            "system": PROMPT_SISTEMA,
            "tools": FERRAMENTAS_LLM,
            "messages": _com_aviso_final(msgs) if (ultima and not reparos) else msgs,
        }
        if haiku:
            kwargs["thinking"] = {"type": "disabled"}
        if ultima:
            kwargs["tool_choice"] = {"type": "none"}
        resp = cliente.with_options(timeout=restante).messages.create(**kwargs)
        if resp.stop_reason == "tool_use" and not ultima:
            msgs.append({"role": "assistant", "content": resp.content})
            resultados = []
            for b in resp.content:
                if getattr(b, "type", "") != "tool_use":
                    continue
                saida = _executar(b.name, dict(b.input), hora_simulada=hora_simulada)
                chamadas.append({"nome": b.name, "entrada": dict(b.input), "resumo": _resumo(b.name, saida), "por": "agente"})
                resultados.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(saida, ensure_ascii=False, default=str)[:6000]})
            msgs.append({"role": "user", "content": resultados})
            continue
        texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            saida = _extrair_json(texto)
        except ValueError:
            # Resposta sem JSON: pede de novo, uma vez, se ainda cabe no prazo.
            if reparos or (prazo - time.monotonic()) < 1.5:
                raise
            reparos += 1
            if texto.strip():
                msgs.append({"role": "assistant", "content": texto})
                msgs.append({"role": "user", "content": AVISO_FINAL})
            else:  # sem texto (só ferramenta pedida): o reparo vai com o aviso de resposta final
                msgs = _com_aviso_final(msgs)
            continue
        saida["_modelo"] = resp.model
        return saida
    return None


_CACHE: dict[str, dict] = {}
_CACHE_MAX = 256


def _chave_cache(rotina: dict, agora: datetime, chegadas: list[dict], avisos: list[dict]) -> str:
    etas = [(c.get("servico"), c.get("id_veiculo"), round(float(c.get("eta_min") or 0))) for c in chegadas]
    marcas = [(a.get("id"), a.get("texto"), a.get("selo")) for a in avisos]
    return json.dumps([rotina, agora.strftime("%Y-%m-%dT%H:%M"), etas, marcas, _config()["modelo"]],
                      sort_keys=True, ensure_ascii=False, default=str)


def _agora(agora_utc: Optional[str]) -> datetime:
    dt = _parse_utc(agora_utc)
    if dt:
        return dt
    try:
        rel = _api().get_relogio()
        dt = _parse_utc(rel.hora_atual_utc())
        if dt:
            return dt
    except Exception:
        pass
    return datetime.now(timezone.utc)


def responder(rotina: dict, agora_utc: Optional[str] = None) -> dict[str, Any]:
    t0 = time.monotonic()
    prazo = t0 + _config()["timeout_s"]
    servico = str(rotina["servico"])
    stop = rotina["stop_embarque"]
    chamadas: list[dict] = []

    prev = ferramenta_prever_chegadas(stop, servico, hora_simulada=agora_utc)
    chamadas.append({"nome": "prever_chegadas_no_ponto", "entrada": {"stop_id": stop, "servico": servico}, "resumo": _resumo("prever_chegadas_no_ponto", prev), "por": "codigo"})
    avisos = ferramenta_avisos(servico, None)
    chamadas.append({"nome": "consultar_avisos", "entrada": {"servico": servico}, "resumo": _resumo("consultar_avisos", avisos), "por": "codigo"})

    agora = _agora(agora_utc or prev.get("referencia_utc"))
    base = decisao_base(rotina, agora, prev.get("proximas_chegadas", []), avisos)

    # Mesmo minuto do relógio, mesma previsão e mesmos avisos: a decisão do modelo é a mesma.
    # A tela pergunta a cada 20 s; sem isto, cada aba aberta chamaria o modelo três vezes por minuto.
    chave = _chave_cache(rotina, agora, prev.get("proximas_chegadas", []), avisos)
    em_cache = _CACHE.get(chave)
    if em_cache is not None:
        return {**copy.deepcopy(em_cache), "em_cache": True, "tempo_s": round(time.monotonic() - t0, 2)}

    resultado = {
        "avisar": base["avisar"], "hora_de_sair": base["hora_de_sair"], "texto": base["texto"],
        "chance_de_pegar": base["chance_de_pegar"], "alternativa": None, "motivo": base["motivo"],
        "ferramentas_usadas": chamadas,
        # campos extras (não quebram o contrato): para a tela montar "Meu ponto" sem outra chamada
        "sair_em_min": base["sair_em_min"], "onibus": base["onibus"], "aviso": base["aviso"],
        "ponto": {"stop_id": prev.get("stop_id"), "stop_name": prev.get("stop_name")},
        "agora_utc": agora.strftime("%Y-%m-%dT%H:%M:%SZ"), "decidido_por": "regra",
    }
    try:
        llm = _agente_llm(rotina, base, chamadas, prazo, hora_simulada=agora_utc)
    except Exception as e:
        log.warning("agente do passageiro caiu para a regra: %s: %s", type(e).__name__, e)
        llm = None
        resultado["motivo"] += " (o modelo não respondeu a tempo ou em formato válido: valeu a regra)"
    if llm:
        resultado["avisar"] = bool(llm.get("avisar", base["avisar"]))
        resultado["texto"] = str(llm.get("texto") or base["texto"])[:280]
        alt = llm.get("alternativa")
        resultado["alternativa"] = alt if isinstance(alt, dict) and alt.get("servico") else None
        resultado["motivo"] = str(llm.get("motivo") or "")
        resultado["decidido_por"] = llm.get("_modelo") or _config()["modelo"]
    elif not os.environ.get("ANTHROPIC_API_KEY"):
        resultado["motivo"] += " (sem chave do modelo: decisão só pela regra)"
    resultado["tempo_s"] = round(time.monotonic() - t0, 2)
    if llm:  # a reserva pela regra não fica guardada: a próxima consulta tenta o modelo de novo
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.pop(next(iter(_CACHE)), None)
        _CACHE[chave] = copy.deepcopy(resultado)
    return resultado
