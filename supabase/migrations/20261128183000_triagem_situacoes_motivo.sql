-- Alinha o banco ao triagem/db.py de main (tarefas 2.3 a 2.5): tabela situacoes e colunas novas.
-- Idempotente; triagem/db.py também garante isto ao iniciar.
CREATE TABLE IF NOT EXISTS public.situacoes (
    chave TEXT PRIMARY KEY, id_evento TEXT, tipo TEXT, servico TEXT, stop_id TEXT, id_alerta TEXT,
    destino TEXT, primeiro_em TEXT, visto_em TEXT
);
CREATE INDEX IF NOT EXISTS situacoes_evento_idx ON public.situacoes(id_evento);
CREATE INDEX IF NOT EXISTS situacoes_alerta_idx ON public.situacoes(id_alerta);

ALTER TABLE public.cartoes ADD COLUMN IF NOT EXISTS motivo_destino TEXT;
ALTER TABLE public.alertas ADD COLUMN IF NOT EXISTS modo TEXT;
ALTER TABLE public.alertas ADD COLUMN IF NOT EXISTS motivo_destino TEXT;

-- Dados operacionais: só o backend acessa (mesma regra das outras tabelas).
ALTER TABLE public.situacoes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.situacoes FROM anon, authenticated;
