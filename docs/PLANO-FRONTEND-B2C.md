# Plano de execução — Frontend B2C (passageiro) · dono: Ian
> Escrito às 11h35 de 28/11. Base: `BRAINSTORM-B2C-PASSAGEIRO.md`, `PLANO-EXPERIENCIA.md`, `PRD.md`, `modelagem/CONTEXTO.md` (D7, D9) e contratos do `repo-base/docs/CONTRACTS.md`.
> Regra de ouro: **o front nunca espera o modelo.** Tudo começa com mock no formato do contrato; trocar mock → API real é mudar 1 variável.

---

## 0. Resumo em 5 linhas
1. App web responsivo (celular primeiro), pasta `web/`, só do Ian.
2. Três telas: **Minha rotina** → **Painel "Saia em X min"** → **Aviso + alternativa** (+ feedback de 1 toque).
3. O front fala só com 1 arquivo `web/src/api.js`, que tem dois modos: `MOCK` e `REAL`.
4. O modelo do Igor entra quando expuser `GET /previsoes` com faixa P10–P90 (D7). Até lá, mock com os CSVs de `entregas/`.
5. Link público até 13h (rodar só em localhost desclassifica).

---

## 1. Stack (decisão sugerida — registrar em DECISIONS.md)
| Item | Escolha | Por quê |
|---|---|---|
| Front | **React + Vite + Tailwind** em `web/` | Rápido, Claude Code domina, gera site estático |
| Deploy do front | **Vercel** (grátis, link em 2 min, conecta no GitHub) | Link público cedo |
| API | FastAPI do Matheus (`api/`) | Já está no contrato |
| Agente do passageiro | Rota `POST /agente/passageiro` em **arquivo próprio** `api/passageiro.py` (dono Ian) | Precisa da chave da Anthropic no servidor; arquivo separado evita conflito |
| Rotina do usuário | `localStorage` do navegador | Privacidade (LGPD) vira argumento de pitch |
| Mapa (desejável) | Leaflet + OpenStreetMap | Grátis, sem chave |

> Confirmar com Matheus: (a) URL da API no ar; (b) ok criar `api/passageiro.py`; (c) CORS liberado para o domínio da Vercel.

---

## 2. Telas e componentes
### Tela 1 — Minha rotina (onboarding, 1 vez)
- "Onde você pega o ônibus?" → botão **Usar minha localização** (ou escolher ponto da lista).
- Lista de **pontos próximos** (raio 500 m) com as linhas de cada um.
- Escolher linha + horário habitual (persona da demo: **Ana, Praça Seca, linha 371, sábado 10h15**).
- Texto fixo: 🔒 *"Sua rotina fica só no seu celular."*
- Botão **Vigiar este trajeto**.

### Tela 2 — Painel (a tela do "uau")
- Cartão grande: **"Saia em 4 min"** · *"371 chega às 10h32 (entre 10h30 e 10h35) · 80% de chance de pegar"*.
- Próximos 3 ônibus da linha com faixa ("6–8 min").
- Relógio simulado visível no topo ("Sábado 10h24 · modo demonstração").
- Selo de estado do dado: 🟢 *GPS ao vivo* · 🟡 *sem GPS recente — usando horário planejado*.
- Painel recolhível **"O que o agente fez"**: lista das ferramentas chamadas (prova de agente em produção — 20 pts).

### Tela 3 — Aviso (chega sozinho)
- Cartão vermelho/laranja: *"Atenção: intervalo grande na 371. Próximo só em 18 min."*
- Selo ✅ **Confirmado pelo CCO** (só aparece aviso com status aprovado).
- **Alternativa pronta**: *"Ande 2 quadras até o ponto X, linha 629 em 6 min."*
- Notificação do navegador (desejável).

### Componente fixo — Feedback de 1 toque
Botões: **Peguei · Perdi · Não passou · Lotado** → `POST /feedback` sem identificação.

---

