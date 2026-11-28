# Brainstorm — Pipeline B2C (passageiro) · dono: Ian
> Só ideias, nada construído. Base: repo-base/docs (PRD, CONTRACTS, TASKS) + mobilidade/README.md do desafio.
> Matheus = pipeline da secretaria (detector + triagem + operador). Este doc = o lado do cidadão.

## 1. O que o desafio permite (e limita)
- Dor oficial: passageiro no ponto que não sabe quando o ônibus chega. O README cita que **um bot pode servir ao passageiro**.
- **Não existem dados de passageiros** nos arquivos. Rotina/localização só podem vir do próprio usuário, com consentimento (opt-in).
- Veículos anonimizados → o modelo do Igor aprende por **linha, trecho e horário**. A rotina do usuário **não melhora a nota do CSV**; ela melhora a **previsão pessoal** ("a que horas EU devo sair e se vou conseguir pegar").
- Demo roda no **horário simulado** (sábado, 10h–11h10). A rotina da demo precisa caber nessa janela.
- Fluxo agêntico vale 20 pts: o diferencial do B2C é um **agente que age sozinho pelo passageiro** (vigia, decide, avisa), não uma tela de consulta.

## 2. A ideia central: "Agente de Rotina"
Em vez de o usuário abrir o app e perguntar, ele cadastra (ou o app percebe) seus trajetos habituais. O agente vigia esses trajetos e **avisa só quando vale a pena**:
- "Saia em 4 min: o 371 chega no seu ponto às 10h32 (margem de ±2 min)."
- "Atenção: possível buraco de intervalo na 371. Próximo só em 18 min. Alternativa: 2 quadras até o ponto X, linha 629 em 6 min."
- Silêncio quando está tudo normal (evitar spam também é decisão do agente).

## 3. Pipeline em 7 etapas
| # | Etapa | Entrada | Saída | Depende de |
|---|---|---|---|---|
| 1 | Contexto do usuário (opt-in) | GPS do navegador + trajetos salvos (casa→trabalho, dia, hora) | origem, destino, janela de horário | — (fica no aparelho) |
| 2 | Resolução de trajeto | origem/destino | pontos próximos (raio ~500 m), linhas que ligam A→B, tempo de caminhada (~1,2 m/s) | GTFS: stops, shapes, frequencies |
| 3 | Previsão pessoal | linhas + ponto + hora | próximos ônibus e **"hora de sair"** = chegada prevista − caminhada − folga | /previsoes (Igor) |
| 4 | Incerteza | previsão | faixa ± e chance de pegar (usar erro do modelo por distância: até 5, 5–10, 10–20 min) | métricas do Igor |
| 5 | Eventos relevantes | linha/trecho do usuário | avisos aprovados pelo operador que afetam ESSE trajeto | /avisos (Matheus) |
| 6 | **Agente do passageiro (LLM)** | tudo acima | decide: avisar ou não, quando, texto, alternativa | ferramentas abaixo |
| 7 | Feedback do passageiro | "peguei / perdi / não passou / lotado" | sinal de volta | alimenta Matheus |

Ferramentas do agente (tool calling): `pontos_proximos`, `linhas_entre`, `previsao`, `avisos_da_linha`, `alternativas`, `notificar`.

## 4. Como a rotina complementa o preditivo (sem prometer o que os dados não dão)
1. **Declarada** (MVP): usuário salva "Sáb 10h15, casa → Centro". Simples, honesto, funciona hoje.
2. **Inferida** (desejável): após alguns usos, o app nota padrão (mesmo ponto, mesmo horário) e sugere "quer que eu vigie esse trajeto?". Na demo: persona pré-carregada com histórico fictício **rotulado como exemplo**.
3. **Personalização da previsão**: o modelo dá a chegada do ônibus; a rotina adiciona caminhada real do usuário, folga que ele costuma precisar, ponto alternativo preferido e tolerância a baldeação.
4. **Antecipação**: o agente começa a vigiar X min antes do horário habitual — o usuário recebe o aviso sem abrir o app.

## 5. Ponte com o pipeline do Matheus (vale ponto em Impacto e Agêntico)
- **Passageiro como sensor**: o botão "o ônibus não passou" vira evidência para um evento candidato (ex.: viagem_nao_saiu). Não confirma o fato, mas **aumenta a confiança** da triagem. Respeita a regra "evento é candidato, não fato".
- **Demanda agregada e anônima**: "N usuários vigiando o ponto X às 10h" → a secretaria vê onde um buraco de intervalo afeta mais gente → prioriza o aviso. (Só contagem, nunca quem.)
- Fecha o ciclo: SMTR detecta → operador aprova → agente do passageiro entrega só a quem é afetado → passageiro devolve feedback.

## 6. Canal — DECIDIDO
- **Só web (site/app responsivo, PWA).** Nada de bot em Telegram, WhatsApp ou outras ferramentas: o agente vive só no nosso site/app.
- Avisos aparecem como cartão na tela (e notificação do navegador, se der tempo).

## 7. Proposta de contrato (combinar com Matheus, ele é dono de api/)
- `GET /pontos-proximos?lat=&lon=&raio=` → [{stop_id, stop_name, lat, lon, dist_m, linhas}]
- `GET /trajeto?origem=lat,lon&destino=lat,lon` → [{servico, stop_embarque, stop_desembarque, caminhada_min}]
- `POST /agente/passageiro` {rotina, hora_simulada} → {avisar: bool, texto, hora_de_sair, alternativa}
- `POST /feedback` {servico, stop_id, tipo: peguei|perdi|nao_passou|lotado, enviado_em} (sem identificação)
- Rotina fica **no aparelho** (localStorage); servidor recebe só o necessário para a consulta.

## 8. Demo de 60 s (roteiro)
1. Persona "Ana, Praça Seca, pega a 371 sábado 10h15" (caso adicional do desafio = linha 371 → encaixe perfeito).
2. Abre o app → permite localização → trajeto salvo aparece vigiado.
3. Relógio simulado avança → cartão "Saia em 4 min".
4. Evento aprovado pelo operador (tela do Matheus) → em segundos Ana recebe aviso + alternativa.
5. Ana toca "não passou" → contador aparece no painel da secretaria.

## 9. Escopo realista para hoje
- **MVP (até 14h)**: etapas 1, 2, 3 e 5 + agente decidindo avisar/não e texto (etapa 6) + tela única.
- **Desejável**: incerteza (4), feedback (7) ligado ao Matheus, rotina inferida.
- **Fora**: login, app nativo, bots externos (Telegram/WhatsApp), dados pessoais em servidor.

## 10. Decisões
| Item | Status |
|---|---|
| Canal | **Decidido (Ian):** só web, sem bots externos |
| Rotina (declarada x inferida, regras) | **Aberto:** o time decide; o pipeline aceita as duas |
| LLM do agente do passageiro | Aberto (a regra de "modelo diferente" vale para a triagem, não para este agente) |
| Rotas novas da API | Combinar com Matheus (dono de api/) |

## 11. Riscos
- Previsão ruim (base ~41–46%) → mostrar **faixa** e chance, nunca hora exata seca.
- Rotina fora da janela simulada → demo trava. Fixar persona em 10h–11h.
- Privacidade (LGPD): consentimento explícito, dados locais, agregados anônimos. Vira argumento de pitch, não problema.
