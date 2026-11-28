# Já Chego — 1565 Builders Day

> Trilha: **mobilidade urbana (Prefeitura do Rio)**. O ônibus, o BRT e o VLT do Rio no horário em que realmente chegam.

## Acesse
**App no ar:** <https://monitor-rt-production.up.railway.app>

- App do passageiro (celular): `/passageiro/`
- Já Chego Gestão, painel da Secretaria: `/gestor/` (sem login na demo; `/gestao/` redireciona)
- APIs e ferramentas dos agentes: `/docs`
- Decisões registradas, no formato da entrega: `/decisoes.csv`
- Arquivos oficiais de entrega no repositório: `entregas/previsoes-caso-adicional.csv`, `entregas/previsoes-caso-principal.csv`, `entregas/eventos.csv` e `entregas/decisoes.csv`
- Bônus, feed GTFS-realtime de Vehicle Positions: `/gtfs-rt/vehicle-positions` (protobuf) e `/gtfs-rt/vehicle-positions.json`

## Exemplo de uso
**Ao vivo, na rede inteira (padrão).** O servidor baixa da API da SMTR, uma vez por minuto, a frota inteira de ônibus, BRT e VLT (cerca de 3.400 veículos em 390 linhas num sábado à tarde). A cada minuto novo, os detectores rodam em todas as linhas com veículo na rua (cerca de 350, em 6 s) e o agente de triagem avalia as situações novas de maior confiança.
- Abra `/passageiro/` no celular e permita a localização. O app acha o ponto mais perto de você, mostra as próximas chegadas de **todas as linhas** desse ponto, com a hora prevista e a faixa de incerteza do modelo HistGB, e o agente calcula a hora de sair para a primeira linha que dá tempo de pegar a pé. Toque numa chegada para o agente acompanhar aquela linha; busque um destino no topo para comparar as linhas que chegam lá.
- Abra `/gestor/`: o cenário vem em **Ao vivo: rede inteira**, e a fila recebe os cartões triados pelo agente sozinha, a cada minuto. **+1 min** força um ciclo na hora.
- O estado da coleta está em `/health` (`frota_ao_vivo` e `ultimo_ciclo_ao_vivo`).

**Replay dos casos do desafio.** Para mostrar um caso conhecido, troque o **Cenário** na Gestão:
1. Abra `/gestor/`, confira ou edite seu nome em **Operador** e clique em **+1 min**. O relógio simulado (replay do caso adicional, com rótulo de replay/SIMULADO) avança, os detectores encontram ocorrências e o agente de triagem avalia cada uma (o botão mostra "Agente triando…" por alguns segundos) e manda os cartões para a fila.
2. Num cartão da linha 371, clique em **ver o raciocínio** para ver as ferramentas que o agente chamou, a justificativa e por que o caso chegou até você. Clique em **Publicar** (ou **Ajustar** para mudar o texto). A decisão fica registrada.
3. Logo abaixo ficam as ocorrências em que **o agente sugere não avisar** (um comboio sem buraco atrás não muda a espera de ninguém). Abra a lista e escolha **Concordar** ou **Avisar mesmo assim**, que publica o texto que você escrever. As duas respostas contam na concordância entre o agente e a operação.
4. Abra `/passageiro/` e, em **Rotina**, toque em "Usar o exemplo da demo" (371 do ponto Albano até a Praça Seca): a tela **Ponto** mostra as próximas chegadas com minutos e faixa de incerteza; a barra de baixo mostra a hora de sair de casa e a chance de pegar o ônibus, calculadas pelo agente do passageiro; o alerta publicado no passo 2 aparece no topo.
5. Em **Rotas**, veja a linha do tempo (sair de casa, embarque), as linhas alternativas que chegam ao mesmo destino e, em **Como o agente decidiu**, as ferramentas que ele chamou. Em **Alertas**, o botão "o ônibus não passou" manda um aviso anônimo para a operação.
6. De volta à Gestão, troque o **Cenário** para **caso crítico na linha 483** e clique em **+1 min**. Aparece um caso crítico real do replay: veículo parado com o sentido inteiro lento. O agente não publica nem decide: ele traz a situação, o envio proposto (agente de trânsito), o local e o aviso pronto, e quem decide é você (**Enviar**, **Outra ação** ou **Não enviar**).
7. **Baixar decisoes.csv** entrega as suas decisões no formato pedido pela Prefeitura. Em **Modos do agente**, passar um tipo para *supervisionado* faz o agente publicar sozinho os alertas de confiança alta e mandar para **Publicados para revisar**.

