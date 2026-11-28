"""Live integration check. Creates two temporary Auth users and removes them.

Run explicitly: python -m infra.verificar_supabase
Secrets are read from .env and are never printed.
"""
from __future__ import annotations

import os
import secrets
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi.testclient import TestClient


def verificar():
    load_dotenv()
    url = os.environ["SUPABASE_URL"].rstrip("/")
    public = os.environ["SUPABASE_PUBLISHABLE_KEY"]
    secret = os.environ["SUPABASE_SECRET_KEY"]
    users = []
    tokens = []
    marker = uuid4().hex
    with httpx.Client(base_url=url, timeout=20) as client:
        def request(method, path, *, key=public, token=None, **kwargs):
            headers = {"apikey": key}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            headers.update(kwargs.pop("headers", {}))
            return client.request(method, path, headers=headers, **kwargs)

        try:
            settings = request("GET", "/auth/v1/settings")
            assert settings.status_code == 200, f"Auth settings: HTTP {settings.status_code}"
            assert settings.json()["external"]["email"], "Email provider is disabled"
            print("OK: URL, publishable key e provedor de e-mail")
            for i in range(2):
                email = f"verificacao-{marker}-{i}@example.com"
                password = secrets.token_urlsafe(28)
                response = request("POST", "/auth/v1/admin/users", key=secret, json={
                    "email": email, "password": password, "email_confirm": True,
                    "user_metadata": {"nome": "Verificação temporária", "papel": "admin"},
                })
                assert response.status_code in (200, 201), f"Create test user: HTTP {response.status_code}"
                user = response.json()
                users.append(user["id"])
                response = request("POST", "/auth/v1/token?grant_type=password", json={"email": email, "password": password})
                assert response.status_code == 200, f"Sign in: HTTP {response.status_code}"
                tokens.append(response.json()["access_token"])
                profile = request("GET", "/rest/v1/perfis?select=id,papel", token=tokens[-1])
                assert profile.status_code == 200
                assert profile.json() == [{"id": users[-1], "papel": "passageiro"}], "Profile/role isolation failed"
            print("OK: chave secreta, criação de perfil, login e bloqueio de promoção via metadata")

            response = request("POST", "/rest/v1/rotinas", token=tokens[0], json={
                "servico": "371", "stop_embarque": "teste-embarque", "stop_destino": "teste-destino",
            }, headers={"Prefer": "return=representation"})
            assert response.status_code == 201, f"Create routine: HTTP {response.status_code}"
            routine = response.json()[0]
            own = request("GET", f"/rest/v1/rotinas?id=eq.{routine['id']}", token=tokens[0])
            other = request("GET", f"/rest/v1/rotinas?id=eq.{routine['id']}", token=tokens[1])
            assert len(own.json()) == 1 and other.json() == []
            moved = request("PATCH", f"/rest/v1/rotinas?id=eq.{routine['id']}", token=tokens[0], json={"usuario_id": users[1]})
            assert moved.status_code in (401, 403), "Routine ownership could be changed"
            escalated = request("PATCH", f"/rest/v1/perfis?id=eq.{users[0]}", token=tokens[0], json={"papel": "admin"})
            assert escalated.status_code in (401, 403), "Role could be self-promoted"
            for table in ("eventos", "cartoes", "decisoes", "alertas", "modos"):
                response = request("GET", f"/rest/v1/{table}?limit=1", token=tokens[0])
                assert response.status_code in (401, 403), f"Operational table exposed: {table}"
            print("OK: RLS entre usuários, propriedade da rotina e tabelas operacionais privadas")

            from monitor_rt.api import app
            with TestClient(app) as api:
                assert api.get("/conta").status_code == 200
                config = api.get("/auth/config").json()
                assert "secret" not in str(config).lower()
                assert api.get("/auth/me").status_code == 401
                assert api.get("/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
                headers = {"Authorization": f"Bearer {tokens[0]}"}
                assert api.get("/auth/me", headers=headers).json()["papel"] == "passageiro"
                assert len(api.get("/rotinas", headers=headers).json()) == 1
                for path, method in (("/fila", "GET"), ("/fila/", "GET"), ("/decisao", "POST"), ("/modos", "POST"), ("/relogio", "POST"), ("/rt/cco/impacto-clima", "GET")):
                    assert api.request(method, path).status_code == 401, path
                    assert api.request(method, path, headers=headers).status_code == 403, path
                promoted = request("PATCH", f"/rest/v1/perfis?id=eq.{users[0]}", key=secret, json={"papel": "operador"})
                assert promoted.status_code in (200, 204)
                # The current root checkout may not yet have /fila implemented.
                # In either case the guard must now let the operator reach routing.
                assert api.get("/fila", headers=headers).status_code not in (401, 403)
            print("OK: API valida token, bloqueia passageiro e permite operador")

            if os.getenv("DATABASE_URL"):
                from triagem import db
                event_id = f"verificacao-{marker}"
                card_id = alert_id = None
                try:
                    assert db.salvar_evento({"id_evento": event_id, "tipo": "buraco", "servico": "371", "evidencia": {"teste": True}})
                    assert not db.salvar_evento({"id_evento": event_id})
                    db.salvar_triagem({"id_evento": event_id, "recomendacao": "avisar"})
                    assert db.get_triagem(event_id)["recomendacao"] == "avisar"
                    db.registrar_ferramenta(event_id, "teste", {}, "ok", True, 1)
                    assert db.listar_ferramentas(event_id)[0]["ok"] is True
                    card_id = db.criar_cartao({"id_evento": event_id, "tipo": "buraco", "servico": "371", "classe": "rotina"})
                    alert_id = db.publicar_alerta({"id_evento": event_id, "tipo": "buraco", "servico": "371", "stop_ids": ["001"], "texto": "Verificação"})
                    assert db.get_alerta(alert_id)["stop_ids"] == ["001"]
                    db.registrar_decisao(card_id, "aceitar", "Verificação", "teste", db.agora_utc())
                    assert db.get_cartao(card_id, interno=True)["acao"] == "aceitar"
                finally:
                    for table in ("decisoes", "acoes", "cartoes", "alertas", "chamadas_ferramenta", "triagens", "eventos"):
                        column = "id_evento"
                        db._exec(f"DELETE FROM {table} WHERE {column} = ?", (event_id,))
                    db._con().close()
                print("OK: PostgreSQL grava evento, triagem, ferramenta, cartão, alerta e decisão")
        finally:
            failures = []
            for user_id in users:
                response = request("DELETE", f"/auth/v1/admin/users/{user_id}", key=secret)
                if response.status_code not in (200, 204):
                    failures.append(user_id)
            if failures:
                raise RuntimeError(f"Remova contas temporárias: {failures}")
            print("OK: contas temporárias removidas")


if __name__ == "__main__":
    verificar()
