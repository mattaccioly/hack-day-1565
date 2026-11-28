# Resumo das frentes (14h20, 28/11) — visão da frente 3 (Ian)

## Branches no GitHub

| Branch | Último commit | O que tem |
|---|---|---|
| `main` | 13:32 Igor | Infra Railway, `/relogio`, laço por minuto, stub da triagem, modelo de previsão HistGB |
| `frente/triagem-2-4` | 13:31 Matheus | Banco SQLite + rotas `/avisos /fila /decisao /modos /indicadores /feedback`, agente de triagem (Haiku, limite 8 s), `decisoes.csv`. **Ainda não está na `main`** |
| `frente/triagem` | 13:25 Matheus | Versão anterior da triagem (já contida na `triagem-2-4`) |
| `frente/tempo-real`, `frente/tempo-real-pendencias` | 11:55–12:00 | Já entraram na `main` |
| `ian/produto` | agora | Marca, telas (`web/`) e agente do passageiro (`passageiro/`) |

## O que cada um fez

**Igor — modelagem (`modelagem/`, `entregas/`).** Previsão de chegada por perfil de tempo por trecho (v1: 77% dentro de 2 min no teste cego) e, às 13:32, pipeline de treino com HistGB (validação por sábado, teste cego em 21/11). Gerou os CSVs de previsão dos casos principal e adicional em `entregas/`.

**Nicholas — dados públicos e plataforma (`monitor_rt/`, `infra/`).** API FastAPI com GTFS, GPS ao vivo e replay de ônibus, BRT e VLT; detectores por regra (atraso, desvio, comboio, buraco, viagem que não saiu); contexto externo (Alerta Rio, COR, api.dados.rio, Fogo Cruzado); catálogo de ferramentas para os agentes. Deploy em Railway pelo `infra/Dockerfile`, relógio simulado (`/relogio`) e laço que chama `triagem.processar` a cada minuto. O `api.py` já inclui sozinho `triagem/router.py`, `passageiro/router.py` e serve a pasta `web/` na raiz.

**Matheus — triagem e Secretaria (`triagem/`).** Agente de triagem que chama ferramentas, recomenda avisar ou não, escreve o texto e justifica; modos de autonomia por tipo de evento (assistido, supervisionado, autônomo); fila do operador em três listas (críticos, subiram, revisar); decisões registradas; indicadores de concordância.

## APIs que já existem (todas no mesmo endereço)

| Rota | Para quê | Usada em |
|---|---|---|
| `GET /relogio`, `POST /relogio` | Hora simulada do replay; avançar, reproduzir, pausar | As duas telas |
| `GET /rt/ponto/{stop_id}` | Próximas chegadas com minutos, margem ± e trânsito | Meu ponto, Rotas |
| `GET /rt/linha/{servico}/alternativas` | Linhas que chegam ao mesmo destino | Rotas, agente do passageiro |
| `GET /rt/pontos-proximos` | Pontos perto de uma coordenada | Rotina |
| `GET /avisos`, `POST /feedback` | Alertas publicados; "o ônibus não passou" | Alertas |
| `GET /fila`, `POST /decisao` | Cartões do agente; Publicar / Ajustar / Rejeitar | Gestão |
| `GET/POST /modos`, `GET /indicadores` | Autonomia do agente; concordância e acerto da previsão | Gestão |
| `POST /agente/passageiro` | **Novo (frente 3):** hora de sair, chance, avisar ou calar, alternativa | Barra da rotina, Rotas |

Formatos: ver `docs/CONTRACTS.md` (congelado). Os dados de exemplo vêm do replay do caso adicional (linha 371, sábado), com rótulo SIMULADO na tela.

## O que faltava para o front funcionar, e o que ainda falta

1. **Merge da triagem na `main`** (Matheus). Sem ela, `/fila`, `/avisos` e `/modos` dão 404 e as telas mostram "ainda não disponível". Testei localmente juntando `main` + `frente/triagem-2-4` + `ian/produto`: tudo funcionou.
2. **Endereço público do Railway** (Nicholas): preciso dele para o README. O deploy acompanha a `main`.
3. **`ANTHROPIC_API_KEY` nas variáveis do Railway**: sem ela os dois agentes respondem só pela regra (o motivo aparece na tela).
4. Conflito conhecido: `.gitignore` muda nas duas branches (triagem e main). Resolver mantendo as linhas das duas.