O replay tem cerca de 1 hora de dados. Quando acaba, **+1 min** recomeça do início; o botão **Recomeçar** faz o mesmo a qualquer momento. As decisões já tomadas continuam registradas.

Pela API: `curl -X POST <link>/agente/passageiro -H 'content-type: application/json' -d '{"rotina":{"servico":"371","stop_embarque":"4124O00003C0","stop_destino":"4124O00004C0","caminhada_min":4,"folga_min":2}}'`

## Resultados — Nível 1: previsão de chegada
Meta da Prefeitura: 90% das previsões com erro de até 2 minutos.

| Indicador | Linha de base dos organizadores | v1: tempo típico por trecho | **HistGB: v1 + correção ao vivo** |
|---|---|---|---|
| **Nota do script oficial nos 5 exemplos** (4.193 pedidos) | 40,3% | 77,4% | **81,0%** |
| **Teste cego na rede inteira, 21/11** (117.910 pedidos) | 47,0%¹ | 78,0% | **80,6%** |
| ↳ chegada em até 5 min | 67,9%¹ | 96,6% | **95,9%** |
| ↳ chegada de 5 a 10 min | 37,1%¹ | 81,3% | **81,9%** |
| ↳ chegada de 10 a 20 min | 35,4%¹ | 56,4% | **64,0%** |
| **Erro médio (min)** — indicador do Anexo I | 2,81¹ | 1,50 | **1,28** |
| Distância até a meta de 90% | −43 p.p. | −12 p.p. | **−9 p.p.** |

¹ Na rede inteira, a linha de base é a regra de bolso de 1,3 min por ponto que os organizadores dão como referência (46% no caso principal); o script oficial deles só tem resultado publicado para os 5 exemplos.
Modelos treinados com 31/10, 07 e 14/11; 21/11 só usado no teste final (cego). O modelo publicado é retreinado com os 4 sábados. Até 5 min o modelo já supera a meta de 90%; a linha 867 chega a 93,3%. O que falta para a meta está no horizonte de 10 a 20 min, onde mais histórico de sábados deve ajudar.

**Faixa de incerteza:** intervalo de predição conformal de 80%, medido em sábados que o modelo não viu: cobre **79,4%** das chegadas reais, com largura média de 3,9 min (a de 95% cobre 94,9%, com 7,4 min).

Detalhes, protocolo de validação e comparação de 10 modelos: [modelagem/README.md](modelagem/README.md).

No app ao vivo e nos replays, cada previsão diz de onde veio no campo `fonte_previsao` de `/previsoes`: o **HistGB (`v20261128-1445`)**, com faixa conformal `p10` a `p90` em todas as chegadas (inclusive quando o GPS traz um traçado de outro GTFS, usando o traçado inferido pelo monitor). Caso o modelo não esteja carregado, vale o perfil v1 por trecho com a mesma faixa por horizonte.

## O problema
No Rio, quem pega ônibus não sabe quando ele chega de verdade: a tabela não bate com a rua, a viagem que não saiu não é avisada e a Secretaria descobre os problemas depois do passageiro. Os dados de GPS da frota existem, mas não viram informação útil, nem para quem espera no ponto, nem para quem opera.

## A solução
Uma base só, calculada a partir do GPS e do GTFS, alimenta duas faces:
- **Passageiro:** previsão de chegada no ponto com faixa de incerteza, aviso de quando sair de casa, alertas da Secretaria e rota alternativa que chega ao mesmo destino.
- **Secretaria (Já Chego Gestão):** fila de alertas do agente para publicar, ajustar ou rejeitar, com o raciocínio à vista, modos de autonomia por tipo de evento e indicadores de concordância.

