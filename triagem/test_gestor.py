"""Testes da persona GESTOR (fila, decisão, modos), sem rede e sem modelo de linguagem.

Uso:
    python3 -m triagem.test_gestor

Cada caso roda isolado (banco limpo), com eventos montados à mão e o agente trocado por uma
triagem fixa. Complementa o test_fluxo (que percorre o replay inteiro): aqui ficam as bordas
que o operador encontra na tela. Imprime OK/FALHOU por caso e sai com código 1 se algum falhar.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback

_TMP = tempfile.mkdtemp(prefix="triagem-gestor-")
os.environ["TRIAGEM_DB"] = os.path.join(_TMP, "triagem.db")
os.environ.pop("TRIAGEM_FONTE", None)

from fastapi.testclient import TestClient  # noqa: E402

import triagem  # noqa: E402
import triagem.agente as agente  # noqa: E402
from monitor_rt.api import app  # noqa: E402
from triagem import db  # noqa: E402

AGORA = "2026-01-03T13:11:00Z"
DESCRICAO = "Veículo SA-01581 da linha 371 (Praça da República) a 208 m do traçado n2a4 por 3 registros"
_n = 0


def evento(tipo: str, **extra) -> dict:
    global _n
    _n += 1
    return {"id_evento": f"ev-g{_n:03d}", "tipo": tipo, "servico": "371", "stop_id": f"4124O0000{_n % 10}C0",
            "id_veiculo": f"SA-9{_n:04d}", "descricao": DESCRICAO, "confianca": 0.7, "detectado_em": AGORA, **extra}


def triagem_fixa(**campos):
    def _f(ev: dict, agora_utc: str, *, fonte=None) -> dict:
        base = {
            "id_evento": str(ev["id_evento"]), "avaliado_em": agora_utc, "modelo_triagem": "regra-de-teste",
            "confianca_triagem": 0.9, "recomendacao": "avisar", "texto_sugerido": "Linha 371 com atraso.",
            "justificativa": "teste", "agrupa": [], "prioridade": 0.5, "nivel_comunicacao": "ativo",
            "classe": "rotina", "qualidade_ok": True, "seguranca": False, "simulado": False,
            "ferramentas_usadas": [], "ferramentas_ok": True, "sem_triagem": False,
        }
        return {**base, **campos}
    return _f


def processar(ev: dict, **tri) -> dict:
    """Roda o laço com um evento e devolve o cartão aberto dele (ou None)."""
    agente.triar = triagem_fixa(**tri)
    triagem.processar([ev], AGORA)
    return db.cartao_do_evento(ev["id_evento"])


CASOS = []


def caso(f):
    CASOS.append(f)
    return f


# ---------------------------------------------------------------- casos

@caso
def nao_avisar_chega_sem_texto(c):
    """O cartão "não avisar" não pode mostrar o texto do detector como sugestão de aviso."""
    ct = processar(evento("desvio"), recomendacao="nao_avisar", texto_sugerido="")
    assert ct["lista"] == "subiram"
    assert ct["texto_sugerido"] == "", f"texto do detector virou sugestão: {ct['texto_sugerido']!r}"


@caso
def ajustar_sem_texto_nao_publica_jargao(c):
    """Ajustar um "não avisar" sem escrever nada não pode publicar ID de veículo para o passageiro."""
    ct = processar(evento("comboio"), recomendacao="nao_avisar", texto_sugerido="")
    r = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "ajustar", "texto_final": "", "operador": "G"})
    alerta = r.json().get("alerta") if r.status_code == 200 else None
    assert not alerta or "SA-01581" not in alerta["texto"], f"publicou: {alerta['texto']!r}"


@caso
def ajustar_sem_mudar_texto_nao_conta_como_ajuste(c):
    """"Ajustar" sem texto novo é um "aceitar": não deve derrubar a concordância do tipo."""
    ct = processar(evento("buraco"))
    r = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "ajustar", "texto_final": None, "operador": "G"})
    assert r.status_code == 422 or r.json()["decisao"]["decisao_humana"] == "aceitou", r.json()["decisao"]


@caso
def corrigir_sem_mudar_conta_como_manter(c):
    c.post("/modos", json={"tipo": "atraso", "modo": "supervisionado", "operador": "G"})
    ct = processar(evento("atraso"))
    d = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "corrigir", "texto_final": ct["texto_sugerido"],
                                 "operador": "G"}).json()
    assert d["decisao"]["decisao_humana"] == "aceitou" and d["alerta"]["status"] == "ativo", d["decisao"]


@caso
def tempo_ate_alerta_conta_a_triagem(c):
    """No replay o relógio fica parado no minuto: o indicador precisa somar o tempo real da triagem."""
    import time as _t
    def lento(ev, agora_utc, *, fonte=None):
        _t.sleep(1.2)
        return triagem_fixa()(ev, agora_utc)
    agente.triar = lento
    ev = evento("buraco", detectado_em=AGORA)
    triagem.processar([ev], AGORA)
    t = c.get("/indicadores").json()["tempo_ate_alerta_s"]
    assert t is not None and 0 < t <= 120, t


@caso
def decisao_exige_operador(c):
    """Sem nome do operador a decisão não tem dono na auditoria (decisoes.csv)."""
    ct = processar(evento("buraco"))
    r = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "aceitar", "operador": "  "})
    assert r.status_code == 422, f"aceitou operador vazio ({r.status_code})"


@caso
def rejeitar_avisar_nao_publica(c):
    ct = processar(evento("buraco"))
    d = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "rejeitar", "operador": "G"}).json()
    assert d["decisao"]["decisao_humana"] == "rejeitou" and d["alerta"] is None
    assert c.get("/avisos").json() == []


@caso
def ajustar_publica_texto_do_gestor_cortado(c):
    ct = processar(evento("buraco"))
    longo = "Linha 371 para Praça Seca com atraso. " * 10
    d = c.post("/decisao", json={"id_cartao": ct["id"], "acao": "ajustar", "texto_final": longo, "operador": "G"}).json()
    assert d["alerta"]["selo"] == "confirmado" and d["alerta"]["texto"].startswith("Linha 371 para Praça Seca")
    assert len(d["alerta"]["texto"]) <= 200, len(d["alerta"]["texto"])


@caso
def supervisionado_publica_so_com_confianca(c):
    c.post("/modos", json={"tipo": "atraso", "modo": "supervisionado", "operador": "G"})
    alto = processar(evento("atraso"), confianca_triagem=0.9)
    baixo = processar(evento("atraso"), confianca_triagem=0.7)
    assert alto["lista"] == "revisar" and db.alerta_ativo_do_evento(alto["id_evento"])["selo"] == "automatico"
    assert baixo["lista"] == "subiram" and "confiança" in (baixo.get("motivo_destino") or ""), baixo.get("motivo_destino")


@caso
def dado_ruim_nunca_sai_sozinho(c):
    c.post("/modos", json={"tipo": "buraco", "modo": "autonomo", "operador": "G"})
    ct = processar(evento("buraco"), qualidade_ok=False)
    assert ct["lista"] == "subiram" and c.get("/avisos").json() == []


@caso
def critico_sobe_mesmo_em_autonomo(c):
    c.post("/modos", json={"tipo": "buraco", "modo": "autonomo", "operador": "G"})
    ct = processar(evento("buraco"), classe="critico")
    assert ct["lista"] == "criticos"
    assert c.post("/decisao", json={"id_cartao": ct["id"], "acao": "aceitar", "operador": "G"}).status_code == 422


@caso
def seguranca_vira_critico(c):
    ct = processar(evento("atraso"), seguranca=True)
    assert ct["lista"] == "criticos"


@caso
def reserva_sem_modelo_nunca_publica(c):
    c.post("/modos", json={"tipo": "atraso", "modo": "autonomo", "operador": "G"})
    ct = processar(evento("atraso"), sem_triagem=True, justificativa="sem triagem: tempo esgotado (8 s)")
    assert ct["lista"] == "subiram" and c.get("/avisos").json() == []


@caso
def retiradas_derrubam_o_modo(c):
    """Gestor retira 5 alertas automáticos seguidos → o agente desce o tipo para assistido."""
    db.definir_agora(AGORA)  # o laço já rodou: a troca fica no relógio do replay
    _cinco_retiradas_e_confere(c)


@caso
def retiradas_derrubam_o_modo_depois_do_replay_recomecar(c):
    """Gestor sobe o modo às 13:30 do replay; o replay recomeça em 13:11 e ele retira 5 alertas.
    A troca de modo ficou "no futuro" do relógio e a janela de decisões não vê nenhuma retirada."""
    db.definir_agora("2026-01-03T13:30:00Z")
    _cinco_retiradas_e_confere(c)


@caso
def retiradas_derrubam_o_modo_trocado_antes_do_laco(c):
    """Gestor sobe o modo logo que o servidor liga (relógio real) e depois o laço roda no replay."""
    db.definir_agora(None)
    _cinco_retiradas_e_confere(c)


def _cinco_retiradas_e_confere(c):
    c.post("/modos", json={"tipo": "atraso", "modo": "supervisionado", "operador": "G"})
    for _ in range(5):
        ct = processar(evento("atraso"))
        assert ct["lista"] == "revisar"
        assert c.post("/decisao", json={"id_cartao": ct["id"], "acao": "retirar", "operador": "G"}).status_code == 200
    processar(evento("atraso"))  # o laço seguinte aplica reduzir_autonomia
    assert c.get("/modos").json()["atraso"]["modo"] == "assistido", c.get("/modos").json()["atraso"]


@caso
def fila_mais_novo_primeiro(c):
    a = processar(evento("buraco"))
    triagem.processar([], "2026-01-03T13:12:00Z")
    agente.triar = triagem_fixa()
    ev = evento("buraco", stop_id="4124O00099C0")
    triagem.processar([ev], "2026-01-03T13:12:00Z")
    ids = [x["id"] for x in c.get("/fila").json()["subiram"]]
    assert ids.index(db.cartao_do_evento(ev["id_evento"])["id"]) < ids.index(a["id"]), ids


def run() -> int:
    falhas = 0
    with TestClient(app) as c:
        for f in CASOS:
            db.limpar()
            triagem._ultimo_agora = None
            try:
                f(c)
                print(f"OK      {f.__name__}")
            except Exception as exc:
                falhas += 1
                msg = str(exc) or traceback.format_exc(limit=1).strip().splitlines()[-1]
                print(f"FALHOU  {f.__name__}: {msg}")
    print(f"\n{len(CASOS) - falhas}/{len(CASOS)} casos do gestor OK")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(run())
