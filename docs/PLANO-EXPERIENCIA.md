# Plano de execução — experiência dos 2 usuários (Secretaria + Passageiro)
> Base: pipeline da Secretaria (PRD.md, etapas 1–7, dono Matheus) + pipeline B2C (BRAINSTORM-B2C-PASSAGEIRO.md, dono Ian).
> Escrito às 11h15. Entrega 17h30. Três eixos: **ganho de tempo**, **confiabilidade**, **atuação dos agentes**.

---

## 0. A ideia que une os dois lados (é isso que o júri precisa ver)
Hoje os dois pipelines terminam em pontos diferentes: o da Secretaria termina no **aviso aprovado**; o do passageiro começa na **previsão**. O ganho real vem de fechar o ciclo:

```
GPS → detector → AGENTE DE TRIAGEM → OPERADOR (CCO) → aviso aprovado
                     ▲                                     │
                     │ evidência + demanda                 ▼
        feedback "não passou" ◄── AGENTE DO PASSAGEIRO ◄── só para quem é afetado
```

- O passageiro vira **sensor** (feedback) e **medida de impacto** (quantos vigiam o ponto).
- O operador decide **mais rápido** porque já recebe prioridade e texto prontos.
- O passageiro recebe **menos e melhores** avisos, porque só chega o que o CCO aprovou e o que afeta a rotina dele.

São **dois agentes em produção** (triagem e passageiro) conversando por dados: isso pontua em Fluxo agêntico (20) e Impacto (30).

---

## 1. Usuário Secretaria (operador do CCO) — dono: Matheus

| Eixo | Melhoria | Como fazer (simples) | Prioridade |
|---|---|---|---|
| Tempo | **Fila ordenada por impacto**, não por horário | nota = confiança × gravidade × passageiros vigiando o trecho | MVP |
| Tempo | **Decisão em 1 clique**: Aceitar / Rejeitar / Ajustar com texto do aviso já escrito pelo agente | agente devolve `texto_publico` pronto; botão "Ajustar" só edita | MVP |
| Tempo | **Agrupar eventos do mesmo corredor** em um cartão só | agente agrupa por linha + trecho + janela de 10 min | MVP |
| Tempo | Cronômetro por cartão (meta ≤ 2 min do alerta à decisão) | mostrar "há 1m40s" em cada cartão | Desejável |
| Confiança | **Painel de evidência** no cartão: passagens, intervalo normal vs atual, qualidade do dado da linha | reaproveita as ferramentas do agente (já previstas no PRD) | MVP |
| Confiança | Selo "**pode ser falta de dado**" quando a linha tem pouco traçado | ferramenta "qualidade do dado" | MVP |
| Confiança | Registro de toda decisão (`decisoes.csv`) com quem, quando e por quê | já previsto; mostrar histórico na tela | MVP |
| Agente | **Justificativa curta** ("por que eu recomendo") + confiança em % | saída JSON fixa do agente | MVP |
| Agente | **Aprende com o operador**: decisões parecidas entram como exemplos no prompt | ferramenta "decisões parecidas" | MVP |
| Agente | Indicador ao vivo "**concordância agente × operador**" (meta 85%) | conta aceitos sem ajuste / total | MVP (vale pitch) |
| Agente | Modo assistido: casos repetidos com confiança > 95% já vêm pré-aprovados, operador só confirma | só se sobrar tempo; nunca publica sozinho | Desejável |

---

## 2. Usuário Passageiro (B2C) — dono: Ian

| Eixo | Melhoria | Como fazer (simples) | Prioridade |
|---|---|---|---|
| Tempo | **"Saia em X min"** em vez de "o ônibus chega às 10h32" | hora de sair = chegada prevista − caminhada − folga | MVP |
| Tempo | **Zero toque**: o agente vigia a rotina salva e avisa sozinho | rotina no aparelho (localStorage) + relógio simulado | MVP |
| Tempo | **Alternativa pronta** quando há problema (outra linha / outro ponto) | ferramenta `alternativas` | MVP |
| Confiança | **Faixa e chance**, nunca hora seca: "10h32 ± 2 min · 80% de chance de pegar" | usa o erro medido do Igor (77% em 2 min) | MVP |
| Confiança | Selo "**confirmado pelo CCO**" nos avisos | só mostra aviso com status aprovado | MVP |
| Confiança | **Plano B quando falta dado**: mostra frequência planejada (GTFS) e diz isso claramente | estado "sem GPS recente" | MVP |
| Confiança | Privacidade visível: "sua rotina fica no seu celular" | texto na tela + nada pessoal no servidor | MVP (vale pitch) |
| Agente | **Decide calar**: não avisa quando está tudo normal | regra no agente: só avisa se mudou a decisão do usuário | MVP |
| Agente | **Feedback de 1 toque**: peguei / perdi / não passou / lotado | `POST /feedback` sem identificação | MVP |
| Agente | Rotina inferida ("quer que eu vigie este trajeto?") | persona de exemplo rotulada | Desejável |

