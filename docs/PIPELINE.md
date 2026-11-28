# Proposta final — pipeline único de dados e back-end

> Escrito às 11h42 de 28/11 e fechado como proposta final às 12h21: modos de autonomia, casos críticos com solução pronta e aderência ao desafio (seção "Quem decide o quê"). O plano de desenvolvimento está em [PLANO.md](PLANO.md). Inclui o commit `cd3d235` da `frente/tempo-real` e as correções da branch `frente/tempo-real-pendencias`. Junta o pipeline do `docs/PRD.md` (Secretaria), o do passageiro (`ian/produto`), a modelagem (`modelagem/`) e o módulo de tempo real (`monitor_rt/`, na branch `frente/tempo-real`).
> A numeração das etapas 1 a 7 é a mesma do PRD. Entraram a etapa 0 (ingestão), a C (contexto externo), a T (treino) e a divisão da etapa 5 em dois agentes.

## Um back-end só: avaliação

**Sim, um back-end único.** Os dois usuários consomem o mesmo estado da rede. O que muda entre eles é o agente (objetivo, ferramentas e permissões) e a tela.

| Camada | Secretaria (operador do centro de controle) | Passageiro |
|---|---|---|
| Dados, estado, previsão, detectores, contexto | **compartilhado** | **compartilhado** |
| Agente | Triagem: avalia cada evento candidato, resolve a rotina sozinho dentro do modo em vigor e leva ao operador os casos críticos, já com a solução | Rotina: vigia o trajeto salvo e decide avisar, calar ou sugerir alternativa |
| O que o agente enxerga | Candidatos, evidência, qualidade do dado, contexto, decisões anteriores | Previsão, **só alertas publicados**, alternativas |
| Tela | Alertas publicados para revisar e fila de decisões (envios e o que o agente não quis publicar sozinho) | "Saia em X min" e cartões de alerta |

Três motivos:
1. **Coerência.** O alerta e o "saia em X min" precisam sair da mesma previsão e do mesmo relógio. Com dois back-ends, o passageiro pode ver 6 min enquanto o alerta diz 18.
2. **O ciclo entre os dois lados passa por dados comuns.** O alerta publicado vai ao passageiro, e o "não passou" volta como evidência ao agente de triagem. Isso é uma tabela compartilhada, e não uma integração entre serviços.
3. **Um deploy só.** O `monitor_rt` já é um FastAPI que atende os dois lados.

Três cuidados:
- **Existiam duas previsões; agora dão o mesmo resultado.** `modelagem/eta.py` (v1) e `monitor_rt/analisador.py` usam o mesmo perfil por trecho. O `monitor_rt` ainda esticava a previsão pelo ritmo do veículo, e a medição mostrou que isso piorava a nota (75,0% contra 78,0% sem o ajuste; v1: 77,1%). O ajuste foi desligado. Ver etapa 4a.
- **Permissão por agente.** O agente do passageiro nunca lê evento candidato nem contexto de segurança direto. Só chega a ele o alerta já publicado. O catálogo de ferramentas já separa isso (`/rt/ferramentas/schema?agente=passageiro`).
- **O back-end precisa de um laço próprio**, que roda a cada minuto do relógio. Sem isso os agentes só reagem a clique, e o júri não conta isso como fluxo agêntico.

## Quem decide o quê

Duas classes de caso:

| Classe | O que é | Quem decide | O que o agente faz |
|---|---|---|---|
| **Rotina** | Os cinco tipos de evento do desafio e o alerta preventivo de chuva: sinalizar, atualizar o texto, encerrar, sugerir alternativa | O agente, dentro do modo em vigor | Publica o alerta para a Secretaria e para o passageiro, atualiza quando a situação muda e encerra quando normaliza |
| **Crítico** | Precisa de um recurso que só uma pessoa pode acionar (agente de trânsito, bombeiro, reboque, reforço de frota, desvio operacional) ou envolve risco a pessoas (ocorrência de segurança) | O operador, em qualquer modo: enviar, não enviar ou outra ação | Entrega a solução pronta: o que fazer, onde, por quê, com que evidência e o que aconteceu nos casos parecidos |

### Modos de autonomia

O agente de triagem tem três modos, do mais assistido ao mais autônomo. O modo vale para a rotina; os casos críticos passam pelo operador em todos eles.

| Modo | Alertas de rotina | O que o operador vê | Quando usar |
|---|---|---|---|
| **Assistido** | O agente recomenda e o operador decide cada alerta antes de publicar | Tudo | Começo de operação, tipo de evento sem histórico e a entrega do desafio. É o nível 3 como está escrito |
| **Supervisionado** | O agente publica o que passa na regra de autonomia; o resto sobe | O que subiu, mais os publicados para revisar (mantém, corrige ou retira) | Tipos em que a concordância já passou de 85% |
| **Autônomo** | O agente publica, atualiza e encerra toda a rotina | Só os críticos, mais uma amostra de 1 em cada 5 alertas para auditoria | Tipos com concordância alta e poucas retiradas por tempo sustentado |

Como o modo muda:
- **Um modo por tipo de evento.** Comboio pode estar em autônomo enquanto desvio continua em assistido. Por linha ou corredor fica para depois.
- **O operador define o teto. O agente só reduz a própria autonomia, nunca aumenta.**
- **Sobe um degrau** quando a concordância do tipo fica em 85% ou mais nas últimas 30 decisões e a taxa de retirada em 5% ou menos. O sistema propõe e uma pessoa confirma.
- **Desce um degrau sozinho** quando a concordância cai abaixo de 70% nas últimas 20 decisões, a retirada passa de 10%, a linha está com pouco traçado, a fonte de contexto de que o evento depende está fora do ar, ou o dia é atípico (chuva forte, muitos eventos ao mesmo tempo).
- **Regra de autonomia por alerta** (nos modos supervisionado e autônomo): confiança da triagem ≥ 0,80, pelo menos metade dos veículos da linha com traçado e todas as ferramentas consultadas responderam. Evento com ocorrência de segurança no contexto ou com dado simulado nunca é publicado sem uma pessoa.
- Todos esses números são valores iniciais. Na demo as janelas são menores (10 decisões), para a troca de modo aparecer ao vivo, e a tela diz isso.

