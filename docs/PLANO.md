# Plano de desenvolvimento

> Escrito às 12h25 de 28/11. Acompanha a proposta final em [PIPELINE.md](PIPELINE.md). A divisão por pessoa é uma sugestão; a fonte de quem faz o quê continua sendo o `TASKS.md`.
> Duas partes: o que entra **hoje, até as 17h30**, e o caminho até a **plataforma completa**, na ordem que o Anexo I da Prefeitura descreve.

## Onde estamos

| Peça | Situação |
|---|---|
| Ingestão, saneamento, localização, estado da rede, detectores (`monitor_rt`) | Pronto, com testes. Na `main` desde as 12h28 (merge de `frente/tempo-real` e `frente/tempo-real-pendencias`) |
| Previsão v1 e CSVs dos dois casos | Pronto (`entregas/`). 77 a 78% dentro de 2 min no teste cego |
| Previsão v2 (modelo de resíduo) | Em andamento |
| Contexto externo (chuva, alagamento, boletins, Fogo Cruzado) | Pronto. Fogo Cruzado ainda sem chamada real |
| Catálogo de ferramentas dos agentes, com permissão por agente | Pronto (7 ferramentas) |
| Relógio e laço por minuto | A fazer |
| Agente de triagem, modos, banco de decisões | A fazer |
| Tela do operador e tela do passageiro | A fazer |
| Agente do passageiro | A fazer |
| `eventos.csv` e `decisoes.csv` | A fazer |
| Deploy público e README final | A fazer |

Tudo que o júri pontua em fluxo agêntico (20 pontos) ainda está por fazer. É a prioridade do dia.

## Parte 1 — hoje, até as 17h30

Regra do dia: primeiro o caminho feliz da demo, de ponta a ponta, e só depois o resto.

### Bloco A, 12h30 às 13h30: base no ar

| # | Entrega | Pronto quando | Sugestão |
|---|---|---|---|
| A1 | Merge de `frente/tempo-real` e `frente/tempo-real-pendencias` na `main` | **Feito às 12h28.** `python3 -m monitor_rt.test_smoke` passa na `main` | Nickolas |
| A2 | Deploy público do serviço | `/health` responde de fora da rede local | Nickolas |
| A3 | Relógio e laço por minuto em replay (`/relogio`) | Avançar o relógio muda a resposta de `/rt/linha/371` | Nickolas |
| A4 | Banco (SQLite) com eventos, triagens, alertas, decisões, ações, modos, feedback e chamadas de ferramenta | Um evento do replay é gravado e lido pela API | Matheus |
| A5 | Esqueleto das duas telas no mesmo deploy, com dados de exemplo no formato do contrato | As duas páginas abrem pelo link público | Ian |
| A6 | Previsão v2 e erro por horizonte para a faixa de incerteza | Tabela comparativa no teste cego | Igor |

Deploy antes das 13h30. Rodar só em localhost desclassifica, e descobrir problema de deploy às 16h custa a entrega.

### Bloco B, 13h30 às 15h00: os dois agentes

| # | Entrega | Pronto quando | Sugestão |
|---|---|---|---|
| B1 | Agente de triagem: laço de ferramentas, saída em JSON, limite de 8 s | Um candidato do replay vira triagem, com as ferramentas chamadas registradas | Matheus |
| B2 | Modos por tipo de evento e regra de autonomia (`/modos`). Tudo começa em assistido | Trocar "comboio" para supervisionado faz o alerta sair sem clique | Matheus |
| B3 | Tela do operador: alertas que subiram (1 clique), publicados para revisar, painel de modos | Uma decisão na tela vira uma linha de `decisoes.csv` | Matheus |
| B4 | `/avisos` e agente do passageiro: "saia em X min", calar, alternativa com destino | A persona da demo recebe o alerta publicado na 371 | Ian |
| B5 | `eventos.csv` gerado pelo laço no replay do caso | Arquivo no formato de `modelo-eventos.csv` | Nickolas |

