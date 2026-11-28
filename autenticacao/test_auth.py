"""Authorization boundary tests, without network or production credentials."""
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from autenticacao.router import ProtegerOperacao, router


class AutorizacaoTest(unittest.TestCase):
    def setUp(self):
        self.papel = "passageiro"
        app = FastAPI()
        app.include_router(router)
        app.add_middleware(ProtegerOperacao)

        @app.get("/fila")
        def fila():
            return {"ok": True}

        self.client = TestClient(app)

        async def upstream(method, path, token=None, **kwargs):
            from fastapi import HTTPException
            if token != "valid":
                raise HTTPException(401, "Sessão inválida")
            if path == "/auth/v1/user":
                return {"id": "usuario", "email": "usuario@example.com", "user_metadata": {"papel": "admin"}}
            return [{"id": "usuario", "nome": "Teste", "papel": self.papel}]

        self.patch = patch("autenticacao.router.requisicao_supabase", upstream)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.client.close()

    def test_anonimo_e_token_invalido(self):
        for path, method in (("/fila", "GET"), ("/fila/", "GET"), ("/decisao", "POST"), ("/modos", "GET"), ("/relogio", "POST"), ("/rt/cco/impacto-clima", "GET")):
            with self.subTest(path=path):
                self.assertEqual(self.client.request(method, path).status_code, 401)
                self.assertEqual(self.client.request(method, path, headers={"Authorization": "Bearer invalid"}).status_code, 401)

    def test_papel_do_banco_define_acesso(self):
        headers = {"Authorization": "Bearer valid"}
        self.assertEqual(self.client.get("/fila", headers=headers).status_code, 403)
        self.papel = "operador"
        self.assertEqual(self.client.get("/fila", headers=headers).status_code, 200)
        self.papel = "passageiro"
        self.assertEqual(self.client.get("/fila", headers=headers).status_code, 403)

    def test_token_nao_vaza_na_resposta(self):
        response = self.client.get("/auth/me", headers={"Authorization": "Bearer valid"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("token", response.json())
        self.assertEqual(response.json()["papel"], "passageiro")


if __name__ == "__main__":
    unittest.main()
