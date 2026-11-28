# Frentes e tarefas

> Divisão de 12h35 de 28/11 para executar o [PLANO.md](PLANO.md). Quatro frentes que andam em paralelo, cada uma dona de pastas próprias, ligadas só pelo contrato abaixo. Cada pessoa roda 2 ou 3 agentes de código, um por linha da sua tabela.

## Regra para trabalhar em paralelo

1. **Cada frente só edita as suas pastas.** Arquivo de outra frente: pede ao dono.
2. **Ninguém espera ninguém.** Até a peça do outro ficar pronta, use mock no formato do contrato abaixo.
3. **Um agente por arquivo.** Dois agentes da mesma pessoa não mexem no mesmo arquivo; cada um trabalha num `git worktree` ou em arquivos separados.
4. **Push pequeno e frequente na `main`**, com `git pull --rebase` antes. O deploy acompanha a `main`.
5. **O único ponto de encontro no código é o `monitor_rt/api.py`**, onde os roteadores das outras frentes são incluídos. Dono: Nickolas.

## Frentes

| Frente | Dono | Pastas | Entrega principal |
|---|---|---|---|
| 1. Plataforma e tempo real | Nickolas | `monitor_rt/`, `infra/`, `.env.example` | Serviço no ar, relógio, laço por minuto, `eventos.csv` |
| 2. Triagem e Secretaria | Matheus | `triagem/` | Agente de triagem, modos, fila, decisões, `decisoes.csv` |
| 3. Telas e passageiro | Ian | `web/`, `passageiro/` | Tela do operador, tela do passageiro, agente do passageiro |
| 4. Modelagem, entrega e pitch | Igor | `modelagem/`, `entregas/`, `README.md`, `pitch/` | Previsão final, CSVs, README, roteiro e vídeo da demo |

## Tarefas por frente

Cada linha é um agente de código. As linhas da mesma frente não dependem uma da outra, a não ser onde está escrito.

### 1. Plataforma e tempo real (Nickolas)

| # | Tarefa | Até | Pronto quando |
|---|---|---|---|
| 1.1 | **Deploy público** do `monitor_rt` (Python 3.10+, cache do GTFS gerado no build, `DATA_DIR` apontando para o submódulo) | 13h30 | `/health` responde pelo link de fora |
| 1.2 | **Relógio e laço por minuto** em replay: `/relogio` e a chamada `triagem.processar(eventos, agora)` a cada minuto, com um stub enquanto a frente 2 não entrega | 14h00 | Avançar o relógio gera eventos novos e chama o stub |
| 1.3 | **`eventos.csv`** gravado pelo laço no formato de `modelo-eventos.csv`, rodando o replay inteiro dos dois casos | 15h00 | Arquivos em `entregas/` |
| 1.4 | Fogo Cruzado com as credenciais reais no `.env` do servidor: uma chamada, conferir o fuso do campo `date` | 14h30 | `/rt/contexto/rio` devolve `disponivel: true` |
| 1.5 | Incluir os roteadores de `triagem/` e `passageiro/` no `api.py` e servir `web/` como arquivos estáticos | quando cada um existir | As telas abrem no mesmo link |

Bônus, só depois das 15h00 se sobrar alguém: feed GTFS-realtime de Vehicle Positions a partir do estado da rede.

### 2. Triagem e Secretaria (Matheus)

| # | Tarefa | Até | Pronto quando |
|---|---|---|---|
| 2.1 | **Banco (SQLite) e rotas** `/avisos`, `/fila`, `/decisao`, `/modos`, `/indicadores`, `/feedback` em `triagem/router.py`, primeiro com dados de exemplo | 13h30 | As rotas respondem no formato do contrato; a frente 3 já pode trocar o mock |
| 2.2 | **Agente de triagem**: laço de ferramentas do catálogo (`?agente=triagem`), saída em JSON, limite de 8 s com texto da regra, registro das ferramentas chamadas | 14h30 | Um evento do replay vira triagem com as ferramentas registradas |
| 2.3 | **Modos e regra de autonomia** por tipo de evento; ciclo do alerta (publicar, atualizar, encerrar). Depende de 2.1 | 14h30 | Trocar "comboio" para supervisionado faz o alerta sair sem clique |
| 2.4 | `decisoes.csv` exportado do banco; indicadores de concordância e retirada; proposta de subir de modo depois de 10 decisões | 15h30 | Arquivo no formato de `modelo-decisoes.csv` |
| 2.5 | Um caso crítico com solução proposta e casos parecidos (`acoes.csv`). **Primeiro corte** se atrasar | 15h30 | Cartão "veículo parado com lentidão no sentido" com enviar ou não enviar |

