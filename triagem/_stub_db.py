"""Stub do banco da triagem, só até o triagem/db.py (tarefa 2.1, agente A) existir.

Mesmos nomes da "Interface interna" de triagem/PROMPTS.md. Grava de verdade em SQLite
(arquivo próprio, TRIAGEM_STUB_DB, padrão triagem/_stub.db) para dar para conferir as
chamadas de ferramenta e as triagens. Quando o db.py chegar, o agente passa a usá-lo
sozinho (import com fallback em ferramentas.py) e este arquivo pode ser apagado.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

_CAMINHO = os.environ.get(
    "TRIAGEM_STUB_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "_stub.db")
)
_lock = threading.Lock()
_con = sqlite3.connect(_CAMINHO, check_same_thread=False)
_con.row_factory = sqlite3.Row
_con.executescript(
    """
    CREATE TABLE IF NOT EXISTS eventos (id_evento TEXT PRIMARY KEY, dados TEXT);
    CREATE TABLE IF NOT EXISTS triagens (id_evento TEXT, avaliado_em TEXT, dados TEXT);
    CREATE TABLE IF NOT EXISTS chamadas_ferramenta (
        id INTEGER PRIMARY KEY AUTOINCREMENT, id_evento TEXT, nome TEXT, entrada TEXT,
        resumo TEXT, ok INTEGER, ms INTEGER, registrado_em TEXT);
    CREATE TABLE IF NOT EXISTS decisoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, id_cartao TEXT, tipo TEXT, servico TEXT,
        recomendacao TEXT, acao TEXT, texto_final TEXT, operador TEXT, decidido_em TEXT);
    CREATE TABLE IF NOT EXISTS feedback (servico TEXT, stop_id TEXT, tipo TEXT, enviado_em TEXT);
    """
)
_con.commit()


def _agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def salvar_evento(evento: dict) -> bool:
    with _lock:
        cur = _con.execute(
            "INSERT OR IGNORE INTO eventos VALUES (?, ?)",
            (str(evento.get("id_evento")), json.dumps(evento, ensure_ascii=False)),
        )
        _con.commit()
        return cur.rowcount == 1


def salvar_triagem(triagem: dict) -> None:
    with _lock:
        _con.execute(
            "INSERT INTO triagens VALUES (?, ?, ?)",
            (triagem.get("id_evento"), triagem.get("avaliado_em"), json.dumps(triagem, ensure_ascii=False)),
        )
        _con.commit()


def registrar_ferramenta(id_evento, nome, entrada: dict, resumo: str, ok: bool, ms: int) -> None:
    with _lock:
        _con.execute(
            "INSERT INTO chamadas_ferramenta (id_evento, nome, entrada, resumo, ok, ms, registrado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (id_evento, nome, json.dumps(entrada, ensure_ascii=False), resumo, int(bool(ok)), int(ms), _agora()),
        )
        _con.commit()


def listar_decisoes(tipo: str | None = None, ultimas: int | None = None) -> list[dict]:
    sql = "SELECT * FROM decisoes"
    args: list[Any] = []
    if tipo:
        sql += " WHERE tipo = ?"
        args.append(tipo)
    sql += " ORDER BY id DESC"
    if ultimas:
        sql += " LIMIT ?"
        args.append(int(ultimas))
    with _lock:
        return [dict(r) for r in _con.execute(sql, args).fetchall()]


def registrar_decisao(id_cartao, acao, texto_final, operador, decidido_em) -> dict:
    with _lock:
        _con.execute(
            "INSERT INTO decisoes (id_cartao, acao, texto_final, operador, decidido_em) VALUES (?, ?, ?, ?, ?)",
            (id_cartao, acao, texto_final, operador, decidido_em),
        )
        _con.commit()
    return {"id_cartao": id_cartao, "acao": acao, "texto_final": texto_final}


def registrar_feedback(fb: dict) -> None:
    with _lock:
        _con.execute(
            "INSERT INTO feedback VALUES (?, ?, ?, ?)",
            (str(fb.get("servico")), fb.get("stop_id"), fb.get("tipo"), fb.get("enviado_em")),
        )
        _con.commit()


def contar_feedback(servico, stop_id, desde_utc) -> int:
    sql = "SELECT COUNT(*) FROM feedback WHERE servico = ? AND tipo = 'nao_passou' AND enviado_em >= ?"
    args: list[Any] = [str(servico), desde_utc]
    if stop_id:
        sql += " AND stop_id = ?"
        args.append(stop_id)
    with _lock:
        return int(_con.execute(sql, args).fetchone()[0])


# O resto da interface não é usado pelo agente; existe só para o import não quebrar.
def criar_cartao(cartao: dict) -> str:
    return "ct-000"


def publicar_alerta(alerta: dict) -> str:
    return "al-000"


def atualizar_alerta(id_alerta, **campos) -> None:
    return None


def alerta_ativo_do_evento(id_evento) -> dict | None:
    return None


def get_modo(tipo) -> dict:
    return {"modo": "assistido", "teto": "supervisionado"}


def set_modo(tipo, modo, operador, motivo) -> None:
    return None


def registrar_acao(acao: dict) -> None:
    return None


def listar_acoes(tipo=None, servico=None) -> list[dict]:
    return []
