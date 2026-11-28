# Pipeline único — dados e back-end

> Escrito às 11h42 de 28/11 e atualizado às 12h08: alertas publicados sem depender do operador (seção "Quem decide o quê"); inclui o commit `cd3d235` da `frente/tempo-real` e as correções da branch `frente/tempo-real-pendencias`. Junta o pipeline do `docs/PRD.md` (Secretaria), o do passageiro (`ian/produto`), a modelagem (`modelagem/`) e o módulo de tempo real (`monitor_rt/`, na branch `frente/tempo-real`).
> A numeração das etapas 1 a 7 é a mesma do PRD. Entraram a etapa 0 (ingestão), a C (contexto externo), a T (treino) e a divisão da etapa 5 em dois agentes.

## Um back-end só: avaliação

**Sim, um back-end único.** Os dois usuários consomem o mesmo estado da rede. O que muda entre eles é o agente (objetivo, ferramentas e permissões) e a tela.

| Camada | Secretaria (operador do centro de controle) | Passageiro |
|---|---|---|
| Dados, estado, previsão, detectores, contexto | **compartilhado** | **compartilhado** |
| Agente | Triagem: avalia cada evento candidato, publica o alerta ou chama o operador | Rotina: vigia o trajeto salvo e decide avisar, calar ou sugerir alternativa |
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

O operador deixa de aprovar cada alerta. O agente de triagem publica os alertas simples sozinho, para a Secretaria e para o passageiro, e o operador fica com as decisões que exigem uma pessoa.

| Trilho | O que entra | Quem decide | Quando aparece | Registro |
|---|---|---|---|---|
| 1. Alerta automático | Evento dos cinco tipos com confiança alta e dado bom | Agente de triagem | No mesmo minuto da detecção, com o selo "alerta automático" | O operador revisa depois: mantém, corrige ou retira (`decisoes.csv`) |
| 2. Alerta que sobe antes | Confiança baixa, linha com pouco traçado, qualquer contexto de segurança, chuva simulada, ferramenta indisponível | Operador | Só depois da decisão, com o selo "confirmado pelo operador" | `decisoes.csv` |
| 3. Decisão de ação | Todo envio: agente de trânsito, bombeiro, reboque, reforço de frota | Operador, sempre | O agente monta o cartão com evidência e recomendação | `acoes.csv` (nosso, fora do formato de entrega) |

Regra de autonomia do trilho 1 (valores iniciais, a calibrar com a taxa de retirada):
- confiança da triagem ≥ 0,80;
- pelo menos metade dos veículos da linha com traçado (senão um "buraco" pode ser só falta de dado);
- nenhuma ocorrência de segurança no contexto e nada marcado como simulado;
- todas as ferramentas consultadas responderam.

Por que assim:
- **Prazo.** A meta é alerta em até 2 min. Com o operador como porteiro, o tempo dele entra nessa conta.
- **Fluxo agêntico.** O júri pede que o agente faça de ponta a ponta e saiba quando chamar o humano. O trilho 2 é a lista de quando ele chama.
- **A entrega continua de pé.** O nível 3 do desafio exige a decisão humana registrada e mede a concordância. A revisão posterior preenche `decisoes.csv` do mesmo jeito: manteve = `aceitou`, corrigiu = `ajustou`, retirou = `rejeitou`. Alerta ainda não revisado não entra no arquivo.
- **Envio está fora dos dados do desafio.** Não há fonte de acidentes nem como despachar de verdade. O trilho 3 entrega o cartão de ação recomendada e a decisão registrada, e é apresentado assim.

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
                                  │               │                 │ dúvida, segurança, envios
                                  │               │ alerta          ▼
                                  │               │ automático   6 OPERADOR: decide envios e o que subiu,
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
| 5a. Agente de triagem | Avalia cada candidato com ferramentas, agrupa eventos do mesmo corredor e escolhe o trilho | Alerta publicado, cartão para o operador ou nada | 85% de concordância com o operador | **A fazer** (catálogo com 7 ferramentas já existe) |
| 6. Operador | Decide os envios e os alertas que subiram; revisa os alertas publicados | Decisões registradas (`decisoes.csv`, `acoes.csv`) | | **A fazer** |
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
- **Segurança é dado sensível.** Um evento com ocorrência da Fogo Cruzado no contexto nunca vira alerta automático: sobe para o operador (trilho 2) e pode gerar um cartão de ação (trilho 3).
- **Fogo Cruzado sem credenciais ou fora do ar:** o bloco `fogo_cruzado` vem com `disponivel: false` e o motivo, e o resto da resposta segue normal. Não usar ocorrência inventada como se fosse real (desclassifica).
- **Chuva simulada só com rótulo.** As rotas de contexto aceitam `simular_estacao` e `simular_mm_15min`, para demonstrar em dia de sol, e devolvem `simulado: true` e `rotulo: "SIMULADO: ..."`. Em replay, só a estação simulada aparece. Quem liga a simulação é a pessoa que conduz a demo, nunca o agente: os dois parâmetros saíram do catálogo de ferramentas. **Falta a tela:** o cartão do operador e o texto do aviso precisam mostrar o rótulo.

