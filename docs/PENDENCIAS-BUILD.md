# Pendências antes do build — interfaces, agentes e modelo preditivo

> Mapeado às 12h37 de 28/11 por Ian (com Claude), a partir da `main` em `9bde39a` (12h28) + `ian/produto` em `e20b0c8` (12h31).
> **Ainda não inclui a atualização nova do Matheus** (o GitHub pede login nesta máquina). Rodar `ATUALIZAR-HACKDAY.bat` e revisar este arquivo contra o que chegou.

## 1. Onde estamos (resumo)

| Peça | Situação | Dono |
|---|---|---|
| API `monitor_rt` (estado da rede, previsão, detectores, contexto, alternativas, catálogo de ferramentas) | Pronta, na `main`, **só roda local** | Nicholas |
| Previsão v1 + CSVs de entrega | Pronta (77–78% em 2 min) | Igor |
| Previsão v2 (resíduo) e erro por horizonte | Em andamento | Igor |
| Módulos geo do front (busca de endereço, caminhada, camadas do mapa) | Prontos, **sem app em volta** (`web/` não tem React/Vite ainda) | Ian |
| Relógio `/relogio`, laço por minuto | A fazer | Nicholas |
| Banco SQLite + rotas `/avisos`, `/fila`, `/decisao`, `/modos`, `/indicadores`, `/feedback`, `/agente/passageiro` | A fazer — **nenhuma existe** | Matheus (+ Ian em `/agente/passageiro` e `/feedback`) |
| Agente de triagem e agente do passageiro | A fazer | Matheus / Ian |
| Deploy público (API + front) | A fazer — **risco de desclassificação** | Nicholas / Ian |

## 2. BLOQUEIOS — resolver antes de começar a codar (ordem de prioridade)

### B1. Contrato das rotas novas (`docs/CONTRACTS.md` ainda é o modelo vazio)
Sem isso as duas telas e os dois agentes não se conversam. Fechar o JSON exato de:
- `GET /avisos?linha=&stop_id=` → campos mínimos: `id, tipo, linha, stop_ids, texto_publico, confianca, selo ("automatico"|"confirmado_operador"), simulado, publicado_em, retirado, proximo_onibus_min`
- `GET /relogio` / `POST /relogio` → `{hora_simulada, fonte, modo: "replay"|"ao_vivo"}`
- `POST /agente/passageiro` → entrada `{rotina, hora_simulada}`; saída `{avisar, hora_de_sair, texto, chance_de_pegar, alternativa, motivo, ferramentas_usadas}`
- `POST /feedback` → `{linha, stop_id, tipo: peguei|perdi|nao_passou|lotado, enviado_em}`
- `GET /fila`, `POST /decisao`, `GET/POST /modos`, `GET /indicadores` (tela da Secretaria)
**Quem:** Matheus propõe, Ian e Nicholas conferem. **Tempo:** 15 min.

### B2. Selo do alerta — o plano do front está desatualizado
`PLANO-FRONTEND-B2C.md` diz "só aparece aviso aprovado pelo CCO". A proposta final (`PIPELINE.md`, decisão 12h22) mudou: o agente publica sozinho nos modos supervisionado/autônomo.
**Decidir:** a tela do passageiro mostra os dois selos ("Automático" e "Confirmado pelo operador") + "SIMULADO" quando for o caso? Sugestão: sim, e a entrega roda em assistido (todos confirmados).

### B3. Onde mora o agente do passageiro
Plano antigo: `api/passageiro.py` na API do Matheus. Agora o back-end é **um só** (`monitor_rt`).
**Decidir:** `monitor_rt/agente_passageiro.py` (dono Ian), registrado no mesmo FastAPI. Evita conflito de arquivo com o Matheus.

### B4. Deploy público — host e responsável
- API: Render ou Railway? Quem tem a conta? Precisa da `ANTHROPIC_API_KEY` no painel do host (não no git).
- Front: Vercel conectado ao repo (pasta `web/`).
- CORS já está ligado no `monitor_rt`; conferir se aceita o domínio da Vercel.
**Meta do plano:** `/health` respondendo de fora às 13h30.

### B5. Stack do front (campo "Stack" vazio em `DECISIONS.md`)
Sugestão do plano: React + Vite + Tailwind + Leaflet, **as duas telas no mesmo app** (`/passageiro` e `/operador`) e no mesmo deploy (tarefa A5). Confirmar com o Matheus que ele usa o mesmo app para a tela do operador.

### B6. Previsão: qual saída o front usa
- Hoje `/rt/ponto/{stop_id}` devolve previsão com faixa "±min" (calculada no `analisador.py`), não `p10/p90`.
- **Decidir:** o front lê só `/rt/ponto`; quando o v2 do Igor ganhar do v1, ele entra **por dentro da API** e o front não muda. Combinar nome dos campos da faixa (ex.: `chegada_min, chegada_max`).

### B7. Cenário da demo (persona e horário)
Persona: Ana, Praça Seca, linha 371. Replay `fonte=caso-adicional`, `hora_simulada=2026-01-03T14:10:00Z`.
**Conferir com o Nicholas:** existe um evento detectável (buraco de intervalo) na 371 nesse trecho do replay? Se não, escolher outra linha/horário agora — a demo inteira depende disso.

