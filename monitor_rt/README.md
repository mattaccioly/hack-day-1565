# `monitor_rt/` — API & Ferramentas de Análise em Tempo Real (Ônibus, BRT e VLT)

Módulo FastAPI desacoplado que cobre as **Etapas 1, 2, 3, 4a (online), 4b (detectores) e Contexto Externo** do [docs/PRD.md](../docs/PRD.md), pronto para ser consumido pelo **Agente de Triagem (CCO)**, pelo **App B2C (Passageiro)** e por demonstrações **Ao Vivo** ou em **Replay**.

## Cobertura Multi-Modal

| Modal | Ao Vivo (API SMTR) | Replay (Arquivos do Desafio) | Projeção no GTFS |
| :--- | :---: | :---: | :--- |
| **Ônibus (SPPO)** | ✅ | ✅ | `shape_id` direto + fallback por inferência + perfil histórico (`historico/`) |
| **BRT (MOBI-Rio)** | ✅ | — *(não está nos arquivos do desafio)* | Inferência automática de `shape_id` sobre o GTFS da MOBI-Rio (`agency_id=20001`) + `stop_times.txt` |
| **VLT Carioca** | ✅ | Parcial *(sem `shape_id`)* | Rastreamento cinemático por GPS (velocidade real por delta de posição e tempo parado) |

## Como rodar localmente

```bash
pip install -r monitor_rt/requirements.txt
uvicorn monitor_rt.api:app --reload --port 8001
```

Documentação interativa Swagger disponível em: `http://localhost:8001/docs`

> Na primeira execução o módulo gera caches em `monitor_rt/cache/` (ignorado pelo git) a partir do GTFS e das chegadas observadas de `builders-day-rio/mobilidade/`. A partir da segunda inicialização sobe em < 1s.

## Principais Endpoints

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Status da API e contagens do índice GTFS + histórico |
| `GET` | `/rt/modos/resumo` | Panorama ao vivo da frota nos 3 modais (`onibus`, `brt`, `vlt`) |
| `GET` | `/rt/linhas?modo=&q=` | Busca linhas cadastradas no GTFS (ônibus, BRT) + VLT |
| `GET` | `/rt/linha/{servico}` | Estado completo da linha: frota ativa, ETAs, índice de engarrafamento, qualidade do dado e eventos (`fonte=ao_vivo` ou `caso-adicional`, `linha-629`, etc.) |
| `GET` | `/rt/linha/{servico}/eventos` | Eventos candidatos (desvio, comboio, buraco, atraso, `viagem_nao_saiu`) no formato compatível com `eventos.csv` |
| `GET` | `/rt/linha/{servico}/contexto` | Chuva nas estações do **Alerta Rio** + tiroteios perto do traçado (**Fogo Cruzado**) + conector resiliente `api.dados.rio` (ocorrências COR + alagamentos 15min/IA, com fallback automático) + boletins **COR Rio** + **Open-Meteo**. **Só ao vivo:** com `fonte=` de replay responde `disponivel: false` |
| `GET` | `/rt/linha/{servico}/alternativas` | Linhas alternativas de ônibus e BRT a poucos metros de caminhada. Com `stop_id_destino` (ou `destino_lat`/`destino_lon`) só devolve linhas que chegam ao destino **no sentido certo**; sem destino vem `confere_destino: false` |
| `GET` | `/rt/cco/impacto-clima` | **Decisão Secretaria/CCO:** cruza áreas com chuva forte/alagamento contra todas as linhas GTFS (ônibus/BRT) na área, gerando recomendações operacionais (aceita `simular_estacao` e `simular_mm_15min` para demos em dia de sol) |
| `GET` | `/rt/pontos-proximos?lat=&lon=&raio=500` | Pontos de ônibus e estações BRT num raio (compatível com o contrato B2C) |
| `GET` | `/rt/ponto/{stop_id}` | Próximos veículos chegando no ponto com ETA e margem `±min` |
| `GET` | `/rt/veiculo/{id_veiculo}` | Telemetria, posição no traçado e próximos pontos de um veículo |
| `GET` | `/gtfs-rt/vehicle-positions` | Feed **GTFS-realtime** (protobuf, `application/x-protobuf`) de Vehicle Positions no instante do relógio; filtros `servico`, `modo`, `fonte`, `hora_simulada` |
| `GET` | `/gtfs-rt/vehicle-positions.json` | O mesmo feed em JSON, para depurar e para os agentes |
| `GET` | `/rt/contexto/rio` | Estações do Alerta Rio com chuva + status `api.dados.rio` (fallback automático) + boletins recentes do COR |
| `GET` | `/rt/ferramentas/schema?agente=` | Catálogo JSON Schema com **7 tools** para *tool calling*. `agente=triagem` ou `agente=passageiro` devolve só o que cada agente pode usar (o passageiro não recebe eventos candidatos nem contexto de segurança) |