## 3. Dados que o front consome (contrato)
| Uso | Rota | Fonte até ficar pronto |
|---|---|---|
| Pontos e linhas | `GET /linhas` → `[{servico, pontos:[{stop_id, stop_name, lat, lon}]}]` | mock gerado do GTFS (`builders-day-rio`) |
| Previsão | `GET /previsoes?servico=&stop_id=` → `{hora_simulada, previsoes:[{id_veiculo, stop_id, chegada_prevista, p10, p90}]}` | mock a partir de `entregas/previsoes-caso-adicional.csv` |
| Relógio | `GET /relogio` → `{hora_simulada}` | relógio local acelerado (1 min real = 1 min simulado; botão "avançar") |
| Avisos | `GET /avisos?servico=&stop_id=` → `[{id, tipo, linha, stop_ids, status, texto_publico, confianca, aprovado_em, proximo_onibus_min}]` | mock com 1 aviso que "aparece" às 10h25 |
| Agente | `POST /agente/passageiro` `{rotina, hora_simulada}` → `{avisar, texto, hora_de_sair, alternativa, ferramentas_usadas:[...]}` | regra simples local (se o LLM falhar > 8 s, usa a regra) |
| Feedback | `POST /feedback` `{linha, stop_id, tipo, enviado_em}` | console + contador local |

⚠️ **Pedido ao Igor:** incluir `p10` e `p90` na saída (já é a decisão D7). Se não der, o front calcula faixa fixa de ±2 min e mostra "~".
⚠️ Horários sempre em **UTC** no contrato; o front converte para horário do Rio (UTC−3).

**Cálculos feitos no front (simples):**
- `caminhada_min = distancia_m / 72` (1,2 m/s).
- `hora_de_sair = chegada_p10 − caminhada − 2 min de folga`.
- `chance_de_pegar`: se sair agora, % da faixa P10–P90 que fica depois da sua chegada ao ponto.

---

## 4. Como trabalhar em paralelo com o modelo (sem travar)
```
Hoje 11h45 ──► front 100% em MOCK (formato do contrato)
Igor publica /previsoes ──► trocar VITE_MODO=REAL (1 variável na Vercel)
Matheus publica /avisos aprovados ──► aviso real substitui o mock
```
- O arquivo `web/src/api.js` é o **único** lugar que sabe se é mock ou real.
- Os mocks ficam em `web/public/mock/*.json` no **mesmo formato** do contrato.
- Se alguma rota real cair na hora da demo, o app volta para o mock sozinho e mostra 🟡.

---

## 5. Cronograma (encaixa no PLANO-EXPERIENCIA)
| Hora | Tarefa | Pronto quando |
|---|---|---|
| 11h45–12h15 | Criar `web/` (Vite+React+Tailwind), `api.js` com modo MOCK, mocks JSON | `npm run dev` abre tela vazia |
| 12h15–12h50 | Tela 1 (rotina) + Tela 2 (painel "Saia em X min") com mock | Ana salva rotina e vê o cartão |
| **12h50–13h** | **Deploy na Vercel → link público** · merge em main | link abre no celular |
| 13h–14h | Relógio simulado + Tela 3 (aviso + alternativa) + selo CCO | aviso mock aparece às 10h25 |
| 14h–14h30 | `api/passageiro.py`: agente com ferramentas (Claude) + painel "O que o agente fez" | resposta real do agente na tela |
| **14h30** | **Checkpoint 2:** trocar para modo REAL (previsão do Igor + aviso do Matheus) | aprovou no CCO → chegou no celular |
| 14h30–15h30 | Feedback 1 toque, estados de erro (🟡), polimento mobile | todos os botões funcionam |
| **15h30** | **Feature freeze** | |
| 15h30–16h30 | Prints/gif, texto do README (seção passageiro), ensaio da demo 60 s | |

---

## 6. Prompts prontos para o Claude Code (copiar e colar, um de cada vez)

