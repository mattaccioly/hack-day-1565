# Relatório de validação — previsão de chegada (Nível 1)

**Protocolo.** Treino com 31/10, 07 e 14/11; escolha do modelo por validação cruzada deixando um sábado de fora (3 dobras); **teste cego em 21/11 (117.910 pedidos), rodado uma vez** depois da escolha. Validação externa = casos de entrega (jurados). Todas as tabelas usam os modelos treinados **só com 31/10, 07 e 14/11**. O modelo final em produção foi retreinado com 31/10+07+14+21 depois do teste (por isso não é avaliado em 21/11). Scripts: `treina.py`, `avalia.py`, `valida.py`, `stacking.py`.

## Tabela 1 — Discriminação: comparação entre os modelos preditivos

| Modelo | ≤ 2 min [IC 95%] | Erro absoluto médio (min) | Horizonte 0–5 | 5–10 | 10–20 |
|---|---|---|---|---|---|
| **HistGB** ★ | **80,6 [80,3–80,8]** | **1,28** | 95,9 | 81,9 | 64,0 |
| XGBoost | 80,5 [80,3–80,7] | 1,28 | 95,7 | 81,7 | 64,2 |
| LightGBM | 80,5 [80,2–80,7] | 1,28 | 95,8 | 81,7 | 64,0 |
| Random Forest | 79,9 [79,6–80,1] | 1,29 | 94,3 | 80,5 | 64,9 |
| CART | 79,3 [79,1–79,5] | 1,34 | 94,2 | 79,6 | 64,1 |
| v1 perfil por trecho | 78,0 [77,8–78,2] | 1,50 | 96,6 | 81,3 | 56,4 |
| Kalman (ritmo) | 77,4 [77,2–77,6] | 1,51 | 96,4 | 80,2 | 55,8 |
| GLM Gamma | 76,4 [76,1–76,6] | 1,56 | 94,2 | 78,7 | 56,4 |
| Regressão linear | 76,2 [75,9–76,4] | 1,48 | 90,8 | 77,5 | 60,3 |
| Regra 1,3 min por ponto | 47,0 [46,8–47,3] | 2,81 | 67,9 | 37,1 | 35,4 |
| Stacking (HistGB + RF + v1 + Kalman, meta HistGB raso) | 80,4 | 1,28 | 95,5 | 82,3 | 63,7 |

★ Escolhido na validação cruzada (80,1%, empatado com XGBoost). No teste empata com XGBoost (+0,05 p.p., McNemar p = 0,33) e fica +0,11 p.p. acima do LightGBM (p = 0,02, diferença sem relevância prática); supera o v1 em +2,55 p.p. [IC 95% +2,36; +2,73], p < 10⁻¹⁴⁵, e o Random Forest em +0,69 p.p. [+0,56; +0,82]. Com o 31/10 no histórico, o próprio v1 subiu de 77,6% para 78,0% e o HistGB de 80,3% para 80,6%.
**Stacking testado e não adotado:** pior na validação cruzada (78,9% × 80,1% do HistGB sozinho) e no teste (−0,12 p.p. [−0,22; −0,02], McNemar p = 0,015). O HistGB já usa o perfil v1 como entrada, e os base learners erram de forma parecida.

## Tabela 2 — Importância das variáveis (HistGB, permutação no teste cego)

| Grupo / variável | Queda no % ≤ 2 min ao embaralhar (p.p.) |
|---|---|
| **Perfil histórico** (tempo típico do trecho) | −56,6 |
| **(a) Ônibus agora** | −6,4 |
| ↳ pontos à frente | −3,9 |
| ↳ posição no traçado | −0,5 |
| ↳ razão velocidade 3 min / velocidade típica | −0,2 |
| **(c) Rede agora** | −1,5 |
| ↳ ritmo dos outros ônibus à frente (30 min) | −0,8 |
| ↳ ritmo nos 3 trechos seguintes | −0,2 |
| **(b) Próprio ônibus hoje** (ritmo) | −0,9 |
| **(d) Terminal** | ~0 |

Sem sinal de vazamento: todas as variáveis usam só registros com `datetime` e `minuto_utc` anteriores a `feita_em`; o ritmo ao vivo usa só chegadas até 60 s antes.

## Tabela 3 — Calibração (tempo de viagem observado ~ previsto, teste cego 21/11)

| | **HistGB** | v1 |
|---|---|---|
| Intercepto (min) — ideal 0 | **0,33** | 1,22 |
| Inclinação — ideal 1 | **0,98** | 0,90 |
| R² | **0,85** | 0,77 |
| Viés médio, observado − previsto (min) | **+0,18** | +0,52 |