**Checkpoint às 14h30:** evento detectado → triagem → decisão ou publicação → alerta na tela do passageiro, tudo pelo link público.

### Bloco C, 15h00 às 15h30: fechar o ciclo

Só começa se o checkpoint das 14h30 passou.

| # | Entrega | Pronto quando | Sugestão |
|---|---|---|---|
| C1 | Indicadores: concordância, taxa de retirada, tempo da detecção ao alerta | Números na tela do operador | Matheus |
| C2 | Proposta de subir de modo depois de 10 decisões concordantes | A proposta aparece e o operador confirma | Matheus |
| C3 | Um caso crítico com solução proposta e casos parecidos (`acoes.csv`) | Cartão "veículo parado com lentidão no sentido" com enviar ou não enviar | Matheus |
| C4 | Feedback "não passou" como evidência para a triagem | O contador aparece no cartão do operador | Ian |

### 15h30: congelamento. Bloco D, até as 17h15: entrega

| # | Entrega | Pronto quando |
|---|---|---|
| D1 | Replay do caso adicional com uma pessoa do time como operador, em modo assistido | `eventos.csv` e `decisoes.csv` em `entregas/`, com decisão humana em cada linha |
| D2 | CSVs finais de previsão (v2 só se ganhar do v1 no teste cego) | Nota conferida com o script oficial; nenhum pedido em branco |
| D3 | README: problema, arquitetura, onde entra a decisão humana, "modelo diferente" declarado, o que veio pronto, link e exemplo de uso | Uma pessoa de fora segue o exemplo sem ajuda |
| D4 | Deploy final às 16h30 e vídeo de 60 s de reserva | Link testado em outro computador |
| D5 | Envio do formulário às 17h15 | Confirmação recebida |

### Se atrasar, cortar nesta ordem

1. C3, o caso crítico. Está fora do que o desafio pede; vira roteiro no pitch.
2. C2, a subida de modo ao vivo. Fica o painel com os modos fixos.
3. C4, o feedback do passageiro.
4. Fogo Cruzado e impacto do clima ao vivo. A ferramenta responde "indisponível".
5. Agrupamento de eventos por corredor.

**Nunca cortar:** link público, os dois CSVs de previsão, triagem com ferramentas e decisão humana registrada, "saia em X min".

### Demo de 60 segundos

1. Relógio simulado visível. A passageira da linha 371 abre o app: "saia em 4 min".
2. O relógio avança e o detector acha um buraco de intervalo. O agente consulta as ferramentas, e a tela mostra quais.
3. Modo assistido: o operador aceita em 1 clique. O alerta chega à passageira com alternativa.
4. Depois de 10 decisões concordantes, o sistema propõe subir "comboio" para supervisionado. O operador confirma e o próximo alerta desse tipo sai sozinho.
5. Um caso crítico aparece com a solução pronta e os casos parecidos. O operador decide enviar.
6. Números na tela: previsão dentro de 2 min, concordância, tempo da detecção ao alerta.

## Parte 2 — plataforma completa

As durações abaixo são estimativas nossas, sem base medida. Cada fase só começa quando o critério de saída da anterior é atingido.

### Fase 1, semanas 1 a 4: piloto em sombra

Roda ao vivo na rede inteira e não publica nada para o público.

| Frente | O que se constrói |
|---|---|
| Dados | Ingestão contínua em ciclos de 30 s, como o Anexo pede. Histórico em banco próprio. Todos os dias da semana, com o histórico do BigQuery da Prefeitura (`rj-smtr`) |
| Previsão | v2 treinado em todos os dias e horários. Re-treino noturno com as chegadas do dia. Clima e segurança como variáveis, agora com datas reais |
| Feed | GTFS-realtime com Vehicle Positions e Trip Updates |
| Agentes | Triagem em modo assistido, com operadores avaliando amostras, sem publicar |

**Critério de saída:** previsão medida por horizonte em todos os dias, e uma base inicial de decisões rotuladas para cada tipo de evento.

### Fase 2, meses 2 e 3: operação assistida no centro de controle