### 3. Telas e passageiro (Ian)

| # | Tarefa | Até | Pronto quando |
|---|---|---|---|
| 3.1 | **Tela do operador** (`web/operador`): casos críticos, alertas que subiram com decisão em 1 clique, publicados para revisar, painel de modos, ferramentas chamadas, relógio simulado visível, rótulo "SIMULADO". Começa com mock | 14h30 | Uma decisão na tela chega a `/decisao` |
| 3.2 | **Tela do passageiro** (`web/passageiro`): rotina salva no aparelho, "saia em X min" com faixa, cartões de alerta com os dois selos, botão "não passou" | 14h30 | A persona da 371 vê a previsão e o alerta |
| 3.3 | **Agente do passageiro** (`passageiro/`): `POST /agente/passageiro` com as ferramentas do catálogo (`?agente=passageiro`) e `/avisos`; decide avisar, calar, hora de sair e alternativa com destino | 14h30 | Responde a rotina da persona no relógio simulado |

As duas telas podem ser agentes diferentes desde o início: só compartilham um arquivo de estilos, que nasce na 3.1.

### 4. Modelagem, entrega e pitch (Igor)

| # | Tarefa | Até | Pronto quando |
|---|---|---|---|
| 4.1 | **Previsão v2** no teste cego; entra nos CSVs **só se ganhar do v1** | 14h30 | Tabela comparativa em `modelagem/README.md` |
| 4.2 | Faixa de incerteza (P10 e P90) por horizonte, no formato que o `monitor_rt` lê. Entregar ao Nickolas como arquivo | 14h30 | A margem da API vem do erro medido |
| 4.3 | **README da entrega**: problema, arquitetura, onde entra a decisão humana, "modelo diferente" declarado, o que veio pronto, link e exemplo de uso. Esqueleto já, link depois | 16h30 | Uma pessoa de fora segue o exemplo sem ajuda |
| 4.4 | **Roteiro da demo e pitch de 6 min**; vídeo de 60 s de reserva gravado sobre o deploy | 17h00 | Ensaio cronometrado |
| 4.5 | Às 15h30: operador humano no replay do caso adicional, em modo assistido, para gerar o `decisoes.csv` com decisões reais | 16h30 | Toda linha tem `decisao_humana` e `operador` |

## Contrato mínimo para trabalhar em paralelo

Proposta para fechar às 12h45 e copiar para `docs/CONTRACTS.md` (que só muda com aviso ao time). É o que cada frente usa como mock.

**Relógio** — `GET /relogio` → `{"agora_utc": "2026-01-03T14:05:00Z", "agora_rio": "11:05", "fonte": "caso-adicional", "rodando": true}`. `POST /relogio` com `{"acao": "avancar" | "play" | "pausar", "minutos": 1}`.

**Ponte do laço (Python, frente 1 → frente 2)** — `triagem.processar(eventos: list[dict], agora_utc: str) -> None`. Cada evento tem as colunas de `modelo-eventos.csv`.

**Alerta publicado** — `GET /avisos?servico=&stop_id=`
```json
{ "id": "al-001", "id_evento": "ev-3fa2c1d0", "tipo": "buraco", "servico": "371", "stop_ids": ["4124O00003C0"],
  "texto": "Linha 371 para Praça Seca com intervalo acima do normal. Próximo ônibus em cerca de 18 min.",
  "nivel_comunicacao": "ativo", "selo": "automatico", "simulado": false, "status": "ativo",
  "publicado_em": "2026-01-03T14:08:55Z", "atualizado_em": "2026-01-03T14:08:55Z", "proximo_onibus_min": 18 }
```
`selo`: `automatico` ou `confirmado`. `status`: `ativo`, `encerrado` ou `retirado`.

