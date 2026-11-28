# Modelagem — previsão de chegada (Nível 1)

**Responsável:** Igor. Contexto, decisões e literatura: [CONTEXTO.md](CONTEXTO.md).

## Resumo: indicadores do case (Nível 1 — meta da Prefeitura: 90% com erro ≤ 2 min)
| Indicador | Linha de base dos organizadores | v1: tempo típico por trecho | **HistGB: v1 + correção ao vivo** |
|---|---|---|---|
| **Nota do script oficial nos 5 exemplos** (4.193 pedidos; versão anterior, treino 07+14)² | 40,3% | 77,1% | **81,3%** |
| **Teste cego na rede inteira, 21/11** (117.910 pedidos) | 47,0%¹ | 78,0% | **80,6%** |
| ↳ chegada em até 5 min | 67,9%¹ | 96,6% | **95,9%** |
| ↳ chegada de 5 a 10 min | 37,1%¹ | 81,3% | **81,9%** |
| ↳ chegada de 10 a 20 min | 35,4%¹ | 56,4% | **64,0%** |
| **Erro médio (min)** — indicador do Anexo I | 2,81¹ | 1,50 | **1,28** |
| Distância até a meta de 90% | −43 p.p. | −12 p.p. | **−9 p.p.** |

¹ Na rede inteira, a linha de base é a regra de bolso de 1,3 min por ponto que os organizadores dão como referência (46% no caso principal); o script oficial deles só tem resultado publicado para os 5 exemplos.
² Não recalculado com a versão nova: os 5 exemplos são de 21/11, que agora entra no modelo final.
Modelos treinados com 31/10, 07 e 14/11; 21/11 só usado no teste final (cego). O modelo publicado é retreinado com os 4 sábados. Até 5 min o modelo já supera a meta de 90%; a linha 867 chega a 92,8%. O que falta para a meta está no horizonte de 10 a 20 min, onde mais histórico de sábados deve ajudar.

Detalhe dos 10 modelos e testes estatísticos mais abaixo. Relatório completo (discriminação, importância, calibração, indicadores e stacking): [RELATORIO_VALIDACAO.md](RELATORIO_VALIDACAO.md).

## Modelo atual: HistGB sobre o perfil por trecho
1. **Perfil (v1):** projeta a última posição *disponível* do veículo no traçado (regra `datetime < feita_em` e `minuto_utc < feita_em`) e soma a mediana histórica do tempo entre pontos consecutivos até o ponto pedido.
2. **Correção (HistGB, perda L1):** aprende o resíduo do perfil com features do momento:
   - (a) o ônibus agora: distância restante, pontos à frente, velocidade em 3 e 5 min, tempo parado, atraso do registro;
   - (b) o próprio ônibus hoje: ritmo (observado ÷ típico) nos últimos trechos;
   - (c) a rede agora: ritmo dos outros ônibus nos trechos à frente em 30 e 15 min, tendência e os 3 trechos seguintes (vizinhança espaço-temporal, como o STA da GM, ITSC 2024);
   - (d) regime de terminal: começo do traçado + parado.
3. **Faixa de incerteza (intervalo de predição conformal de 80%):** percentis do erro por horizonte, medidos fora da amostra nos 4 sábados; cobre 79,4% das chegadas reais (95%: 94,9%). Detalhes na Tabela 5 do [relatório](RELATORIO_VALIDACAO.md) (`artefatos/atual/faixas.json`).

## Resultados (dentro de 2 min)
Protocolo: escolha por validação cruzada deixando um sábado de fora (31/10, 07 e 14/11); **teste cego em 21/11, rodado uma vez**; validação externa = casos de entrega (jurados).

