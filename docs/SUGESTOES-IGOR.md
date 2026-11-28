# Sugestões do Igor (14h42 de 28/11)

## Front-end do passageiro
- Funcionalidades bem parecidas com as do **Google Maps e do Moovit** (busca de destino, linhas no ponto, "chega em X min", mapa com o ônibus), que o cidadão já sabe usar.
- Incorporar os detalhes técnicos que o desafio pede, mostrados de forma simples:
  - previsão com **faixa** ("chega entre 10h31 e 10h34") — já vem de `GET /previsoes` (`p10`, `p90`);
  - **alertas aprovados** pela Secretaria: buraco de intervalo ("espera maior que o normal"), atraso, viagem que não saiu, desvio de itinerário, comboio (só quando muda a espera);
  - como mostrar: selo no cartão da linha, aviso no topo quando afeta a rotina salva, alternativa sugerida, botão "não passou" (feedback).

## Jornada do decisor da Secretaria
- **Cada botão do menu superior abre uma página própria** (fila de decisões, alertas publicados, mapa da operação, indicadores, modos de autonomia).
- Fazer um **grill me** para levantar como gerar informação útil e decisão rápida para o tomador de decisão, indo além dos alertas e decisões sugeridos:
  - acidente → acionar reboque / CET-Rio / moto do COR;
  - assalto ou tiroteio perto do trajeto → comunicar a polícia e avaliar desvio;
  - chuva forte / alagamento → reforçar frota ou desviar linhas da área;
  - outros cruzamentos possíveis com os dados que temos (GPS, GTFS, eventos, contexto externo).

## Cenário de uso claro por persona, com dado real
- Um cenário para o **passageiro** e um para o **decisor**, usando dados reais do repositório (GPS dos casos, eventos detectados, previsões, contexto).
- Completar com dados que passageiros ou decisores poderiam informar, gerados de forma **sintética e rotulada como tal** (ex.: "não passou", decisões anteriores do operador), para o caso parecer real sem inventar dado como se fosse real.

## Pendências do front para ver e melhorar (15h50)
- **Sem tela de login.** Acesso aberto para a Secretaria (e o júri) testar rápido. O `/gestor` da branch `front-map-first` pede o nome do operador antes de abrir: trocar por um nome padrão editável (ex.: "Operador demo") ou pedir o nome só na hora da primeira decisão.
- **Passageiro: hora da chegada além dos minutos.** Como Moovit e Google Maps: "5 min · 11h15", com a faixa em horário ("entre 11h13 e 11h16"); na rota, "sai às 11h05 · chega às 11h42". A API já entrega `chegada_prevista`, `p10` e `p90` em horário.
- **Faixa em todas as previsões.** Hoje parte das chegadas cai no v1 (`fonte_previsao: perfil_v1`) e vem sem `p10`/`p90` (ex.: 371 no ponto Comendador Pinto, 9,7 min). Dar a faixa por horizonte também nesses casos.
- **Modelo no ar desatualizado.** O Railway serve o HistGB `v20261128-1311`; a main tem a `v20261128-1445` (retreino com 31/10 + faixa conformal). Precisa de redeploy.
- **Indicador da Gestão.** Mostra "acerta em 77%" (número do v1); o correto é 80,6% no teste cego (81,0% nos 5 exemplos).
- **Fila do decisor com ruído.** 197 alertas, quase todos "agente sugere não avisar". Mostrar primeiro o que pede decisão e agrupar os "não avisar" num resumo.