## Exemplos rápidos (`curl`)

```bash
# 1. Ônibus ao vivo (ex.: linha 371)
curl "http://localhost:8001/rt/linha/371?fonte=ao_vivo"

# 2. BRT ao vivo (ex.: linha 22 — inferência automática de traçado no GTFS MOBI-Rio!)
curl "http://localhost:8001/rt/linha/22?fonte=ao_vivo&modo=brt"

# 3. VLT ao vivo
curl "http://localhost:8001/rt/linha/VLT-Linha%201?fonte=ao_vivo&modo=vlt"

# 4. Replay do desafio (caso adicional — linha 371 às 11h10 Rio = 14:10Z)
curl "http://localhost:8001/rt/linha/371?fonte=caso-adicional&hora_simulada=2026-01-03T14:10:00Z"

# 5. Contexto externo (Alerta Rio + COR) para a linha 371
curl "http://localhost:8001/rt/linha/371/contexto"

# 6. Pontos próximos (ex.: Praça Seca)
curl "http://localhost:8001/rt/pontos-proximos?lat=-22.8965&lon=-43.3522&raio=500"

# 7. Alternativas no corredor para a linha 371 (Cidadão + CCO)
curl "http://localhost:8001/rt/linha/371/alternativas?lat=-22.8965&lon=-43.3522&raio_m=400"

# 8. Decisão CCO/Secretaria — impacto de chuva (real ou simulando cenário extremo na demo)
curl "http://localhost:8001/rt/cco/impacto-clima?simular_estacao=Piedade&simular_mm_15min=18"
```

## Regras do contexto externo

- **Só ao vivo.** Nos casos do desafio as datas foram trocadas. Com `fonte=caso-adicional` (ou qualquer replay), `/rt/linha/{servico}/contexto` e `/rt/cco/impacto-clima` respondem `disponivel: false` em vez de devolver a chuva de hoje.
- **Simulação sempre rotulada.** `simular_estacao` e `simular_mm_15min` existem só nas rotas, para quem conduz a demo. A resposta traz `simulado: true` e `rotulo: "SIMULADO: ..."`, que a tela e o texto do aviso precisam mostrar. Em replay, só a estação simulada aparece. Esses parâmetros **não estão no catálogo de ferramentas**: o agente não consegue ligar a simulação.
- **Fogo Cruzado.** Preencha `FOGO_CRUZADO_EMAIL` e `FOGO_CRUZADO_PASSWORD` no `.env` da raiz. O módulo faz o login, guarda o token (cerca de 1 h) e renova sozinho. Sem credenciais ou com a API fora do ar, o bloco `fogo_cruzado` vem com `disponivel: false` e o motivo, e o resto da resposta segue normal. É dado sensível: só o agente de triagem recebe.

```bash
# 9. Alternativas que chegam ao destino, no sentido certo
curl "http://localhost:8001/rt/linha/629/alternativas?stop_id=3076O00030C9&stop_id_destino=3076O00036C0"

# 10. Ferramentas liberadas para o agente do passageiro
curl "http://localhost:8001/rt/ferramentas/schema?agente=passageiro"
```