### Casos críticos: a solução já vem pronta

O cartão que chega ao operador traz:
1. **Situação** em uma frase, com a evidência (registros, intervalo normal contra o atual, contexto externo).
2. **Solução proposta:** o tipo de envio, o local e o alerta público já redigido.
3. **Casos parecidos:** mesmo tipo, corredor, faixa de horário e contexto. Quantos foram, o que o operador decidiu em cada um e quanto tempo a linha levou para normalizar.
4. **Decisão em 1 clique:** enviar, não enviar ou outra ação.

A decisão vai para `acoes.csv` e passa a contar como caso parecido. É assim que a recorrência vira solução: quanto mais o operador decide, mais específica fica a proposta.

Sem histórico, o agente parte de uma tabela de soluções padrão e o cartão diz "sem casos anteriores". Hoje a base começa vazia e é preenchida pelas decisões tomadas no replay.

| Sinal | Leitura provável | Solução padrão proposta |
|---|---|---|
| Veículo parado há muito tempo no meio do trajeto, com lentidão em todo o sentido | Incidente na via | Agente de trânsito no local + alerta de atraso |
| Veículo parado há muito tempo, sem lentidão ao redor | Quebra do veículo | Reboque + informar o próximo ônibus |
| Várias linhas fora do traçado no mesmo trecho | Via interditada | Agente de trânsito + desvio operacional comunicado |
| Ocorrência de segurança perto do traçado, com transporte afetado | Risco a pessoas | Operador avalia desvio ou suspensão; alerta só depois da decisão |
| Zona crítica de chuva ou alagamento | Corredor comprometido | Reforço de frota em linhas paralelas + alerta preventivo |
| Viagem que não saiu, repetida na mesma linha | Falta de frota da operadora | Acionar a operadora + reforço |

Essa tabela é uma proposta inicial e precisa ser validada com quem opera. O sistema registra a decisão e não despacha nada.

### Aderência ao desafio

| O que o desafio pede | Onde está na proposta | Atende? |
|---|---|---|
| Nível 1: previsão de chegada, erro de até 2 min em 90% | Etapas T e 4a | Sim. Hoje em 77 a 78% no teste cego |
| Nível 2: detector dos cinco tipos, com hora, linha, veículo e evidência | Etapa 4b, `eventos.csv` | Sim |
| Nível 2: alerta disponível em até 2 min | Laço por minuto (0 a 5a) | Sim. O Anexo mede até o alerta ficar disponível para triagem, então não depende do modo |
| Nível 3: segundo modelo avalia, dá a confiança e sugere se vale avisar e com que texto | Etapa 5a (detector por regras, triagem por modelo de linguagem) | Sim |
| Nível 3: um operador aceita, rejeita ou ajusta, e a decisão fica registrada | Etapa 6, `decisoes.csv` | **Sim nos modos assistido e supervisionado.** No autônomo só a amostra e os críticos têm decisão humana; por isso a entrega roda em assistido ou supervisionado |
| Nível 3: 85% de concordância entre a IA e o operador | Indicador de concordância | Sim, e é o critério para o agente subir de modo |
| Anexo: nível de comunicação (alerta genérico ou comunicação ativa a quem é afetado) | Campo `nivel_comunicacao` na triagem; a comunicação ativa é o agente do passageiro | Sim |
| Anexo: retroalimentação com as decisões humanas | Casos parecidos e calibração dos limiares | Sim |
| Rubrica: o agente pede confirmação humana quando a decisão é arriscada | Casos críticos e a regra de autonomia | Sim |
| Bônus: feed GTFS-realtime | Etapa 7 | Roteiro |

**Fora do que o desafio pede:** a decisão de envio. A decisão humana do nível 3 é sobre avisar o público. Enviar agente de trânsito ou bombeiro não é pedido nem pontuado, e não há dados de acidente nem despacho real. Entra como extensão e não pode atrasar os níveis 1 a 3.

## Visão geral

```
 FONTES            GTFS planejado     GPS (API SMTR ou arquivos)     Fogo Cruzado · Alerta Rio · api.dados.rio · Open-Meteo · COR
                         │                     │                                  ┆
                         │              0 INGESTÃO + RELÓGIO                      ┆
                         │                     │                                  ┆
                         │              1 SANEAMENTO                              ┆
                         │                     │                                  ┆
                         └────────────► 2 LOCALIZAÇÃO                      C1 CONTEXTO EXTERNO
                                               │                           (cache por fonte)
 T TREINO (fora do ar)                  3 ESTADO DA REDE                          │
 histórico → perfil por trecho           │            │                    C2 IMPACTO DO CLIMA
 + modelo de resíduo ─────────► 4a PREVISÃO ──► 4b DETECTORES (regras)     (chuva × linhas na área)
                                  │    ┆              │ candidato + evidência     │ zona de risco
                                  │    └┄┄┄┄┄► 5a AGENTE DE TRIAGEM ◄─────────────┘
                                  │               │                 │ casos críticos e o que o modo manda subir
                                  │               │ alerta          ▼
                                  │               │ (pelo modo)  6 OPERADOR: decide os críticos e o que subiu,
                                  │               │                 │       revisa os alertas publicados
                                  │               ▼                 │ (mantém, corrige, retira) ┄┄► exemplos para o 5a
                                  ├┄┄┄┄┄► 5b AGENTE DO PASSAGEIRO ◄─┘ ──► feedback "não passou" ┄┄► (evidência para o 5a)
                                  ▼               ▼                 ▼
                       7 SAÍDAS: API única · fila do operador · tela do passageiro · CSVs de entrega · feed GTFS-realtime
```