### C2. Impacto do clima na rede

O contexto deixa de ser só consulta e passa a gerar trabalho para o agente de triagem.

1. Lê as estações do Alerta Rio e fica com as de chuva **moderada ou mais forte**.
2. Para cada uma, lista as linhas de ônibus e BRT com pontos a até 1,5 km (`linhas_na_area`).
3. Classifica a gravidade: **atenção** (moderada) ou **crítica** (forte ou muito forte).
4. Devolve a zona de risco com as linhas afetadas e as recomendações (monitorar desvios e buracos, aviso preventivo, reforço de frota, integração com BRT).

Como entra no pipeline:
- **Não é um dos cinco tipos de evento** do desafio, então não vai para `eventos.csv`. O alerta preventivo ("chuva forte na região, estas linhas podem atrasar") segue a regra de autonomia como qualquer outro. A recomendação de reforço de frota é envio: vai para o operador (trilho 3).
- **Pesa nos eventos das linhas da zona.** Um buraco ou atraso em linha dentro de uma zona crítica sobe de prioridade, e a causa provável entra na justificativa.
- **As recomendações são texto fixo de regra.** O agente de triagem decide quais valem para cada caso, com base no estado real das linhas. Sem isso, é "IA que só gera o texto da tela".
- **Só ao vivo**, pelo mesmo motivo do C1.

### 5a. Agente de triagem (Secretaria)

Dispara quando os detectores geram um candidato novo ou quando o C2 abre uma zona de risco. Usa um modelo de linguagem com chamada de ferramentas; o detector é feito de regras, o que atende ao "modelo diferente" pedido pela Prefeitura.

```
 candidato ─► agente lê a evidência ─► escolhe as ferramentas ─► decide ─► saída em JSON ─┬─► publica o alerta (trilho 1)
                                          ▲          │                                     ├─► sobe para o operador (trilhos 2 e 3)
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
| `decisoes_parecidas` | O que o operador aceitou ou rejeitou para o mesmo tipo e linha | A fazer |
| `feedback_passageiros` | Quantos "não passou" e quantos vigiam o ponto | A fazer |

Saída fixa (vira uma linha de `decisoes.csv`):

```json
{ "id_evento": "ev-3fa2c1d0", "avaliado_em": "...", "modelo_triagem": "...",
  "confianca_triagem": 0.86, "recomendacao": "avisar",
  "texto_sugerido": "Linha 371 para Praça Seca com intervalo acima do normal. Próximo ônibus em cerca de 18 min.",
  "justificativa": "Intervalo de 31 min contra mediana de 9. Qualidade do dado boa. Chuva forte na estação Madureira.",
  "agrupa": ["ev-91b0aa12"], "prioridade": 0.74, "ferramentas_usadas": ["estado_da_linha", "contexto_externo"],
  "trilho": "automatico", "motivo_trilho": "confiança 0,86 e 9 de 11 veículos com traçado",
  "acao_recomendada": null }