**Cartão da fila** — `GET /fila` → `{"criticos": [...], "subiram": [...], "revisar": [...]}`
```json
{ "id": "ct-001", "id_evento": "ev-3fa2c1d0", "classe": "rotina", "tipo": "buraco", "servico": "371", "modo": "assistido",
  "recomendacao": "avisar", "confianca_triagem": 0.86, "texto_sugerido": "...", "justificativa": "...",
  "ferramentas_usadas": [{"nome": "estado_da_linha", "entrada": {}, "resumo": "9 de 11 com traçado"}],
  "solucao_proposta": null, "casos_parecidos": [], "simulado": false, "criado_em": "2026-01-03T14:08:55Z" }
```

**Decisão** — `POST /decisao` com `{"id_cartao": "ct-001", "acao": "aceitar", "texto_final": "...", "operador": "Igor"}`. `acao`: `aceitar`, `rejeitar`, `ajustar` (fila "subiram"); `manter`, `corrigir`, `retirar` (fila "revisar"); `enviar`, `nao_enviar`, `outra` (fila "criticos").

**Modos** — `GET /modos` → `{"buraco": {"modo": "assistido", "teto": "supervisionado", "concordancia": 0.9, "retirada": 0.0, "n": 12, "proposta": "supervisionado"}}`. `POST /modos` com `{"tipo": "buraco", "modo": "supervisionado", "operador": "Igor"}`.

**Indicadores** — `GET /indicadores` → `{"concordancia": 0.88, "retirada": 0.04, "tempo_ate_alerta_s": 62, "previsao_2min": 0.78, "n_decisoes": 25}`.

**Agente do passageiro** — `POST /agente/passageiro` com `{"rotina": {"servico": "371", "stop_embarque": "...", "stop_destino": "...", "caminhada_min": 4, "folga_min": 2}, "agora_utc": "..."}` → `{"avisar": true, "hora_de_sair": "...", "texto": "...", "chance_de_pegar": 0.8, "alternativa": null, "motivo": "...", "ferramentas_usadas": [...]}`.

**Feedback** — `POST /feedback` com `{"servico": "371", "stop_id": "...", "tipo": "nao_passou", "enviado_em": "..."}`. Sem identificação.

Chave do modelo de linguagem: `ANTHROPIC_API_KEY` no `.env`, a mesma para os dois agentes.

## Dependências entre frentes

| Quem precisa | De quê | Até | Enquanto isso |
|---|---|---|---|
| Todos | Contrato acima fechado | 12h45 | — |
| Frentes 2, 3 e 4 | Link público (1.1) | 13h30 | Rodam local |
| Frente 3 | Rotas da frente 2 com exemplo (2.1) | 13h30 | Mock em `web/mock/` |
| Frente 2 | Laço chamando `triagem.processar` (1.2) | 14h00 | Chama a função à mão com eventos de `/rt/linha/371/eventos` |
| Frente 1 | Faixa de incerteza (4.2) | 14h30 | Mantém a margem atual |
| Frente 4 | Tudo integrado para o `decisoes.csv` (4.5) | 15h30 | Escreve o README e o roteiro |

## Cronograma

| Hora | Marco |
|---|---|
| **12h45** | Contrato fechado; cada frente abre seus agentes |
| **13h30** | Link público; rotas da triagem com dados de exemplo |
| **14h30** | **Checkpoint:** evento do replay → triagem → decisão ou publicação → alerta na tela do passageiro, pelo link público |
| **15h30** | **Congelamento**: só correção e polimento. Início do replay com operador humano (4.5) |
| 16h30 | Deploy final, README com link e exemplo de uso |
| **17h15** | Push final e envio do formulário |

## Se atrasar, cortar nesta ordem

1. 2.5 (caso crítico) · 2. proposta de subir de modo ao vivo · 3. botão "não passou" · 4. Fogo Cruzado ao vivo · 5. bônus GTFS-realtime.

**Nunca cortar:** link público, os dois CSVs de previsão, triagem com ferramentas e decisão humana registrada, "saia em X min".