O HistGB está praticamente calibrado; o v1 subestima o tempo de viagem, mais nas viagens longas.

## Tabela 4 — Indicadores detalhados do melhor modelo (teste cego 21/11)

| Indicador | **HistGB** | v1 |
|---|---|---|
| **% com erro ≤ 2 min** (meta da Prefeitura: 90%) | **80,6** | 78,0 |
| % ≤ 1 min / ≤ 3 min | **57,3** / **90,4** | 55,7 / 87,3 |
| % ≤ 2 min nos pedidos das 11h10 (instante oficial) | **79,2** | 75,4 |
| Horizonte 0–2 / 2–5 min | 98,7 / 94,0 | 99,3 / 94,7 |
| Horizonte 5–10 / 10–15 / 15–20 min | **81,9** / **70,7** / **49,5** | 81,3 / 63,9 / 40,1 |
| Erro absoluto: médio / mediano / P90 (min) | **1,28** / **0,81** / **2,94** | 1,50 / 0,84 / 3,50 |
| Chegou mais de 2 min **antes** do previsto | 7,7% | 6,3% |
| Chegou mais de 2 min **depois** do previsto | **11,7%** | 15,7% |
| Por linha (268 linhas com ≥ 30 pedidos): mediana [P10–P90] do % ≤ 2 min | **80,4 [65,0–90,3]** | 77,2 [60,3–89,7] |
| Linhas que atingem a meta de 90% | **31** | 26 |
| **Script oficial dos organizadores nos 5 exemplos** (4.193 pedidos) | **81,0** | 77,4 |
| ↳ por exemplo: 483 / 557 / 629 / 863 / 867 | 68,8 / 81,7 / 82,2 / 73,3 / **93,3** | 63,3 / 76,3 / 80,4 / 72,2 / 89,8 |

## Tabela 5 — Intervalo de predição por chegada (faixa conformal)

Dois intervalos com papéis diferentes: o **intervalo de confiança** (bootstrap, Tabelas 1 e 4) mede a incerteza das *métricas*; o **intervalo de predição** abaixo diz onde *cada chegada* deve cair. Método: **predição conformal por horizonte** (Vovk; Angelopoulos & Bates, 2021), sem suposição de distribuição. Cada sábado é previsto por um HistGB que não o viu; em rodízio, os percentis do erro são calibrados em 3 sábados e a faixa é avaliada no 4º (31/10, 07, 14 e 21/11). Métricas: cobertura real (PICP), largura média (MPIW) e interval score (Gneiting & Raftery, 2007; quanto menor, melhor, só comparável dentro do mesmo nível).

| Métrica (média do rodízio) | **80% — app** | 95% — referência |
|---|---|---|
| **Cobertura real** (meta = nível) | **79,4%** | 94,9% |
| Largura média (min) | **3,9** | 7,4 |
| Largura: 0–2 / 2–5 / 5–10 / 10–20 min | 1,3 / 2,6 / 4,3 / 5,8 | 2,7 / 5,6 / 8,8 / 9,6 |
| Cobertura: 0–2 / 2–5 / 5–10 / 10–20 min | 80,0 / 80,0 / 79,4 / 78,8 | 95,1 / 95,0 / 94,9 / 94,6 |
| Cobertura sem ritmo ao vivo | 74,6% | 92,7% |
| Cobertura com ônibus parado > 60 s | 60,5% | 82,6% |
| Interval score (min) | 6,59 | 10,68 |
| Cobertura por sábado avaliado (31/10, 07, 14, 21/11) | 80,6 / 76,2 / 78,7 / 82,2 | 95,5 / 93,9 / 94,7 / 95,4 |

A faixa anterior (P10/P90 do erro no treino) prometia 80% e cobria 71,9% fora da amostra; a conformal cumpre o nível prometido. **Em produção:** `p10`/`p90` da `/previsoes` = faixa de 80% calibrada nos 4 sábados (`artefatos/atual/faixas.json`, que também guarda os percentis de 95%). **Limitação:** com o ônibus parado há mais de 60 s a cobertura cai (60,5% a 80%); próximo passo é a faixa condicional por quantil + conformal. Script: `faixa_conformal.py` → `resultados/faixa_conformal.csv`.

Arquivos: `resultados/validacao.csv`, `teste.csv`, `validacao_ic.csv`, `comparacao_pareada.csv`, `importancia.csv`, `indicadores_melhor_modelo.csv`, `stacking.csv`, `exemplos.csv`, `faixa_conformal.csv`. Scripts: `indicadores.py`, `avalia_exemplos.py`, `faixa_conformal.py`.
