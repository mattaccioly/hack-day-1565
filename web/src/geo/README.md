# web/src/geo — módulos de dados geográficos

JavaScript puro (ES modules). Sem framework, sem build. Roda no navegador e no Node 18+ (fetch nativo).
Nenhuma chave de API. Nada de tela aqui: estes módulos só devolvem **dados**.

## API

| Função | Entrada | Saída | Plano B |
|---|---|---|---|
| `buscarEndereco(texto, opcao?)` | texto digitado | `[{nome, lat, lon}]` (até 5, só município do Rio) | mock `busca-praca-seca` / `busca-central-do-brasil` se o texto bater; senão `[]` |
| `enderecoDoPonto(lat, lon, opcao?)` | coordenada | `{nome}` | `{nome: "-22.89650, -43.35220"}` (a coordenada como nome) |
| `criarBuscaComAtraso(callback, opcao?)` | callback | função `digitou(texto)`; chama `callback(resultados, texto)` 1 s depois da última tecla | o da `buscarEndereco` |
| `rotaAPe(origem, destino, opcao?)` | `{lat,lon}` × 2 | `{distancia_m, duracao_min, geojson (LineString), passos:[{instrucao_pt, distancia_m}], fonte:"osm"\|"linha_reta"}` | 1º mock (`opcao.mock`), 2º linha reta ÷ 1,2 m/s × 1,2 de folga, 1 passo "Caminhe X m até o destino", `fonte:"linha_reta"` |
| `camadasDaViagem({...})` | `caminhadaIda, caminhadaVolta, tracadoLinha:[[lat,lon]], veiculos:[{id_veiculo,lat,lon}], embarque, desembarque` | `FeatureCollection` com `tipo` (`caminhada\|linha\|veiculo\|embarque\|desembarque`) e `estilo` em cada feição | ignora o que vier vazio |
| `limitesDoMapa(fc)` | FeatureCollection | `[[sul,oeste],[norte,leste]]` | caixa do município do Rio se não houver geometria |
| `estiloLeaflet(feature)` | feição | objeto de estilo Leaflet (`color`, `weight`, `dashArray`, `radius`…) | estilo cinza padrão |
| `distanciaEmLinhaReta(a, b)` | `{lat,lon}` × 2 | metros (haversine) | — |

Toda função de rede aceita `opcao = { modo: "real" | "mock" }` e cai no mock se o real falhar ou der timeout (6 s).

## Como chamar da tela

```js
import { buscarEndereco, rotaAPe, camadasDaViagem, limitesDoMapa, estiloLeaflet } from './geo/index.js';

const destinos = await buscarEndereco('Central do Brasil');           // [{nome, lat, lon}]
const ida = await rotaAPe({lat:-22.8965,lon:-43.3522}, destinos[0], { mock:'caminhada-ida-ana' });
const fc = camadasDaViagem({ caminhadaIda: ida, embarque, desembarque, tracadoLinha, veiculos });
// depois, na tela: L.geoJSON(fc, { style: estiloLeaflet }).addTo(mapa); mapa.fitBounds(limitesDoMapa(fc));
```

Para a caixa de destino, use o debounce já pronto (respeita o limite de 1 consulta/s do Nominatim):

```js
const digitou = criarBuscaComAtraso((lista) => setSugestoes(lista));
<input onInput={(e) => digitou(e.target.value)} />
```

## Serviços usados (grátis, sem chave)

- **Nominatim** (`nominatim.openstreetmap.org`) — busca e reverse. Limite: 1 consulta/s. Há uma fila interna que garante isso, mais debounce de 1 s e cache em memória por texto.
- **OSRM a pé** (`routing.openstreetmap.de/routed-foot`) — passo a passo. Servidor de demonstração, pode cair: por isso o mock.

## Plano B offline (`web/public/mock/geo/`)

Respostas **reais** da persona Ana, gravadas em 28/11 às 12h25 (o teste grava na 1ª execução com rede e não sobrescreve):

| Arquivo | Conteúdo |
|---|---|
| `busca-praca-seca.json` | busca "Praça Seca" (2 resultados) |
| `busca-central-do-brasil.json` | busca "Central do Brasil" (5 resultados) |
| `caminhada-ida-ana.json` | Praça Seca (-22.8965,-43.3522) → ponto de embarque (-22.8951,-43.3512), 281 m / 4 min |
| `caminhada-volta-ana.json` | Central do Brasil (-22.9035,-43.1909) → destino no Centro (-22.9061,-43.1875), 601 m / 8 min |

No navegador os mocks são lidos de `/mock/geo/<nome>.json`; no Node, direto do arquivo.

## Decisões (tomadas sozinho, sem travar o time)

1. **OSRM direto do navegador**, não pela API do Nicholas: não precisa de chave e já funciona sem a API publicada (seção 13 do plano).
2. **`EMAIL_CONTATO` vazio por padrão** em `config.js`. O Nominatim só pede identificação; funciona sem. Preencher antes da demo reduz risco de bloqueio (`definirEmailContato('...')`).
3. **`User-Agent` só no Node** — o navegador proíbe esse cabeçalho; mandar causaria erro de CORS.
4. **Fila + debounce + cache** na busca, em vez de confiar na tela para respeitar 1 consulta/s.
5. **`mapa.js` não importa Leaflet**: devolve GeoJSON e um objeto de estilo. A tela decide como desenhar — assim estes módulos rodam no Node e dá para testar sem DOM.
6. **Plano B em cascata**: real → mock (se a função receber `opcao.mock`) → linha reta. A caminhada nunca falha; no pior caso vem `fonte:"linha_reta"` para a tela mostrar o selo 🟡.
7. **Tudo sem acento no código** (nomes e strings internas), para não depender de encoding em arquivo `.js`. Os textos que o usuário lê vêm do Nominatim/OSRM, já em pt-BR.

## Teste

```
node web/src/geo/teste.mjs
```

Resultado em 28/11 12h25 (tudo real, nada de plano B):

```
[busca]      OK - "Praca Seca": 2 resultado(s) | Praça Seca, Rio de Janeiro, Região Sudeste, Brasil | "Central do Brasil": 5
[reverso]    OK - Rua Baronesa, Praça Seca, Rio de Janeiro, ... 21321-010
[caminhada]  OK (osm) - ida 281 m / 4 min / 4 passo(s) | 1o: Siga em frente pela Rua Baronesa
[caminhada2] OK (osm) - volta 601 m / 8 min / 10 passo(s)
[mapa]       OK - 6 feicoes [caminhada,caminhada,linha,embarque,desembarque,veiculo]
```

## O que falta para integrar com a tela

O ponto de embarque/desembarque e o `tracadoLinha` precisam vir da API do Nicholas
(`/rt/pontos-proximos` e `/rt/linha/{servico}`) ou do mock de `/rt/rotas` — estes módulos
só recebem coordenadas prontas, não escolhem a linha.
