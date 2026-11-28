# Modelagem preditiva — contexto e decisões (frente do Igor)

> Registro do grill me e da pesquisa feita até 11h28 de 28/11. Complementa o pipeline do `docs/PRD.md` (etapa 4a).

## Divisão do time
- **Igor:** modelagem preditiva (Nível 1, previsão de chegada).
- **Nickolas:** dados externos em tempo real (clima, violência etc.).
- **Matheus e Ian:** pipeline como um todo (saneamento → detecção → agente → operador).

## Produto: duas jornadas
1. **Usuário final (passageiro):** objetivo parecido com o do Moovit. Diz qual ônibus pegar, quando ele chega, com a maior precisão possível, e alerta em caso de alteração.
2. **Secretaria (SMTR / COM Rio):** indicadores e visualizações para melhorar a mobilidade, com decisão em tempo real (alertas, triagem pelo agente e decisão do operador registrada).

## Decisões de modelagem
| # | Decisão | Por quê |
|---|---|---|
| D1 | Trilha Prefeitura do Rio | Dados prontos, gabarito para medir, dor com números oficiais |
| D2 | **Foco no modelo dinâmico** (ônibus já com GPS no traçado) | Os pedidos avaliados pelo júri são todos de ônibus em viagem (próximos 15 pontos) |
| D3 | **Um modelo só, executado de novo a cada minuto** com os dados novos (realimentação por features, sem re-treino durante o dia) | A previsão do mesmo ônibus vai se corrigindo ao longo do tempo. Re-treino noturno com as chegadas do dia fica como roteiro |
| D4 | "Ônibus que ainda não saiu" = **regime de terminal** dentro do mesmo modelo (quando sai + viagem). Sem ônibus visível: regra simples pelo intervalo típico (não é um modelo) | Com o GPS da frota, o próximo ônibus quase sempre já é visível (no terminal ou na volta) |
| D5 | Modelo = **v1 (perfil histórico por trecho) + LightGBM que corrige o resíduo** | Híbrido histórico + tempo real é o que a literatura aponta como melhor. É interpretável e cabe no tempo |
| D6 | Validação sem vazamento: **treino em 07 e 14/11, ajuste em 14/11, teste cego em 21/11** (rede inteira e os 5 exemplos) | O júri abre o código. A nota precisa ser honesta |
| D7 | Saída para o produto: previsão central + **faixa (percentis 10 e 90)** + motivos | O agente usa a confiança para decidir se avisa o público; a tela mostra "chega em 6–8 min" |
| D8 | Contexto externo (clima etc.) **entra no agente, não na previsão** (decisão do PRD) | O efeito já aparece no GPS de quem acabou de passar; as datas dos casos foram trocadas |

## Decisões do grill me (11h20–11h28)
| # | Decisão | Por quê |
|---|---|---|
| D9 | **Foco em sábado.** Depois afirmamos que a mesma metodologia se replica para os outros dias e horários (histórico do BigQuery da Prefeitura, projeto `rj-smtr`) | Todos os dados e todos os casos avaliados são sábado das 10h às 11h10; features de dia e hora não teriam efeito agora |
| D10 | **Treino com 07, 14 e 21/11.** Escolha de modelo e hiperparâmetros por validação cruzada deixando um sábado de fora por vez, só dentro do treino | Usa todo o histórico, como a validação cruzada no treino do artigo da UTI (Peres et al., 2022) |
| D11 | **Teste cego: hoje, 28/11 (sábado), das 10h às 11h10**, com dados abertos (estudo do Nickolas) ou com o `baixar_gps.py` dos organizadores. Chegadas calculadas com o `chegadas_observadas.py` deles. Pedidos gerados como os oficiais | Mesmo regime dos casos, o dado mais recente possível, e não pode ser um dos dias do caso (risco de vazamento descartado) |
| D12 | **Treinar vários modelos e escolher pelo desempenho**, sem escolher nenhum de antemão | Metodologia do artigo da UTI: vários modelos de ML + stacking, comparados na mesma base |
| D13 | Validação externa = casos de entrega, medidos pelos jurados | Equivalente à validação externa do artigo |
| D14 | **Features (Q3 aprovada):** (a) ônibus agora: distância restante, pontos à frente, velocidade recente suavizada, tempo parado; (b) o próprio ônibus no dia: ritmo nos últimos trechos comparado com o típico; (c) a rede agora: ritmo dos outros ônibus nos trechos à frente, nos últimos 30 min; (d) regime de terminal | Híbrido histórico + tempo real, apontado pela literatura como o melhor |

## Pipeline de modelagem (adaptado de Peres et al., 2022 e TRIPOD+AI/CRISP-DM)
1. **Preparação:** saneamento dos organizadores (repetidos, relógio errado, regra de disponibilidade, projeção no traçado). Casos extremos do alvo tratados pelo método do intervalo interquartil. O alvo já é truncado em 20 min pela definição dos pedidos.
2. **Divisão:** treino 07+14+21/11 (validação cruzada por dia) → teste cego 28/11 → validação externa com os jurados.
3. **Pré-processamento ajustado só no treino:** preencher faltantes, normalizar para os modelos que precisam, analisar correlação entre features.
4. **Modelos candidatos:**
   - referências: linha de base dos organizadores, 1,3 min por ponto, v1;
   - do artigo da UTI: regressão linear, GLM, kNN, CART, Random Forest, Bagging, SVR, GBM;
   - da literatura: XGBoost, LightGBM, Kalman sobre o ritmo do ônibus, LSTM/GRU;
   - stacking (ex.: Random Forest + regressão linear, com meta-modelo GBM, GLM ou Random Forest).
   - Fora: GNN/T-GCN (exige grafo viário e séries longas). SVR e kNN em subamostra (2 núcleos).