```

Decisões que o agente toma:
- **Avisar ou não.** Comboio sem buraco atrás não muda a espera do passageiro: não avisa.
- **É falta de dado?** Se poucos veículos da linha têm traçado, rebaixa a confiança e diz isso.
- **Agrupar.** Eventos da mesma linha e trecho em 10 min viram um cartão.
- **Prioridade** = confiança × gravidade × passageiros afetados (contagem de quem vigia o ponto).
- **Publicar sozinho ou chamar o humano.** Aplica a regra de autonomia da seção "Quem decide o quê" e registra o motivo em `motivo_trilho`. Na dúvida, sobe.
- **Recomendar ação.** Quando a evidência aponta um incidente (veículo parado há muito tempo no meio do trajeto, lentidão em todo o sentido, ocorrência do COR ou da Fogo Cruzado perto do traçado, zona crítica de chuva), preenche `acao_recomendada` com o tipo de envio e o local. Nunca aciona nada: quem decide é o operador.

Proteções: se o modelo demorar mais de 8 s ou devolver JSON inválido, **nada é publicado**: o cartão sobe para o operador com o texto padrão da regra e a marca "sem triagem". Cada chamada de ferramenta fica registrada (qual, com que entrada, o que voltou) e aparece na tela do operador.

### 6. Operador

Três listas na mesma tela:

1. **Decisões de ação.** Cartões com evidência e o envio recomendado (agente de trânsito, bombeiro, reboque, reforço de frota). O operador aprova, troca o tipo de envio ou descarta, e a decisão vai para `acoes.csv`. O sistema registra a decisão; não despacha.
2. **Alertas que subiram.** O que o agente não quis publicar sozinho, com o motivo. O operador aceita, rejeita ou ajusta o texto em 1 clique. Aceitou ou ajustou: o alerta é publicado com o selo "confirmado pelo operador".
3. **Alertas publicados, para revisar.** O que o agente publicou sozinho. O operador mantém, corrige o texto ou retira. Retirado: o alerta some para todos e quem recebeu é avisado.

Toda decisão das listas 2 e 3 vira uma linha de `decisoes.csv` (`decisao_humana, operador, decidido_em, texto_final`), volta ao agente como exemplo (ferramenta `decisoes_parecidas`) e alimenta dois indicadores:
- **concordância** = decisões sem mudança (aceitou ou manteve) ÷ decisões tomadas;
- **taxa de retirada** = alertas automáticos retirados ÷ alertas automáticos revisados. É o freio da autonomia: se subir, o limiar de confiança sobe junto.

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
| GET | `/fila` (ações, alertas que subiram e alertas publicados para revisar) | Tela do operador | A fazer |
| POST | `/decisao` (aceitar, rejeitar, ajustar, manter, retirar, decidir envio) | Tela do operador | A fazer |
| GET | `/avisos?linha=&stop_id=` (alertas publicados, com `selo` e `simulado`) | As duas telas e o agente do passageiro | A fazer |
| POST | `/agente/passageiro` | Tela do passageiro | A fazer |
| POST | `/feedback`, `/demanda` | Tela do passageiro | A fazer |
| GET | `/indicadores` (tempo da detecção ao alerta, concordância, taxa de retirada, % dentro de 2 min) | As duas telas e o pitch | A fazer |
| GET | `/gtfs-rt` (bônus) | Aplicativos de terceiros | Roteiro |

Arquivos de entrega, gerados pelo mesmo código: `previsoes-caso-adicional.csv`, `previsoes-caso-principal.csv` (prontos com o v1 em `entregas/`), `eventos.csv` e `decisoes.csv` (a fazer). O `acoes.csv` é registro nosso e não faz parte da entrega.

As rotas novas precisam entrar em `docs/CONTRACTS.md` quando o time fechar o contrato.

## Atravessam todas as etapas

- **Armazenamento.** Estado da rede em memória. Eventos, triagens, alertas, decisões, ações, feedback e registro de ferramentas em um banco simples (SQLite no próprio serviço). Os CSVs de entrega são exportados desse banco.
- **Avaliador.** Monta pedidos a partir do histórico e mede a nota antes de tocar no caso principal (`avalia_v1.py`).
- **Rastreabilidade.** Cada alerta publicado tem o caminho completo: registros de GPS → evento → ferramentas chamadas → recomendação → trilho e motivo → revisão do operador.
- **Segredos.** Chave do modelo de linguagem e credenciais da Fogo Cruzado só em `.env`.

## Decisões de desenho

- **Um back-end, dois agentes, duas telas.** O núcleo de dados é comum. Os agentes diferem em objetivo, ferramentas e permissão.
- **Uma previsão só.** A API, os agentes e os CSVs usam o mesmo perfil por trecho, e a diferença entre eles foi medida.
- **Localizar antes de prever.** A ligação confiável com o planejado é o `shape_id`.
- **Detector por regras, triagem por modelo de linguagem.** Atende ao "modelo diferente" e deixa cada alerta auditável.
- **Os agentes nunca leem GPS bruto.** O código calcula e o agente consulta.
- **Contexto externo entra nos agentes, só ao vivo.** Nunca cruzar por data nos casos de entrega. Ele pode disparar um cartão preventivo (C2), mas não altera a previsão.
- **Simulação sempre rotulada e fora do alcance do agente.**
- **Alerta não depende do operador; envio depende.** O agente publica sozinho os alertas simples, para a Secretaria e para o passageiro. O operador decide os envios, os casos que o agente fez subir e revisa o que foi publicado. Segurança e simulação nunca são automáticas.
- **Um relógio.** Ao vivo ou simulado, todos usam a mesma hora.

## Recorte

**Até as 17h30, nesta ordem:**
1. Merge de `frente/tempo-real-pendencias` e `frente/tempo-real` em `main` e deploy do serviço (link público).
2. Credenciais da Fogo Cruzado no `.env` e uma chamada real para validar.
3. Relógio + laço por minuto + gravação de `eventos.csv`.
4. Agente de triagem com as ferramentas prontas + regra de autonomia + alertas publicados (`/avisos`).
5. Tela do operador: alertas que subiram e revisão dos publicados em 1 clique + `decisoes.csv`.
6. Agente do passageiro (avisar, calar, hora de sair) lendo os alertas publicados.
7. Cartões de ação recomendada (trilho 3) + `acoes.csv`.
8. Impacto do clima (C2) ligado ao laço: alerta preventivo e peso na prioridade.
9. Feedback do passageiro como evidência para o agente de triagem.

**Roteiro:** clima e segurança como variáveis da previsão (exige histórico com datas reais, do BigQuery da Prefeitura), feed GTFS-realtime completo, re-treino noturno com as chegadas do dia, calibração dos limiares com as decisões do operador, outros dias da semana.

## Pendências

Resolvidas na branch `frente/tempo-real-pendencias` (2 commits sobre a `frente/tempo-real`, testes do módulo passando):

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
| Revisar e fazer o merge da `frente/tempo-real-pendencias` | Nickolas |
| Mostrar o rótulo "SIMULADO" no cartão do operador e no alerta | Matheus + Ian |
| Calibrar a regra de autonomia (confiança ≥ 0,80 e metade da frota com traçado são valores iniciais) | Matheus |
| Trocar o selo "confirmado pelo CCO" do plano do passageiro pelos dois selos (automático e confirmado) | Ian |
| Ligar o impacto do clima (C2) ao laço por minuto e à fila | Matheus |
| `api.dados.rio` continua respondendo 503 (conferido de novo às 11h56). Vale a reserva | Nickolas |
| Fechar as rotas novas em `docs/CONTRACTS.md` | Matheus + Ian |
| Registrar stack e deploy em `docs/DECISIONS.md` | time |
