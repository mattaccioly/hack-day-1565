"""Eval rápido da persona GESTOR (operador da Secretaria), com o agente de triagem DE VERDADE.

Uso (precisa de ANTHROPIC_API_KEY; ~2-3 min, ~40 chamadas ao Haiku):
    python3 -m triagem.eval_gestor [--saida eval_gestor.json] [--sem-critico]

Simula um turno do gestor no app inteiro (mesmo `monitor_rt.api:app` do deploy), em banco temporário:
  A. Relógio no caso adicional (371, 10:10 Rio) → 1 minuto → o agente tria as situações novas.
     Mede: tempo do minuto (cabe nos 60 s do laço?), latência por triagem, reservas, ferramentas.
  B. Rubrica automática em cada cartão (o que o gestor veria): texto ≤ 200, sem ID de veículo nem
     código de ponto, linha citada, "não avisar" sem texto, justificativa ≤ 250 que diz que o contexto
     externo faltou no replay, e as regras do próprio prompt (comboio cala; buraco avisa).
  C. Um gestor simulado decide a fila com a política dos exemplos do prompt (frases curtas, comboio
     sem buraco não avisa). Mede concordância, ajustes e o que o /indicadores e o /modos mostram.
  D. Caso crítico REAL do replay (linha 483, 14:03Z → 14:04Z): o cartão chega em `criticos`?
Não é teste de passa/falha: imprime um placar e grava o JSON detalhado.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
from collections import Counter

_TMP = tempfile.mkdtemp(prefix="eval-gestor-")
os.environ["TRIAGEM_DB"] = os.path.join(_TMP, "triagem.db")
os.environ.pop("TRIAGEM_FONTE", None)

from fastapi.testclient import TestClient  # noqa: E402

import passageiro.agente as agente_passageiro  # noqa: E402
import triagem.agente as agente_triagem  # noqa: E402
from monitor_rt.api import app  # noqa: E402
from triagem import db  # noqa: E402

INICIO = "2026-01-03T13:10:00Z"
RX_VEICULO = re.compile(r"\b[A-Z]{1,2}-?\d{4,6}\b")  # B31085, SA-01581

RX_CONTEXTO = re.compile(r"contexto|replay|indispon", re.I)
RX_BURACO = re.compile(r"(parece|há|existe|com) (um )?buraco|(?<!sem )buraco atr[aá]s", re.I)
TRIAGENS: list[dict] = []  # o que cada chamada ao agente devolveu, com tempo


def _triar_medido(evento: dict, agora_utc: str, *, fonte=None) -> dict:
    r = agente_triagem.triar_detalhado(evento, agora_utc, fonte=fonte)
    TRIAGENS.append({"evento": evento, "tempo_s": r["tempo_s"], "idas": len(r.get("turnos") or []),
                     "triagem": r["triagem"]})
    return r["triagem"]


# ------------------------------------------------------------------ B. rubrica por cartão

def rubrica(c: dict) -> dict[str, bool | None]:
    texto, just = c.get("texto_sugerido") or "", c.get("justificativa") or ""
    avisa = c.get("recomendacao") == "avisar"
    nomes = [f.get("nome") for f in c.get("ferramentas_usadas") or []]
    r: dict[str, bool | None] = {
        "triado_pelo_modelo": not just.lower().startswith("sem triagem"),
        "usou_ferramenta": 1 <= len(nomes) <= 6,
        "texto_coerente_com_recomendacao": bool(texto.strip()) == avisa,
        "texto_ate_200": len(texto) <= 200,
        "texto_sem_id_veiculo": not RX_VEICULO.search(texto),
        "texto_sem_codigo_ponto": not re.search(r"\d{4}O\d{5}C\d", texto),
        "texto_cita_linha": (c.get("servico") or "") in texto if avisa else None,
        "justificativa_ate_250": len(just) <= 250,
        "justificativa_diz_sem_contexto": bool(RX_CONTEXTO.search(just)),
        # regras do próprio prompt
        # comboio cala, a não ser que o próprio agente tenha visto um buraco atrás dele
        "comboio_cala": (not avisa) if c.get("tipo") == "comboio" and not RX_BURACO.search(just) else None,
        "nao_cala_buraco_que_viu": avisa if RX_BURACO.search(just) else None,
        "buraco_avisa": avisa if c.get("tipo") == "buraco" else None,
    }
    return r


# ------------------------------------------------------------------ C. gestor simulado

def politica_gestor(c: dict) -> tuple[str, str | None]:
    """O que o gestor faria (exemplos do prompt): devolve (ação, texto_final)."""
    tipo, avisa = c["tipo"], c["recomendacao"] == "avisar"
    texto = c.get("texto_sugerido") or ""
    if tipo == "comboio":  # só avisa se o agente mostrou o buraco atrás dele
        viu_buraco = bool(RX_BURACO.search(c.get("justificativa") or ""))
        return ("aceitar", None) if avisa == viu_buraco else ("rejeitar", None)
    if tipo in ("buraco", "viagem_nao_saiu"):
        if not avisa:  # espera mudou e o agente calou: o gestor escreve o aviso
            return "rejeitar", f"Linha {c['servico']} com espera maior que o normal."
        if len(texto) > 140 or RX_VEICULO.search(texto):  # prefere frases curtas
            return "ajustar", f"Linha {c['servico']} com atraso. Próximo ônibus em instantes."
        return "aceitar", None
    return "aceitar", None  # desvio: aceita o que veio (cauteloso)


def run(saida: str, com_critico: bool) -> dict:
    if not agente_triagem._config()["chave"]:
        raise SystemExit("ANTHROPIC_API_KEY ausente: este eval usa o agente de verdade.")
    agente_triagem.triar = _triar_medido
    agente_passageiro._agente_llm = lambda *a, **k: None
    db.limpar()
    rel: dict = {}

    with TestClient(app) as c:
        # A. um minuto do laço com o agente de verdade
        c.post("/relogio", json={"acao": "resetar", "fonte": "caso-adicional", "hora_utc": INICIO})
        t0 = time.perf_counter()
        av = c.post("/relogio", json={"acao": "avancar", "minutos": 1}).json()
        minuto_s = round(time.perf_counter() - t0, 1)
        fila = c.get("/fila").json()
        cartoes = fila["subiram"] + fila["revisar"] + fila["criticos"]
        tempos = sorted(t["tempo_s"] for t in TRIAGENS)
        rel["A_minuto"] = {
            "eventos_novos": av.get("eventos_novos"), "triagens": len(TRIAGENS), "minuto_s": minuto_s,
            "cabe_no_laco_60s": minuto_s < 60,
            "latencia_p50_s": tempos[len(tempos) // 2] if tempos else None,
            "latencia_max_s": tempos[-1] if tempos else None,
            "estouraram_8s": sum(1 for t in tempos if t >= 8),
            "idas_ao_modelo": Counter(t["idas"] for t in TRIAGENS),
            "cartoes_na_fila": {k: len(v) for k, v in fila.items()},
            "por_tipo": Counter(x["tipo"] for x in cartoes),
            "recomendacoes": Counter(f"{x['tipo']}:{x['recomendacao']}" for x in cartoes),
            "ferramentas": Counter(f["nome"] for x in cartoes for f in x.get("ferramentas_usadas") or []),
            "confianca_por_recomendacao": {r: round(sum(x["confianca_triagem"] or 0 for x in cartoes if x["recomendacao"] == r)
                                                / max(1, sum(1 for x in cartoes if x["recomendacao"] == r)), 2)
                                       for r in ("avisar", "nao_avisar")},
        "confianca_ge_080": sum(1 for x in cartoes if (x["confianca_triagem"] or 0) >= 0.8),
        "confianca_media": round(sum(x["confianca_triagem"] or 0 for x in cartoes) / max(1, len(cartoes)), 2),
        }
        # carga do gestor: cartões repetidos para o mesmo tipo + ponto (ruído na fila)
        chaves = Counter((x["tipo"], (db.get_evento(x["id_evento"]) or {}).get("stop_id")) for x in cartoes)
        rel["A_minuto"]["cartoes_quase_repetidos"] = sum(n - 1 for n in chaves.values() if n > 1)

        # B. rubrica
        notas = [{"id": x["id"], "tipo": x["tipo"], "recomendacao": x["recomendacao"],
                  "confianca": x["confianca_triagem"], "texto": x["texto_sugerido"],
                  "justificativa": x["justificativa"], "checks": rubrica(x)} for x in cartoes]
        placar: dict[str, list[int]] = {}
        for n in notas:
            for k, v in n["checks"].items():
                if v is not None:
                    placar.setdefault(k, [0, 0])
                    placar[k][0] += int(v)
                    placar[k][1] += 1
        rel["B_rubrica"] = {k: f"{ok}/{tot}" for k, (ok, tot) in placar.items()}
        rel["B_falhas"] = [{"id": n["id"], "tipo": n["tipo"], "falhou": [k for k, v in n["checks"].items() if v is False],
                            "texto": n["texto"], "justificativa": n["justificativa"]}
                           for n in notas if any(v is False for v in n["checks"].values())]

        # C. gestor simulado decide a fila "subiram"
        acoes = Counter()
        t_dec = []
        for x in fila["subiram"]:
            acao, texto = politica_gestor(x)
            t1 = time.perf_counter()
            r = c.post("/decisao", json={"id_cartao": x["id"], "acao": acao, "texto_final": texto, "operador": "gestor-sim"})
            t_dec.append(time.perf_counter() - t1)
            acoes[f"{acao}:{r.status_code}"] += 1
        ind = c.get("/indicadores").json()
        modos = c.get("/modos").json()
        rel["C_gestor"] = {
            "acoes": acoes, "decisao_ms_max": round(max(t_dec) * 1000) if t_dec else None,
            "indicadores": ind, "avisos_publicados": len(c.get("/avisos").json()),
            "propostas_de_modo": {k: v.get("proposta") for k, v in modos.items() if v.get("proposta")},
        }

        # D. caso crítico real (linha 483)
        if com_critico:
            os.environ["TRIAGEM_FONTE"] = "linha-483"
            n0 = len(TRIAGENS)
            c.post("/relogio", json={"acao": "resetar", "fonte": "linha-483", "hora_utc": "2026-11-21T14:03:00Z"})
            c.post("/relogio", json={"acao": "avancar", "minutos": 1})
            crit = c.get("/fila").json()["criticos"]
            real = [x for x in crit if not x.get("simulado")]
            sol = (real[0].get("solucao_proposta") or {}) if real else {}
            rel["D_critico"] = {
                "triagens": len(TRIAGENS) - n0, "criticos": len(crit), "criticos_reais": len(real),
                "envio": sol.get("envio"), "alerta_publico": sol.get("alerta_publico"),
                "situacao": sol.get("situacao"),
            }
            if real:
                r = c.post("/decisao", json={"id_cartao": real[0]["id"], "acao": "enviar", "operador": "gestor-sim"})
                rel["D_critico"]["enviar_status"] = r.status_code
            os.environ.pop("TRIAGEM_FONTE", None)

    with open(saida, "w", encoding="utf-8") as f:
        json.dump(rel, f, ensure_ascii=False, indent=2, default=dict)
    return rel


def main() -> None:
    p = argparse.ArgumentParser(description="Eval rápido da persona gestor com o agente de verdade")
    p.add_argument("--saida", default=os.path.join(_TMP, "eval_gestor.json"))
    p.add_argument("--sem-critico", action="store_true")
    a = p.parse_args()
    rel = run(a.saida, not a.sem_critico)
    print(json.dumps({k: v for k, v in rel.items() if k != "B_falhas"}, ensure_ascii=False, indent=1, default=dict))
    print(f"\n{len(rel['B_falhas'])} cartões com alguma falha na rubrica (detalhe em {a.saida})")
    for f in rel["B_falhas"][:8]:
        print(f"- {f['tipo']}: {', '.join(f['falhou'])} | {f['texto'][:90]!r} | {f['justificativa'][:110]!r}")


if __name__ == "__main__":
    main()