Linha cheia é fluxo contínuo, executado a cada minuto do relógio. Linha pontilhada é consulta sob demanda de um agente ou retorno de informação. O contexto (C1) continua disponível aos dois agentes como consulta; o impacto do clima (C2) é novo e funciona como gatilho.

| Etapa | Processo | Saída | Meta da Prefeitura | Situação |
|---|---|---|---|---|
| 0. Ingestão e relógio | Lê um minuto de GPS por vez, da API ao vivo ou dos arquivos (replay) | Lote do minuto + horário de referência único | | Pronto em `monitor_rt/coletor.py`. Falta o laço por minuto e a rota do relógio |
| 1. Saneamento | Remove repetidos, trata relógio errado, descarta posição fora do município, aplica a regra de disponibilidade | Registros confiáveis, na ordem em que eram conhecidos | | Pronto em `coletor.py`. Conferir a regra de disponibilidade no replay |
| 2. Localização | Projeta no traçado, infere o traçado quando falta, marca quem está fora da rota | Veículo, traçado, metros percorridos, instante | | Pronto em `gtfs_index.py` (ônibus, BRT e VLT) |
| 3. Estado da rede | Agrega por linha × trecho × horário (histórico) e pelos últimos veículos (agora) | Tempo típico, ritmo do momento, intervalos, frota ativa, qualidade do dado | | Pronto em `analisador.py` |
| T. Treino | Aprende o perfil por trecho e o modelo que corrige o resíduo, com validação por sábado | Artefatos de modelo + tabela de métricas | | v1 pronto. v2 em andamento (Igor) |
| 4a. Previsão | Tempo típico por trecho, mais correção do resíduo (v2) | Chegada com faixa de incerteza | Erro ≤ 2 min em 90% | 77 a 78% no teste cego dos 5 exemplos, na API e nos CSVs. v2 em andamento |
| 4b. Detectores | Regras para atraso, viagem que não saiu, desvio, comboio e buraco | Candidato com evidência e confiança (`eventos.csv`) | Alerta em ≤ 2 min | Regras prontas em `analisador.py`. Falta gravar `eventos.csv` |
| C1. Contexto externo | Consulta chuva, alagamento, ocorrências de segurança e boletins perto de um trecho | Fatos com fonte, hora e distância | | Pronto em `contexto.py`, com Fogo Cruzado. Falta pôr as credenciais no `.env` e validar a Fogo Cruzado ao vivo |
| C2. Impacto do clima | Cruza cada estação com chuva moderada ou mais forte com as linhas que têm pontos na área | Zona de risco: linhas afetadas, gravidade, recomendações | | Pronto (`/rt/cco/impacto-clima`). Falta ligar ao laço e à fila |
| 5a. Agente de triagem | Avalia cada candidato com ferramentas, agrupa eventos do mesmo corredor, resolve a rotina pelo modo em vigor e monta a solução dos casos críticos | Alerta publicado, atualizado ou encerrado; cartão para o operador | 85% de concordância com o operador | **A fazer** (catálogo com 7 ferramentas já existe) |
| 6. Operador | Decide os casos críticos e o que o modo faz subir; revisa os alertas publicados; define o teto de autonomia | Decisões registradas (`decisoes.csv`, `acoes.csv`) | | **A fazer** |
| 5b. Agente do passageiro | Vigia a rotina salva e decide avisar, calar ou sugerir alternativa | Cartão "saia em X min", alerta, alternativa | | **A fazer** (ferramentas de previsão, pontos e alternativas prontas) |
| 7. Saídas | API única, CSVs, indicadores | Rotas da seção 7 | Bônus: feed GTFS-realtime | Rotas `/rt/*` prontas. Faltam alertas, fila, decisão, revisão e agentes |

## Fontes de dados

| Fonte | O que traz | Acesso | Cadência | Onde entra | Situação |
|---|---|---|---|---|---|
| GPS da frota (SMTR) | Posição por veículo: ônibus, BRT e VLT | API pública `its.mobilidade.rio`, um minuto por consulta, até 5 requisições por segundo | 1 min | Etapa 0, modo ao vivo | Pronto |
| Arquivos do desafio | GPS dos casos, 3 sábados de histórico, chegadas observadas | Submódulo `builders-day-rio/mobilidade` | fixo | Etapa 0 (replay) e etapa T | Pronto |
| GTFS planejado | Pontos, traçados, sequência de pontos, intervalos planejados | `referencias/gtfs_schedule.zip` | fixo | Etapas 2, 3 e 4b | Pronto |
| **Fogo Cruzado** | Tiroteios com latitude, longitude, hora, motivo principal, ação policial e **interrupção de transporte** (campo `transports`) | API v2 com login (o time já tem). O token dura cerca de 1 h | 3 min | Etapa C1 (segurança) | Conector pronto. **Ainda não rodou contra a API real**: faltam as credenciais no `.env` desta máquina |
| **Alerta Rio** | Chuva por estação pluviométrica (15 min e 1 h), classificada de fraca a muito forte | JSON público da Prefeitura | 2 min | Etapas C1 e C2 (clima, o que está acontecendo) | Pronto |
| **api.dados.rio** (Escritório de Dados da Prefeitura) | Ocorrências abertas no COR, alagamento dos últimos 15 min e alagamento detectado por IA | API pública, sem chave | 2 min | Etapa C1 (eventos de clima e ocorrências) | Conector pronto, mas **a API respondeu 503 nos três endereços às 11h46**. Enquanto estiver fora, vale a reserva (Alerta Rio + boletins do COR) |
| Open-Meteo | Condição atual e previsão para as próximas horas | API pública, sem chave | 5 min | Etapa C1 (clima, o que vem) | Pronto |
| Centro de Operações (COR) | Boletins oficiais: bloqueios, alagamentos, acidentes | API pública do site | 3 min | Etapa C1 (ocorrências) | Pronto |
| Decisões do operador | Aceitou, rejeitou ou ajustou | Gerado pelo sistema | a cada decisão | Etapa 5a (exemplos) | A fazer |
| Feedback do passageiro | Peguei, perdi, não passou, lotado, e contagem anônima de quem vigia cada ponto | Gerado pelo sistema | a cada toque | Etapas 5a e 6 (evidência e prioridade) | A fazer |

