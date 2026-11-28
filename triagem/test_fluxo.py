"""Teste do fluxo único da aplicação, de ponta a ponta, sem rede e sem modelo de linguagem.

Uso:
    python3 -m triagem.test_fluxo

Roda o app inteiro em processo (o mesmo `monitor_rt.api:app` do deploy), no replay do caso adicional,
com banco temporário. O agente de triagem é trocado por uma regra fixa e o agente do passageiro fica
na regra de base, para o resultado não depender de chave nem de rede. Os agentes de verdade são
conferidos à mão (ver "Como testar" no README).

Cobre: relógio → detectores → triagem.processar → fila → decisão do operador → /avisos → agente do
passageiro → feedback → ciclo do alerta (um buraco é uma situação só) → modo supervisionado (publica
sozinho, operador revisa e retira) → caso crítico (enviar, acoes) → indicadores → decisoes.csv.
"""
from __future__ import annotations

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="triagem-fluxo-")
os.environ["TRIAGEM_DB"] = os.path.join(_TMP, "triagem.db")  # antes de importar triagem.db
os.environ.pop("TRIAGEM_FONTE", None)
os.environ.setdefault("RELOGIO_FONTE_PADRAO", "caso-adicional")  # offline, sem a frota ao vivo
os.environ.setdefault("FROTA_AO_VIVO", "0")

from fastapi.testclient import TestClient  # noqa: E402

import passageiro.agente as agente_passageiro  # noqa: E402
import triagem.agente as agente_triagem  # noqa: E402
from monitor_rt.api import app  # noqa: E402
from triagem import ciclo, criticos, db, exportar  # noqa: E402

INICIO = "2026-01-03T13:10:00Z"  # 10:10 no Rio; às 10:11 há buraco, comboio, atraso e desvio na 371
CHAVES_CARTAO = {
    "id", "id_evento", "classe", "tipo", "servico", "modo", "recomendacao", "confianca_triagem",
    "texto_sugerido", "justificativa", "ferramentas_usadas", "solucao_proposta", "casos_parecidos",
    "simulado", "criado_em",
}
CHAVES_ALERTA = {
    "id", "id_evento", "tipo", "servico", "stop_ids", "texto", "nivel_comunicacao", "selo",
    "simulado", "status", "publicado_em", "atualizado_em", "proximo_onibus_min",
}
CHAVES_PASSAGEIRO = {"avisar", "hora_de_sair", "texto", "chance_de_pegar", "alternativa", "motivo", "ferramentas_usadas"}
ROTINA = {"servico": "371", "stop_embarque": "4124O00003C0", "stop_destino": "4124O00004C0",
          "caminhada_min": 4, "folga_min": 2}


def _triagem_fixa(evento: dict, agora_utc: str, *, fonte=None) -> dict:
    """Regra no lugar do modelo: avisa buraco e atraso, cala comboio e desvio."""
    avisa = evento.get("tipo") in ("buraco", "atraso", "viagem_nao_saiu")
    return {
        "id_evento": str(evento["id_evento"]), "avaliado_em": agora_utc, "modelo_triagem": "regra-de-teste",
        "confianca_triagem": 0.9, "recomendacao": "avisar" if avisa else "nao_avisar",
        "texto_sugerido": f"Linha {evento.get('servico')} com {evento.get('tipo')}." if avisa else "",
        "justificativa": "regra fixa do teste de fluxo", "agrupa": [], "prioridade": 0.5,
        "nivel_comunicacao": "ativo", "classe": "rotina", "qualidade_ok": True, "seguranca": False,
        "simulado": False, "ferramentas_usadas": [], "ferramentas_ok": True, "sem_triagem": False,
        "destino": None, "motivo_destino": None,
    }


def _todos_os_cartoes(tipo: str) -> list[dict]:
    return db._query("SELECT * FROM cartoes WHERE tipo = ? ORDER BY seq", (tipo,))


