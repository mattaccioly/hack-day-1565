# CLAUDE.md — 1565 Builders Day (time de 4)

Contexto: hackathon de 1 dia (1565 x TAICOR). Tema: **mobilidade urbana (Prefeitura do Rio)**. Os cidadãos devem conseguir saber os horários de ônibus, trem e metrô usando os dados integrados.
**Critério principal: uso de agente em produção.** O júri dá 30 pts para impacto real e 20 para fluxo agêntico (o agente usa ferramentas e toma decisões). Detalhes em `docs/EVENTO.md`.
**Entrega até 17:30**, no repositório deles e pelo formulário. O README precisa ter **link funcionando + exemplo de uso**.
Todos os 4 membros usam Claude Code neste mesmo repositório, em paralelo.

## Fonte da verdade
- `docs/PRD.md` — problema, usuário, escopo do MVP, fora de escopo. Ninguém codifica fora do PRD sem atualizar o PRD.
- `docs/CONTRACTS.md` — interfaces entre as frentes (schemas de dados, rotas de API, props de componentes). **Congelado depois do kickoff**; mudar exige avisar o time.
- `docs/TASKS.md` — quem faz o quê. Cada pessoa só edita os arquivos da sua frente.
- `docs/DECISIONS.md` — decisões rápidas (1 linha cada, com hora).
- `docs/EVENTO.md` — regras, prazo e critérios do júri. Toda decisão de escopo deve maximizar impacto real e fluxo agêntico.

## Regras para o Claude
1. Antes de implementar, leia PRD, CONTRACTS e TASKS. Trabalhe só na frente indicada pelo usuário.
2. Não altere arquivos de outra frente nem `docs/CONTRACTS.md` sem o usuário pedir explicitamente.
3. Se faltar algo no contrato, use mock/stub com o formato do contrato — não invente outro formato.
4. Commits pequenos e frequentes (a cada ~30–45 min), mensagem `tipo(frente): descrição`, ex.: `feat(api): rota /ocorrencias`.
5. Sempre `git pull --rebase` antes de `git push`. Conflito em arquivo de outra frente: pare e avise.
6. Priorize o caminho feliz do demo. Sem refatorações, sem testes extensos, sem features fora do MVP.
7. Segredos (API keys) só em `.env` (no `.gitignore`). Nunca commitar.

## Skills do repo (`.claude/skills/`, de mattpocock/skills, MIT)
- `/grill-me` → entrevista em rodadas (usa `grilling`). Rodar UMA vez com o time todo, no kickoff, para fechar o PRD. Depois, cada frente pode rodar de novo no seu pedaço.
- `/prototype` → protótipo descartável para validar lógica ou UI antes de construir de verdade.
- `/handoff` → resume a sessão para outra pessoa ou agente continuar (ex.: trocar de frente, contexto cheio).
- Não implemente nada durante um grilling: espere o usuário confirmar o entendimento compartilhado.

## Fluxo de branches
- `main` sempre demonstrável. Cada frente trabalha em `frente/<nome>` e abre PR curto, ou faz push direto em `main` se o time decidir (decisão registrada em DECISIONS.md).
- Integração obrigatória a cada 1h30 ("checkpoint"): todos fazem merge em `main` e testam o demo ponta a ponta.

## Stack
(preencher no kickoff — ver DECISIONS.md)

## Como rodar
(preencher no kickoff)