| Frente | O que se constrói |
|---|---|
| Operador | Interface completa: triagem, filtros, priorização, trilha de auditoria com o responsável por cada decisão |
| Público | Service Alerts no feed, consumidos por Google Maps e Moovit. Agente do passageiro em piloto |
| Aprendizado | Casos parecidos, calibração dos limiares e comparação entre versões de prompt e de modelo, com versionamento |
| Casos críticos | Tabela de soluções padrão validada com os operadores; base de casos crescendo |

**Critério de saída:** as metas do Anexo, tipo a tipo. 85% de concordância e 90% dos alertas disponíveis para triagem em até 2 min.

### Fase 3, do mês 4 em diante: autonomia graduada

| Frente | O que se constrói |
|---|---|
| Modos | Cada tipo que cumpriu a meta sobe para supervisionado e depois autônomo, por tipo e por corredor, com amostra de auditoria |
| Casos críticos | Integração com os sistemas de despacho (COR, CET-Rio). Até aqui o sistema só registra a decisão |
| Passageiro | Notificações, rotina inferida, feedback como sensor |
| Cobertura | BRT e VLT com previsão medida; trem e metrô |
| Sustentação | Modelo de linguagem atrás de uma interface própria e nada preso a uma nuvem, para a Prefeitura operar sem depender de fornecedor |

### Sugestões de evolução (v2 / pós-MVP) — Nicholas

> Sugestões registradas por Nicholas para evolução do produto (fora do escopo obrigatório do MVP das 17h30; o toggle Replay ↔ Ao vivo pode entrar antes se sobrar tempo após o congelamento).

#### Opção de rodar Replay ↔ Ao vivo de ponta a ponta (ônibus, BRT e VLT)
- **Objetivo:** manter o Replay (`caso-adicional`) como padrão seguro para a entrega e os CSVs, mas oferecer um toggle de 1 clique para ligar dados **ao vivo** da SMTR (ônibus, BRT e VLT) + previsão HistGB + contexto real (Alerta Rio, COR, Open-Meteo e Fogo Cruzado).
- **1. Ligar os detectores no laço ao vivo (`monitor_rt/relogio.py` — Frente 1, Nicholas):**
  - Hoje `_executar_minuto_sync` retorna lista vazia (`[]`) quando `self.fonte == "ao_vivo"`.
  - Passar a monitorar uma lista curta com os 3 modais (ex.: ônibus `371`, `483`, `629`, um BRT ativo e `VLT-Linha 1`, configurável via `RELOGIO_LINHAS_AO_VIVO`), chamando `coletar_ao_vivo(...)` → `analisar_servico(...)` → `notificar_triagem(...)` (5–8 linhas para não estourar tempo nem rate limit da SMTR).
- **2. Fazer o agente de triagem seguir a fonte do `/relogio` (`triagem/ferramentas.py` — Frente 2, Matheus):**
  - Hoje `fonte_padrao()` está fixo em `"caso-adicional"`.
  - Quando `fonte` não for passado, ler `get_relogio().fonte` do `monitor_rt.api` (caindo em `"caso-adicional"` só se não houver relógio), destravando GPS ao vivo e contexto externo real na triagem.
- **3. Botão `Ao vivo ↔ Replay` na barra do relógio (`web/gestao/index.html` — Frente 3, Ian):**
  - Adicionar botão/seletor que chama `POST /relogio` com `{"acao": "resetar", "fonte": "ao_vivo"}` ou `{"acao": "resetar", "fonte": "caso-adicional"}`. O topo do app do passageiro (`web/assets/comum.js`) já alterna o selo `SIMULADO` / `ao vivo` automaticamente.
  - **Cuidado na entrega:** gerar o `decisoes.csv` oficial no modo Replay antes de usar o modo Ao vivo, para não misturar linhas.

