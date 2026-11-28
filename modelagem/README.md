# Modelagem — previsão de chegada (Nível 1)

**Responsável:** Igor. **Dados:** submódulo `builders-day-rio/mobilidade` (ou `DATA_DIR=<caminho>/mobilidade`).

## Como rodar
```bash
pip install numpy pandas pyarrow lightgbm
cd modelagem
python3 avalia_v1.py          # teste cego nos 5 exemplos (aprende só com 07/11 e 14/11)
python3 gera_entrega.py v1    # gera entregas/previsoes-caso-*.csv
```

## Método v1: perfil de tempo por trecho
1. Projeta a última posição **disponível** do veículo no traçado (shape), respeitando a regra `datetime < feita_em` e `minuto_utc < feita_em`.
2. Soma a mediana histórica do tempo entre pontos consecutivos daquele shape (aprendida das chegadas observadas) até o ponto pedido. Trecho sem histórico usa a velocidade típica do shape/linha.
3. Previsão = instante do último registro + tempo típico (nunca antes de `feita_em`).

## Resultados (dentro de 2 min, teste cego em 21/11)
| Linha | Linha de base (organizadores) | v1 |
|---|---|---|
| 629 | 45,2% | 80,6% |
| 557 | 38,3% | 75,9% |
| 483 | 26,1% | 63,6% |
| 867 | 46,9% | 89,3% |
| 863 | 42,6% | 71,1% |
| **Total** | ~40% | **77,1%** (4.193 pedidos) |