Todas as fontes externas são APIs públicas ou dados abertos. Nada de leitura automática de páginas (a regra do evento proíbe).

## Subpipelines

### 0. Ingestão e relógio

Dois modos, com o mesmo formato de saída (`{minuto_utc, registros}`):
- **Ao vivo:** consulta a API da SMTR a cada minuto.
- **Replay:** lê os arquivos do desafio e libera um minuto por vez, conforme o relógio simulado.

O **relógio** é a única fonte de "agora" do sistema. Todas as etapas e os dois agentes recebem a hora de referência dele, e as duas telas mostram essa hora. Em replay, o operador da demo avança ou acelera o relógio.

A cada minuto do relógio, o **laço principal** executa: ingestão → saneamento → localização → estado → previsão → detectores → agente de triagem para os candidatos novos → agente do passageiro para as rotinas ativas.

### 1. Saneamento

| Passo | Regra | Tamanho do problema (21/11) |
|---|---|---|
| 1 | Descartar registro idêntico repetido | 0,7% |
| 2 | Mesmo veículo e mesmo `datetime`: ficar com um | 4,1% |
| 3 | Descartar posição fora do município | 0,2% |
| 4 | Relógio com cerca de 3 h de diferença ou registro antigo reenviado: comparar `datetime` com `minuto_utc` | 0,4% |
| 5 | Velocidade fora de 0 a 100: tratar como ausente | 161 registros |
| 6 | **Regra de disponibilidade:** só usar registro com `datetime` < agora **e** `minuto_utc` < agora | obrigatória |
| 7 | IDs e `servico` sempre como texto (zeros à esquerda e letras) | |

O `monitor_rt` **descarta** o registro com relógio errado (mais de 10 min antes ou 2 min depois do minuto de recebimento). O PRD dizia **corrigir**. Descartar é mais seguro e custa 0,4% dos registros; fica assim.

### 2. Localização

1. Com `shape_id` válido (78% dos registros): projeta a posição no traçado e obtém os metros percorridos.
2. Sem `shape_id` (22%): infere o traçado pela linha (`servico`) e pela posição. É o caso de todo o BRT e de parte dos ônibus.
3. VLT: sem traçado, usa velocidade real entre posições e tempo parado.
4. A mais de 200 m do traçado em 2 registros seguidos: marca "fora da rota".
5. Veículo que troca de linha na janela (225 de 3.965): cada trecho fica com a linha daquele momento.

A ligação com o planejado é `shape_id` → `trips.txt` → `stop_times.txt` → `stops.txt`. O `trip_id` do GPS não serve (só 16% existem no GTFS).

### 3. Estado da rede

| Camada | O que guarda | De onde vem |
|---|---|---|
| Histórico | Tempo típico (mediana) entre pontos consecutivos, por traçado | Chegadas observadas de 07, 14 e 21/11 (etapa T) |
| Agora, por veículo | Posição no traçado, tempo parado, ritmo (tempo observado ÷ tempo típico nos últimos trechos) | Etapa 2 |
| Agora, por linha e sentido | Frota ativa, intervalos entre veículos, índice de lentidão (mediana dos ritmos) | Agregação dos veículos |
| Qualidade do dado | Parcela de veículos com traçado, atraso do último registro | Etapas 1 e 2 |

O estado fica em memória e é refeito a cada minuto. É a única coisa que os detectores, a previsão e as ferramentas dos agentes consultam.

### T. Treino dos modelos (fora do ar)

Roda antes da demo, no computador do Igor. O back-end só carrega os artefatos.

```
 histórico (3 sábados) ─► saneamento + localização (as mesmas das etapas 1 e 2)
        │
        ├─► perfil de tempo por trecho (v1) ──────────────────────────────┐
        │                                                                 ▼
        └─► pedidos simulados + features ─► modelos candidatos ─► validação por sábado ─► escolha ─► artefatos
                                                                          │
                                                             teste cego (28/11, 10h às 11h10)
```

| Passo | O que faz |
|---|---|
| 1. Preparação | Mesmo saneamento e mesma projeção do back-end. Casos extremos do alvo tratados por intervalo interquartil |
| 2. Alvo | Instante da passagem pelo ponto (`chegadas-observadas`), truncado em 20 min |
| 3. Features | (a) ônibus agora: distância restante, pontos à frente, velocidade recente, tempo parado; (b) ritmo do próprio ônibus contra o típico; (c) ritmo dos outros ônibus nos trechos à frente, últimos 30 min; (d) regime de terminal |
| 4. Divisão | Treino em 07, 14 e 21/11, com validação cruzada deixando um sábado de fora. Teste cego em 28/11. Validação externa: os casos de entrega, medidos pelo júri |
| 5. Candidatos | Referências (linha de base dos organizadores, 1,3 min por ponto, v1), modelos de árvore (LightGBM, XGBoost, Random Forest), lineares, Kalman e combinação de modelos |
| 6. Métricas | % dentro de 2 min (a do júri), erro absoluto médio, % por horizonte (0–5, 5–10, 10–20 min), cobertura da faixa P10–P90 |
| 7. Artefatos | `perfil_trechos` (v1), `modelo_residuo` (v2) e a tabela de erro por horizonte, que vira a faixa de incerteza da etapa 4a |

Sem re-treino durante o dia. O modelo é o mesmo e roda de novo a cada minuto com os dados novos. Re-treino noturno com as chegadas do dia fica como roteiro.

