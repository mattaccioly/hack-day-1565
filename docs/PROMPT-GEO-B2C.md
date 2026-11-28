# Prompt — módulos de busca de endereço, caminhada e mapa (sem tela)
> Colar inteiro no Claude Code, aberto na pasta `hack-day-1565`, branch `ian/produto`.

```
Eu sou o Ian (frente web/). Objetivo: criar SÓ os módulos de dados geográficos do app do passageiro, SEM nenhuma tela/frontend. Rapidez e economia de tokens são prioridade.

REGRAS DE ECONOMIA
- Não leia o repositório inteiro. Leia apenas: docs/PLANO-FRONTEND-B2C.md seções 10, 12 e 13.
- Não mostre código no chat. Escreva os arquivos direto.
- Respostas no chat: no máximo 5 linhas. Detalhes vão para web/src/geo/README.md.
- Sem perguntas: decida pelo mais simples e anote a decisão no README.
- Não mexa fora de web/.

O QUE CRIAR (JavaScript puro, ES modules, sem framework, sem build; funcionam no navegador e no Node 18+ com fetch nativo)
web/src/geo/
  config.js       -> URLs e limites num só lugar:
                     NOMINATIM_URL=https://nominatim.openstreetmap.org
                     ROTA_A_PE_URL=https://routing.openstreetmap.de/routed-foot
                     VIEWBOX do município do Rio (-43.80,-22.75,-43.09,-23.08), EMAIL_CONTATO (variável, vazio por padrão),
                     VELOCIDADE_A_PE_MS=1.2, TIMEOUT_MS=6000
  buscaEndereco.js
     buscarEndereco(texto) -> [{nome, lat, lon}] (até 5; limitado ao Rio: countrycodes=br, viewbox+bounded=1, accept-language=pt-BR)
     enderecoDoPonto(lat, lon) -> {nome} (reverse)
     Respeitar 1 consulta/s (fila simples) e esperar 1 s depois da última tecla (debounce exportado: criarBuscaComAtraso(callback)).
     Cache em memória por texto.
  caminhada.js
     rotaAPe(origem{lat,lon}, destino{lat,lon}) -> {distancia_m, duracao_min, geojson (LineString), passos:[{instrucao_pt, distancia_m}], fonte:"osm"|"linha_reta"}
     Usar OSRM (/route/v1/foot/LON,LAT;LON,LAT?overview=full&geometries=geojson&steps=true).
     Traduzir manobras para português simples ("Siga em frente pela Rua X", "Vire à esquerda na Rua Y", "Chegou ao destino").
     PLANO B se falhar/timeout: linha reta, duracao = distancia/1.2 m/s * 1.2 de folga, passos = 1 passo "Caminhe X m até o destino", fonte:"linha_reta".
  mapa.js   (dados prontos para o mapa, sem desenhar nada)
     camadasDaViagem({caminhadaIda, caminhadaVolta, tracadoLinha:[[lat,lon],...], veiculos:[{id_veiculo,lat,lon}], embarque, desembarque})
       -> FeatureCollection GeoJSON com propriedade "tipo" em cada feição: caminhada | linha | veiculo | embarque | desembarque, e "estilo" sugerido (cor, tracejado).
     limitesDoMapa(featureCollection) -> [[sul,oeste],[norte,leste]] para enquadrar.
     estiloLeaflet(feature) -> objeto de estilo Leaflet (para usar depois com L.geoJSON). Não importar Leaflet aqui.
  index.js        -> reexporta tudo.
  README.md       -> 1 tabela: função | entrada | saída | plano B. E como chamar do frontend (3 linhas de exemplo).

PLANO B OFFLINE (para a demo não depender dos serviços gratuitos)
- web/public/mock/geo/: salvar respostas reais da persona Ana:
  busca "Praça Seca" e "Central do Brasil", caminhada Praça Seca (-22.8965,-43.3522) até o ponto mais próximo (usar ponto a ~200 m se não souber), e uma caminhada no destino.
- Cada função aceita opcao {modo: "real"|"mock"} e cai no mock se o real falhar.

TESTE (1 só, rápido)
- web/src/geo/teste.mjs: roda as 3 funções com os dados da Ana e imprime 1 linha por função (OK/plano B + resumo). Gera os arquivos de mock na primeira execução.
- Rodar: node web/src/geo/teste.mjs. Se a rede bloquear, deixar os mocks escritos à mão no formato certo e avisar.

FINAL
- git add web/ && git commit -m "feat(web): módulos geo (busca de endereço, caminhada a pé, camadas do mapa)"
- Não fazer push (eu rodo o ENVIAR-GITHUB-HACKDAY.bat).
- Responder no chat só: arquivos criados, resultado do teste, e 1 linha do que falta para integrar com a tela.
```