---

## 3. Ponte entre os dois (o que ninguém mais vai ter)
| Do passageiro para a Secretaria | Da Secretaria para o passageiro |
|---|---|
| "Não passou" vira **evidência extra** no cartão do operador (aumenta confiança, não confirma sozinho) | Aviso aprovado chega **só a quem tem aquela linha/ponto na rotina**, em segundos |
| **Contagem anônima** de quem vigia cada ponto → entra na prioridade da fila | Previsão da etapa 4a entra no texto do aviso ("próximo 371 em 18 min") |

---

## 4. Contrato comum (fechar com Matheus até 12h — ele é dono de `api/`)
```json
// aviso (Secretaria → Passageiro)
{ "id": "av-001", "tipo": "buraco_intervalo", "linha": "371", "stop_ids": ["..."],
  "status": "aprovado", "texto_publico": "...", "confianca": 0.86,
  "aprovado_em": "2026-11-21T10:24:00", "proximo_onibus_min": 18 }

// feedback (Passageiro → Secretaria)
{ "linha": "371", "stop_id": "...", "tipo": "nao_passou", "enviado_em": "..." }

// demanda (Passageiro → Secretaria, só contagem)
{ "stop_id": "...", "linha": "371", "janela": "10:00-10:30", "vigiando": 12 }
```
Rotas: `GET /avisos?linha=&stop_id=` · `POST /feedback` · `POST /demanda` · `GET /fila` (operador) · `POST /decisao`.
**Regra:** os dois lados usam o mesmo **relógio simulado** (sáb 10h–11h10) vindo de um só lugar (`GET /relogio`).

---

## 5. Confiabilidade técnica (evita travar na demo)
1. **Saída do agente sempre em JSON fixo**; se o modelo falhar ou demorar mais de 8 s → usa texto padrão da regra (o sistema não para).
2. **Mostrar o "raciocínio" do agente** (quais ferramentas chamou) num painel lateral → prova que é agente em produção, não mock.
3. **Deploy cedo** (link público até 13h) — rodar só em localhost desclassifica.
4. Cada frente trabalha com **mock no formato do contrato** até a API real ficar pronta.
5. Persona e rotina **fixas na janela simulada** para a demo nunca cair num horário sem dado.

---

## 6. Cronograma (a partir de agora)
| Hora | Matheus (Secretaria) | Ian (Passageiro) | Igor / Nicholas |
|---|---|---|---|
| 11h30–12h | Fecha contrato da seção 4 com Ian | Fecha contrato; mock de avisos | Igor: expõe `/previsao`; Nicholas: GTFS de pontos/linhas p/ `pontos_proximos` |
| 12h–13h | Fila + cartão com evidência | Tela "Saia em X min" + rotina salva | Deploy da base (link no ar) |
| **13h** | **Checkpoint 1: merge em main, link público** | | |
| 13h–14h30 | Agente de triagem com ferramentas + 1 clique | Agente do passageiro (avisa/cala/alternativa) | Igor: faixa de erro por distância |
| **14h30** | **Checkpoint 2: ponta a ponta (aprovou → chegou no celular)** | | |
| 14h30–15h30 | Feedback e demanda no cartão; indicador de concordância | Botões de feedback; selo CCO; plano B | Nicholas: README + roteiro do pitch |
| **15h30** | **Feature freeze** | | |
| 15h30–17h15 | Polimento, testes, vídeo/gif, README com link e exemplo | | |

---

## 7. Roteiro de demo (60 s, junta os dois usuários)
1. Ana (Praça Seca, 371, sáb 10h15) abre o app → "Saia em 4 min · 80% de chance".
2. Relógio avança → detector acha buraco de intervalo na 371 → **cartão do CCO** já com prioridade "12 passageiros afetados", evidência e texto pronto.
3. Operador aprova em 1 clique (cronômetro mostra 40 s).
4. Em segundos, Ana recebe aviso + alternativa (629 em 6 min).
5. Outro usuário toca "não passou" → confiança do próximo cartão sobe na tela do CCO.
6. Fecha com os números: concordância agente × operador, tempo de decisão, erro da previsão.

---

## 8. Se atrasar, cortar nesta ordem
1. Rotina inferida · 2. Modo assistido · 3. Cronômetro · 4. Demanda agregada (manter só feedback) · 5. Agrupamento por corredor.
**Nunca cortar:** link público, 1 clique com texto pronto, "Saia em X min", aviso aprovado chegando ao passageiro.

## 9. Métricas para mostrar na tela e no pitch
- Tempo médio do alerta à decisão do operador (meta ≤ 2 min)
- Concordância agente × operador (meta 85%)
- Tempo da aprovação até o aviso no celular (meta < 10 s)
- Previsão dentro de 2 min (hoje 77,1% no teste cego)