| Modelo | Validação cruzada | **Teste cego 21/11** [IC 95%] | Pedidos das 11h10 | 0–5 min | 5–10 | 10–20 |
|---|---|---|---|---|---|---|
| 1,3 min por ponto (regra dos organizadores) | 49,8% | 47,0% | 47,8% | 67,9% | 37,1% | 35,4% |
| v1 perfil por trecho | 77,5% | 78,0% | 75,4% | 96,6% | 81,3% | 56,4% |
| Kalman (ritmo) | 77,4% | 77,4% | 75,0% | 96,4% | 80,2% | 55,8% |
| Regressão linear | 75,6% | 76,2% | 74,7% | 90,8% | 77,5% | 60,3% |
| GLM (Gamma, log) | 75,6% | 76,4% | 74,5% | 94,2% | 78,7% | 56,4% |
| CART | 78,3% | 79,3% | 78,2% | 94,2% | 79,6% | 64,1% |
| Random Forest | 79,3% | 79,9% | 77,9% | 94,3% | 80,5% | 64,9% |
| **HistGB (escolhido)** | **80,1%** | **80,6%** [80,4–80,8] | **79,2%** | 95,9% | 81,9% | 64,0% |
| LightGBM | 79,9% | 80,5% | 79,2% | 95,8% | 81,7% | 64,0% |
| XGBoost | 80,1% | 80,5% | 79,4% | 95,7% | 81,7% | 64,2% |

Script oficial dos organizadores nos 5 exemplos de 21/11 (modelo treinado só com 07 e 14/11): **81,3%** (v1: 77,1%; linha de base deles: ~40%). Linha 867: 92,8%, acima da meta de 90%.

### Validação estatística (teste cego 21/11, 117.910 pedidos; `valida.py`)
IC 95% por bootstrap (1.000 reamostragens) e comparação pareada nos mesmos pedidos (bootstrap da diferença + McNemar):

| HistGB contra | Diferença (p.p.) [IC 95%] | p (McNemar) | Leitura |
|---|---|---|---|
| LightGBM | −0,05 [−0,15; +0,04] | 0,29 | empate |
| XGBoost | +0,01 [−0,08; +0,10] | 0,82 | empate |
| Random Forest | +0,97 [+0,82; +1,10] | < 10⁻⁴² | HistGB melhor |
| v1 perfil por trecho | +2,68 [+2,48; +2,87] | < 10⁻¹⁵⁰ | HistGB melhor |

Os três boosting empatam; mantido o HistGB, escolhido na validação cruzada (sem trocar pelo resultado do teste) e o mais simples de operar (só scikit-learn).

**Importância por permutação** (queda no % dentro de 2 min ao embaralhar, no teste cego): perfil histórico −56,3 p.p.; (a) ônibus agora −6,0 (pontos à frente −3,6); (c) rede agora −1,7 (ritmo 30 min −0,9); (b) próprio ônibus −0,8; (d) terminal ~0. Nenhuma feature com importância desproporcional que indique vazamento: todas usam só registros com `datetime` e `minuto_utc` anteriores a `feita_em`, e o ritmo ao vivo usa só chegadas até 60 s antes.

Fora da comparação, com justificativa: kNN e SVR (custo e desempenho no artigo de referência), transformers e GNN/T-GCN (exigem séries longas e densas por sensor; temos 3 sábados × 90 min). Stacking testado e não adotado (80,0% no teste, −0,32 p.p. contra o HistGB sozinho; ver relatório).

## Como rodar
```bash
pip install numpy pandas pyarrow scikit-learn lightgbm xgboost
cd modelagem
export DATA_DIR=<caminho>/builders-day-rio/mobilidade
python3 pipeline.py            # prepara → valida → testa → exporta → CSVs de entrega
```

## Atualizar com mais dados
```bash
# baixar sábados da API (no seu computador ou no Colab): coleta/baixa_sabados.py ou coleta/baixa_um_sabado.ipynb
# (pausa sozinho e retoma quando a API da SMTR dá erro 500; janela de horário configurável)
python3 adiciona_dia.py gps-2026-10-31.jsonl.gz treino   # calcula chegadas e registra em dias.csv
python3 pipeline.py                                        # novo modelo em artefatos/atual
```
`dias.csv` define o papel de cada dia (`treino`, `teste_cego`). 21/11 é o teste cego e não entra no treino.

## Arquivos
| Arquivo | Papel |
|---|---|
| `eta.py` | núcleo: GTFS, perfil por trecho, estado do veículo, features ao vivo, rótulo |
| `prepara.py` | passo 1: datasets por dia (cache/) |
| `modelos.py` | candidatos e métricas |
| `treina.py` / `avalia.py` | validação cruzada / teste cego (resultados/) |
| `exporta.py` | artefatos do modelo escolhido + faixa P10/P90 |
| `gera_entrega.py` | CSVs de entrega (`v1` ou `v2`) |
| `pipeline.py` / `adiciona_dia.py` | tudo em um comando / entrada de dias novos |