5. **Métricas:** % dentro de 2 min (a do júri), erro absoluto médio, erro quadrático médio, % por horizonte (0–5, 5–10, 10–20 min), calibração observado × previsto, cobertura da faixa P10–P90, intervalos de confiança por bootstrap. Reportar **cada sábado separado e juntos** e o **corte só com os pedidos das 11h10** (o instante dos pedidos oficiais). Em caso de empate estatístico, fica o modelo mais simples.
6. **Entrega:** importância das features, tabela comparativa no README (no formato da Tabela 1 do artigo), CSVs finais com o modelo escolhido.

## Resultados até agora (dentro de 2 min)
| Modelo | Teste | Nota |
|---|---|---|
| Linha de base dos organizadores | 5 exemplos | ~40% (26–47% por linha) |
| Regra de bolso de 1,3 min por ponto | caso principal | 46,0% (referência dos organizadores) |
| **v1** perfil por trecho (no repositório) | 5 exemplos, cego | **77,1%** (conferido com o script oficial: 80,6% na linha 629) |
| v1 | rede inteira 21/11, cego | 77,6% (117.910 pedidos) |
| v2 preliminar (LightGBM, sem features ao vivo, local) | rede inteira 21/11 | 79,2% — sobe de 56% para 63% no horizonte de 10 a 20 min |

Onde mais erra: horizonte de 10 a 20 min e ônibus parados no terminal. Os CSVs de entrega com o v1 já estão em `entregas/`.

## Benchmarks
- **No Rio, para o passageiro:** Moovit (tempo real com GPS das operadoras; parceria com o COR-Rio), Cittamobi (com a Rio Ônibus) e Google Maps. Eles dependem de dados das operadoras, não de um feed oficial da Prefeitura.
- **Na Prefeitura:** COM Rio, inaugurado em 01/10/2026 (GPS, bilhetagem Jaé, câmeras; 10 estações de trabalho e 33 profissionais). A reportagem não menciona previsão de chegada nem IA.
- **São Paulo:** SPTrans Olho Vivo, uma API pública com posição e previsão. Há queixas de atraso e instabilidade.
- **Boston (MBTA):** precisão medida por horizonte (0–3 min: 1 min adiantado a 1 min atrasado; 12–30 min: 4 min adiantado a 6 min atrasado). Subiu de 75% para 84% quando a precisão virou critério de contratação. A meta do Rio (2 min em 90% para qualquer horizonte) é mais exigente.
- **Swiftly** (200+ agências) e **Optibus Agent** (jun/2026, "a IA é o copiloto, não o capitão"): o produto comercial mais próximo dos níveis 2 e 3.

## Literatura (pesquisas do Igor na Scopus AI)
**Busca 1 (previsão de tráfego, tipo Waze/Google Maps; 19 + 6 artigos):** a literatura é dominada por previsão de fluxo e velocidade em vias com sensores fixos (LSTM de Ma et al. 2015, CNN 2017, T-GCN 2020, revisões 2018–2026). Três dos artigos são sobre tráfego de internet. Modelos profundos exigem séries longas e regulares que não temos (3 sábados × 90 min). Destaque: *Traffic Speed Prediction Using Explicit Spatial Temporal Dynamics* (IEEE ITSC 2024) monta à mão uma vizinhança espaço-temporal e **empata com o T-GCN sendo interpretável**. É a justificativa das features (b) e (c).

**Busca 2 (previsão de chegada de ônibus por GPS/AVL):**
- **Híbridos histórico + tempo real têm o melhor desempenho geral** (confirma D5).
- Kalman é robusto a GPS ruidoso e esparso, mas fica atrás nos horizontes longos.
- LSTM e CNN-LSTM têm alta precisão, mas pedem mais dados. Os números "dentro de 2 min" vêm de cenários com poucas linhas e meses de dados.
- O tempo parado no terminal precisa ser modelado explicitamente (confirma D4).
- Gradient boosting não apareceu nos resumos recuperados (ausência de evidência, não evidência contra).
- **Não há estudos de cidades latino-americanas:** é um argumento para o pitch.
- Busca usada: *"Best methods for real-time bus arrival time prediction from GPS/AVL data: combining historical travel times between stops with real-time info from the bus and buses ahead. Compare gradient boosting, Kalman filters and deep learning (LSTM, GNN) on accuracy by horizon (errors within 2 min), noisy/sparse GPS, terminal dwell time and bunching. Include Latin American cities if possible."*

## Argumentos para o pitch
- "Apps de 'quando chega' já existem. O que falta à cidade é o lado do operador, e um feed oficial que o Moovit e o Google possam consumir."
- "A literatura usa redes neurais em grafo; nós usamos a mesma informação espaço-temporal de forma explícita, o que dá para auditar, como a Prefeitura pede."
- "Testado em teste cego por dia: de ~40% (linha de base) para 77–79% dentro de 2 min."
