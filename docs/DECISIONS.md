# Decisões (log rápido)

| Hora | Decisão | Por quê | Quem |
|---|---|---|---|
| 10:02 | Repo de trabalho = `mattaccioly/hack-day-1565` (criado no dia) | Regra do evento: não pode existir antes | time |
| 10:02 | Trilha: mobilidade urbana (Prefeitura RJ) — confirmar | Tema principal anunciado | time |
| 12:08 | Alerta não depende do operador: o agente de triagem publica os alertas simples (Secretaria e passageiro) e o operador decide envios, casos que sobem e revisa depois. Detalhe em `docs/PIPELINE.md` | Meta de alerta em até 2 min e fluxo agêntico; a revisão posterior mantém `decisoes.csv` e a concordância | Matheus |
| 12:22 | Agente de triagem com modos de autonomia por tipo de evento (assistido, supervisionado, autônomo). Casos críticos (envio, risco a pessoas) sempre com o operador, com a solução já proposta. A entrega roda em assistido. Detalhe em `docs/PIPELINE.md` e `docs/PLANO.md` | O nível 3 exige decisão humana registrada; os 85% de concordância viram o critério para subir de modo | Matheus |
| | Stack: | | |
| | Branches: PR por frente ou push direto em main | | |
