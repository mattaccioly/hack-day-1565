# Banco de Validação e Teste — API SMTR (Ônibus, BRT e VLT)

Base real coletada da API ao vivo da SMTR (`https://its.mobilidade.rio/v1/geolocalizacao/veiculos`) estruturada **exatamente no padrão oficial do desafio (`builders-day-rio/mobilidade/`)**, pronta para uso direto com os scripts oficiais (`baseline_previsao.py`, `avaliar_previsao.py`), com `modelagem/` e com `monitor_rt/`.

## Padrão oficial do dataset (`builders-day-rio/mobilidade/`)

O desafio não usa banco SQL/NoSQL — cada conjunto é uma pasta com **3 arquivos padronizados**:

| Arquivo | Formato | Colunas / Campos |
| --- | --- | --- |
| `gps.jsonl.gz` | JSON Lines compactado (1 linha por minuto) | `{"minuto_utc": "ISO-8601-UTC", "registros": [...]}` com os 12 campos oficiais: `id_veiculo`, `modo`, `servico`, `sentido`, `latitude`, `longitude`, `velocidade`, `route_id`, `trip_id`, `shape_id`, `direction_id`, `datetime` |
| `pedidos-de-previsao.csv` | CSV (UTF-8) | `feita_em,id_veiculo,servico,stop_id,stop_name,chegada_prevista` (última coluna em branco para ser preenchida pelo modelo) |
| `chegadas-observadas.csv` | CSV (gabarito / ground truth) | `id_veiculo,modo,servico,shape_id,direction_id,destino,stop_sequence,stop_id,stop_name,chegada_observada` |

## Resumo da coleta atual

- **Janela coletada (UTC):** `2026-11-28T14:23:00Z` a `2026-11-28T14:37:00Z` (**15 minutos contínuos**, limite de retenção histórica do fornecedor `sonda` do BRT na API ao vivo)
- **Instantes `feita_em`:** `2026-11-28T14:27:00Z` e `2026-11-28T14:29:00Z`
- **Split anti-vazamento:** **100% disjunto por veículo e por linha** (50/50 estratificado por modal `onibus`, `brt` e `vlt`), mantendo a frota completa de cada linha dentro do mesmo split.

| Split | Ônibus (GPS) | BRT (GPS) | VLT (GPS) | Pedidos (`pedidos-de-previsao.csv`) | Chegadas observadas (`chegadas-observadas.csv`) |
| --- | --- | --- | --- | --- | --- |
| **`validacao/`** | 103.215 regs · 1.798 veíc · 260 linhas | 13.403 regs · 486 veíc · 22 linhas | 2.775 regs · 13 trens · 3 linhas | **5.931** (4.782 ônibus + 1.149 BRT) | **1.106** (828 ônibus + 278 BRT) |
| **`teste/`** | 102.247 regs · 1.714 veíc · 270 linhas | 11.425 regs · 375 veíc · 21 linhas | 1.666 regs · 6 trens · 4 linhas | **6.854** (5.307 ônibus + 1.547 BRT) | **1.337** (977 ônibus + 360 BRT) |

### Particularidades de cada modal
- **Ônibus (`onibus`)**: `shape_id` nativo da API + projeção oficial (`chegadas_observadas.py`).
- **BRT (`brt`)**: na API da SMTR, o BRT vem com `shape_id` vazio, mas 33+ linhas existem no GTFS da MOBI-Rio (`agency_id=20001`). O arquivo `gps.jsonl.gz` preserva os registros brutos da API (fiéis à produção) e o gabarito (`pedidos-de-previsao.csv` e `chegadas-observadas.csv`) usa inferência de `shape_id` sobre o GTFS oficial (usando estritamente registros anteriores a `feita_em`).
- **VLT (`vlt`)**: todos os registros das 4 linhas estão salvos integralmente em `gps.jsonl.gz` para replay, rastreamento cinemático e detecção de eventos no `monitor_rt/`. Como o VLT não existe no `gtfs_schedule.zip`, não gera linhas em `pedidos-de-previsao.csv` nem `chegadas-observadas.csv` (mesma regra oficial documentada em `builders-day-rio/mobilidade/CHEGADAS.md`).

## Como rodar a avaliação oficial

```bash
# Validação — linha de base oficial
python3 builders-day-rio/mobilidade/scripts/baseline_previsao.py \
  --gps data/validacao_teste/validacao/gps.jsonl.gz \
  --gtfs builders-day-rio/mobilidade/referencias/gtfs_schedule.zip \
  --pedidos data/validacao_teste/validacao/pedidos-de-previsao.csv \
  --saida /tmp/prev_val.csv

python3 builders-day-rio/mobilidade/scripts/avaliar_previsao.py \
  --previsoes /tmp/prev_val.csv \
  --pedidos data/validacao_teste/validacao/pedidos-de-previsao.csv \
  --chegadas data/validacao_teste/validacao/chegadas-observadas.csv

# Teste — linha de base oficial
python3 builders-day-rio/mobilidade/scripts/baseline_previsao.py \
  --gps data/validacao_teste/teste/gps.jsonl.gz \
  --gtfs builders-day-rio/mobilidade/referencias/gtfs_schedule.zip \
  --pedidos data/validacao_teste/teste/pedidos-de-previsao.csv \
  --saida /tmp/prev_tst.csv

python3 builders-day-rio/mobilidade/scripts/avaliar_previsao.py \
  --previsoes /tmp/prev_tst.csv \
  --pedidos data/validacao_teste/teste/pedidos-de-previsao.csv \
  --chegadas data/validacao_teste/teste/chegadas-observadas.csv
```

## Como gerar uma nova coleta (inclusive janelas mais longas)

```bash
# Nova coleta imediata de 15 min (limite histórico imediato do BRT)
python3 data/validacao_teste/gerar_db_validacao_teste.py --minutos 15

# Janela longa (ex.: 45 min) coletando os últimos 15 min + 30 min em tempo real (horizonte cheio de 20 min)
python3 data/validacao_teste/gerar_db_validacao_teste.py --minutos 45 --aguardar

# Reprocessar apenas pedidos e chegadas a partir dos gps.jsonl.gz já salvos
python3 data/validacao_teste/gerar_db_validacao_teste.py --reprocessar
```
