"""Smoke tests rápidos (offline em Replay + contrato das ferramentas).

Uso:
    python3 -m monitor_rt.test_smoke
"""
from __future__ import annotations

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

    # Schema de ferramentas para agentes
    r = client.get("/rt/ferramentas/schema")
    assert r.status_code == 200, r.text
    assert len(r.json()["tools"]) >= 7

    print("monitor_rt smoke tests OK!")


if __name__ == "__main__":
    run()
