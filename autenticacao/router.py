from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

router = APIRouter(tags=["Conta"])
bearer = HTTPBearer(auto_error=False)


def configuracao():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if not url or not key:
        raise HTTPException(503, "Autenticação indisponível: configure o Supabase no servidor.")
    return url, key


async def requisicao_supabase(method, path, token=None, **kwargs):
    url, key = configuracao()
    headers = {"apikey": key}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    headers.update(kwargs.pop("headers", {}))
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.request(method, url + path, headers=headers, **kwargs)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Não foi possível acessar o Supabase.") from exc
    if response.status_code in (401, 403):
        raise HTTPException(401, "Sessão inválida ou expirada.", headers={"WWW-Authenticate": "Bearer"})
    if response.is_error:
        raise HTTPException(502, "O Supabase não conseguiu atender esta solicitação.")
    return response.json() if response.content else None


async def usuario_atual(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(401, "Entre na sua conta para continuar.", headers={"WWW-Authenticate": "Bearer"})
    token = credentials.credentials
    # Validate with Auth; never trust a decoded but unverified JWT or user metadata.
    usuario = await requisicao_supabase("GET", "/auth/v1/user", token)
    perfis = await requisicao_supabase(
        "GET", "/rest/v1/perfis", token,
        params={"id": f"eq.{usuario['id']}", "select": "id,nome,papel"},
    )
    perfil = perfis[0] if perfis else {"nome": "", "papel": "passageiro"}
    return {"id": usuario["id"], "email": usuario.get("email"), **perfil, "token": token}


def rota_operador(path: str, method: str) -> bool:
    path = path.rstrip("/")
    return (
        path in {"/fila", "/decisao", "/modos"}
        or path.startswith("/rt/cco/")
        or (path == "/relogio" and method != "GET")
    )


class ProtegerOperacao(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Also normalizes encoded slashes (ASGI path is decoded), trailing slashes
        # and optional HEAD routes, so alternate spellings cannot bypass the check.
        if request.method != "OPTIONS" and rota_operador(request.url.path, request.method):
            value = request.headers.get("authorization", "")
            scheme, _, token = value.partition(" ")
            try:
                credentials = HTTPAuthorizationCredentials(scheme=scheme, credentials=token) if scheme.lower() == "bearer" and token else None
                usuario = await usuario_atual(credentials)
                if usuario["papel"] not in {"operador", "admin"}:
                    raise HTTPException(403, "Acesso restrito a operadores.")
                request.state.usuario = usuario
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
        return await call_next(request)


@router.get("/conta", include_in_schema=False)
def pagina_conta():
    return FileResponse(Path(__file__).parent / "static" / "conta.html")


@router.get("/auth/config")
def config_publica():
    url, key = configuracao()
    return {"url": url, "publishable_key": key}


@router.get("/auth/me")
async def minha_conta(usuario=Depends(usuario_atual)):
    return {k: v for k, v in usuario.items() if k != "token"}


class Rotina(BaseModel):
    nome: str = Field(default="Minha rotina", min_length=1, max_length=120)
    servico: str = Field(min_length=1, max_length=80)
    stop_embarque: str = Field(min_length=1, max_length=120)
    stop_destino: str = Field(min_length=1, max_length=120)
    caminhada_min: int = Field(default=4, ge=0, le=180)
    folga_min: int = Field(default=2, ge=0, le=180)


@router.get("/rotinas")
async def listar_rotinas(usuario=Depends(usuario_atual)):
    return await requisicao_supabase("GET", "/rest/v1/rotinas", usuario["token"], params={"select": "*", "order": "criado_em.desc"})


@router.post("/rotinas", status_code=201)
async def salvar_rotina(rotina: Rotina, usuario=Depends(usuario_atual)):
    return await requisicao_supabase(
        "POST", "/rest/v1/rotinas", usuario["token"],
        json={**rotina.model_dump(), "usuario_id": usuario["id"]},
        headers={"Prefer": "return=representation"},
    )