**Prompt 1 — base**
```
Leia CLAUDE.md, docs/PLANO-FRONTEND-B2C.md e docs/BRAINSTORM-B2C-PASSAGEIRO.md. Eu sou o Ian, frente web/.
Crie a pasta web/ com React + Vite + Tailwind, layout mobile-first, em português.
Crie web/src/api.js com modo MOCK e REAL (variável VITE_MODO e VITE_API_URL), seguindo exatamente as rotas da seção 3 do plano.
Crie mocks em web/public/mock/ (linhas.json, previsoes.json, avisos.json, relogio.json) para a linha 371, sábado 10h–11h10 (UTC−3), usando o formato da seção 3.
Não mexa em nenhuma pasta fora de web/. Ao final, me diga só os comandos para rodar.
```

**Prompt 2 — telas 1 e 2**
```
Implemente a Tela 1 (Minha rotina) e a Tela 2 (Painel "Saia em X min") da seção 2 do plano, usando só web/src/api.js.
Rotina salva no localStorage. Calcule hora_de_sair e chance_de_pegar como na seção 3.
Mostre relógio simulado no topo e o selo de estado do dado. Visual limpo, letras grandes, botões grandes.
```

**Prompt 3 — deploy**
```
Prepare web/ para deploy na Vercel (vercel.json se precisar, build estático). Me dê o passo a passo não técnico para conectar o repositório na Vercel com Root Directory = web e as variáveis VITE_MODO=MOCK.
```

**Prompt 4 — aviso e relógio**
```
Implemente a Tela 3 (aviso + alternativa + selo "Confirmado pelo CCO") e o relógio simulado com botão "avançar 1 min" e "avançar 5 min".
O painel consulta /avisos a cada 10 s e mostra o aviso só se status = aprovado e se a linha/ponto estão na rotina salva.
```

**Prompt 5 — agente do passageiro**
```
Crie api/passageiro.py (FastAPI router, não altere outros arquivos do api/ além de registrar o router — me avise antes) com POST /agente/passageiro.
Use Claude com tool calling e as ferramentas: pontos_proximos, previsao, avisos_da_linha, alternativas. O agente decide avisar ou calar, escreve o texto e devolve JSON fixo {avisar, texto, hora_de_sair, alternativa, ferramentas_usadas}.
Se demorar mais de 8 s ou falhar, devolve a regra simples. Chave em ANTHROPIC_API_KEY no .env.
No front, mostre ferramentas_usadas no painel "O que o agente fez".
```

**Prompt 6 — feedback e polimento**
```
Adicione os botões de feedback (Peguei, Perdi, Não passou, Lotado) com POST /feedback sem identificação, e uma confirmação "Obrigado, isso ajuda a Prefeitura".
Revise a experiência no celular (390 px de largura): tamanhos, contraste, estados de carregando e de erro.
```

---

## 7. Dependências dos colegas (cobrar nestes horários)
| De quem | O quê | Até |
|---|---|---|
| Igor | `GET /previsoes` com `p10`/`p90` (ou CSV no formato do contrato) | 14h |
| Matheus | URL da API no ar + `GET /avisos` com status aprovado + CORS | 13h (URL) / 14h30 (avisos) |
| Nicholas | Lista de pontos + linhas do GTFS (para `GET /linhas` e alternativas) | 12h30 |

---

## 8. Se atrasar, cortar nesta ordem
1. Mapa · 2. Notificação do navegador · 3. Chance de pegar em % (fica só a faixa) · 4. Feedback "lotado/perdi" (fica só "não passou").
**Nunca cortar:** link público, "Saia em X min" com faixa, aviso aprovado chegando, painel "O que o agente fez".

## 9. Checklist da demo (passageiro)
- [ ] Link abre no celular de outra pessoa
- [ ] Rotina da Ana pré-carregada (botão "Usar persona de exemplo")
- [ ] Relógio começa em 10h20 e avança no clique
- [ ] Aviso aparece em < 10 s após o operador aprovar
- [ ] Se a API cair, app continua em modo 🟡 (nunca tela branca)

