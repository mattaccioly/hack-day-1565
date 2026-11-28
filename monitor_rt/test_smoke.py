"""Smoke tests rápidos (offline em Replay + contrato das ferramentas).

Uso:
    python3 -m monitor_rt.test_smoke
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from .api import app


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
    assert r.status_code == 401, r.text
    with patch("autenticacao.router.usuario_atual", new=AsyncMock(return_value={"id": "smoke", "papel": "operador"})):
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

    # Fogo Cruzado sem credenciais: responde indisponível, sem derrubar a rota
    from . import contexto as _ctx
    import os as _os

    if not _os.environ.get("FOGO_CRUZADO_EMAIL"):
        fc = _ctx.buscar_fogo_cruzado()
        assert fc["disponivel"] is False and fc["ocorrencias"] == []

    print("monitor_rt smoke tests OK!")


if __name__ == "__main__":
    run()