### 4a. Previsão (no ar)

Entrada: veículo localizado + ponto + agora. Saída: chegada prevista, faixa (P10 e P90) e os motivos.

1. Pega a última posição **disponível** do veículo no traçado.
2. Soma o tempo típico de cada trecho até o ponto pedido (v1).
3. Corrige com o modelo de resíduo, que usa o ritmo do veículo e da rede (v2).
4. Calcula a faixa a partir do erro medido por horizonte.
5. Sem veículo visível: usa o intervalo planejado do GTFS e **diz isso** na resposta (`origem: "planejado"`).

**Uma previsão só**, igual na API (`/rt/ponto/{stop_id}`), na ferramenta "próximo ônibus" dos agentes e nos CSVs de entrega. O `monitor_rt` usava uma fórmula própria (`tempo típico × (1 + 0,35 × (ritmo − 1))`). Medimos as duas nos mesmos 4.193 pedidos dos 5 exemplos de 21/11, com o perfil aprendido só em 07 e 14/11:

| Previsão | Dentro de 2 min | 0–5 min | 5–10 min | 10–20 min | Erro médio |
|---|---|---|---|---|---|
| v1 (`modelagem/eta.py`) | 77,1% | 96,3% | 78,9% | 55,1% | 1,45 min |
| `monitor_rt` com o ajuste de ritmo de 0,35 | 75,0% | 94,7% | 77,0% | 52,3% | 1,86 min |
| `monitor_rt` sem o ajuste | 78,0% | 96,4% | 80,8% | 56,0% | 1,42 min |

O ajuste de ritmo piorava a nota em todas as faixas, então foi desligado (`PESO_RITMO_ETA = 0` em `analisador.py`). Sem ele, a API e o v1 usam o mesmo perfil e ficam a menos de 1 ponto um do outro; essa diferença vem da projeção no traçado e não foi testada para saber se é ruído. O ritmo continua calculado para os detectores. Quando o v2 entrar, ele substitui as duas ao mesmo tempo. A medição se repete com `python3 -m monitor_rt.medir_previsao`.

### 4b. Detectores

Regras sobre o estado da rede. Cada regra gera um **candidato**, e não um fato.

| Tipo | Regra atual (`analisador.py`) | Confiança |
|---|---|---|
| Desvio | Mais de 200 m fora do traçado em 2 registros seguidos | 0,55 (0,78 com 4 ou mais) |
| Atraso (retenção) | Parado há 3,5 min ou mais no meio do trajeto (entre 5% e 95%) | pela duração |
| Atraso (corredor) | Índice de lentidão do sentido ≥ 1,65 com 2 ou mais veículos | pelo índice |
| Comboio | Dois veículos da mesma linha a menos de 90 s ou 300 m | pela proximidade |
| Buraco | Intervalo ≥ o maior entre 20 min e 2× o intervalo de referência | 0,55 a 0,88 |
| Viagem que não saiu | Linha deveria operar agora e está com zero veículos ativos | fixa |

Cada candidato sai no formato de `modelo-eventos.csv`: `id_evento, detectado_em, tipo, servico, id_veiculo, stop_id, descricao, evidencia, confianca, modelo_detector`. O `id_evento` é estável por tipo, linha e janela de 5 min, então o mesmo problema não vira dez cartões. O candidato novo é gravado em `eventos.csv` e entra na fila do agente de triagem.

### C1. Contexto externo

Cada fonte tem um coletor com cache próprio. Os coletores entregam o mesmo formato, para o agente não precisar conhecer cada API:

```json
{ "fonte": "fogo_cruzado", "tipo": "seguranca", "descricao": "Tiroteio, ação policial",
  "ocorrido_em": "2026-11-28T13:42:00Z", "lat": -22.87, "lon": -43.34,
  "distancia_m": 380, "afeta_transporte": true, "coletado_em": "2026-11-28T13:45:10Z" }
```

| Fonte | Como consultar | Filtro | Detalhes |
|---|---|---|---|
| Fogo Cruzado | `POST /auth/login` (e-mail e senha) → token; `GET /occurrences?idState=&idCities=&initialdate=&finaldate=&page=&take=` | Estado RJ, cidade do Rio, ontem e hoje, até 1 km do traçado, últimas 3 h | Base `https://api-service.fogocruzado.org.br/api/v2`. Token de cerca de 1 h, renovado em `/auth/refresh`. Os IDs de estado e cidade vêm de `/states` e `/cities`. Credenciais em `.env` (`FOGO_CRUZADO_EMAIL`, `FOGO_CRUZADO_PASSWORD`). Cache de 3 min. A documentação não deixa claro o fuso do campo `date`: conferir na primeira chamada real |
| Alerta Rio | JSON de chuvas por estação | Estações a até ~3 km do traçado | Classifica em fraca, moderada, forte e muito forte |
| api.dados.rio | Três consultas: ocorrências do COR, alagamento de 15 min, alagamento detectado por IA | Até 30 itens por consulta | Limite de 2,5 s por consulta. Se as três falharem, guarda a falha por 3 min, marca `fallback_ativo: true` e a API segue com Alerta Rio + boletins do COR |
| Open-Meteo | Condição atual e próximas horas | Coordenada do centro do traçado | Serve de reserva se o Alerta Rio cair |
| COR | Últimos 10 boletins | Palavras-chave (nome de via, bairro, "alagamento", "interdição") | Texto livre: o agente lê e decide se é relevante |

