"""Agente de triagem (tarefa 2.2): `triar(evento, agora_utc) -> dict`.

Um modelo de linguagem (diferente do detector por regras) recebe o evento candidato, escolhe
as ferramentas do catálogo (máx. 6 chamadas), decide e devolve a triagem em JSON. A função é
pura: não publica nem cria cartão. Quem decide modo e destino é a regra de autonomia (2.3).

Proteções: limite de 8 s no total; sem chave, erro de API, recusa ou JSON inválido → triagem
de reserva com o texto da regra e "sem triagem: <motivo>" (nada é publicado nesse caso).

Teste de mão:
    python3 -m triagem.agente --servico 371 --fonte caso-adicional --hora 2026-01-03T14:10:00Z
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, ValidationError

try:
    import anthropic
except ImportError:  # sem o pacote, toda triagem vira reserva
    anthropic = None  # type: ignore[assignment]

from triagem import ferramentas
from triagem.ferramentas import db

_RAIZ = Path(__file__).resolve().parent.parent
_PROMPT = (Path(__file__).resolve().parent / "prompt_sistema.md").read_text(encoding="utf-8")

MAX_FERRAMENTAS = 6
LIMITE_JUSTIFICATIVA = 250
TIPOS = ("atraso", "viagem_nao_saiu", "desvio", "comboio", "buraco")


def _carregar_env() -> None:
    caminho = _RAIZ / ".env"
    if not caminho.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(caminho, override=False)
        return
    except ImportError:
        pass
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            k, v = linha.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_carregar_env()


def _config() -> dict[str, Any]:
    # Haiku 5.5 por padrão: medido em 28/11, fecha a triagem em ~3 s; o Sonnet 5.5 estourou os 8 s
    # em 3 de 9 rodadas (2 idas ao modelo de 2,5 a 5 s cada). TRIAGEM_MODELO=claude-sonnet-5-5 volta.
    modelo = os.environ.get("TRIAGEM_MODELO", "claude-haiku-5-5")
    haiku = "haiku" in modelo
    return {
        "modelo": modelo,
        "timeout_s": float(os.environ.get("TRIAGEM_TIMEOUT_S", "8")),
        "esforco": os.environ.get("TRIAGEM_ESFORCO", "low"),
        # Raciocínio curto para caber nos 8 s: no Sonnet 5.5 é "between_tools"; no Haiku 5.5, "disabled".
        "pensamento": os.environ.get("TRIAGEM_PENSAMENTO", "disabled" if haiku else "between_tools"),
        # Fallback do servidor quando o modelo recusa (o Haiku 5.5 não tem).
        "fallbacks": os.environ.get("TRIAGEM_FALLBACKS", "0" if haiku else "1") != "0",
        "chave": os.environ.get("ANTHROPIC_API_KEY", "").strip(),
    }


# --------------------------------------------------------------------------- saída

class SaidaModelo(BaseModel):
    """O que o modelo decide."""

    confianca_triagem: float = Field(ge=0, le=1)
    recomendacao: Literal["avisar", "nao_avisar"]
    texto_sugerido: str = ""
    justificativa: str
    agrupa: list[str] = []
    prioridade: float = Field(ge=0, le=1)
    nivel_comunicacao: Literal["generico", "ativo"]
    classe: Literal["rotina", "critico"]
    qualidade_ok: bool = False
    seguranca: bool = False
    simulado: bool = False


class FerramentaUsada(BaseModel):
    nome: str
    entrada: dict[str, Any]
    resumo: str


class Triagem(SaidaModelo):
    """Triagem completa: vira linha de decisoes.csv e cartão da fila."""

    id_evento: str
    avaliado_em: str
    modelo_triagem: str
    ferramentas_usadas: list[FerramentaUsada]
    ferramentas_ok: bool
    sem_triagem: bool = False
    # Preenchidos pela regra de autonomia (2.3), nunca pelo modelo. A reserva já sai com "subiu".
    destino: Optional[str] = None
    motivo_destino: Optional[str] = None


# --------------------------------------------------------------------------- checagens

def _frac_tracado(chamadas: list[dict]) -> Optional[float]:
    for c in reversed(chamadas):
        if c["ok"] and c["nome"] == "analisar_linha_tempo_real":
            r = (c["bruto"] or {}).get("resumo", {})
            frota = r.get("frota_ativa") or 0
            return (r.get("frota_no_tracado") or 0) / frota if frota else 0.0
    for c in reversed(chamadas):
        q = (c["bruto"] or {}).get("qualidade_dado") if c["ok"] and isinstance(c["bruto"], dict) else None
        if q:
            return (q.get("pct_com_shape_id_gps") or 0) / 100 if q.get("veiculos_total") else 0.0
    return None


def _algum(chamadas: list[dict], chave: str) -> bool:
    return any(c["ok"] and isinstance(c["bruto"], dict) and c["bruto"].get(chave) is True for c in chamadas)


def _numeros(texto: str) -> list[str]:
    # Ignora IDs alfanuméricos (ev-9cfe8de6, 3065O00001C0, SA-01300): só números soltos.
    return re.findall(r"(?<![\w.,-])\d+(?:[.,]\d+)?(?![\w-])", texto or "")


def _valores(obj: Any, chave: str = "", saida: Optional[set] = None) -> set:
    saida = set() if saida is None else saida
    if isinstance(obj, dict):
        for k, v in obj.items():
            _valores(v, str(k), saida)
    elif isinstance(obj, list):
        for v in obj:
            _valores(v, chave, saida)
    elif isinstance(obj, bool) or obj is None:
        pass
    elif isinstance(obj, (int, float)):
        v = float(obj)
        saida.add(v)
        if chave.endswith("_s"):
            saida.add(v / 60)
    elif isinstance(obj, str):
        for n in _numeros(obj):
            saida.add(float(n.replace(",", ".")))
    return saida


def _numeros_sem_fonte(texto: str, evento: dict, chamadas: list[dict]) -> list[str]:
    """Números do texto que não aparecem no evento nem no que as ferramentas devolveram ao modelo."""
    vistos: set = _valores(evento)
    for c in chamadas:
        try:
            _valores(json.loads(c["conteudo"]), saida=vistos)
        except ValueError:
            _valores(c["bruto"], saida=vistos)
    faltam = []
    for n in _numeros(texto):
        v = float(n.replace(",", "."))
        # aceita arredondamento: 3,5 → "cerca de 4"; 7,46 → "7,5"
        if not any(abs(v - x) < 0.051 or abs(v - round(x)) < 0.01 or v in (float(int(x)), float(int(x) + 1)) for x in vistos):
            faltam.append(n)
    return faltam


def _cortar(texto: str, limite: int = 200) -> str:
    texto = (texto or "").strip()
    if len(texto) <= limite:
        return texto
    corte = texto[: limite - 1].rsplit(" ", 1)[0]
    return corte.rstrip(",;:") + "…"


def _usadas(chamadas: list[dict]) -> list[dict]:
    return [{"nome": c["nome"], "entrada": c["entrada"], "resumo": c["resumo"]} for c in chamadas]


def _ids_vistos(chamadas: list[dict]) -> set[str]:
    return set(re.findall(r"ev-[0-9a-zA-Z]+", " ".join(json.dumps(c["bruto"], ensure_ascii=False) for c in chamadas)))


# --------------------------------------------------------------------------- reserva

def _reserva(evento: dict, agora_utc: str, motivo: str, chamadas: list[dict], modelo: str) -> dict:
    frac = _frac_tracado(chamadas)
    seguranca = _algum(chamadas, "alerta_seguranca")
    try:
        conf = max(0.0, min(1.0, float(evento.get("confianca") or 0)))
    except (TypeError, ValueError):
        conf = 0.0
    t = Triagem(
        id_evento=str(evento.get("id_evento", "")),
        avaliado_em=agora_utc,
        modelo_triagem=modelo,
        confianca_triagem=conf,
        recomendacao="avisar",
        texto_sugerido=_cortar(str(evento.get("descricao") or "")),
        justificativa=f"sem triagem: {motivo}",
        agrupa=[],
        prioridade=conf,
        ferramentas_usadas=_usadas(chamadas),
        nivel_comunicacao="generico",
        classe="critico" if seguranca else "rotina",
        qualidade_ok=bool(frac is not None and frac >= 0.5),
        ferramentas_ok=all(c["ok"] for c in chamadas),
        seguranca=seguranca,
        simulado=_algum(chamadas, "simulado"),
        sem_triagem=True,
        destino="subiu",
        motivo_destino=f"sem triagem: {motivo}",
    )
    return t.model_dump()


# --------------------------------------------------------------------------- laço

def _mensagem_evento(evento: dict, agora_utc: str, fonte: str) -> str:
    casos = []
    try:
        casos = ferramentas._casos_parecidos(str(evento.get("tipo", "")), str(evento.get("servico", "")))["casos"]
    except Exception:
        pass
    modo = "ao vivo" if fonte == "ao_vivo" else f"replay ({fonte}): contexto externo indisponível"
    partes = [
        f"Relógio: {agora_utc}. Fonte dos dados: {modo}.",
        "Evento candidato do detector:",
        json.dumps(evento, ensure_ascii=False),
        "Casos parecidos já decididos pelo operador para este tipo e linha (já consultado no banco, "
        "não precisa chamar casos_parecidos de novo):",
        json.dumps(casos, ensure_ascii=False) if casos else "nenhum caso parecido registrado ainda.",
        "Faça a triagem.",
    ]
    return "\n".join(partes)


AVISO_FINAL = "Você não pode mais chamar ferramentas. Responda agora só com o objeto JSON da triagem, com o que já tem."


def _com_aviso_final(mensagens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cópia das mensagens com o aviso de resposta final no fim da última mensagem do usuário."""
    ult = mensagens[-1]
    if ult.get("role") != "user":
        return mensagens
    if isinstance(ult["content"], str):
        conteudo: Any = ult["content"] + "\n\n" + AVISO_FINAL
    else:
        conteudo = list(ult["content"]) + [{"type": "text", "text": AVISO_FINAL}]
    return mensagens[:-1] + [{"role": "user", "content": conteudo}]