---

## 10. Adendo (12h00) — Direções, rotas e alertas "estilo Moovit"
Pergunta do Ian: a interface já cobre direções, rotas e alertas como o Moovit?

### O que já estava no plano e o que faltava
| Função do Moovit | Já estava no plano? | Situação |
|---|---|---|
| **Alertas** (linha atrasada, intervalo grande, mudança) | ✅ Sim | Tela 3, com selo do CCO e alternativa. Até melhor que o Moovit: só chega o que o operador aprovou e o que afeta a sua rotina |
| **Próximos ônibus no ponto** | ✅ Sim | Tela 2 |
| **Rotas A → B** ("como chego em…") | ⚠️ Em parte | Só existia a ferramenta `linhas_entre` no brainstorm; nenhuma tela para buscar destino |
| **Direções** (caminhar até o ponto, onde descer) | ❌ Não | Só a distância a pé, sem orientação |
| **Mapa com ônibus ao vivo** | ❌ Era "desejável" | |

### O que acrescentar (versão que cabe até 15h30)
**Tela 0 — "Para onde vamos?"** (vira a tela inicial; a rotina passa a ser "salvar esta rota")
1. Origem = minha localização (ou ponto escolhido). Destino = digitar bairro/lugar da lista ou tocar no mapa.
2. O app mostra **até 3 opções**, ordenadas por **horário de chegada no destino**, cada uma com:
   - 🚶 *"Caminhe 4 min até o ponto Rua X"* → 🚌 *"371 · saia em 4 min · chega entre 10h30 e 10h35"* → 📍 *"Desça no ponto Y (12 paradas)"* → 🚶 *"Caminhe 3 min até o destino"*.
3. Ao tocar numa opção: **mapa** com a caminhada (linha reta tracejada), o traçado da linha (shape do GTFS) e o ônibus vindo (posição do GPS).
4. Botão **"Vigiar esta rota"** → vira rotina salva → o agente passa a mandar os alertas da Tela 3.

**Regras para caber no dia (dizer isso no pitch, com honestidade):**
- **Só linhas diretas** (sem baldeação) entre pontos a até 500 m da origem e do destino. Baldeação fica no roteiro.
- Caminhada = **distância em linha reta ÷ 1,2 m/s** + 20% de folga. Sem navegação curva a curva (não temos mapa de ruas; mencionar como roteiro).
- Tempo dentro do ônibus = previsão do Igor até o ponto de descida (o modelo já prevê os próximos 15 pontos — usar o mesmo).
- Destinos da demo: lista curta pronta (ex.: Centro, Madureira, Barra) para não depender de busca de endereço.

### Novas rotas no contrato (combinar com Matheus/Nicholas)
- `GET /rotas?origem=lat,lon&destino=lat,lon&hora=` → `[{servico, stop_embarque, stop_desembarque, n_paradas, caminhada_ida_min, caminhada_volta_min, saida_prevista, chegada_destino_p10, chegada_destino_p90}]`
- `GET /veiculos?servico=` → `[{id_veiculo, lat, lon, minuto_utc}]` (para o ônibus no mapa)
- `GET /shapes?servico=` → traçado da linha (GeoJSON)
- No mock: 1 rota pronta Praça Seca → Centro com a 371 e uma alternativa com a 629.

### O agente ganha uma ferramenta nova
`rotas_entre(origem, destino, hora)` — o agente usa para montar a **alternativa** quando há alerta ("a 371 vai demorar; vá a pé até o ponto Z e pegue a 629"). Isso reforça o fluxo agêntico: ele **replaneja a rota sozinho**.

### Posicionamento (não brigar com o Moovit)
O júri pode perguntar "por que não usar o Moovit?". Resposta: *"Rotas e horários todo app tem. O nosso diferencial é a previsão auditável da Prefeitura (77–79% em 2 min), alertas confirmados pelo CCO e um agente que replaneja sozinho. E o feed pode alimentar o próprio Moovit."* Por isso: rotas **simples e bem feitas**; o tempo de polimento vai para o alerta + replanejamento.

