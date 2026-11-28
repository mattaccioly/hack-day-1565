"""Small DB-API adapter for the existing triagem queries (psycopg 3)."""
from __future__ import annotations

import re

import psycopg
from psycopg.rows import dict_row


class Conexao:
    def __init__(self, url: str):
        self.url = url
        self._conn = None

    def _get(self):
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(
                self.url, row_factory=dict_row, autocommit=False,
                connect_timeout=10, sslmode="require",
            )
        return self._conn

    def execute(self, sql, params=()):
        sql = sql.replace("?", "%s")
        if re.match(r"\s*INSERT OR IGNORE\b", sql, re.I):
            sql = re.sub(r"INSERT OR IGNORE", "INSERT", sql, count=1, flags=re.I)
            sql += " ON CONFLICT DO NOTHING"
        needs_id = bool(re.match(r"\s*INSERT INTO (cartoes|alertas)\b", sql, re.I))
        if needs_id:
            sql += " RETURNING seq"
        conn = self._get()
        try:
            cur = conn.execute(sql, params)
        except Exception:
            conn.rollback()
            raise
        return Cursor(cur, cur.fetchone()["seq"] if needs_id else None)

    def commit(self):
        self._get().commit()

    def close(self):
        if self._conn:
            self._conn.close()


class Cursor:
    def __init__(self, cursor, lastrowid):
        self.cursor = cursor
        self.lastrowid = lastrowid
        self.rowcount = cursor.rowcount

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()


def conectar(url: str) -> Conexao:
    return Conexao(url)