def _extrair_json(texto: str) -> dict:
    texto = (texto or "").strip()
    i, j = texto.find("{"), texto.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("resposta sem objeto JSON")
    return json.loads(texto[i : j + 1])


def triar_detalhado(evento: dict, agora_utc: str, *, fonte: Optional[str] = None) -> dict[str, Any]:
    """Roda a triagem e devolve {triagem, chamadas, log, tempo_s}. `triar` devolve só a triagem."""
    cfg = _config()
    fonte = fonte or ferramentas.fonte_padrao()
    t0 = time.perf_counter()
    prazo = t0 + cfg["timeout_s"]
    chamadas: list[dict] = []
    log: list[dict] = []
    turnos: list[dict] = []  # cada ida ao modelo: tempo e tokens
    modelo = "sem-triagem"  # vira o ID do modelo assim que ele responder

    def fim(triagem: dict) -> dict[str, Any]:
        try:
            db.salvar_triagem(triagem)
        except Exception:
            pass
        return {"triagem": triagem, "chamadas": chamadas, "log": log, "turnos": turnos,
                "tempo_s": round(time.perf_counter() - t0, 2)}

    def reserva(motivo: str) -> dict[str, Any]:
        return fim(_reserva(evento, agora_utc, motivo, chamadas, modelo))

    if not cfg["chave"]:
        return reserva("ANTHROPIC_API_KEY ausente")

    if anthropic is None:
        return reserva("pacote anthropic não instalado")

    id_evento = str(evento.get("id_evento", ""))
    try:
        tools, specs = ferramentas.carregar_ferramentas()
    except Exception as exc:
        return reserva(f"catálogo de ferramentas indisponível ({type(exc).__name__})")

    cliente = anthropic.Anthropic(api_key=cfg["chave"], max_retries=0)
    sistema = [{"type": "text", "text": _PROMPT, "cache_control": {"type": "ephemeral"}}]
    mensagens: list[dict[str, Any]] = [{"role": "user", "content": _mensagem_evento(evento, agora_utc, fonte)}]
    turno = 0

    try:
        while True:
            restante = prazo - time.perf_counter()
            if restante <= 0.05:
                return reserva(f"tempo esgotado ({cfg['timeout_s']:g} s)")
            turno += 1
            pedido: dict[str, Any] = dict(
                model=cfg["modelo"],
                max_tokens=2048,
                system=sistema,
                tools=tools,
                messages=mensagens,
                thinking={"type": cfg["pensamento"]},
                output_config={"effort": cfg["esforco"]},
            )
            # Mais uma rodada de ferramentas custa ~2 idas ao modelo (a rodada + a resposta final).
            # Se não cabe no tempo que sobra, o modelo responde agora com o que já tem.
            sem_tempo = bool(turnos) and restante < 2 * turnos[-1]["ms"] / 1000
            if len(chamadas) >= MAX_FERRAMENTAS or sem_tempo:
                pedido["tool_choice"] = {"type": "none"}
                # Sem saber que é a última ida, o modelo pode responder "vou consultar mais uma" em
                # texto, sem o JSON. O aviso vai só neste pedido, não fica no histórico.
                pedido["messages"] = _com_aviso_final(mensagens)
            c = cliente.with_options(timeout=restante)
            t_api = time.perf_counter()
            if cfg["fallbacks"]:
                resp = c.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **pedido)
            else:
                resp = c.messages.create(**pedido)
            modelo = getattr(resp, "model", None) or modelo
            u = getattr(resp, "usage", None)
            turnos.append({
                "turno": turno, "ms": int((time.perf_counter() - t_api) * 1000), "stop_reason": resp.stop_reason,
                "entrada_tokens": getattr(u, "input_tokens", None), "cache_lido": getattr(u, "cache_read_input_tokens", None),
                "saida_tokens": getattr(u, "output_tokens", None),
            })

            if resp.stop_reason == "refusal":
                return reserva("o modelo recusou o pedido")
            if resp.stop_reason == "max_tokens":
                return reserva("resposta cortada (max_tokens)")
            if resp.stop_reason == "pause_turn":
                mensagens.append({"role": "assistant", "content": resp.content})
                continue

            pedidos_ferramenta = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason == "tool_use" and pedidos_ferramenta:
                mensagens.append({"role": "assistant", "content": resp.content})
                resultados = []
                for tu in pedidos_ferramenta:
                    if len(chamadas) >= MAX_FERRAMENTAS:
                        resultados.append({
                            "type": "tool_result", "tool_use_id": tu.id, "is_error": True,
                            "content": f"Limite de {MAX_FERRAMENTAS} ferramentas atingido. Responda agora com o JSON.",
                        })
                        continue
                    if time.perf_counter() >= prazo:
                        return reserva(f"tempo esgotado ({cfg['timeout_s']:g} s)")
                    ch = ferramentas.executar(
                        tu.name, dict(tu.input or {}), id_evento=id_evento, agora_utc=agora_utc, fonte=fonte, specs=specs
                    )
                    chamadas.append(ch)
                    log.append({"turno": turno, "nome": ch["nome"], "entrada_do_modelo": dict(tu.input or {}),
                                "entrada_executada": ch["entrada"], "ok": ch["ok"], "ms": ch["ms"], "resumo": ch["resumo"]})
                    resultados.append({"type": "tool_result", "tool_use_id": tu.id, "content": ch["conteudo"],
                                       "is_error": not ch["ok"]})
                mensagens.append({"role": "user", "content": resultados})
                continue

            texto = "".join(getattr(b, "text", "") for b in resp.content if b.type == "text")
            break
    except anthropic.APITimeoutError:
        return reserva(f"tempo esgotado ({cfg['timeout_s']:g} s)")
    except anthropic.AuthenticationError:
        return reserva("chave da API recusada")
    except anthropic.RateLimitError:
        return reserva("limite de requisições da API")
    except anthropic.APIStatusError as exc:
        return reserva(f"erro de API {exc.status_code}")
    except anthropic.APIConnectionError:
        return reserva("sem conexão com a API")
    except Exception as exc:
        return reserva(f"erro inesperado ({type(exc).__name__})")

    if time.perf_counter() > prazo:
        return reserva(f"tempo esgotado ({cfg['timeout_s']:g} s)")
    try:
        saida = SaidaModelo.model_validate(_extrair_json(texto))
    except (ValueError, ValidationError) as exc:
        log.append({"turno": turno, "nome": "_resposta_invalida", "texto": texto[:600], "erro": str(exc)[:300]})
        return reserva(f"JSON inválido ({type(exc).__name__})")

    # Regras duras aplicadas em código, a partir do que as ferramentas devolveram.
    d = saida.model_dump()
    frac = _frac_tracado(chamadas)
    if frac is not None:
        d["qualidade_ok"] = frac >= 0.5
    d["simulado"] = d["simulado"] or _algum(chamadas, "simulado")
    d["seguranca"] = d["seguranca"] or _algum(chamadas, "alerta_seguranca")
    if d["seguranca"]:
        d["classe"] = "critico"
    if d["recomendacao"] == "nao_avisar":
        d["texto_sugerido"] = ""
    elif d["simulado"] and not d["texto_sugerido"].upper().startswith("SIMULADO"):
        d["texto_sugerido"] = "SIMULADO: " + d["texto_sugerido"]
    d["texto_sugerido"] = _cortar(d["texto_sugerido"])
    d["justificativa"] = _cortar(d["justificativa"], LIMITE_JUSTIFICATIVA)  # o cartão do operador é curto
    vistos = _ids_vistos(chamadas)
    d["agrupa"] = [i for i in d["agrupa"] if i in vistos and i != id_evento]
    faltam = _numeros_sem_fonte(d["texto_sugerido"], evento, chamadas)
    if faltam:
        d["justificativa"] += f" [verificação: número(s) {', '.join(faltam)} no texto sem fonte nas ferramentas]"
        d["confianca_triagem"] = min(d["confianca_triagem"], 0.5)

    triagem = Triagem(
        **d,
        id_evento=id_evento,
        avaliado_em=agora_utc,
        modelo_triagem=modelo,
        ferramentas_usadas=_usadas(chamadas),
        ferramentas_ok=all(c["ok"] for c in chamadas),
    ).model_dump()
    return fim(triagem)


