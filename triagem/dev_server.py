"""App local para testar a triagem sem editar monitor_rt/api.py.

Uso: uvicorn triagem.dev_server:app --port 8001
"""
from __future__ import annotations

from monitor_rt.api import app

from .router import router

# Se o api.py já incluir o roteador (tarefa 1.5), não inclui de novo.
if not any(getattr(r, "path", None) == "/fila" for r in app.routes):
    app.include_router(router)