#### App do Passageiro — experiência estilo Moovit
- **Mapa em tela cheia + painel deslizável (bottom sheet):** mapa Leaflet/MapLibre leve (estilo CartoDB Positron combinando com o tema claro da marca) mostrando a localização do usuário, pontos próximos clicáveis, traçado da linha (`incluir_tracado=true`) e ícones dos ônibus se movendo em tempo real com o letreiro da linha.
- **Busca "Para onde você vai?" no topo:** plugar `buscarEndereco` e `rotaAPe` já prontos em `web/src/geo/` para eliminar 100% os campos de `stop_id`. O usuário digita o endereço ou toca no ponto no mapa.
- **Comparador de rotas A → B:** mostrar 2–4 opções ordenadas por tempo total (caminhada até o ponto + espera prevista pelo modelo ML com faixa ±min + tempo no ônibus + caminhada final), com badges claros ("Mais rápida", "Menos caminhada", "Sem alerta", "BRT"), linha do tempo visual e desenho no mapa (`camadasDaViagem`).
- **Acompanhamento da viagem ao vivo:** tocar em um ônibus da lista abre a linha no mapa + termômetro vertical de paradas ("está em X · faltam 4 pontos · a 1,1 km"), velocidade/trânsito real e modo "Me avise quando sair de casa / descer".
- **Múltiplas rotinas favoritas:** Casa, Trabalho, Faculdade com troca em 1 toque, e o bloco técnico "Como o agente decidiu" recolhido num botão discreto ("Ver detalhes da previsão").

#### Painel Gestão / Operador (CCO visual)
- **Layout split-screen (Mapa da rede + Fila de triagem):**
  - Mapa central com pinos coloridos por tipo de ocorrência (crítico, desvio, buraco, atraso, comboio), posição dos ônibus da linha selecionada e camadas ligáveis de clima/alagamento (`/rt/cco/impacto-clima`) e segurança (Fogo Cruzado).
  - Clicar num cartão da fila dá zoom automático no trecho afetado e destaca o veículo/traçado.
- **Barra de KPIs no topo (4 cartões com semáforo de meta):** Pendentes vs Publicados · Previsão ≤ 2 min (meta 90%) · Concordância Agente × Operador (meta 85%) · Tempo sinal → alerta (meta ≤ 2 min).
- **Diagrama de espaçamento da linha (drill-down):** clicar em uma linha em "Linhas com mais ocorrências" mostra uma barra linear do terminal A ao B com os ônibus plotados na distância real — comboios e buracos ficam óbvios em 1 segundo.
- **Triagem rápida:** filtros por chips (Críticos, Buraco, Desvio, Atraso, Comboio, busca por linha), contador de relatos "não passou" dos passageiros direto no cartão, seletor **Ao vivo ↔ Replay** e painel lateral de clima/COR.

## Indicadores

| Indicador | Meta | De onde vem |
|---|---|---|
| Previsões com erro de até 2 min | 90% | Anexo I |
| Alertas disponíveis para triagem em até 2 min | 90% | Anexo I |
| Recomendações mantidas sem ajuste pelo operador | 85% em 3 meses | Anexo I |
| Taxa de retirada de alertas publicados pelo agente | 5% ou menos para subir de modo | Nossa |
| Parcela da rotina resolvida sem intervenção humana | Acompanhar por tipo | Nossa |
| Tempo do cartão crítico até a decisão do operador | Acompanhar | Nossa |

## Riscos

| Risco | Resposta |
|---|---|
| O agente publica um alerta errado | Autonomia por tipo, conquistada com concordância. Retirada em 1 clique com aviso a quem recebeu. O modo desce sozinho |
| "Buraco" que é só falta de dado (22% dos registros sem traçado) | Qualidade do dado no cartão e na regra de autonomia |
| Fonte externa fora do ar | Cache, resposta `disponivel: false` e decisão registrada sem a fonte |
| Modelo de linguagem lento ou fora do ar | Limite de 8 s; nada é publicado e o cartão sobe com o texto da regra |
| Entrega sem decisão humana registrada | A entrega roda em assistido; `decisoes.csv` só leva linhas com decisão de uma pessoa |
| Caso crítico tomar o tempo dos níveis 1 a 3 | É o primeiro item da lista de corte |
| Deploy tardio | Link público até as 13h30 |
