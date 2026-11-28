# Decisões (log rápido)

| Hora | Decisão | Por quê | Quem |
|---|---|---|---|
| 10:02 | Repo de trabalho = `mattaccioly/hack-day-1565` (criado no dia) | Regra do evento: não pode existir antes | time |
| 10:02 | Trilha: mobilidade urbana (Prefeitura RJ) — confirmar | Tema principal anunciado | time |
| 12:08 | Alerta não depende do operador: o agente de triagem publica os alertas simples (Secretaria e passageiro) e o operador decide envios, casos que sobem e revisa depois. Detalhe em `docs/PIPELINE.md` | Meta de alerta em até 2 min e fluxo agêntico; a revisão posterior mantém `decisoes.csv` e a concordância | Matheus |
| 12:22 | Agente de triagem com modos de autonomia por tipo de evento (assistido, supervisionado, autônomo). Casos críticos (envio, risco a pessoas) sempre com o operador, com a solução já proposta. A entrega roda em assistido. Detalhe em `docs/PIPELINE.md` e `docs/PLANO.md` | O nível 3 exige decisão humana registrada; os 85% de concordância viram o critério para subir de modo | Matheus |
| 15:00 | Integração final: entra `frente/gtfs-rt` (bônus do edital). `frente/supabase` fica fora do deploy da entrega, **a confirmar pelo Matheus** | Do jeito que está, ela exige login com papel de operador em `/fila`, `/decisao`, `/modos` e `POST /relogio` (o jurado não testaria sozinho, e a ferramenta `/rt/cco/impacto-clima` do agente passaria a dar 401), restringe o CORS a localhost, troca o Dockerfile do Railway e traz um `triagem/db.py` anterior às tarefas 2.3 a 2.5 (sem `situacoes`, sem `motivo_destino`) | Matheus (com Claude) |
| 15:00 | Um buraco de intervalo é uma situação por linha e sentido, não por ponto | O detector reemite o mesmo buraco a cada minuto com outro ponto: abria triagem, cartão e alerta novos por minuto e encerrava o alerta publicado em 2 min | Matheus (com Claude) |
| 15:00 | Quando o relógio volta no tempo ou troca de fonte, a triagem abre nova rodada (encerra alertas, tira da fila os cartões sem decisão, libera os eventos); as decisões ficam | O replay dura cerca de 1 h; depois de rodar uma vez nenhum cartão novo aparecia e o fluxo principal parava no link público | Matheus (com Claude) |
| 15:00 | As ferramentas do agente de triagem seguem a fonte do `/relogio` | O caso crítico real está na `linha-483`; antes exigia reiniciar o servidor com `TRIAGEM_FONTE` | Matheus (com Claude) |
| 15:40 | Deploy: telas na Vercel (`web/`, rewrite de tudo para o Railway), API e agentes no Railway, banco no Supabase via `DATABASE_URL` (Session pooler). `triagem/db.py` de `main` ganha o caminho PostgreSQL (SQLite segue sem a variável); a autenticação da `frente/supabase` continua fora. Passo a passo em `infra/README.md` | Mesma origem para as telas (sem CORS nem chave no navegador), dados persistem fora do container, e o jurado testa sem login | Matheus (com Claude) |
| | Stack: | | |
| | Branches: PR por frente ou push direto em main | | |