## Como os agentes funcionam
- **Detectores por regra** (código) acham candidatos no GPS: atraso, viagem que não saiu, desvio, comboio e intervalo longo.
- **Agente de triagem** (modelo de linguagem, `triagem/`): chama ferramentas (estado da linha, evidência, contexto externo, decisões parecidas), recomenda avisar ou não, escreve o texto e justifica. Pode publicar sozinho no modo supervisionado; casos críticos ficam sempre com o operador.
- **Operador** decide na tela de Gestão; cada decisão fica registrada (`decisoes.csv`) e mede a concordância que libera subir de modo.
- **Agente do passageiro** (`passageiro/`): recebe a rotina, consulta a previsão no ponto e os alertas publicados, decide avisar ou calar, calcula a hora de sair e a chance de pegar, e procura alternativa com destino conferido. Se o modelo não responder em 8 s, vale a regra, e a tela diz isso.

```
GPS + GTFS → saneamento → localização → estado da rede → previsão ─────────────► app do passageiro
                                                       → detectores → agente de triagem → operador → avisos
```

## Stack e como rodar localmente
Python 3.11, FastAPI, SQLite, Anthropic SDK; telas em HTML, CSS e JavaScript sem build, servidas pela própria API.
```bash
git submodule update --init      # dados do builders-day-rio
cp .env.example .env             # preencher ANTHROPIC_API_KEY
pip install -r monitor_rt/requirements.txt anthropic
uvicorn monitor_rt.api:app --port 8001   # abre em http://localhost:8001
```
Deploy: `infra/Dockerfile` no Railway, acompanhando a `main` (ver `infra/README.md`).

Sem `ANTHROPIC_API_KEY` o sistema continua de pé: a triagem sobe para o operador com o texto da regra e a marca "sem triagem", e o agente do passageiro responde pela regra, dizendo isso na tela.

Variáveis do modo ao vivo: `RELOGIO_FONTE_PADRAO` (`ao_vivo` por padrão; um replay, como `caso-adicional`, para a demo offline), `FROTA_AO_VIVO=0` (desliga o coletor da rede inteira), `TRIAGEM_MAX_NOVOS_AO_VIVO` (situações novas triadas pelo modelo por minuto ao vivo, padrão 6; cada uma é uma chamada ao modelo).

### Como testar
```bash
python3 -m monitor_rt.test_smoke   # rotas da plataforma, relógio, catálogo de ferramentas e feed GTFS-realtime
python3 -m triagem.test_fluxo      # o fluxo inteiro: relógio → detectores → triagem → fila → decisão → aviso
                                   # → agente do passageiro → modos → caso crítico → decisoes.csv
```
Os dois rodam sem rede e sem chave (fixam `RELOGIO_FONTE_PADRAO=caso-adicional` e `FROTA_AO_VIVO=0`) (no teste de fluxo a triagem é uma regra fixa). Os agentes de verdade são conferidos pelo exemplo de uso acima, com a chave no `.env`.

## O que veio pronto
- Dados, GTFS, scripts de linha de base e de avaliação: [builders-day-rio](https://github.com/mattaccioly/builders-day-rio) (SMTR, Prefeitura do Rio de Janeiro)
- Skills do Claude Code `grill-me`, `grilling`, `prototype` e `handoff` ([mattpocock/skills](https://github.com/mattpocock/skills), MIT) e modelos de documentação do time (`docs/`), escritos antes das 10h, sem código
- Bibliotecas: FastAPI, Uvicorn, Pydantic, NumPy, pandas, scikit-learn, httpx, Anthropic SDK; fontes Saira, Outfit e Doto (Google Fonts)

## Time
- Nome do time: 1565
- **Ian** — produto, marca, telas do passageiro e da Secretaria, agente do passageiro
- **Nicholas** — dados públicos, plataforma em tempo real, infraestrutura e deploy
- **Matheus** — agente de triagem, modos de autonomia, fila e decisões da Secretaria
- **Igor** — modelo de previsão de chegada, avaliação e arquivos de entrega

---
Docs internos: [PRD](docs/PRD.md) · [Contratos](docs/CONTRACTS.md) · [Tarefas](docs/TASKS.md) · [Decisões](docs/DECISIONS.md) · [Regras do evento](docs/EVENTO.md) · [Resumo das frentes](docs/RESUMO-FRENTES.md) · [Marca](docs/marca/DESIGN.md)
