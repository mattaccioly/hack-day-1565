# Relatório de validação — previsão de chegada (Nível 1)

**Protocolo.** Treino com 07 e 14/11; escolha do modelo por validação cruzada deixando um sábado de fora (07 ↔ 14); **teste cego em 21/11 (117.910 pedidos), rodado uma vez** depois da escolha. Validação externa = casos de entrega (jurados). Todas as análises abaixo usam os modelos treinados **só com 07 e 14/11**; o modelo final em produção foi retreinado com 07+14+21 depois do teste (por isso não é avaliado em 21/11). Scripts: `treina.py`, `avalia.py`, `valida.py`, `stacking.py`.

## Tabela 1 — Discriminação: comparação entre os modelos preditivos

| Modelo | ≤ 2 min [IC 95%] | Erro absoluto médio (min) | Horizonte 0–5 | 5–10 | 10–20 |
|---|---|---|---|---|---|
| **HistGB** ★ | **80,3 [80,1–80,5]** | **1,29** | 95,6 | 81,1 | 64,2 |
| LightGBM | 80,3 [80,1–80,6] | 1,29 | 95,5 | 81,2 | 64,4 |
| XGBoost | 80,3 [80,1–80,5] | 1,29 | 95,4 | 81,1 | 64,4 |
| Random Forest | 79,3 [79,1–79,6] | 1,32 | 93,6 | 79,5 | 64,8 |
| CART | 78,6 [78,4–78,9] | 1,37 | 93,7 | 78,6 | 63,6 |
| v1 perfil por trecho | 77,6 [77,4–77,9] | 1,52 | 96,3 | 80,6 | 56,1 |
| Kalman (ritmo) | 77,5 [77,2–77,7] | 1,52 | 96,4 | 80,3 | 55,9 |
| GLM Gamma | 75,7 [75,5–76,0] | 1,58 | 93,2 | 77,3 | 56,8 |
| Regressão linear | 74,7 [74,5–75,0] | 1,54 | 88,7 | 75,3 | 60,1 |
| Regra 1,3 min por ponto | 47,1 [46,8–47,3] | 2,81 | 67,9 | 37,1 | 35,4 |
| Stacking (HistGB + RF + v1 + Kalman, meta HistGB raso) | 80,0 | 1,29 | 94,9 | 81,5 | 63,6 |

★ Escolhido na validação cruzada (76,9%). Empata com LightGBM e XGBoost (McNemar p = 0,29 e 0,82); supera o v1 em +2,68 p.p. [IC 95% +2,48; +2,87], p < 10⁻¹⁵⁰, e o Random Forest em +0,97 p.p. [+0,82; +1,10].
**Stacking testado e não adotado:** pior na validação cruzada (74,2% × 76,9%) e no teste (−0,32 p.p. [−0,43; −0,21], McNemar p < 10⁻⁷). O HistGB já usa o perfil v1 como entrada, e os base learners erram de forma parecida.

## Tabela 2 — Importância das variáveis (HistGB, permutação no teste cego)

| Grupo / variável | Queda no % ≤ 2 min ao embaralhar (p.p.) |
|---|---|
| **Perfil histórico** (tempo típico do trecho) | −56,3 |
| **(a) Ônibus agora** | −6,0 |
| ↳ pontos à frente | −3,6 |
| ↳ posição no traçado | −0,2 |
| ↳ razão velocidade 3 min / velocidade típica | −0,2 |
| **(c) Rede agora** | −1,7 |
| ↳ ritmo dos outros ônibus à frente (30 min) | −0,9 |
| ↳ ritmo nos 3 trechos seguintes | −0,2 |
| **(b) Próprio ônibus hoje** (ritmo) | −0,8 |
| **(d) Terminal** | ~0 |

Sem sinal de vazamento: todas as variáveis usam só registros com `datetime` e `minuto_utc` anteriores a `feita_em`; o ritmo ao vivo usa só chegadas até 60 s antes.

## Tabela 3 — Calibração (tempo de viagem observado ~ previsto)

| | **HistGB** | v1 |
|---|---|---|
| Intercepto (min) — ideal 0 | **0,32** | 1,32 |
| Inclinação — ideal 1 | **0,98** | 0,88 |
| R² | **0,85** | 0,76 |
| Viés médio, observado − previsto (min) | **+0,14** | +0,45 |

O HistGB está praticamente calibrado; o v1 subestimava o tempo de viagem, mais nas viagens longas.

## Tabela 4 — Indicadores detalhados do melhor modelo

| Indicador | **HistGB** | v1 |
|---|---|---|
| **% com erro ≤ 2 min** (meta da Prefeitura: 90%) | **80,3** | 77,6 |
| % ≤ 1 min / ≤ 3 min | 56,7 / **90,2** | 55,1 / 87,1 |
| % ≤ 2 min nos pedidos das 11h10 (instante oficial) | **79,2** | 75,1 |
| Horizonte 0–2 / 2–5 min | 98,6 / 93,6 | 99,2 / 94,4 |
| Horizonte 5–10 / 10–15 / 15–20 min | 81,1 / **70,5** / **50,6** | 80,6 / 63,6 / 40,0 |
| Erro absoluto: médio / mediano / P90 (min) | **1,29** / 0,82 / **2,97** | 1,52 / 0,86 / 3,55 |
| Chegou mais de 2 min **antes** do previsto | 8,3% | 7,1% |
| Chegou mais de 2 min **depois** do previsto | **11,4%** | 15,3% |
| Por linha (157 linhas): mediana [P10–P90] do % ≤ 2 min | **81,3 [70,1–89,7]** | 78,4 [66,1–88,8] |
| Linhas que atingem a meta de 90% | **16** | 10 |
| Script oficial dos organizadores nos 5 exemplos | **81,3** | 77,1 |

Arquivos: `resultados/validacao.csv`, `teste.csv`, `validacao_ic.csv`, `comparacao_pareada.csv`, `importancia.csv`, `indicadores_melhor_modelo.csv`, `stacking.csv`.
