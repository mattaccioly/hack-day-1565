"""Smoke tests rápidos (offline em Replay + contrato das ferramentas).

Uso:
    python3 -m monitor_rt.test_smoke
"""
from __future__ import annotations

import os

# offline: o teste roda no replay do caso adicional, sem a frota ao vivo da SMTR
os.environ.setdefault("RELOGIO_FONTE_PADRAO", "caso-adicional")
os.environ.setdefault("FROTA_AO_VIVO", "0")

from fastapi.testclient import TestClient  # noqa: E402

from .api import app  # noqa: E402


def run() -> None:
    client = TestClient(app)

    r = client.get("/health")
    assert r.status_code == 200, r.text
    h = r.json()
    assert h["status"] == "ok" and h["gtfs_linhas"] > 400

    # Replay caso adicional (linha 371 às 11h10 Rio = 14:10Z)
    r = client.get(
        "/rt/linha/371",
        params={
            "fonte": "caso-adicional",
            "hora_simulada": "2026-01-03T14:10:00Z",
            "incluir_tracado": "true",
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["servico"] == "371"
    assert d["resumo"]["frota_ativa"] > 0
    assert len(d["sentidos"]) >= 1

    # Eventos Nível 2
    r = client.get(
        "/rt/linha/371/eventos",
        params={"fonte": "caso-adicional", "hora_simulada": "2026-01-03T14:10:00Z"},
    )
    assert r.status_code == 200, r.text
    assert "eventos" in r.json()

    # Pontos próximos (Praça Seca)
    r = client.get("/rt/pontos-proximos", params={"lat": -22.8965, "lon": -43.3522, "raio": 500})
    assert r.status_code == 200, r.text
    assert r.json()["total"] > 0

    # Previsão no ponto
    stop_id = d["sentidos"][0]["paradas"][10]["stop_id"]
    r = client.get(
        f"/rt/ponto/{stop_id}",
        params={
            "servico": "371",
            "fonte": "caso-adicional",
            "hora_simulada": "2026-01-03T14:10:00Z",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["stop_id"] == stop_id

    # Alternativas no corredor (Cidadão + CCO)
    r = client.get("/rt/linha/371/alternativas", params={"stop_id": stop_id, "raio_m": 400})
    assert r.status_code == 200, r.text
    assert len(r.json()["alternativas"]) > 0

    # Alternativas com destino: só linhas que chegam lá, com o embarque antes do desembarque
    paradas = d["sentidos"][0]["paradas"]
    destino_id = paradas[min(25, len(paradas) - 1)]["stop_id"]
    r = client.get(
        "/rt/linha/371/alternativas",
        params={"stop_id": stop_id, "stop_id_destino": destino_id, "raio_m": 400, "limite": 20},
    )
    assert r.status_code == 200, r.text
    alt = r.json()
    assert alt["confere_destino"] is True and alt["linha_base_atende_destino"] is True
    for a in alt["alternativas"]:
        assert a["confere_destino"] and a["paradas_no_trecho"] > 0 and a["caminhada_destino_m"] <= 400
    # Sentido invertido (destino antes da origem no traçado): a linha base não serve nesse traçado
    r = client.get("/rt/linha/371/alternativas", params={"stop_id": destino_id, "stop_id_destino": stop_id})
    assert r.status_code == 200, r.text

    # Contexto externo não existe em replay (datas trocadas)
    r = client.get("/rt/linha/371/contexto", params={"fonte": "caso-adicional"})
    assert r.status_code == 200, r.text
    ctx = r.json()
    assert ctx["disponivel"] is False and ctx["simulado"] is False and ctx["alerta_chuva"] is False
    r = client.get("/rt/cco/impacto-clima", params={"fonte": "caso-adicional"})
    assert r.status_code == 200, r.text
    assert r.json()["disponivel"] is False and r.json()["zonas_afetadas"] == []

    # Schema de ferramentas para agentes: sem parâmetros de simulação e com permissão por agente
    r = client.get("/rt/ferramentas/schema")
    assert r.status_code == 200, r.text
    tools = r.json()["tools"]
    assert len(tools) >= 7
    for t in tools:
        assert t["agentes"], t["name"]
        assert not any(k.startswith("simular") for k in t["parameters"]["properties"]), t["name"]
    r = client.get("/rt/ferramentas/schema", params={"agente": "passageiro"})
    nomes = {t["name"] for t in r.json()["tools"]}
    assert "detectar_eventos_linha" not in nomes and "consultar_contexto_externo_linha" not in nomes
    assert "prever_chegadas_no_ponto" in nomes

    # Relógio e laço por minuto (Tarefa 1.2 + contrato docs/CONTRACTS.md)
    from . import ponte_triagem as _ponte

    _ponte.resetar_historico()
    recebidos: list[tuple[list[dict], str]] = []
    _ponte.definir_processar_teste(lambda evs, agora: recebidos.append((evs, agora)))
    try:
        r = client.get("/relogio")
        assert r.status_code == 200, r.text
        rel0 = r.json()
        assert set(rel0.keys()) == {"agora_utc", "agora_rio", "fonte", "rodando"}
        assert rel0["fonte"] == "caso-adicional"

        r_lin0 = client.get("/rt/linha/371")
        assert r_lin0.status_code == 200, r_lin0.text
        ref0 = r_lin0.json()["referencia_utc"]

        r = client.post("/relogio", json={"acao": "avancar", "minutos": 3})
        assert r.status_code == 200, r.text
        rel1 = r.json()
        assert rel1["agora_utc"] > rel0["agora_utc"]
        assert len(recebidos) == 3

        # Avançar o relógio muda a resposta de /rt/linha/371
        r_lin1 = client.get("/rt/linha/371")
        assert r_lin1.status_code == 200, r_lin1.text
        assert r_lin1.json()["referencia_utc"] == rel1["agora_utc"]
        assert r_lin1.json()["referencia_utc"] > ref0

        # Confere schema exato de 10 colunas de modelo-eventos.csv nos eventos enviados à triagem
        todos_evs = [ev for evs, _ in recebidos for ev in evs]
        for ev in todos_evs:
            assert tuple(ev.keys()) == _ponte.COLUNAS_EVENTOS_CSV

        # Play e pausar
        r = client.post("/relogio", json={"acao": "play"})
        assert r.status_code == 200 and r.json()["rodando"] is True
        r = client.post("/relogio", json={"acao": "pausar"})
        assert r.status_code == 200 and r.json()["rodando"] is False
    finally:
        _ponte.definir_processar_teste(None)

    # Fogo Cruzado sem credenciais: responde indisponível, sem derrubar a rota
    from . import contexto as _ctx
    import os as _os

    if not _os.environ.get("FOGO_CRUZADO_EMAIL"):
        fc = _ctx.buscar_fogo_cruzado()
        assert fc["disponivel"] is False and fc["ocorrencias"] == []

    # Feed GTFS-realtime de Vehicle Positions (protobuf + espelho JSON)
    p = {"fonte": "caso-adicional", "hora_simulada": "2026-01-03T14:10:00Z"}
    r = client.get("/gtfs-rt/vehicle-positions", params=p)
    assert r.status_code == 200 and r.headers["content-type"] == "application/x-protobuf", r.text
    assert len(r.content) > 0
    j = client.get("/gtfs-rt/vehicle-positions.json", params=p).json()
    assert j["header"]["gtfs_realtime_version"] == "2.0" and len(j["entity"]) > 0

    print("monitor_rt smoke tests OK!")


if __name__ == "__main__":
    run()
