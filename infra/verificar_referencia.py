"""Verify the imported network via the app loader and replay endpoints."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient

from infra.importar_referencia import extrair, hash_linhas
from monitor_rt.gtfs_index import IndiceRedeRT


def main():
    load_dotenv()
    report = json.loads(Path("supabase/importacao_referencia.json").read_text())
    os.environ["REDE_FONTE"] = "supabase"
    rede = IndiceRedeRT(fonte="supabase")
    assert rede.versao_rede == report["versao"], "Versão ativa diferente do relatório"
    assert rede.vel_global == report["velocidade_global_ms"]
    for table, rows in extrair(rede).items():
        assert len(rows) == report["contagens"][table], table
        assert hash_linhas(rows) == report["hashes"][table], f"Loader alterou dados de {table}"
    assert len(rede.servicos_por_stop) > 7000
    for sid, pontos in rede.pts_por_shape.items():
        svc = rede.info_shape[sid]["servico"]
        for _, stop, *_ in pontos:
            assert sid in rede.shapes_por_stop[stop]
            if svc:
                assert svc in rede.servicos_por_stop[stop]
    print("OK: loader reconstrói integralmente a rede e os índices espaciais", flush=True)

    from monitor_rt.api import app, get_rede
    get_rede.cache_clear()
    # Avoid a second download inside this same test; use the verified instance.
    from unittest.mock import patch
    with patch("monitor_rt.api.get_rede", return_value=rede):
        with TestClient(app) as api:
            health = api.get("/health")
            assert health.status_code == 200
            assert health.json()["rede_fonte"] == "supabase"
            assert health.json()["rede_versao"] == report["versao"]
        from monitor_rt.test_smoke import run
        run()
    print("OK: health, previsão, replay e alternativas usando a rede importada", flush=True)


if __name__ == "__main__":
    main()
