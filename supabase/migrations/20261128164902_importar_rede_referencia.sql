-- Backend-only reference network. Versions are immutable; activation is atomic.
CREATE SCHEMA IF NOT EXISTS referencia;
REVOKE ALL ON SCHEMA referencia FROM PUBLIC, anon, authenticated;

CREATE TABLE referencia.versoes (
    id TEXT PRIMARY KEY CHECK (length(id) = 64),
    formato INTEGER NOT NULL,
    origens JSONB NOT NULL,
    contagens JSONB NOT NULL,
    hashes JSONB NOT NULL,
    velocidade_global DOUBLE PRECISION NOT NULL CHECK (velocidade_global > 0),
    uso TEXT NOT NULL DEFAULT 'operacional',
    importado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE referencia.pontos (
    versao TEXT NOT NULL REFERENCES referencia.versoes(id),
    stop_id TEXT NOT NULL,
    ordem INTEGER NOT NULL,
    nome TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    PRIMARY KEY (versao, stop_id)
);
CREATE TABLE referencia.linhas (
    versao TEXT NOT NULL REFERENCES referencia.versoes(id),
    servico TEXT NOT NULL,
    ordem INTEGER NOT NULL,
    nome_linha TEXT NOT NULL,
    operadora TEXT NOT NULL,
    modo TEXT NOT NULL CHECK (modo IN ('onibus', 'brt')),
    shape_ids JSONB NOT NULL,
    PRIMARY KEY (versao, servico)
);
CREATE TABLE referencia.tracados (
    versao TEXT NOT NULL REFERENCES referencia.versoes(id),
    shape_id TEXT NOT NULL,
    ordem INTEGER NOT NULL,
    metadados JSONB NOT NULL,
    geometria_xy JSONB NOT NULL,
    geometria_mapa JSONB NOT NULL,
    PRIMARY KEY (versao, shape_id)
);
CREATE TABLE referencia.paradas_tracado (
    versao TEXT NOT NULL,
    shape_id TEXT NOT NULL,
    posicao INTEGER NOT NULL CHECK (posicao >= 0),
    sequencia INTEGER NOT NULL,
    stop_id TEXT NOT NULL,
    distancia_m DOUBLE PRECISION NOT NULL CHECK (distancia_m >= 0),
    tempo_gtfs_s DOUBLE PRECISION,
    PRIMARY KEY (versao, shape_id, posicao),
    FOREIGN KEY (versao, shape_id) REFERENCES referencia.tracados(versao, shape_id),
    FOREIGN KEY (versao, stop_id) REFERENCES referencia.pontos(versao, stop_id)
);
CREATE INDEX paradas_tracado_ponto_idx ON referencia.paradas_tracado(versao, stop_id);
CREATE TABLE referencia.frequencias (
    versao TEXT NOT NULL,
    shape_id TEXT NOT NULL,
    dia TEXT NOT NULL,
    inicio_s INTEGER NOT NULL,
    fim_s INTEGER NOT NULL,
    intervalo_s INTEGER NOT NULL CHECK (intervalo_s > 0),
    PRIMARY KEY (versao, shape_id, dia, inicio_s, fim_s, intervalo_s),
    FOREIGN KEY (versao, shape_id) REFERENCES referencia.tracados(versao, shape_id)
);
CREATE TABLE referencia.tempos_trecho (
    versao TEXT NOT NULL,
    shape_id TEXT NOT NULL,
    indice INTEGER NOT NULL CHECK (indice >= 0),
    mediana_s DOUBLE PRECISION NOT NULL CHECK (mediana_s > 0),
    amostras INTEGER NOT NULL CHECK (amostras >= 2),
    PRIMARY KEY (versao, shape_id, indice),
    FOREIGN KEY (versao, shape_id) REFERENCES referencia.tracados(versao, shape_id)
);
-- Historical service codes can be absent from the current GTFS.
CREATE TABLE referencia.velocidades_linha (
    versao TEXT NOT NULL REFERENCES referencia.versoes(id),
    servico TEXT NOT NULL,
    velocidade_ms DOUBLE PRECISION NOT NULL CHECK (velocidade_ms > 0),
    PRIMARY KEY (versao, servico)
);
CREATE TABLE referencia.ativa (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    versao TEXT NOT NULL REFERENCES referencia.versoes(id)
);
CREATE INDEX ativa_versao_idx ON referencia.ativa(versao);

ALTER TABLE referencia.versoes ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.pontos ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.linhas ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.tracados ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.paradas_tracado ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.frequencias ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.tempos_trecho ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.velocidades_linha ENABLE ROW LEVEL SECURITY;
ALTER TABLE referencia.ativa ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA referencia FROM PUBLIC, anon, authenticated;
