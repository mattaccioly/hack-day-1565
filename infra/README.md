# Deploy: Vercel (telas) + Railway (API e agentes) + Supabase (banco)

```
navegador → Vercel (web/, estático) ──rewrite──▶ Railway (monitor_rt.api:app + triagem + passageiro) ──▶ Supabase (PostgreSQL)
```

O navegador só fala com o domínio da Vercel. A Vercel serve os arquivos de `web/` e repassa
qualquer outro caminho (`/fila`, `/avisos`, `/relogio`, `/docs`, `/decisoes.csv`...) para o
Railway (`web/vercel.json`). Por isso as telas continuam chamando a API no mesmo endereço, sem CORS
e sem chave nenhuma no navegador. O Railway também serve as telas sozinho (link reserva).

## 1. Railway (backend)

O serviço FastAPI é empacotado em `infra/Dockerfile` com:
- Python 3.11;
- clone de reserva do submódulo `builders-day-rio` (público) quando o provedor não faz checkout recursivo;
- pré-aquecimento do cache GTFS e do perfil histórico no build (boot em segundos);
- `triagem/requirements.txt` (psycopg, para o Supabase), `passageiro/requirements.txt` e `anthropic`.

Passo a passo:

1. **New Project → Deploy from GitHub Repo** → `mattaccioly/hack-day-1565`, branch `main`.
2. **Settings → Config-as-code → Config File Path:** `infra/railway.toml` (Dockerfile `infra/Dockerfile`, healthcheck `/health`). Raiz do serviço = raiz do repositório.
3. **Variables:**

   | Variável | Valor | Obrigatória |
   |---|---|---|
   | `ANTHROPIC_API_KEY` | chave da Anthropic (agentes de triagem e do passageiro) | sim |
   | `DATABASE_URL` | Supabase → **Connect → Session pooler** (porta 5432). É a mesma do `.env` local do Matheus | sim |
   | `FOGO_CRUZADO_EMAIL` / `FOGO_CRUZADO_PASSWORD` | conta da API Fogo Cruzado | sim (ferramenta do agente) |
   | `RELOGIO_INTERVALO_S` | `4` (segundos reais por minuto simulado no `play`) | não |

   Não precisa: `PORT` (o Railway injeta), `DATA_DIR` (o Dockerfile define), `TRIAGEM_DB` (só sem Supabase).
   `REDE_FONTE`/`SUPABASE_*` do `.env` local são da `frente/supabase` e o código de `main` não lê.
4. **Settings → Deploy:** 1 réplica, sem *sleep*/serverless (o laço do relógio roda dentro do processo).
5. **Settings → Networking → Generate Domain** → `https://<servico>.up.railway.app`.
6. Validar:
   ```bash
   curl https://<servico>.up.railway.app/health
   curl https://<servico>.up.railway.app/relogio
   curl https://<servico>.up.railway.app/fila        # 200 = triagem integrada e banco conectado
   curl https://<servico>.up.railway.app/indicadores
   ```
   Se `/fila` der 404, o roteador da triagem não subiu: veja nos logs "Falha ao integrar roteador
   opcional triagem.router" (quase sempre `DATABASE_URL` errada ou senha sem percent-encoding).

## 2. Supabase (banco)

Projeto `xcpguncdfvshvhfeuepj`. As migrações ficam em `supabase/migrations/`. Tabelas operacionais
(`eventos`, `triagens`, `cartoes`, `alertas`, `decisoes`, `situacoes`...) com RLS ligado e sem acesso
para `anon`/`authenticated`: só o backend lê e grava, pela `DATABASE_URL`.

`triagem/db.py` usa PostgreSQL quando `DATABASE_URL` está definida e SQLite quando não está. Ao
iniciar, ele garante (idempotente) as tabelas e colunas que o código usa. Mesmo assim, aplique a
migração `20261128183000_triagem_situacoes_motivo.sql` no **SQL Editor** antes do primeiro deploy:
ela cria `situacoes` com RLS e as colunas `cartoes.motivo_destino`, `alertas.modo` e
`alertas.motivo_destino`, que faltavam no banco.

Atenção: `python -m triagem.seed` e a nova rodada do relógio apagam/encerram dados. Com
`DATABASE_URL` no ambiente, eles agem no Supabase. Para testar localmente, rode sem `DATABASE_URL`.

## 3. Vercel (telas)

1. **Add New → Project** → `mattaccioly/hack-day-1565`.
2. **Root Directory:** `web` · **Framework Preset:** Other · **Build Command:** vazio · **Output Directory:** `.` (padrão).
3. Em `web/vercel.json`, troque `TROCAR-PELO-DOMINIO.up.railway.app` pelo domínio do Railway e faça commit (a Vercel não lê variável de ambiente em rewrite).
4. Deploy. Conferir `https://<projeto>.vercel.app/`, `/passageiro/`, `/gestao/` e `/docs`.

Enquanto o Railway não tem domínio, as telas na Vercel abrem com dados vazios. Dá para apontar
qualquer cópia das telas para outra API com `?api=https://<servico>.up.railway.app` no fim do link.

## Testes locais

```bash
python -m triagem.test_fluxo      # fluxo inteiro, SQLite temporário, sem rede e sem chave
python -m monitor_rt.test_smoke
```
O mesmo `triagem.test_fluxo` passa contra PostgreSQL (`DATABASE_URL` apontando para um Postgres
local descartável, nunca para o Supabase: o teste limpa as tabelas).
