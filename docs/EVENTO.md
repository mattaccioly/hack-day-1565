# Regras do 1565 Builders Day (1565 x TAICOR) — 28/11/2026

## Entrega
- **Prazo: 17:30**, no repositório **deles** (o git de entrega), com envio pelo **formulário**.
- O **README precisa ter um link funcionando (app no ar) e um exemplo de uso**.
- As apresentações só entram em foco **depois das 17:30**, quando o time já tiver fechado a entrega.
- Este repositório (`hack-day-1565`) foi criado no dia porque não podia existir antes do evento.

## Tema
- **Trilha principal: mobilidade urbana, proposta pela Prefeitura do Rio.**
  Pergunta central: como aproveitar o sistema de dados integrados para que os cidadãos saibam os horários de ônibus, trens e metrô.
- Alternativa: trilha aberta.

## Critério principal
**Como a solução usa um agente em produção.**

## Como o júri avalia (100 pts)
| Pts | Critério | Pergunta do júri |
|---|---|---|
| **30** | Impacto real | Quem vive o problema usaria a solução hoje? |
| **20** | Fluxo agêntico | O agente usa ferramentas e toma decisões? |
| 15 | Produto | O usuário conclui a tarefa e entende o resultado? |
| 15 | Engenharia | A solução é confiável e funciona em escala? |
| 10 | Ideia | A abordagem traz algo novo e resolve o problema? |
| 10 | Apresentação | O time mostra como o produto resolve o problema? |

**Desempate: maior nota em impacto real.**

## O que isso implica para nós
- **Impacto + agente valem 50%**: a solução precisa ser algo que um carioca usaria hoje (ex.: WhatsApp/web no celular), com um agente que **chama ferramentas de verdade** (APIs de GTFS/horários, GPS em tempo real, rotas) e **decide** (qual modal, qual horário, replanejar se atrasou).
- Mostrar as chamadas de ferramenta na interface (o passo a passo do agente) ajuda a pontuar em "fluxo agêntico" e em "produto".
- Engenharia: app no ar com deploy público, tratamento de erro quando uma API cair (fallback para cache/mock) e logs.
- O README é parte da nota: link no ar + exemplo de uso + arquitetura do agente em 1 diagrama.