### B8. Git — arquivos marcados como alterados só por fim de linha
Na pasta do Ian, 19 arquivos aparecem "modificados" (4.822 linhas) mas a diferença é só CRLF do Windows. O `ATUALIZAR-HACKDAY.bat` faz `git add -A` e commitaria isso, o que pode gerar conflito com o `PIPELINE.md`/`PLANO.md` do Matheus.
**Antes de rodar o .bat**, abrir o terminal na pasta `hack-day-1565` e colar:
```
git config core.autocrlf true
git restore .
```
(Descarta só a mudança de fim de linha; o conteúdo é idêntico ao da `main`.)

## 3. Pendências por frente

### Interface B2C — passageiro (Ian)
- [ ] Criar o app em `web/` (Vite + React + Tailwind + Leaflet) e plugar os módulos `web/src/geo/`
- [ ] `web/src/api.js` com `VITE_RT_URL` e fallback para mock (selo 🟡)
- [ ] Tela Minha rotina (`/rt/pontos-proximos`, rotina no `localStorage`)
- [ ] Painel "Saia em X min" (`/rt/ponto`, relógio visível, selo GPS ao vivo/planejado, painel "O que o agente fez")
- [ ] Cartão de aviso com selo e alternativa (`/avisos` — mock até existir; `/rt/linha/{servico}/alternativas`)
- [ ] Feedback de 1 toque (`/feedback`)
- [ ] Rota A→B: **não existe `/rt/rotas`** → usar lista curta de destinos (Centro, Madureira, Barra) + mock; só fazer a rota se sobrar tempo
- [ ] Rótulo "SIMULADO" no alerta (pendência aberta com o Matheus)

### Agente do passageiro (Ian)
- [ ] `POST /agente/passageiro`: laço de ferramentas com Claude, saída em JSON, limite 8 s, regra simples de fallback
- [ ] Ferramentas que faltam: `avisos_da_linha` (depende de `/avisos`) e `registrar_feedback` (depende do banco)
- [ ] Usar o catálogo `/rt/ferramentas/schema?agente=passageiro` (já separa permissões)
- [ ] Registrar cada chamada de ferramenta (aparece no painel "O que o agente fez")

### Interface da Secretaria — operador (Matheus)
- [ ] Banco SQLite (eventos, triagens, alertas, decisões, ações, modos, feedback, chamadas de ferramenta) — A4
- [ ] Agente de triagem (B1) e modos por tipo de evento (B2) — `/modos`
- [ ] Tela do operador: alertas que subiram (1 clique), publicados para revisar, painel de modos — B3
- [ ] `/fila`, `/decisao`, `/indicadores`; exportar `decisoes.csv`
- [ ] Ferramentas a fazer da triagem: `vizinhanca`, `casos_parecidos`, `feedback_passageiros`
- [ ] Calibrar limiares de autonomia

### Dados e tempo real (Nicholas)
- [ ] Deploy público da `monitor_rt` (A2) — **primeiro**
- [ ] `/relogio` + laço por minuto em replay (A3) — as duas telas dependem
- [ ] `eventos.csv` pelo laço no replay (B5)
- [ ] Credenciais Fogo Cruzado no `.env` + teste real (cortável)
- [ ] Responder B7 (evento na 371 no replay)

### Modelo preditivo (Igor)
- [ ] v2 e tabela comparativa no teste cego (A6); só substitui o v1 se ganhar
- [ ] Erro por horizonte → alimenta a faixa mostrada na tela
- [ ] Entrar no `monitor_rt` sem mudar o formato da resposta de `/rt/ponto`

### Coletivo
- [ ] Atualizar `TASKS.md` (donos estão vazios) e `DECISIONS.md` (stack e política de branch)
- [ ] Checkpoint 14h30: evento → triagem → decisão/publicação → alerta na tela do passageiro, pelo link público

## 4. Ordem sugerida para o Ian começar (próximos 60 min)
1. **12h40** — B8 (git) e rodar `ATUALIZAR-HACKDAY.bat` para trazer a atualização do Matheus.
2. **12h45** — mandar no WhatsApp as decisões B1–B7 (texto pronto abaixo); fechar em 10 min.
3. **12h55** — criar o app `web/` com mocks no formato do contrato B1 e publicar na Vercel (link no ar antes das 13h30, mesmo com mock).
4. **13h30** — trocar mock por `VITE_RT_URL` assim que a API do Nicholas estiver pública.
5. **13h30–15h00** — agente do passageiro + cartão de aviso.

## 5. Mensagem pronta para o grupo (WhatsApp)
```
Time, antes de eu começar o build do app do passageiro preciso fechar 7 pontos (detalhes em docs/PENDENCIAS-BUILD.md):
1) Matheus: JSON de /avisos, /relogio, /feedback e /agente/passageiro no CONTRACTS.md — eu proponho o do passageiro?
2) Selo do alerta: mostramos "Automático" e "Confirmado pelo operador" + "SIMULADO"? Entrega roda em assistido.
3) Agente do passageiro em monitor_rt/agente_passageiro.py (eu cuido), mesmo FastAPI. Ok?
4) Nicholas: onde vamos publicar a API (Render/Railway) e quem põe a ANTHROPIC_API_KEY no host? Meta 13h30.
5) Front único em web/ (React+Vite+Tailwind+Leaflet) com /passageiro e /operador, deploy na Vercel. Matheus, usa o mesmo app?
6) Igor: o front lê só /rt/ponto; o v2 entra por dentro da API sem mudar campos. Ok?
7) Nicholas: na fonte caso-adicional às 14h10Z tem buraco de intervalo na 371 para a demo? Se não, qual linha/horário?