### Cronograma ajustado
| Hora | Muda o quê |
|---|---|
| 12h15–13h | Tela 0 (destino + opções) **com mock**, junto com a Tela 2 |
| 13h–14h | Mapa (Leaflet) com caminhada + traçado + ônibus |
| 14h–14h30 | Ferramenta `rotas_entre` no agente |
| Corte se atrasar | Mapa vira só lista de passos; rotas viram só 1 opção |

### Prompt pronto (colar depois do Prompt 2)
```
Leia a seção 10 do docs/PLANO-FRONTEND-B2C.md. Crie a Tela 0 "Para onde vamos?" como tela inicial:
origem = localização, destino = lista curta (Centro, Madureira, Barra) ou toque no mapa.
Mostre até 3 opções de rota direta (sem baldeação) vindas de GET /rotas (use mock em web/public/mock/rotas.json no formato da seção 10),
cada uma com passos: caminhe até o ponto → linha e "saia em X min" com faixa → desça no ponto Y → caminhe até o destino.
Ao tocar numa opção, abra um mapa Leaflet com a caminhada tracejada, o traçado da linha e o ônibus.
Botão "Vigiar esta rota" salva a rotina no localStorage. Não mexa fora de web/.
```

---

## 11. Adendo (12h05) — Usar as APIs do Nicholas para direções
Situação: as APIs do Nicholas (mapas, rotas e demais informações) **ainda não aparecem na pasta local** (última atualização às 11h33). Rodar `ATUALIZAR-HACKDAY.bat` ou pedir o link/arquivo dele.

**Sim, com essas APIs dá para ter direções completas**, no lugar das simplificações da seção 10:
| Se a API do Nicholas tiver… | Então a interface ganha… | Substitui na seção 10 |
|---|---|---|
| Rota a pé (ex.: OSRM, OpenRouteService, Google Directions, Mapbox) | Caminhada pelas ruas reais, com passo a passo ("vire à esquerda na Rua X") e tempo real de caminhada | Linha reta ÷ 1,2 m/s |
| Rota de transporte público (com baldeação) | Opções com 1 baldeação ("371 até Madureira → 629") | "Só linhas diretas" |
| Busca de endereço (geocodificação) | Digitar qualquer endereço como destino | Lista curta de destinos |
| Mapa base / ônibus ao vivo | Mapa com ruas + ônibus se movendo | Leaflet + OSM sem ônibus |

**Regra para não perder o diferencial:** o horário do ônibus em cada opção **sempre vem da previsão do Igor** (com faixa), não da API externa. A API externa dá o caminho; o nosso modelo dá o "quando".

**Checar com o Nicholas (2 min):**
1. Quais APIs exatamente e se precisam de chave (a chave vai no `.env` do servidor, nunca no front).
2. Se estão expostas como rota da nossa API (ex.: `GET /direcoes?origem=&destino=&modo=a_pe`) ou se o front chama direto.
3. Limite de uso grátis (a demo não pode estourar cota).

**Prompt pronto (depois que as APIs estiverem na pasta):**
```
Leia as seções 10 e 11 do docs/PLANO-FRONTEND-B2C.md e o código/README das APIs do Nicholas.
Use essas APIs para: caminhada pelas ruas com passo a passo, busca de endereço no destino e mapa com o caminho.
O horário do ônibus em cada opção continua vindo de GET /previsoes (faixa p10–p90).
Chamadas que precisem de chave passam pela nossa API, nunca direto do navegador. Mantenha o mock como plano B. Não mexa fora de web/ sem me avisar.
```

---