Regras do contexto:
- **Entra nos agentes, e não na previsão.** O efeito de chuva ou bloqueio já aparece no GPS de quem acabou de passar. O contexto corrobora o alerta, explica a causa no texto e pesa na prioridade.
- **Só vale no modo ao vivo.** Nos casos principal e adicional as datas foram trocadas. Em replay (`fonte=caso-adicional`, por exemplo), `/rt/linha/{servico}/contexto` e `/rt/cco/impacto-clima` respondem `disponivel: false` em vez de devolver a chuva de hoje para um evento de outro dia.
- **Fonte fora do ar não trava nada.** A ferramenta devolve `disponivel: false` e o agente decide sem ela, registrando isso na justificativa.
- **Segurança é dado sensível.** Um evento com ocorrência da Fogo Cruzado no contexto nunca vira alerta automático: sobe para o operador como caso crítico, em qualquer modo.
- **Fogo Cruzado sem credenciais ou fora do ar:** o bloco `fogo_cruzado` vem com `disponivel: false` e o motivo, e o resto da resposta segue normal. Não usar ocorrência inventada como se fosse real (desclassifica).
- **Chuva simulada só com rótulo.** As rotas de contexto aceitam `simular_estacao` e `simular_mm_15min`, para demonstrar em dia de sol, e devolvem `simulado: true` e `rotulo: "SIMULADO: ..."`. Em replay, só a estação simulada aparece. Quem liga a simulação é a pessoa que conduz a demo, nunca o agente: os dois parâmetros saíram do catálogo de ferramentas. **Falta a tela:** o cartão do operador e o texto do aviso precisam mostrar o rótulo.

### C2. Impacto do clima na rede

O contexto deixa de ser só consulta e passa a gerar trabalho para o agente de triagem.

1. Lê as estações do Alerta Rio e fica com as de chuva **moderada ou mais forte**.
2. Para cada uma, lista as linhas de ônibus e BRT com pontos a até 1,5 km (`linhas_na_area`).
3. Classifica a gravidade: **atenção** (moderada) ou **crítica** (forte ou muito forte).
4. Devolve a zona de risco com as linhas afetadas e as recomendações (monitorar desvios e buracos, aviso preventivo, reforço de frota, integração com BRT).

Como entra no pipeline:
- **Não é um dos cinco tipos de evento** do desafio, então não vai para `eventos.csv`. O alerta preventivo ("chuva forte na região, estas linhas podem atrasar") segue a regra de autonomia como qualquer outro. A recomendação de reforço de frota é envio: vai para o operador como caso crítico.
- **Pesa nos eventos das linhas da zona.** Um buraco ou atraso em linha dentro de uma zona crítica sobe de prioridade, e a causa provável entra na justificativa.
- **As recomendações são texto fixo de regra.** O agente de triagem decide quais valem para cada caso, com base no estado real das linhas. Sem isso, é "IA que só gera o texto da tela".
- **Só ao vivo**, pelo mesmo motivo do C1.

### 5a. Agente de triagem (Secretaria)

Dispara quando os detectores geram um candidato novo ou quando o C2 abre uma zona de risco. Usa um modelo de linguagem com chamada de ferramentas; o detector é feito de regras, o que atende ao "modelo diferente" pedido pela Prefeitura.

```
 candidato ─► agente lê a evidência ─► escolhe as ferramentas ─► decide ─► saída em JSON ─┬─► rotina: publica, atualiza ou encerra o alerta
                                          ▲          │                                     ├─► crítico, ou o modo manda subir: cartão para o operador
                                          └──────────┘ repete até ter o suficiente          └─► não avisa (fica para revisão)
                                                       (máx. 6 chamadas)
```

| Ferramenta | Para quê | Situação |
|---|---|---|
| `evidencia_do_evento` | Passagens e registros que geraram o candidato | Pronta (`/rt/linha/{servico}/eventos`) |
| `estado_da_linha` | Frota ativa, intervalos, lentidão, **qualidade do dado** | Pronta (`/rt/linha/{servico}`) |
| `proximo_onibus` | Previsão da etapa 4a, que entra no texto do aviso | Pronta (`/rt/ponto/{stop_id}`) |
| `vizinhanca` | Outras linhas no mesmo trecho, para corroborar desvio ou lentidão | A fazer |
| `contexto_externo` | Chuva, alagamento, tiroteio ou boletim perto do trecho (etapa C1) | Pronta (`/rt/linha/{servico}/contexto`) |
| `impacto_clima` | Zonas de chuva e as linhas afetadas (etapa C2) | Pronta (`/rt/cco/impacto-clima`) |
| `linhas_alternativas` | Linhas do mesmo corredor, para sugerir no texto do aviso | Pronta (`/rt/linha/{servico}/alternativas`) |
| `casos_parecidos` | Decisões e envios anteriores para o mesmo tipo, corredor, horário e contexto, com o tempo até normalizar | A fazer |
| `feedback_passageiros` | Quantos "não passou" e quantos vigiam o ponto | A fazer |

Saída fixa (vira uma linha de `decisoes.csv`):

```json
{ "id_evento": "ev-3fa2c1d0", "avaliado_em": "...", "modelo_triagem": "...",
  "confianca_triagem": 0.86, "recomendacao": "avisar",
  "texto_sugerido": "Linha 371 para Praça Seca com intervalo acima do normal. Próximo ônibus em cerca de 18 min.",
  "justificativa": "Intervalo de 31 min contra mediana de 9. Qualidade do dado boa. Chuva forte na estação Madureira.",
  "agrupa": ["ev-91b0aa12"], "prioridade": 0.74, "ferramentas_usadas": ["estado_da_linha", "contexto_externo"],
  "nivel_comunicacao": "ativo",
  "classe": "rotina", "modo": "supervisionado", "destino": "publicado",
  "motivo_destino": "confiança 0,86 e 9 de 11 veículos com traçado",
  "solucao_proposta": null, "casos_parecidos": [] }
```

