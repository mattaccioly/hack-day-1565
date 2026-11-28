# APIs de transporte da Prefeitura — situação em 28/11/2026, 14h56
Fonte: folha dos organizadores ([PDF](referencias/apis-transporte-rio-status-2026-11-28.pdf)). A situação pode mudar a qualquer momento.

## No ar
| API | URL | Observação |
|---|---|---|
| Ônibus, posições em tempo real (GTFS-RT) | https://dados.mobilidade.rio/gtfs/realtime/onibus/vehicle-positions | 1.364 ônibus, posições com ~38 s |
| BRT, posições em tempo real (GTFS-RT) | https://dados.mobilidade.rio/gtfs/realtime/brt/vehicle-positions | 140 veículos, ~19 s |
| BRT, JSON antigo | https://dados.mobilidade.rio/gps/brt | 861 veículos; sai do ar até 30/11 |
| GTFS estático | https://dados.mobilidade.rio/gtfs/schedule | zip de 25 MB, ônibus e BRT |
| Pontos de parada (mapa da Prefeitura) | pgeo3.rio.rj.gov.br … Rede_Ônibus_SPPO_2 … FeatureServer/0/query?where=1=1&outFields=*&f=geojson | 7.612 paradas em GeoJSON |
| Bike Itaú (GBFS) | https://riodejaneiro.publicbikesystem.net/customer/gbfs/v3.0/gbfs.json | 402 estações, 2.792 bikes livres |
| Chuva Alerta Rio, 1h a 96h (XML) | https://alertario.rio.rj.gov.br/upload/xml/Chuvas.xml | 33 estações |
| Chuva Alerta Rio, 5 e 15 min (XML) | http://websirene.rio.rj.gov.br/xml/chuvas.xml | 84 estações; só http |

## Fora do ar
| API | URL | Situação |
|---|---|---|
| API centralizada de frota (beta) | https://its.mobilidade.rio/v1/geolocalizacao/veiculos | lista vazia ou erro 500; health check diz "redis unavailable" (é a API do nosso download de histórico) |
| Ônibus, JSON antigo | https://dados.mobilidade.rio/gps/sppo | desligado (404); usar o GTFS-RT |
| API do Escritório de Dados | https://api.dados.rio | erro 503 |
| Previsão de chegada (trip-updates) | https://dados.mobilidade.rio/gtfs/realtime/onibus/trip-updates | não existe (404): a Prefeitura não publica previsão |

## Antes de usar
- Todo o Wi-Fi do evento sai pelo mesmo IP, e a Prefeitura limita cada IP a 5 requisições por segundo, divididas entre todos os times.
- As posições atualizam a cada 30 a 60 s. Consultar no máximo a cada 30 s e salvar localmente.
- Para o produto: como a Prefeitura não publica trip-updates, nossa `/previsoes` preenche exatamente essa lacuna.
