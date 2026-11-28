# PRD — (nome do projeto)

> Preenchido depois da sessão "grill me" (máx. 30 min). Uma página só.

## Problema (1 frase)
Quem sofre, com o quê, no Rio, e por que hoje é ruim.

## Usuário principal
Persona concreta (ex.: "moradora da Maré que pega 2 ônibus").

## Momento "uau" do demo
O que o júri vê funcionando em 60 segundos.

## MVP — obrigatório até o pitch
- [ ] ...
- [ ] ...
- [ ] ...

## Desejável (só se sobrar tempo)
- ...

## Fora de escopo (explicitamente)
- ...

## Dados
Fonte (aberta/mock), formato, onde fica.

## Riscos e premissas
- ...

## Métrica de sucesso / impacto
Como medimos que resolve o problema.

## Pipeline (do GPS ao aviso aprovado)

> A proposta final, com as duas jornadas, as fontes externas, o treino, os agentes e os modos de autonomia, está em [PIPELINE.md](PIPELINE.md). O plano de desenvolvimento está em [PLANO.md](PLANO.md).

O código calcula o estado da rede, um agente avalia cada alerta com ferramentas e o operador do centro de controle decide. A mesma base alimenta a previsão que o passageiro vê no ponto.

```
 GTFS planejado        GPS por minuto          contexto (clima, segurança, obras)
       │                     │                              ┆
       │              1 SANEAMENTO                          ┆
       │                     │                              ┆
       └────────────► 2 LOCALIZAÇÃO                         ┆
                             │                              ┆
                      3 ESTADO DA REDE                      ┆
                       │            │                       ┆
               4a PREVISÃO ──► 4b DETECTORES (regras)       ┆
                 │     ┆            │ candidato + evidência ┆
                 │     └┄┄┄┄► 5 AGENTE DE TRIAGEM ◄┄┄┄┄┄┄┄┄┄┘
                 │                  │ recomendação + texto  ▲
                 │            6 OPERADOR (CCO) ─────────────┘ decisões registradas
                 │                  │ aviso aprovado
                 ▼                  ▼
        7 SAÍDAS: previsão no ponto · avisos · feed GTFS-realtime · indicadores
```

Linha cheia é fluxo contínuo; linha pontilhada é consulta sob demanda do agente.

| Etapa | Processo | Saída | Meta da Prefeitura | Situação |
|---|---|---|---|---|
| 1. Saneamento | Remove repetidos, corrige relógio com 3 h de diferença, descarta posição fora do município, aplica a regra de disponibilidade | Registros confiáveis, na ordem em que eram conhecidos | | |
| 2. Localização | Projeta cada registro no traçado, infere o traçado quando falta, separa voltas, marca quem está fora da rota | Veículo, traçado, metros percorridos, instante | | |
| 3. Estado da rede | Agrega por linha × trecho × horário (histórico) e pelos últimos veículos em cada trecho (agora) | Tempo típico, ritmo do momento, intervalos por ponto, frota ativa contra a planejada | | |
| 4a. Previsão | Tempo típico × ritmo do momento, mais correção do erro residual | Chegada com faixa de incerteza | Erro ≤ 2 min em 90% | v1 em `modelagem/` (só tempo típico): 77,1% no teste cego dos 5 exemplos |
| 4b. Detectores | Regras para atraso, viagem que não saiu, desvio, comboio e buraco | Candidato com evidência e confiança (`eventos.csv`) | Alerta em ≤ 2 min | |
| 5. Agente | Avalia cada candidato com ferramentas e agrupa eventos do mesmo corredor | Recomendação, confiança, texto, justificativa | 85% de concordância com o operador | |
| 6. Operador | Aceita, rejeita ou ajusta | Decisão registrada (`decisoes.csv`), que volta ao agente | | |

Atravessam todas as etapas: um relógio simulado (replay, com o horário visível na tela) e um avaliador que monta pedidos a partir do histórico e mede a nota antes de tocar no caso principal.

**Decisões de desenho**
- **Localizar antes de prever.** Só 16% dos `trip_id` existem no GTFS e 22% dos registros não têm traçado válido; a ligação confiável é o `shape_id`.
- **Contexto externo entra no agente, não na previsão.** O efeito de chuva ou bloqueio já aparece no GPS dos ônibus que acabaram de passar pelo trecho. O contexto serve para corroborar um alerta e explicar a causa no aviso. Nos casos principal e adicional as datas foram trocadas, então não há cruzamento por data (e tentar recuperá-las desclassifica).
- **Detector por regras, triagem por modelo de linguagem.** Atende ao "modelo diferente" pedido pela Prefeitura. As decisões do operador voltam como exemplos para o agente e para calibrar os limiares.
- **O agente nunca lê GPS bruto.** O código calcula e o agente consulta.

**Ferramentas do agente**
- Evidência do evento: as passagens e os registros que geraram o candidato.
- Histórico de intervalos: o que é normal para aquela linha e ponto.
- Qualidade do dado na linha: se poucos veículos têm traçado, um buraco pode ser falta de dado.
- Próximo ônibus: a previsão da etapa 4a, que entra no texto do aviso.
- Vizinhança: outros veículos e linhas no mesmo trecho, para corroborar um desvio.
- Contexto: chuva ou ocorrência perto do trecho.
- Decisões parecidas: o que o operador aceitou ou rejeitou antes.

**Recorte**
- Até as 17h30: etapas 1 a 6 em replay e uma tela mínima de previsão para o passageiro. Contexto externo, no máximo, como uma ferramenta do agente na demo ao vivo.
- Roteiro: clima e ocorrências como variável da previsão, feed GTFS-realtime completo, re-treino com as decisões do operador, relatório diário e indicadores de regularidade.

## Atualização de escopo — 28/11

Por solicitação do usuário, o app passa a usar banco Supabase e autenticação real por e-mail/senha. Cada conta começa como passageiro; acesso à operação exige promoção explícita no banco. Rotinas podem ser salvas na conta, com isolamento por usuário. Migrações e detalhes de integração em `infra/STACK.md`.