Decisões que o agente toma:
- **Avisar ou não.** Comboio sem buraco atrás não muda a espera do passageiro: não avisa.
- **É falta de dado?** Se poucos veículos da linha têm traçado, rebaixa a confiança e diz isso.
- **Agrupar.** Eventos da mesma linha e trecho em 10 min viram um cartão.
- **Prioridade** = confiança × gravidade × passageiros afetados (contagem de quem vigia o ponto).
- **Rotina ou crítico.** Crítico é o que precisa de envio ou envolve risco a pessoas. Sempre vai ao operador.
- **Publicar sozinho ou chamar o humano**, na rotina. Segue o modo do tipo de evento e a regra de autonomia, e registra o motivo em `motivo_destino`. Na dúvida, sobe.
- **Nível de comunicação.** Genérico (painel e feed) ou ativo (o agente do passageiro avisa quem tem a linha ou o ponto na rotina).
- **Ciclo do alerta.** Atualiza o texto quando a previsão muda e encerra quando o intervalo ou o ritmo volta ao normal, sem esperar ninguém.
- **Solução do caso crítico.** Consulta os casos parecidos e preenche `solucao_proposta` com o tipo de envio, o local e o alerta redigido. Sem histórico, usa a tabela de soluções padrão. Nunca aciona nada: quem decide é o operador.
- **Reduzir a própria autonomia.** Em dia atípico ou com dado ruim, desce um modo e registra por quê.

Proteções: se o modelo demorar mais de 8 s ou devolver JSON inválido, **nada é publicado**: o cartão sobe para o operador com o texto padrão da regra e a marca "sem triagem". Cada chamada de ferramenta fica registrada (qual, com que entrada, o que voltou) e aparece na tela do operador.

### 6. Operador

O que aparece na tela depende do modo de cada tipo de evento:

1. **Casos críticos** (sempre). Cartão com a situação, a solução proposta e os casos parecidos. O operador escolhe enviar, não enviar ou outra ação, e a decisão vai para `acoes.csv`. O sistema registra; não despacha.
2. **Alertas que subiram.** Todos, no modo assistido; nos outros, só o que não passou na regra de autonomia, com o motivo. O operador aceita, rejeita ou ajusta o texto em 1 clique.
3. **Alertas publicados, para revisar.** Todos, no modo supervisionado; uma amostra de 1 em cada 5, no autônomo. O operador mantém, corrige ou retira. Retirado: o alerta some para todos e quem recebeu é avisado.
4. **Painel de modos.** O modo de cada tipo de evento, a concordância e a taxa de retirada que o sustentam, e as propostas de subir de modo aguardando confirmação.

Toda decisão das listas 2 e 3 vira uma linha de `decisoes.csv` (`decisao_humana, operador, decidido_em, texto_final`): aceitou ou manteve = `aceitou`, ajustou ou corrigiu = `ajustou`, rejeitou ou retirou = `rejeitou`. Alerta sem decisão humana não entra no arquivo. As decisões alimentam os casos parecidos e dois indicadores:
- **concordância** = decisões sem mudança ÷ decisões tomadas;
- **taxa de retirada** = alertas publicados pelo agente e retirados ÷ alertas publicados e revisados.

### 5b. Agente do passageiro

Dispara a cada minuto do relógio, para cada rotina ativa, e na hora quando um alerta publicado toca a linha ou o ponto da rotina. A rotina fica no aparelho; o servidor recebe só o necessário para a consulta.

| Ferramenta | Para quê | Situação |
|---|---|---|
| `pontos_proximos` | Pontos a até 500 m da origem | Pronta (`/rt/pontos-proximos`) |
| `previsao` | Próximos ônibus no ponto, com faixa | Pronta (`/rt/ponto/{stop_id}`) |
| `avisos_da_linha` | **Só alertas publicados** que afetam a linha ou o ponto, com o selo (automático ou confirmado pelo operador) | A fazer |
| `alternativas` | Outra linha que leva ao mesmo destino, com embarque e desembarque | Pronta (`/rt/linha/{servico}/alternativas`). Com o destino informado, só devolve linha que passa pelo embarque antes do desembarque no mesmo traçado. Sem destino, a resposta vem com `confere_destino: false` e o agente não deve prometer a alternativa |
| `registrar_feedback` | Grava "peguei, perdi, não passou, lotado", sem identificação | A fazer |

Saída fixa: `{ "avisar": true, "hora_de_sair": "...", "texto": "...", "chance_de_pegar": 0.8, "alternativa": {...}, "motivo": "..." }`

Decisões que o agente toma:
- **Calar.** Se nada mudou a decisão do usuário desde o último aviso, não avisa.
- **Hora de sair** = chegada prevista (P10, para não perder o ônibus) − caminhada − folga.
- **Alternativa** quando há alerta publicado ou a espera passa do limite da rotina.
- **Correção.** Se o operador retira um alerta que o passageiro já recebeu, avisa que ele foi retirado.
- **Sem GPS recente:** mostra o intervalo planejado e diz que é o planejado.

As mesmas proteções do 5a valem aqui: saída em JSON, limite de tempo e registro das ferramentas chamadas.

### 7. Saídas e API

Um serviço FastAPI. As rotas `/rt/*` já existem; as demais entram no mesmo serviço.

| Método | Rota | Quem usa | Situação |
|---|---|---|---|
| GET | `/relogio` (e `POST` para avançar no replay) | Todos | A fazer |
| GET | `/rt/linha/{servico}`, `/rt/linha/{servico}/eventos`, `/rt/linha/{servico}/contexto` | Agente de triagem, tela do operador | Pronto |
| GET | `/rt/cco/impacto-clima` | Laço principal (C2), agente de triagem, tela do operador | Pronto |
| GET | `/rt/linha/{servico}/alternativas` | Os dois agentes | Pronto |
| GET | `/rt/ponto/{stop_id}`, `/rt/pontos-proximos`, `/rt/veiculo/{id}` | Agente do passageiro, tela do passageiro | Pronto |
| GET | `/fila` (casos críticos, alertas que subiram e alertas publicados para revisar) | Tela do operador | A fazer |
| POST | `/decisao` (aceitar, rejeitar, ajustar, manter, retirar, decidir envio) | Tela do operador | A fazer |
| GET | `/avisos?linha=&stop_id=` (alertas publicados, com `selo` e `simulado`) | As duas telas e o agente do passageiro | A fazer |
| POST | `/agente/passageiro` | Tela do passageiro | A fazer |
| POST | `/feedback`, `/demanda` | Tela do passageiro | A fazer |
| GET | `/indicadores` (tempo da detecção ao alerta, concordância, taxa de retirada, % dentro de 2 min) | As duas telas e o pitch | A fazer |
| GET, POST | `/modos` (modo por tipo de evento, proposta de subida, confirmação do operador) | Tela do operador, agente de triagem | A fazer |
| GET | `/gtfs-rt` (bônus) | Aplicativos de terceiros | Roteiro |