def triar(evento: dict, agora_utc: str, *, fonte: Optional[str] = None) -> dict:
    return triar_detalhado(evento, agora_utc, fonte=fonte)["triagem"]


# --------------------------------------------------------------------------- teste de mão

def _main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Roda a triagem num evento real do replay.")
    ap.add_argument("--servico", default="371")
    ap.add_argument("--fonte", default=ferramentas.fonte_padrao())
    ap.add_argument("--hora", required=True, help="ISO UTC, ex: 2026-01-03T14:10:00Z")
    ap.add_argument("--tipo", choices=TIPOS, help="Pega o primeiro evento deste tipo")
    ap.add_argument("--indice", type=int, default=0, help="Qual evento da lista (depois do filtro de tipo)")
    a = ap.parse_args()

    os.environ["TRIAGEM_FONTE"] = a.fonte
    params = {"fonte": a.fonte}
    if a.fonte != "ao_vivo":
        params["hora_simulada"] = a.hora
    status, corpo = ferramentas._chamar_rota("GET /rt/linha/{servico}/eventos", {"servico": a.servico, **params})
    if status >= 400:
        raise SystemExit(f"GET /rt/linha/{a.servico}/eventos → {status}: {corpo}")
    eventos = [e for e in corpo.get("eventos", []) if not a.tipo or e.get("tipo") == a.tipo]
    if len(eventos) <= a.indice:
        raise SystemExit(f"Nenhum evento{' do tipo ' + a.tipo if a.tipo else ''} na linha {a.servico} às {a.hora}.")
    evento = eventos[a.indice]
    agora = corpo.get("referencia_utc") or a.hora

    print("EVENTO:", json.dumps(evento, ensure_ascii=False))
    r = triar_detalhado(evento, agora, fonte=a.fonte)
    print("\nFERRAMENTAS CHAMADAS (escolhidas pelo modelo):")
    for x in r["log"]:
        if x["nome"] == "_resposta_invalida":
            print(f"  RESPOSTA INVÁLIDA no turno {x['turno']}: {x['erro']}\n      texto: {x['texto']!r}")
            continue
        print(f"  turno {x['turno']} · {x['nome']} · {x['ms']} ms · ok={x['ok']}")
        print(f"      modelo pediu: {json.dumps(x['entrada_do_modelo'], ensure_ascii=False)}")
        print(f"      executado com: {json.dumps(x['entrada_executada'], ensure_ascii=False)}")
        print(f"      resumo: {x['resumo']}")
    if not r["log"]:
        print("  (nenhuma)")
    print("\nIDAS AO MODELO:")
    for x in r.get("turnos", []):
        print(f"  turno {x['turno']} · {x['ms']} ms · {x['stop_reason']} · entrada {x['entrada_tokens']}"
              f" (cache {x['cache_lido']}) · saída {x['saida_tokens']}")
    print("\nTRIAGEM:")
    print(json.dumps(r["triagem"], ensure_ascii=False, indent=2))
    print(f"\nTEMPO TOTAL: {r['tempo_s']} s · {len(r['log'])} chamadas · "
          f"{len({x['nome'] for x in r['log']})} ferramentas diferentes")


if __name__ == "__main__":
    _main()