## 12. Adendo (12h15) — Análise da API do Nicholas (`monitor_rt/`, branch `frente/tempo-real`, commit 12h00)
API FastAPI pronta (`uvicorn monitor_rt.api:app --port 8001`). Cobre ônibus, BRT e VLT, ao vivo (API SMTR) e replay.

### O que ela JÁ entrega para a interface do passageiro
| Necessidade da interface | Rota do Nicholas | Status |
|---|---|---|
| Pontos perto de mim | `GET /rt/pontos-proximos?lat=&lon=&raio=500` | ✅ pronto |
| Próximos ônibus no ponto com faixa (±min) | `GET /rt/ponto/{stop_id}?servico=&fonte=&hora_simulada=` | ✅ pronto — **substitui o mock de previsão já agora** |
| Ônibus no mapa (posição ao vivo) | `GET /rt/linha/{servico}` e `GET /rt/veiculo/{id}` | ✅ pronto |
| Traçado da linha no mapa | dentro de `GET /rt/linha/{servico}` (coordenadas do shape) | ✅ pronto (confirmar o campo com o Nicholas) |
| Alertas da linha (atraso, buraco, comboio, desvio, não saiu) | `GET /rt/linha/{servico}/eventos` | ✅ pronto (são **candidatos**; o selo "CCO" só depois da aprovação do Matheus) |
| Alternativa quando há problema (com caminhada) | `GET /rt/linha/{servico}/alternativas?lat=&lon=` | ✅ pronto |
| Chuva / alagamento / ocorrências | `GET /rt/linha/{servico}/contexto` | ✅ pronto (bônus: alerta "chuva forte no seu trajeto") |
| Busca de linha por nome/número | `GET /rt/linhas?q=` | ✅ pronto |
| Ferramentas para o agente | `GET /rt/ferramentas/schema` (7 tools) | ✅ pronto — o agente do passageiro usa direto |

### O que ela NÃO tem (direções estilo Moovit)
| Falta | Solução rápida | Tempo |
|---|---|---|
| **Rota A → B** (planejar viagem) | Nova rota `GET /rt/rotas?origem=&destino=` usando o índice que já existe: linhas que passam perto da origem **e** do destino, na ordem certa do traçado. Só linhas diretas | ~40 min (Nicholas ou Ian via Claude Code) |
| **Caminhada pelas ruas, passo a passo** | Serviço gratuito de rota a pé do OpenStreetMap (`routing.openstreetmap.de`, perfil a pé). Sem chave | ~30 min |
| **Busca de endereço** | Nominatim (OpenStreetMap), grátis, sem chave, máx. 1 consulta/s → digitar com atraso de 1 s. Plano B: lista curta de destinos | ~20 min |

**Resposta à pergunta:** com a API do Nicholas dá para ter **mapa, ônibus ao vivo, próximos ônibus, alertas e alternativas** já. **Direções completas** precisam de 3 peças pequenas acima. É possível até 15h30 se o mapa básico estiver pronto às 13h30.

### 3 alertas importantes
1. **A API roda em localhost:8001** → precisa ser publicada (Render/Railway) antes das 13h, senão o front não tem o que chamar e a regra desclassifica.
2. **Duas previsões no time:** a do Nicholas (`/rt/ponto`) e o modelo do Igor (77–79%). Decidir agora: o front usa a do Nicholas **já**; quando o Igor terminar, o Nicholas troca por dentro da API (o front não muda). Registrar em DECISIONS.md.
3. **Rotas com prefixo `/rt/`** diferente do contrato antigo (`/previsoes`, `/linhas`). O `web/src/api.js` deve usar as rotas do Nicholas; atualizar CONTRACTS.md.

### Mudança no plano do front
- `api.js` passa a ter **3 fontes**: `monitor_rt` (Nicholas) · `api` do Matheus (avisos aprovados, feedback) · `api/passageiro.py` (agente).
- Mock só para o que ainda não existe: `/rt/rotas` e avisos aprovados.
- Demo em replay: `fonte=caso-adicional&hora_simulada=2026-01-03T14:10:00Z` (linha 371, 11h10 Rio) — encaixa com a persona Ana. Ao vivo (`fonte=ao_vivo`) como "e funciona hoje, agora".

