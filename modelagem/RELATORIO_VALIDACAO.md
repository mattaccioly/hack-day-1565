# Relatório de validação — previsão de chegada (Nível 1)

**Protocolo.** Treino com 31/10, 07 e 14/11; escolha do modelo por validação cruzada deixando um sábado de fora (3 dobras); **teste cego em 21/11 (117.910 pedidos), rodado uma vez** depois da escolha. Validação externa = casos de entrega (jurados). Tabelas 1 e 2 usam os modelos treinados **só com 31/10, 07 e 14/11**; Tabelas 3 e 4 e o stacking são da versão anterior (treino 07+14) e não foram recalculados. O modelo final em produção foi retreinado com 31/10+07+14+21 depois do teste (por isso não é avaliado em 21/11). Scripts: `treina.py`, `avalia.py`, `valida.py`, `stacking.py`.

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
| Stacking (HistGB + RF + v1 + Kalman, meta HistGB raso) — versão anterior, treino 07+14 | 80,0 | 1,29 | 94,9 | 81,5 | 63,6 |

★ Escolhido na validação cruzada (80,1%, empatado com XGBoost). No teste empata com XGBoost (+0,05 p.p., McNemar p = 0,33) e fica +0,11 p.p. acima do LightGBM (p = 0,02, diferença sem relevância prática); supera o v1 em +2,55 p.p. [IC 95% +2,36; +2,73], p < 10⁻¹⁴⁵, e o Random Forest em +0,69 p.p. [+0,56; +0,82]. Com o 31/10 no histórico, o próprio v1 subiu de 77,6% para 78,0% e o HistGB de 80,3% para 80,6%.
**Stacking testado e não adotado:** pior na validação cruzada (74,2% × 76,9%) e no teste (−0,32 p.p. [−0,43; −0,21], McNemar p < 10⁻⁷). O HistGB já usa o perfil v1 como entrada, e os base learners erram de forma parecida.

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

## Tabela 3 — Calibração *(versão anterior, treino 07+14)* (tempo de viagem observado ~ previsto)

| | **HistGB** | v1 |
|---|---|---|
| Intercepto (min) — ideal 0 | **0,32** | 1,32 |
| Inclinação — ideal 1 | **0,98** | 0,88 |
| R² | **0,85** | 0,76 |
| Viés médio, observado − previsto (min) | **+0,14** | +0,45 |

O HistGB está praticamente calibrado; o v1 subestimava o tempo de viagem, mais nas viagens longas.

## Tabela 4 — Indicadores detalhados do melhor modelo *(versão anterior, treino 07+14)*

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