Arquivos de entrega, gerados pelo mesmo código: `previsoes-caso-adicional.csv`, `previsoes-caso-principal.csv` (prontos com o v1 em `entregas/`), `eventos.csv` e `decisoes.csv` (a fazer). O `acoes.csv` é registro nosso e não faz parte da entrega.

As rotas novas precisam entrar em `docs/CONTRACTS.md` quando o time fechar o contrato.

## Atravessam todas as etapas

- **Armazenamento.** Estado da rede em memória. Eventos, triagens, alertas, decisões, ações, feedback e registro de ferramentas em um banco simples (SQLite no próprio serviço). Os CSVs de entrega são exportados desse banco.
- **Avaliador.** Monta pedidos a partir do histórico e mede a nota antes de tocar no caso principal (`avalia_v1.py`).
- **Rastreabilidade.** Cada alerta publicado tem o caminho completo: registros de GPS → evento → ferramentas chamadas → recomendação → modo, destino e motivo → decisão ou revisão do operador.
- **Segredos.** Chave do modelo de linguagem e credenciais da Fogo Cruzado só em `.env`.

## Decisões de desenho

- **Um back-end, dois agentes, duas telas.** O núcleo de dados é comum. Os agentes diferem em objetivo, ferramentas e permissão.
- **Uma previsão só.** A API, os agentes e os CSVs usam o mesmo perfil por trecho, e a diferença entre eles foi medida.
- **Localizar antes de prever.** A ligação confiável com o planejado é o `shape_id`.
- **Detector por regras, triagem por modelo de linguagem.** Atende ao "modelo diferente" e deixa cada alerta auditável.
- **Os agentes nunca leem GPS bruto.** O código calcula e o agente consulta.
- **Contexto externo entra nos agentes, só ao vivo.** Nunca cruzar por data nos casos de entrega. Ele pode disparar um cartão preventivo (C2), mas não altera a previsão.
- **Simulação sempre rotulada e fora do alcance do agente.**
- **A rotina é do agente; o caso crítico é do operador.** O agente publica, atualiza e encerra os alertas dentro do modo em vigor. O operador decide os envios e os riscos a pessoas, sempre com a solução já proposta.
- **Autonomia é conquistada, por tipo de evento.** Começa em assistido, sobe com 85% de concordância e confirmação humana, e desce sozinha quando o dia ou o dado pioram. O agente nunca aumenta a própria autonomia.
- **A entrega do desafio roda em assistido ou supervisionado**, para o `decisoes.csv` mostrar uma pessoa decidindo.
- **Um relógio.** Ao vivo ou simulado, todos usam a mesma hora.

## Recorte

O que entra até as 17h30, em que ordem, o que se corta primeiro e o caminho até a plataforma completa estão em [PLANO.md](PLANO.md).

## Pendências

Resolvidas na branch `frente/tempo-real-pendencias` (2 commits sobre a `frente/tempo-real`), já na `main`, com os testes do módulo passando:

| Pendência | O que foi feito |
|---|---|
| Contexto devolvia a chuva de hoje em replay | `/contexto` e `/cco/impacto-clima` recebem `fonte` e respondem `disponivel: false` em replay |
| O agente podia ligar a simulação de chuva | `simular_*` saiu do catálogo de ferramentas. A resposta traz `simulado` e `rotulo` |
| Agente do passageiro com acesso a tudo | Catálogo com permissão por agente (`?agente=triagem` ou `passageiro`) |
| Alternativas sem conferir destino e sentido | Parâmetros de destino na rota. Conferido contra busca exaustiva em 44 pares de pontos de 6 linhas (43 iguais; 1 diferença na borda do raio) |
| Fogo Cruzado a fazer | Conector com login, renovação de token, cache e resposta segura sem credenciais |
| Duas previsões diferentes | Medidas nos mesmos pedidos. Ajuste de ritmo desligado na API |

Abertas:

| Pendência | Quem |
|---|---|
| Pôr `FOGO_CRUZADO_EMAIL` e `FOGO_CRUZADO_PASSWORD` no `.env` e validar com uma chamada real (inclusive o fuso do campo `date`) | Nickolas |
| Revisar as correções da `frente/tempo-real-pendencias`, que já estão na `main` (merge às 12h35) | Nickolas |
| Mostrar o rótulo "SIMULADO" no cartão do operador e no alerta | Matheus + Ian |
| Calibrar os limiares de autonomia e de troca de modo (todos são valores iniciais) | Matheus |
| Validar a tabela de soluções padrão dos casos críticos com quem opera | time |
| Trocar o selo "confirmado pelo CCO" do plano do passageiro pelos dois selos (automático e confirmado) | Ian |
| Ligar o impacto do clima (C2) ao laço por minuto e à fila | Matheus |
| `api.dados.rio` continua respondendo 503 (conferido de novo às 11h56). Vale a reserva | Nickolas |
| Fechar as rotas novas em `docs/CONTRACTS.md` | Matheus + Ian |
| Registrar stack e deploy em `docs/DECISIONS.md` | time |