### Prompt pronto (substitui o Prompt 1)
```
Leia docs/PLANO-FRONTEND-B2C.md (seções 2, 10, 11 e 12) e monitor_rt/README.md (branch frente/tempo-real do Nicholas).
Crie web/ com React + Vite + Tailwind + Leaflet, mobile-first, em português.
web/src/api.js deve chamar a API do Nicholas (VITE_RT_URL) nas rotas /rt/pontos-proximos, /rt/ponto/{stop_id}, /rt/linha/{servico}, /rt/linha/{servico}/eventos, /rt/linha/{servico}/alternativas e /rt/linha/{servico}/contexto,
com parâmetros fonte e hora_simulada (padrão: fonte=caso-adicional, hora_simulada=2026-01-03T14:10:00Z).
Crie mock só para /rt/rotas (formato da seção 10) e para avisos aprovados. Se uma rota falhar, use o mock e mostre o selo 🟡.
Caminhada passo a passo: routing.openstreetmap.de (perfil a pé). Busca de endereço: Nominatim com atraso de 1 s e lista curta como plano B.
Não mexa fora de web/.
```

### Pedido ao Nicholas (mandar no WhatsApp)
> Nicholas, vou consumir a monitor_rt no app do passageiro. Preciso de: (1) ela publicada com link (Render/Railway) até 13h; (2) CORS liberado; (3) qual campo de `/rt/linha/{servico}` tem as coordenadas do traçado; (4) você consegue criar `GET /rt/rotas?origem=lat,lon&destino=lat,lon` (linhas diretas que passam perto dos dois, com ponto de embarque, de descida e nº de paradas)? Se não der, eu faço.

---

## 13. Adendo (12h15) — Dá para começar rota A→B, caminhada e busca sem a API publicada?
**Sim. Nada disso precisa esperar o link da API do Nicholas.**

| Peça | Depende da API publicada? | Como começar agora |
|---|---|---|
| Busca de endereço (Nominatim) | ❌ Não | O front chama direto. Funciona já |
| Caminhada pelas ruas (routing.openstreetmap.de, a pé) | ❌ Não | O front chama direto. Funciona já |
| Mapa (Leaflet + OpenStreetMap) | ❌ Não | Funciona já |
| Rota A→B (quais linhas levam de A a B) | ⚠️ Só para os dados reais | Front: usa **mock** `rotas.json` no formato da seção 10. Back: escrever `monitor_rt/rotas.py` e testar **rodando a API do Nicholas no seu computador** (não precisa estar publicada para desenvolver) |
| Horário do ônibus em cada opção | ⚠️ Só para os dados reais | Mock até o link sair; depois `GET /rt/ponto/{stop_id}` |

**Divisão para não dar conflito:**
- Ian: tudo em `web/` (telas, mapa, busca, caminhada, mock da rota).
- `rotas.py` fica dentro de `monitor_rt/`, que é do Nicholas → **combinar antes**: ou ele faz, ou ele autoriza o Ian a criar só esse arquivo novo + 1 linha registrando a rota no `api.py`.

**Ordem sugerida (12h20–14h):**
1. 12h20–13h: base `web/` + Tela 0 "Para onde vamos?" com busca de endereço real e rota mock.
2. 13h–13h30: caminhada real no mapa (origem → ponto de embarque; ponto de descida → destino).
3. 13h30–14h: trocar o mock pela rota real (`/rt/rotas`) quando a API estiver no ar.

**Cuidados com os serviços gratuitos:** Nominatim aceita 1 consulta por segundo e pede identificação do app (cabeçalho/parâmetro `email` ou `User-Agent`); routing.openstreetmap.de é servidor de demonstração. Guardar as respostas da rota da Ana em `mock/` como plano B para a demo não depender deles.