def run() -> None:
    agente_triagem.triar = _triagem_fixa
    agente_passageiro._agente_llm = lambda *a, **k: None
    db.limpar()

    with TestClient(app) as c:
        def avancar(minutos: int = 1) -> dict:
            r = c.post("/relogio", json={"acao": "avancar", "minutos": minutos})
            assert r.status_code == 200, r.text
            return r.json()

        def decidir(id_cartao: str, acao: str, texto: str | None = None, espera: int = 200) -> dict:
            r = c.post("/decisao", json={"id_cartao": id_cartao, "acao": acao, "texto_final": texto, "operador": "Teste"})
            assert r.status_code == espera, (r.status_code, r.text)
            return r.json()

        # 0. Telas e documentação no mesmo endereço
        for caminho in ("/", "/gestao/", "/passageiro/", "/operador/", "/docs", "/assets/comum.js"):
            assert c.get(caminho).status_code == 200, caminho

        # 1. Relógio → detectores → triagem → fila
        r = c.post("/relogio", json={"acao": "resetar", "fonte": "caso-adicional", "hora_utc": INICIO})
        assert r.status_code == 200 and r.json()["fonte"] == "caso-adicional", r.text
        assert avancar()["eventos_novos"] > 0
        fila = c.get("/fila").json()
        assert set(fila) == {"criticos", "subiram", "revisar"}
        assert fila["subiram"] and not fila["revisar"], "em assistido tudo sobe para o operador"
        for cartao in fila["subiram"]:
            assert CHAVES_CARTAO <= set(cartao), set(cartao) ^ CHAVES_CARTAO
            assert cartao["modo"] == "assistido" and cartao["servico"] == "371"
        assert c.get("/avisos").json() == [], "nada sai sozinho em assistido"

        # 2. Operador aceita o buraco → alerta confirmado em /avisos
        buracos = [x for x in fila["subiram"] if x["tipo"] == "buraco"]
        assert len(buracos) == 1, f"um buraco, um cartão (vieram {len(buracos)})"
        d = decidir(buracos[0]["id"], "aceitar")
        assert d["decisao"]["decisao_humana"] == "aceitou"
        alerta = d["alerta"]
        assert CHAVES_ALERTA <= set(alerta) and alerta["selo"] == "confirmado" and alerta["status"] == "ativo"
        assert [a["id"] for a in c.get("/avisos", params={"servico": "371"}).json()] == [alerta["id"]]
        assert c.get("/avisos", params={"stop_id": alerta["stop_ids"][0]}).json()
        assert c.get("/avisos", params={"servico": "999"}).json() == []

        # 3. Erros da decisão: repetida, cartão que não existe, ação de outra lista
        decidir(buracos[0]["id"], "aceitar", espera=409)
        decidir("ct-999", "aceitar", espera=404)
        outro = next(x for x in fila["subiram"] if x["tipo"] != "buraco")
        decidir(outro["id"], "enviar", espera=422)

        # 4. Operador concorda com um "não avisar" (nada publica) e discorda de outro (publica o texto dele)
        calados = [x for x in fila["subiram"] if x["recomendacao"] == "nao_avisar"]
        assert len(calados) >= 2
        assert decidir(calados[0]["id"], "aceitar")["alerta"] is None
        pub = decidir(calados[1]["id"], "rejeitar", "Linha 371 com ônibus juntos. Pode haver espera maior.")
        assert pub["decisao"]["decisao_humana"] == "rejeitou" and pub["alerta"]["selo"] == "confirmado"

        # 5. Agente do passageiro vê o alerta publicado (formato do contrato)
        r = c.post("/agente/passageiro", json={"rotina": ROTINA})
        assert r.status_code == 200, r.text
        p = r.json()
        assert CHAVES_PASSAGEIRO <= set(p), CHAVES_PASSAGEIRO - set(p)
        assert p["avisar"] is True and p["aviso"]["id"] in {alerta["id"], pub["alerta"]["id"]}
        assert {f["nome"] for f in p["ferramentas_usadas"]} >= {"prever_chegadas_no_ponto", "consultar_avisos"}
        assert p["decidido_por"] == "regra" and 0 <= p["chance_de_pegar"] <= 1

        # 6. Feedback anônimo
        fb = {"servico": "371", "stop_id": ROTINA["stop_embarque"], "tipo": "nao_passou"}
        assert c.post("/feedback", json=fb).json() == {"ok": True}
        assert c.post("/feedback", json={**fb, "tipo": "outro"}).status_code == 422
        assert db.contar_feedback("371", ROTINA["stop_embarque"], None) == 1

        # 7. Ciclo do alerta: o buraco anda pela rota e continua sendo a mesma situação
        avancar(3)
        assert len(_todos_os_cartoes("buraco")) == 1, "o mesmo buraco não abre cartão novo a cada minuto"
        vivo = db.get_alerta(alerta["id"])
        assert vivo["status"] == "ativo", "o alerta segue no ar enquanto o buraco existe"
        assert vivo["stop_ids"][0] == alerta["stop_ids"][0] and len(vivo["stop_ids"]) >= len(alerta["stop_ids"])
        # ... e encerra sozinho quando a situação some por 2 minutos do relógio
        sit = db.situacao_do_evento(alerta["id_evento"])
        depois = ciclo.menos(db.agora_utc(), -600)
        db.salvar_situacao(sit["chave"], visto_em=db.agora_utc())
        assert alerta["id"] in ciclo.encerrar(depois)
        assert db.get_alerta(alerta["id"])["status"] == "encerrado"

        # 8. Modo supervisionado: o alerta sai sozinho e o operador revisa depois
        r = c.post("/modos", json={"tipo": "atraso", "modo": "supervisionado", "operador": "Teste"})
        assert r.status_code == 200 and r.json()["atraso"]["modo"] == "supervisionado"
        revisar = []
        for _ in range(12):
            avancar()
            revisar = [x for x in c.get("/fila").json()["revisar"] if x["tipo"] == "atraso"]
            if revisar:
                break
        assert revisar, "em 12 minutos de replay deveria haver um atraso novo publicado sozinho"
        auto = db.alerta_ativo_do_evento(revisar[0]["id_evento"])
        assert auto and auto["selo"] == "automatico"
        retirado = decidir(revisar[0]["id"], "retirar")
        assert retirado["alerta"]["status"] == "retirado"
        assert auto["id"] not in [a["id"] for a in c.get("/avisos").json()]

        # 9. Caso crítico (gatilho SIMULADO e rotulado): sempre com uma pessoa, em qualquer modo
        critico = criticos.injetar_demo(servico="371")
        assert critico and critico["lista"] == "criticos" and critico["simulado"] is True
        sol = critico["solucao_proposta"]
        assert sol["envio"] and sol["alerta_publico"].startswith("SIMULADO") and sol["situacao"]
        decidir(critico["id"], "aceitar", espera=422)
        enviado = decidir(critico["id"], "enviar")
        assert enviado["alerta"]["selo"] == "confirmado" and enviado["alerta"]["simulado"] is True
        assert [a["acao"] for a in db.listar_acoes()] == ["enviar"]

        # 10. Indicadores e modos no formato do contrato
        ind = c.get("/indicadores").json()
        assert set(ind) == {"concordancia", "retirada", "tempo_ate_alerta_s", "previsao_2min", "n_decisoes"}
        assert ind["n_decisoes"] == 4 and 0 < ind["concordancia"] < 1 and ind["retirada"] == 1.0
        assert ind["tempo_ate_alerta_s"] is not None and ind["tempo_ate_alerta_s"] <= 120, "meta: alerta em até 2 min"
        assert 0.78 < ind["previsao_2min"] < 1, "métrica do modelo no ar (teste cego), não a reserva do v1"
        modos = c.get("/modos").json()
        assert set(modos) == set(db.TIPOS)
        assert set(modos["buraco"]) == {"modo", "teto", "concordancia", "retirada", "n", "proposta"}

        # 11. decisoes.csv: só decisões de pessoas, um id_evento por linha, sem o caso crítico
        linhas = exportar.linhas()
        assert len(linhas) == 4 and all(set(l) == set(exportar.CABECALHO) for l in linhas)
        assert {l["decisao_humana"] for l in linhas} == {"aceitou", "rejeitou"}
        assert all(l["operador"] == "Teste" and l["modelo_triagem"] == "regra-de-teste" for l in linhas)
        assert critico["id_evento"] not in {l["id_evento"] for l in linhas}
        calou = [l for l in linhas if l["recomendacao"] == "nao_avisar"]
        assert calou and all(l["texto_sugerido"] == "" for l in calou), "no 'não avisar' o agente não sugere texto"
        assert any(l["texto_final"] for l in calou if l["decisao_humana"] == "rejeitou"), "texto do operador que discordou"
        r = c.get("/decisoes.csv")  # o mesmo conteúdo, baixável pelo link público
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        corpo = r.text.splitlines()
        assert corpo[0] == ",".join(exportar.CABECALHO) and len(corpo) == 1 + len(linhas)

        # 12. Bônus: feed GTFS-realtime no instante do relógio
        feed = c.get("/gtfs-rt/vehicle-positions.json").json()
        assert feed["header"]["gtfs_realtime_version"] == "2.0" and feed["entity"]

        # 13. O replay recomeça (o relógio volta): nova rodada, a fila enche de novo
        fila_antes = {x["id"] for lista in c.get("/fila").json().values() for x in lista}
        avisos_antes = {a["id"] for a in c.get("/avisos").json()}
        assert fila_antes and avisos_antes
        r = c.post("/relogio", json={"acao": "resetar", "fonte": "caso-adicional", "hora_utc": INICIO})
        assert r.status_code == 200, r.text
        avancar()
        fila_nova = c.get("/fila").json()
        ids_novos = {x["id"] for lista in fila_nova.values() for x in lista}
        assert [x for x in fila_nova["subiram"] if x["tipo"] == "buraco"], "na nova rodada o buraco volta a subir"
        assert not fila_antes & ids_novos, "os cartões sem decisão da rodada anterior saem da fila"
        assert not avisos_antes & {a["id"] for a in c.get("/avisos").json()}, "os alertas da rodada anterior encerram"
        assert len(exportar.linhas()) == 4, "as decisões já registradas ficam"
        decidir(sorted(fila_antes)[0], "aceitar", espera=409)

    print("triagem: teste do fluxo único OK!")


if __name__ == "__main__":
    run()
