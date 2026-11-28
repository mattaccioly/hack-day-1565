# Contratos entre frentes

> Fechado às 12h45 de 28/11. **Congelado:** mudar qualquer formato aqui exige avisar o time antes. Cada frente usa estes formatos como mock até a peça real ficar pronta. Quem é dono de cada rota está em [TASKS.md](TASKS.md).

## Rotas e donos

| Método | Rota | Dono | Quem consome |
|---|---|---|---|
| GET, POST | `/relogio` | Plataforma (Nickolas) | Todos |
| GET | `/rt/*` (estado da linha, eventos, contexto, ponto, alternativas, ferramentas) | Plataforma (Nickolas) | Agentes e telas |
| GET | `/avisos` | Triagem (Matheus) | Telas, agente do passageiro |
| GET | `/fila` | Triagem (Matheus) | Tela do operador |
| POST | `/decisao` | Triagem (Matheus) | Tela do operador |
| GET, POST | `/modos` | Triagem (Matheus) | Tela do operador |
| GET | `/indicadores` | Triagem (Matheus) | As duas telas |
| POST | `/feedback` | Triagem (Matheus) | Tela do passageiro |
| POST | `/agente/passageiro` | Passageiro (Ian) | Tela do passageiro |

## Formatos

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

## Arquivos de entrega

`eventos.csv` e `decisoes.csv` seguem exatamente `builders-day-rio/mobilidade/referencias/modelo-eventos.csv` e `modelo-decisoes.csv`. As previsões seguem `modelo-previsoes.csv` (UTC, IDs como texto).
