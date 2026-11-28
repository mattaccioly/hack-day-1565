"""Banco da triagem (SQLite local ou PostgreSQL/Supabase em produção, sem ORM).

Uma conexão compartilhada e um lock: o laço por minuto (frente 1) e as rotas FastAPI rodam em
threads diferentes.

Com ``DATABASE_URL`` definida (Supabase, Session pooler, porta 5432) usa PostgreSQL via psycopg 3;
as consultas continuam escritas no dialeto SQLite e ``_Pg`` traduz o pouco que muda (``?``,
``INSERT OR IGNORE``, ``lastrowid``). Sem ela, SQLite em ``TRIAGEM_DB`` (padrão
``triagem/triagem.db``). As tabelas nascem na importação.
Campos JSON ficam como texto e voltam decodificados. IDs e ``servico`` sempre texto.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import threading
from datetime import datetime, timezone
from typing import Any, Optional

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip()
USA_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))

DB_PATH = os.environ.get(
    "TRIAGEM_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "triagem.db")
)

TIPOS = ["atraso", "viagem_nao_saiu", "desvio", "comboio", "buraco"]
MODOS = ["assistido", "supervisionado", "autonomo"]
LISTAS = ["criticos", "subiram", "revisar"]

# Ações válidas por lista da fila e o que viram em decisoes.csv (lista 2 e 3).
ACOES_POR_LISTA = {
    "subiram": {"aceitar": "aceitou", "ajustar": "ajustou", "rejeitar": "rejeitou"},
    "revisar": {"manter": "aceitou", "corrigir": "ajustou", "retirar": "rejeitou"},
    "criticos": {"enviar": None, "nao_enviar": None, "outra": None},
}

CAMPOS_CARTAO = [
    "id", "id_evento", "classe", "tipo", "servico", "modo", "recomendacao", "confianca_triagem",
    "texto_sugerido", "justificativa", "ferramentas_usadas", "solucao_proposta", "casos_parecidos",
    "simulado", "criado_em", "motivo_destino",
]
CAMPOS_ALERTA = [
    "id", "id_evento", "tipo", "servico", "stop_ids", "texto", "nivel_comunicacao", "selo",
    "simulado", "status", "publicado_em", "atualizado_em", "proximo_onibus_min",
]
CAMPOS_EVENTO = [
    "id_evento", "detectado_em", "tipo", "servico", "id_veiculo", "stop_id", "descricao",
    "evidencia", "confianca", "modelo_detector",
]
JSON_CAMPOS = {"stop_ids", "ferramentas_usadas", "casos_parecidos", "solucao_proposta", "evidencia", "entrada", "dados", "json"}
BOOL_CAMPOS = {"simulado", "ok"}

_lock = threading.RLock()
_conn: Any = None

# Último "agora" do relógio simulado visto por processar(); as rotas usam para carimbar datas.
_agora_simulado: Optional[str] = None


# ---------------------------------------------------------------- utilidades

def agora_utc() -> str:
    """Relógio simulado se o laço já informou; senão o relógio real. ISO 8601 com Z."""
    if _agora_simulado:
        return _agora_simulado
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_inicio_ciclo: Optional[float] = None  # time.time() do início do minuto do laço (processar)


def definir_inicio_ciclo(t: Optional[float]) -> None:
    global _inicio_ciclo
    _inicio_ciclo = t


def definir_agora(agora: Optional[str]) -> None:
    global _agora_simulado
    _agora_simulado = agora


def _enc(campo: str, valor: Any) -> Any:
    if campo in JSON_CAMPOS:
        if valor is None:
            return None
        if campo == "evidencia" and isinstance(valor, str):
            return json.dumps(valor, ensure_ascii=False)
        return json.dumps(valor, ensure_ascii=False)
    if campo in BOOL_CAMPOS:
        return 1 if valor else 0
    if campo in ("servico", "id_veiculo", "stop_id", "id_evento") and valor is not None:
        return str(valor)
    return valor


def _dec(row: Any) -> Optional[dict]:
    if row is None:
        return None
    d = dict(row)
    for k, v in d.items():
        if k in JSON_CAMPOS and isinstance(v, str):
            try:
                d[k] = json.loads(v)
            except ValueError:
                pass
        elif k in BOOL_CAMPOS and v is not None:
            d[k] = bool(v)
    return d


class _PgCursor:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid, self.rowcount = cur, lastrowid, cur.rowcount

    def fetchone(self):
        return self._cur.fetchone() if self._cur.description else None

    def fetchall(self):
        return self._cur.fetchall() if self._cur.description else []


class _Pg:
    """Mesma interface usada aqui da conexão sqlite3, sobre psycopg 3 em autocommit."""

    _RETORNA_SEQ = re.compile(r"\s*INSERT INTO (cartoes|alertas)\b", re.I)

    def __init__(self, url: str):
        self.url, self._c = url, None

    def _get(self):
        if self._c is None or self._c.closed:
            import psycopg
            from psycopg.rows import dict_row
            # prepare_threshold=None: compatível também com o Transaction pooler (porta 6543).
            self._c = psycopg.connect(self.url, row_factory=dict_row, autocommit=True,
                                      connect_timeout=10, prepare_threshold=None)
        return self._c

    def execute(self, sql: str, params=()):
        sql = sql.replace("?", "%s")
        if re.match(r"\s*INSERT OR IGNORE\b", sql, re.I):
            sql = re.sub(r"INSERT OR IGNORE", "INSERT", sql, count=1, flags=re.I) + " ON CONFLICT DO NOTHING"
        retorna = bool(self._RETORNA_SEQ.match(sql))
        if retorna:
            sql += " RETURNING seq"
        import psycopg
        try:
            cur = self._get().execute(sql, list(params))
        except (psycopg.OperationalError, psycopg.InterfaceError):
            # conexão caiu (pooler fecha ociosas): reconecta uma vez
            self._c = None
            cur = self._get().execute(sql, list(params))
        return _PgCursor(cur, cur.fetchone()["seq"] if retorna else None)

    def commit(self):  # autocommit
        pass


def _con():
    global _conn
    if _conn is None:
        if USA_PG:
            _conn = _Pg(DATABASE_URL)
        else:
            os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
    return _conn


def _exec(sql: str, params: tuple | list = ()):
    with _lock:
        c = _con()
        cur = c.execute(sql, params)
        c.commit()
        return cur


def _query(sql: str, params: tuple | list = ()) -> list[dict]:
    with _lock:
        return [_dec(r) for r in _con().execute(sql, params).fetchall()]


def _one(sql: str, params: tuple | list = ()) -> Optional[dict]:
    with _lock:
        return _dec(_con().execute(sql, params).fetchone())


# ---------------------------------------------------------------- esquema

SCHEMA = """
CREATE TABLE IF NOT EXISTS eventos (
    id_evento TEXT PRIMARY KEY, detectado_em TEXT, tipo TEXT, servico TEXT, id_veiculo TEXT,
    stop_id TEXT, descricao TEXT, evidencia TEXT, confianca REAL, modelo_detector TEXT,
    simulado INTEGER DEFAULT 0, recebido_em TEXT
);
CREATE TABLE IF NOT EXISTS triagens (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id_evento TEXT, avaliado_em TEXT, json TEXT
);
CREATE TABLE IF NOT EXISTS chamadas_ferramenta (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id_evento TEXT, nome TEXT, entrada TEXT,
    resumo TEXT, ok INTEGER, ms INTEGER, chamado_em TEXT
);
CREATE TABLE IF NOT EXISTS cartoes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE, lista TEXT NOT NULL, id_alerta TEXT,
    id_evento TEXT, classe TEXT, tipo TEXT, servico TEXT, modo TEXT, recomendacao TEXT,
    confianca_triagem REAL, texto_sugerido TEXT, justificativa TEXT, ferramentas_usadas TEXT,
    solucao_proposta TEXT, casos_parecidos TEXT, simulado INTEGER DEFAULT 0, criado_em TEXT,
    acao TEXT, decidido_em TEXT
);
CREATE TABLE IF NOT EXISTS alertas (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE, id_evento TEXT, tipo TEXT, servico TEXT,
    stop_ids TEXT, texto TEXT, nivel_comunicacao TEXT, selo TEXT, simulado INTEGER DEFAULT 0,
    status TEXT, publicado_em TEXT, atualizado_em TEXT, proximo_onibus_min INTEGER
);
CREATE TABLE IF NOT EXISTS decisoes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id_cartao TEXT, id_evento TEXT, tipo TEXT, servico TEXT,
    lista TEXT, acao TEXT, decisao_humana TEXT, texto_sugerido TEXT, texto_final TEXT,
    operador TEXT, decidido_em TEXT
);
CREATE TABLE IF NOT EXISTS modos (
    tipo TEXT PRIMARY KEY, modo TEXT, teto TEXT, proposta TEXT
);
CREATE TABLE IF NOT EXISTS historico_modos (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT, modo_anterior TEXT, modo TEXT, teto TEXT,
    operador TEXT, motivo TEXT, em TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, servico TEXT, stop_id TEXT, tipo TEXT, enviado_em TEXT
);
CREATE TABLE IF NOT EXISTS situacoes (
    chave TEXT PRIMARY KEY, id_evento TEXT, tipo TEXT, servico TEXT, stop_id TEXT, id_alerta TEXT,
    destino TEXT, primeiro_em TEXT, visto_em TEXT
);
CREATE TABLE IF NOT EXISTS acoes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id_cartao TEXT, id_evento TEXT, tipo TEXT, servico TEXT,
    acao TEXT, operador TEXT, decidido_em TEXT, dados TEXT
);
"""

TABELAS = [
    "eventos", "triagens", "chamadas_ferramenta", "cartoes", "alertas", "decisoes",
    "modos", "historico_modos", "feedback", "acoes", "situacoes",
]

# Colunas que entraram depois da 2.1 (bancos já criados ganham a coluna na importação).
_COLUNAS_NOVAS = [
    ("cartoes", "motivo_destino", "TEXT"),
    ("alertas", "modo", "TEXT"),
    ("alertas", "motivo_destino", "TEXT"),
    # última decisão já gravada quando o modo trocou: a janela da autonomia conta só as posteriores.
    # Por seq e não por horário, porque o relógio do replay volta (nova rodada) e o servidor troca
    # de relógio (real → simulado) quando o laço começa.
    ("historico_modos", "ate_decisao", "INTEGER"),
    # segundos reais do início do minuto do laço até o cartão existir (tempo da triagem)
    ("cartoes", "latencia_s", "REAL"),
]


def _garantir_modos() -> None:
    for t in TIPOS:
        _exec(
            "INSERT OR IGNORE INTO modos (tipo, modo, teto, proposta) VALUES (?, 'assistido', 'supervisionado', NULL)",
            (t,),
        )


# Mesmo esquema no PostgreSQL (Supabase). As migrações em supabase/migrations criam isto com RLS;
# aqui fica idempotente para um banco novo e para as colunas que entraram depois.
SCHEMA_PG = [
    re.sub(r"\bREAL\b", "DOUBLE PRECISION",
           stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"))
    for stmt in (x.strip() for x in SCHEMA.split(";")) if stmt
]


def iniciar() -> None:
    if USA_PG:
        with _lock:
            c = _con()
            for stmt in SCHEMA_PG:
                c.execute(stmt)
            for tabela, coluna, tipo in _COLUNAS_NOVAS:
                c.execute(f"ALTER TABLE {tabela} ADD COLUMN IF NOT EXISTS {coluna} {tipo}")
        _garantir_modos()
        return
    with _lock:
        _con().executescript(SCHEMA)
        for tabela, coluna, tipo in _COLUNAS_NOVAS:
            existentes = {r[1] for r in _con().execute(f"PRAGMA table_info({tabela})")}
            if coluna not in existentes:
                _con().execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
        _con().commit()
    _garantir_modos()


def limpar() -> None:
    """Apaga todos os dados e zera os contadores de ID (usado pelo seed)."""
    with _lock:
        c = _con()
        if USA_PG:
            c.execute(f"TRUNCATE {', '.join(TABELAS)} RESTART IDENTITY")
            definir_agora(None)
            _garantir_modos()
            return
        for t in TABELAS:
            c.execute(f"DELETE FROM {t}")
        try:
            c.execute("DELETE FROM sqlite_sequence")
        except sqlite3.OperationalError:
            pass
        c.commit()
    definir_agora(None)
    _garantir_modos()


# ---------------------------------------------------------------- eventos e triagens

def salvar_evento(evento: dict) -> bool:
    """True se o id_evento é novo. Colunas de modelo-eventos.csv."""
    vals = [_enc(k, evento.get(k)) for k in CAMPOS_EVENTO]
    vals[CAMPOS_EVENTO.index("evidencia")] = (
        evento.get("evidencia") if isinstance(evento.get("evidencia"), str)
        else _enc("evidencia", evento.get("evidencia"))
    )
    with _lock:
        cur = _con().execute(
            f"INSERT OR IGNORE INTO eventos ({', '.join(CAMPOS_EVENTO)}, simulado, recebido_em) "
            f"VALUES ({', '.join('?' * len(CAMPOS_EVENTO))}, ?, ?)",
            vals + [1 if evento.get("simulado") else 0, agora_utc()],
        )
        _con().commit()
        return cur.rowcount == 1


def get_evento(id_evento: str) -> Optional[dict]:
    return _one("SELECT * FROM eventos WHERE id_evento = ?", (str(id_evento),))


def ultimo_recebido() -> Optional[str]:
    """Instante (do relógio) do último evento gravado. Serve para notar que o relógio voltou."""
    r = _one("SELECT MAX(recebido_em) AS m FROM eventos")
    return r["m"] if r else None


def nova_rodada(agora: str, desde: str) -> dict[str, int]:
    """O relógio voltou para ``agora``: fecha o que ficou aberto da rodada anterior e libera os
    eventos de ``desde`` em diante para serem triados de novo quando o replay passar por eles.
    Decisões, ações e o histórico de modos ficam como estão."""
    with _lock:
        c = _con()
        alertas = c.execute(
            "UPDATE alertas SET status = 'encerrado', atualizado_em = ? WHERE status = 'ativo'", (agora,)
        ).rowcount
        cartoes = c.execute(
            "UPDATE cartoes SET acao = 'expirado', decidido_em = ? WHERE acao IS NULL", (agora,)
        ).rowcount
        c.execute("DELETE FROM situacoes")
        eventos = c.execute("DELETE FROM eventos WHERE detectado_em >= ?", (desde,)).rowcount
        c.commit()
    return {"alertas_encerrados": alertas, "cartoes_expirados": cartoes, "eventos_liberados": eventos}


def salvar_triagem(triagem: dict) -> None:
    _exec(
        "INSERT INTO triagens (id_evento, avaliado_em, json) VALUES (?, ?, ?)",
        (str(triagem.get("id_evento")), triagem.get("avaliado_em") or agora_utc(),
         json.dumps(triagem, ensure_ascii=False)),
    )


def get_triagem(id_evento: str) -> Optional[dict]:
    r = _one("SELECT json FROM triagens WHERE id_evento = ? ORDER BY seq DESC LIMIT 1", (str(id_evento),))
    return r["json"] if r else None


def registrar_ferramenta(id_evento, nome, entrada: dict, resumo: str, ok: bool, ms: int) -> None:
    _exec(
        "INSERT INTO chamadas_ferramenta (id_evento, nome, entrada, resumo, ok, ms, chamado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(id_evento), nome, json.dumps(entrada or {}, ensure_ascii=False), resumo, 1 if ok else 0, int(ms or 0), agora_utc()),
    )


def listar_ferramentas(id_evento: str) -> list[dict]:
    return _query("SELECT * FROM chamadas_ferramenta WHERE id_evento = ? ORDER BY seq", (str(id_evento),))


# ---------------------------------------------------------------- cartões

def _cartao_publico(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    c = {k: row.get(k) for k in CAMPOS_CARTAO}
    c["ferramentas_usadas"] = c["ferramentas_usadas"] or []
    c["casos_parecidos"] = c["casos_parecidos"] or []
    return c


def criar_cartao(cartao: dict) -> str:
    """Formato "Cartão da fila" do contrato. Chaves internas extras:
    ``lista`` (criticos|subiram|revisar; padrão: criticos se classe == "critico", senão subiram)
    e ``id_alerta`` (o alerta publicado que o cartão de "revisar" revisa). Devolve ct-NNN."""
    lista = cartao.get("lista") or ("criticos" if cartao.get("classe") == "critico" else "subiram")
    if lista not in LISTAS:
        raise ValueError(f"lista inválida: {lista}")
    campos = [k for k in CAMPOS_CARTAO if k != "id"]
    vals = [_enc(k, cartao.get(k)) for k in campos]
    i = campos.index("criado_em")
    vals[i] = vals[i] or agora_utc()
    for k, padrao in (("ferramentas_usadas", "[]"), ("casos_parecidos", "[]")):
        j = campos.index(k)
        vals[j] = vals[j] or padrao
    latencia = round(time.time() - _inicio_ciclo, 2) if _inicio_ciclo else None
    with _lock:
        c = _con()
        cur = c.execute(
            f"INSERT INTO cartoes (lista, id_alerta, latencia_s, {', '.join(campos)}) "
            f"VALUES (?, ?, ?, {', '.join('?' * len(campos))})",
            [lista, cartao.get("id_alerta"), latencia] + vals,
        )
        cid = f"ct-{cur.lastrowid:03d}"
        c.execute("UPDATE cartoes SET id = ? WHERE seq = ?", (cid, cur.lastrowid))
        c.commit()
    return cid


def get_cartao(id_cartao: str, interno: bool = False) -> Optional[dict]:
    r = _one("SELECT * FROM cartoes WHERE id = ?", (id_cartao,))
    return r if interno else _cartao_publico(r)


def cartao_do_evento(id_evento: str, so_abertos: bool = True) -> Optional[dict]:
    sql = "SELECT * FROM cartoes WHERE id_evento = ?" + (" AND acao IS NULL" if so_abertos else "")
    return _one(sql + " ORDER BY seq DESC LIMIT 1", (str(id_evento),))


def listar_fila() -> dict:
    """Cartões ainda sem decisão, mais novos primeiro, separados por lista."""
    fila: dict[str, list] = {k: [] for k in LISTAS}
    for r in _query("SELECT * FROM cartoes WHERE acao IS NULL ORDER BY criado_em DESC, seq DESC"):
        fila[r["lista"]].append(_cartao_publico(r))
    return fila


# ---------------------------------------------------------------- alertas

def _alerta_publico(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    a = {k: row.get(k) for k in CAMPOS_ALERTA}
    a["stop_ids"] = a["stop_ids"] or []
    return a


def publicar_alerta(alerta: dict) -> str:
    """Formato "Alerta publicado" do contrato. Devolve al-NNN."""
    agora = agora_utc()
    a = dict(alerta)
    a.setdefault("status", "ativo")
    a.setdefault("selo", "automatico")
    a.setdefault("nivel_comunicacao", "ativo")
    a["publicado_em"] = a.get("publicado_em") or agora
    a["atualizado_em"] = a.get("atualizado_em") or a["publicado_em"]
    a["stop_ids"] = [str(s) for s in (a.get("stop_ids") or [])]
    campos = [k for k in CAMPOS_ALERTA if k != "id"] + ["modo", "motivo_destino"]
    with _lock:
        c = _con()
        cur = c.execute(
            f"INSERT INTO alertas ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})",
            [_enc(k, a.get(k)) for k in campos],
        )
        aid = f"al-{cur.lastrowid:03d}"
        c.execute("UPDATE alertas SET id = ? WHERE seq = ?", (aid, cur.lastrowid))
        c.commit()
    return aid


def atualizar_alerta(id_alerta, **campos) -> None:
    campos = {k: v for k, v in campos.items() if k in CAMPOS_ALERTA and k != "id"}
    if not campos:
        return
    campos.setdefault("atualizado_em", agora_utc())
    sets = ", ".join(f"{k} = ?" for k in campos)
    _exec(f"UPDATE alertas SET {sets} WHERE id = ?", [_enc(k, v) for k, v in campos.items()] + [id_alerta])


def get_alerta(id_alerta: str) -> Optional[dict]:
    return _alerta_publico(_one("SELECT * FROM alertas WHERE id = ?", (id_alerta,)))


def alerta_ativo_do_evento(id_evento) -> Optional[dict]:
    return _alerta_publico(_one(
        "SELECT * FROM alertas WHERE id_evento = ? AND status = 'ativo' ORDER BY seq DESC LIMIT 1",
        (str(id_evento),),
    ))


def listar_alertas(servico: Optional[str] = None, stop_id: Optional[str] = None, status: str = "ativo") -> list[dict]:
    sql, params = "SELECT * FROM alertas WHERE status = ?", [status]
    if servico:
        sql += " AND servico = ?"
        params.append(str(servico))
    alertas = [_alerta_publico(r) for r in _query(sql + " ORDER BY publicado_em DESC, seq DESC", params)]
    if stop_id:
        alertas = [a for a in alertas if str(stop_id) in a["stop_ids"]]
    return alertas


def get_alerta_interno(id_alerta: str) -> Optional[dict]:
    return _one("SELECT * FROM alertas WHERE id = ?", (id_alerta,))


# ---------------------------------------------------------------- situações (ciclo do alerta)
# O detector troca o id_evento a cada 2 min para a mesma situação; a chave
# tipo|servico|veículo-ou-ponto liga os eventos repetidos ao mesmo alerta e cartão.

def get_situacao(chave: str) -> Optional[dict]:
    return _one("SELECT * FROM situacoes WHERE chave = ?", (chave,))


def salvar_situacao(chave: str, **campos) -> None:
    permitidos = {"id_evento", "tipo", "servico", "stop_id", "id_alerta", "destino", "primeiro_em", "visto_em"}
    campos = {k: (str(v) if k in ("id_evento", "servico", "stop_id") and v is not None else v)
              for k, v in campos.items() if k in permitidos}
    with _lock:
        c = _con()
        c.execute("INSERT OR IGNORE INTO situacoes (chave) VALUES (?)", (chave,))
        if campos:
            sets = ", ".join(f"{k} = ?" for k in campos)
            c.execute(f"UPDATE situacoes SET {sets} WHERE chave = ?", list(campos.values()) + [chave])
        c.commit()


def situacao_do_evento(id_evento) -> Optional[dict]:
    return _one("SELECT * FROM situacoes WHERE id_evento = ? LIMIT 1", (str(id_evento),))


def situacoes_com_alerta_ativo() -> list[dict]:
    return _query(
        "SELECT s.* FROM situacoes s JOIN alertas a ON a.id = s.id_alerta WHERE a.status = 'ativo'"
    )


def triagens_desde(desde_utc: str) -> list[dict]:
    return [r["json"] for r in _query("SELECT json FROM triagens WHERE avaliado_em >= ? ORDER BY seq", (desde_utc,))]


def ultima_troca_modo(tipo) -> Optional[str]:
    r = _one("SELECT em FROM historico_modos WHERE tipo = ? ORDER BY seq DESC LIMIT 1", (tipo,))
    return r["em"] if r else None


def decisao_na_ultima_troca(tipo) -> Optional[int]:
    """seq da última decisão gravada quando o modo do tipo trocou pela última vez (None: nunca trocou)."""
    r = _one("SELECT ate_decisao FROM historico_modos WHERE tipo = ? ORDER BY seq DESC LIMIT 1", (tipo,))
    return (r["ate_decisao"] or 0) if r else None


# ---------------------------------------------------------------- decisões

def registrar_decisao(id_cartao, acao, texto_final, operador, decidido_em) -> dict:
    """Grava a decisão e fecha o cartão. Não valida nem aplica efeitos (isso é da rota/ciclo)."""
    c = get_cartao(id_cartao, interno=True)
    if c is None:
        raise KeyError(id_cartao)
    decidido_em = decidido_em or agora_utc()
    humana = ACOES_POR_LISTA.get(c["lista"], {}).get(acao)
    with _lock:
        con = _con()
        con.execute(
            "INSERT INTO decisoes (id_cartao, id_evento, tipo, servico, lista, acao, decisao_humana, "
            "texto_sugerido, texto_final, operador, decidido_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_cartao, c["id_evento"], c["tipo"], c["servico"], c["lista"], acao, humana,
             c["texto_sugerido"], texto_final, operador, decidido_em),
        )
        con.execute("UPDATE cartoes SET acao = ?, decidido_em = ? WHERE id = ?", (acao, decidido_em, id_cartao))
        con.commit()
    return {
        "id_cartao": id_cartao, "lista": c["lista"], "acao": acao, "decisao_humana": humana,
        "texto_final": texto_final, "operador": operador, "decidido_em": decidido_em,
    }


def listar_decisoes(tipo: Optional[str] = None, ultimas: Optional[int] = None,
                    desde: Optional[str] = None, apos_seq: Optional[int] = None) -> list[dict]:
    """Decisões das listas "subiram" e "revisar" (as que entram em decoes.csv), em ordem cronológica."""
    sql, params = "SELECT * FROM decisoes WHERE decisao_humana IS NOT NULL", []
    if tipo:
        sql += " AND tipo = ?"
        params.append(tipo)
    if desde:
        sql += " AND decidido_em >= ?"
        params.append(desde)
    if apos_seq is not None:
        sql += " AND seq > ?"
        params.append(int(apos_seq))
    sql += " ORDER BY seq DESC"
    if ultimas:
        sql += " LIMIT ?"
        params.append(int(ultimas))
    return list(reversed(_query(sql, params)))


# ---------------------------------------------------------------- modos

def get_modo(tipo) -> dict:
    r = _one("SELECT * FROM modos WHERE tipo = ?", (tipo,))
    return r or {"tipo": tipo, "modo": "assistido", "teto": "supervisionado", "proposta": None}


def listar_modos() -> list[dict]:
    return _query("SELECT * FROM modos ORDER BY tipo")


def set_modo(tipo, modo, operador, motivo) -> None:
    """Troca o modo. Se o modo pedido passa do teto, o teto sobe junto (quem define o teto é o operador)."""
    if modo not in MODOS:
        raise ValueError(f"modo inválido: {modo}")
    atual = get_modo(tipo)
    teto = atual.get("teto") or "supervisionado"
    if MODOS.index(modo) > MODOS.index(teto):
        teto = modo
    _exec(
        "INSERT INTO modos (tipo, modo, teto, proposta) VALUES (?, ?, ?, NULL) "
        "ON CONFLICT(tipo) DO UPDATE SET modo = excluded.modo, teto = excluded.teto, proposta = NULL",
        (tipo, modo, teto),
    )
    _exec(
        "INSERT INTO historico_modos (tipo, modo_anterior, modo, teto, operador, motivo, em, ate_decisao) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, (SELECT COALESCE(MAX(seq), 0) FROM decisoes))",
        (tipo, atual.get("modo"), modo, teto, operador, motivo, agora_utc()),
    )


def set_proposta(tipo, proposta: Optional[str]) -> None:
    _exec("UPDATE modos SET proposta = ? WHERE tipo = ?", (proposta, tipo))


def listar_historico_modos(tipo: Optional[str] = None) -> list[dict]:
    if tipo:
        return _query("SELECT * FROM historico_modos WHERE tipo = ? ORDER BY seq", (tipo,))
    return _query("SELECT * FROM historico_modos ORDER BY seq")


# ---------------------------------------------------------------- feedback

def registrar_feedback(fb: dict) -> None:
    """Sem identificação: só serviço, ponto, tipo e hora de envio."""
    _exec(
        "INSERT INTO feedback (servico, stop_id, tipo, enviado_em) VALUES (?, ?, ?, ?)",
        (str(fb.get("servico")), str(fb.get("stop_id")) if fb.get("stop_id") is not None else None,
         fb.get("tipo"), fb.get("enviado_em") or agora_utc()),
    )


def contar_feedback(servico, stop_id, desde_utc) -> int:
    sql, params = "SELECT COUNT(*) AS n FROM feedback WHERE servico = ?", [str(servico)]
    if stop_id:
        sql += " AND stop_id = ?"
        params.append(str(stop_id))
    if desde_utc:
        sql += " AND enviado_em >= ?"
        params.append(desde_utc)
    r = _one(sql, params)
    return int(r["n"]) if r else 0


# ---------------------------------------------------------------- ações (casos críticos)

def registrar_acao(acao: dict) -> None:
    _exec(
        "INSERT INTO acoes (id_cartao, id_evento, tipo, servico, acao, operador, decidido_em, dados) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (acao.get("id_cartao"), _enc("id_evento", acao.get("id_evento")), acao.get("tipo"),
         _enc("servico", acao.get("servico")), acao.get("acao"), acao.get("operador"),
         acao.get("decidido_em") or agora_utc(), json.dumps(acao, ensure_ascii=False)),
    )


def listar_acoes(tipo=None, servico=None) -> list[dict]:
    sql, params = "SELECT * FROM acoes WHERE 1=1", []
    if tipo:
        sql += " AND tipo = ?"
        params.append(tipo)
    if servico:
        sql += " AND servico = ?"
        params.append(str(servico))
    out = []
    for r in _query(sql + " ORDER BY seq", params):
        d = dict(r.pop("dados") or {})
        d.update({k: v for k, v in r.items() if k != "seq"})
        out.append(d)
    return out


iniciar()
