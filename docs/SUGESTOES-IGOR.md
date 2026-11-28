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
