# Já Chego — 1565 Builders Day

> **Time:** 1565 · **Trilha:** Mobilidade Urbana (Prefeitura do Rio — Desafio 10, SMTR)  
> **Resumo:** Uma base única de previsão em tempo real (ônibus SPPO, BRT e VLT) alimenta dois agentes em produção: um **Agente do Passageiro** (planejador A → B com até 2 baldeações, previsão com faixa de incerteza e aviso de quando sair de casa) e um **Agente de Triagem para a Secretaria** (fila priorizada com confiança, autonomia gradual e decisão humana registrada).

---

## 🔗 Deploy e Acesso Direto (sem login)

**Aplicação em produção (Railway — frontend + backend + base GTFS):**  
👉 **<https://monitor-rt-production.up.railway.app>**

- **App do Passageiro (Direções A → B, Linhas e Alertas):** <https://monitor-rt-production.up.railway.app/passageiro/>
- **Já Chego Gestão (Painel do CCO / Secretaria):** <https://monitor-rt-production.up.railway.app/gestor/>
- **Documentação interativa das APIs e ferramentas dos agentes:** <https://monitor-rt-production.up.railway.app/docs>
- **Saúde da rede ao vivo (`/health`):** <https://monitor-rt-production.up.railway.app/health>
- **Bônus — Feed GTFS-realtime (Vehicle Positions):** `/gtfs-rt/vehicle-positions` (protobuf) e `/gtfs-rt/vehicle-positions.json`
- **Exportação de decisões registradas (Nível 3):** `/decisoes.csv`
- **Vídeo de demonstração:** [pitch/video/ja-chego-v3.mp4](pitch/video/ja-chego-v3.mp4)
- **Arquivos oficiais da trilha no repositório:**
  - `entregas/previsoes-caso-adicional.csv` (226 previsões)
  - `entregas/previsoes-caso-principal.csv` (42.480 previsões — 100% preenchidas)
  - `entregas/eventos.csv` (36.986 eventos detectados) e `entregas/eventos-caso-adicional.csv`

---

## 🎯 Guia Rápido para o Júri (pelos 6 critérios de avaliação)

| Critério (peso) | O que entregamos | Onde conferir em 30 segundos |
|---|---|---|
| **Impacto Real (30 pts)** | Atende **cidadão e operador da SMTR** sobre a rede inteira ao vivo (~3.000+ veículos, 494 linhas, 7.694 pontos), com previsão **80,6% ≤ 2 min** (vs 46% baseline) e rotas A → B com até **2 baldeações** sem exigir códigos de ponto. | Abrir `/passageiro/` e testar **Ipanema → Alfa Barra** ou **Vargem Grande → Galeão** (`GET /rt/rotas`). |
| **Fluxo Agêntico (20 pts)** | **Dois agentes reais com tool calling** (Anthropic SDK, separados dos detectores de regra): o **Agente de Triagem** consulta frota, evidências, clima/COR e histórico para decidir avisar/calar ou escalar críticos ao humano; o **Agente do Passageiro** decide quando sair e replaneja alternativas. Tudo rastreável na tela. | Em `/gestor/`: clicar em **"ver o raciocínio"**. Em `/passageiro/`: abrir **"Como o agente decidiu"** no cartão **Minha Rotina**. |
| **Produto (15 pts)** | UX familiar estilo Moovit nas cores oficiais Já Chego: **Ponto A ⇅ Ponto B**, sugestões de endereço no Rio, caminhada nas ruas (OSRM), rotas diretas e multi-baldeação no mapa, **Minha Rotina** em 1 clique sem `stop_id` e feedback anônimo ("ônibus não passou"). | Testar `/passageiro/` (desktop split-screen ou celular) + `/gestor/`. |
| **Engenharia (15 pts)** | Modelo **HistGB** com faixa conformal P10–P90 (cobertura 79,4%), motor de roteamento *meet-in-the-middle* (< 15 ms para 0/1/2 baldeações), coletor único da frota SMTR ao vivo, **feed GTFS-RT (protobuf)** e fallback resiliente sem quebrar se a LLM falhar. | `/health`, `/docs`, `/gtfs-rt/vehicle-positions`, [modelagem/README.md](modelagem/README.md). |
| **Ideia (10 pts)** | **Autonomia progressiva auditável** no CCO: cada tipo de evento só sobe de modo (*assistido → supervisionado → autônomo*) com concordância ≥ 85% do operador humano; casos críticos/segurança sempre ficam com o humano. | Em `/gestor/`: bloco **Modos do agente** e **Indicadores**. |
| **Apresentação (10 pts)** | Fluxo demonstrável ao vivo na rede inteira + modo **Replay dos casos oficiais** (`caso-adicional` e `linha-483` crítica) + vídeo em [pitch/video/ja-chego-v3.mp4](pitch/video/ja-chego-v3.mp4). | Alternar **Cenário** no topo de `/gestor/`. |

---

## 🧪 Como testar (passo a passo + exemplos de entrada)

### 1. Jornada do Passageiro (ao vivo na rede inteira do Rio)
1. Acesse **<https://monitor-rt-production.up.railway.app/passageiro/>**.
2. Na aba **Direções**, informe:
   - **Rota direta:** Ponto A `Praça Seca, Jacarepaguá` → Ponto B `Central do Brasil, Centro`
   - **Com 1 baldeação:** Ponto A `Rua Visconde de Pirajá, 517, Ipanema` → Ponto B `Alfa Barra II, Barra da Tijuca` *(atalho pronto na tela)*
   - **Com 2 baldeações (3 linhas):** Ponto A `Vargem Grande` → Ponto B `Galeão` (retorna `810 → BRT 35 → BRT 42`)
3. Clique em uma rota sugerida para ver o passo a passo, a caminhada tracejada e os veículos ao vivo no mapa.
4. Clique em **★ Salvar como minha Rotina**: o **Agente do Passageiro** passa a calcular *"Saia em X min"* e a chance de pegar o ônibus; abra **"Como o agente decidiu"** para auditar as ferramentas chamadas.
5. Explore também as abas **Linhas** (busca entre as 494 linhas + chegadas no ponto) e **Alertas** (avisos da Secretaria + relato anônimo *"O ônibus não passou"*).

### 2. Jornada da Secretaria / CCO (Agente de Triagem + Decisão Humana)
1. Acesse **<https://monitor-rt-production.up.railway.app/gestor/>** (inicia em **Ao vivo: rede inteira**; clique em **+1 min** para disparar um ciclo imediato, ou troque o **Cenário** para `caso-adicional` / `caso crítico na linha 483`).
2. Num cartão da fila, clique em **ver o raciocínio** para conferir as ferramentas usadas, a confiança e a justificativa do agente.
3. Clique em **Publicar**, **Ajustar** ou **Rejeitar** (ou **Enviar / Outra ação / Não enviar** em casos críticos). A decisão é gravada imediatamente e exportável em **Baixar `decisoes.csv`**.
4. Em **Modos do agente**, altere um tipo de ocorrência para *supervisionado* para ver o agente publicar sozinho alertas de alta confiança e enviá-los para auditoria posterior.

### 3. Teste rápido via API (`curl`)
```bash
# Roteamento A -> B com até 2 baldeações (Vargem Grande -> Galeão)
curl "https://monitor-rt-production.up.railway.app/rt/rotas?origem_lat=-22.9875&origem_lon=-43.4950&destino_lat=-22.8140&destino_lon=-43.2460&max_baldeacoes=2"

# Agente do Passageiro (decisão + ferramentas usadas)
curl -X POST https://monitor-rt-production.up.railway.app/agente/passageiro \
  -H 'content-type: application/json' \
  -d '{"rotina":{"servico":"371","stop_embarque":"4124O00003C0","stop_destino":"4124O00004C0","caminhada_min":4,"folga_min":2}}'
```

---

## ❗ O Problema
- **Quem tem a dor:** o **passageiro carioca** (que espera no ponto sem saber quando o ônibus passa ou se a viagem saiu) e o **operador do CCO/SMTR** (que monitora centenas de linhas simultaneamente e descobre falhas depois da reclamação do cidadão).
- **Como resolvem hoje:** passageiros dependem de tabelas estáticas que não batem com a rua ou grupos informais; operadores acompanham painéis manuais sem triagem automatizada nem histórico estruturado de decisões.
- **Quanto custa:** dezenas de minutos perdidos por dia em espera incerta no ponto, abandono do transporte público para modos individuais e sobrecarga operacional para comunicar falhas em tempo útil (meta da Prefeitura: alerta em ≤ 2 min).

---

## 📊 Resultados — Nível 1: Previsão de Chegada
Meta da Prefeitura: **90% das previsões com erro ≤ 2 minutos**.

| Indicador | Linha de base dos organizadores | v1: tempo típico por trecho | **HistGB: v1 + correção ao vivo** |
|---|---|---|---|
| **Nota do script oficial nos 5 exemplos** (4.193 pedidos) | 40,3% | 77,4% | **81,0%** |
| **Teste cego na rede inteira, 21/11** (117.910 pedidos) | 47,0%¹ | 78,0% | **80,6%** |
| ↳ chegada em até 5 min | 67,9%¹ | 96,6% | **95,9%** |
| ↳ chegada de 5 a 10 min | 37,1%¹ | 81,3% | **81,9%** |
| ↳ chegada de 10 a 20 min | 35,4%¹ | 56,4% | **64,0%** |
| **Erro médio (min)** — indicador do Anexo I | 2,81¹ | 1,50 | **1,28** |
| Distância até a meta de 90% | −43 p.p. | −12 p.p. | **−9 p.p.** |

¹ Na rede inteira, a linha de base é a regra de bolso de 1,3 min por ponto dos organizadores (46% no caso principal). Modelos treinados em 31/10, 07/11 e 14/11; 21/11 usado apenas no teste cego; modelo publicado retreinado nos 4 sábados.  
**Faixa de incerteza (conformal 80%):** cobre **79,4%** das chegadas reais (largura média de 3,9 min). Detalhes completos em [modelagem/README.md](modelagem/README.md).

---

## 🏗️ Arquitetura e Fluxo dos Agentes

```text
GPS SMTR (ao vivo/replay) + GTFS (494 linhas, 7.694 pontos)
   │
   ├─► Saneamento + Map-Matching + Previsão HistGB (P10–P90)
   │      ├─► Motor de Rotas A→B (0, 1 e 2 baldeações) ──► App Passageiro (/passageiro)
   │      ├─► Feed GTFS-realtime (/gtfs-rt/vehicle-positions)
   │      └─► Agente do Passageiro (LLM + tools: previsão, avisos, alternativas)
   │
   └─► Detectores por regra (atraso, buraco, comboio, desvio, não saiu)
          └─► Agente de Triagem (LLM + tools: estado, contexto/clima/COR, casos parecidos)
                 └─► Fila do CCO (/gestor) ──► Decisão humana (decisoes.csv) ──► Alertas publicados
```

- **Onde entra a decisão humana:** no modo *assistido*, todo alerta sugerido pelo agente passa pelo operador (publicar, ajustar ou rejeitar); casos críticos (segurança / envio de equipe) **sempre** exigem aprovação humana. As decisões alimentam o indicador de concordância que permite promover (ou rebaixar) a autonomia por tipo de ocorrência.
- **Resiliência:** se `ANTHROPIC_API_KEY` não estiver ativa ou a LLM exceder o timeout (8 s), os dois agentes degradam de forma transparente para regras determinísticas indicando isso na interface.

### Como a IA foi usada para construir o projeto
O time de 4 pessoas trabalhou em paralelo com agentes de código (**Claude Code** e **Antigravity**) guiados por um conjunto único de contratos congelados (`docs/PRD.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`):
- **Frente de Modelagem:** experimentação de 10 modelos, validação temporal cega e calibração conformal.
- **Frente de Tempo Real e Rotas:** coletor SMTR ao vivo, detectores, feed GTFS-RT e roteador multi-baldeação.
- **Frente de Triagem:** arquitetura de ferramentas do agente de triagem, modos de autonomia e persistência SQLite/CSV.
- **Frente de Produto/UX:** design e implementação das interfaces `/passageiro` (estilo Moovit) e `/gestor`, além do agente do passageiro e testes automatizados.

---

## ⚙️ Stack e Execução Local
Python 3.11, FastAPI, Uvicorn, SQLite (WAL), scikit-learn (HistGB), Anthropic SDK, Leaflet + OpenStreetMap/Nominatim/OSRM; frontend estático sem passo de build servido diretamente pelo FastAPI no Railway (`infra/Dockerfile`).

```bash
git submodule update --init      # dados oficiais builders-day-rio
cp .env.example .env             # preencher ANTHROPIC_API_KEY
pip install -r monitor_rt/requirements.txt -r modelagem/requirements.txt anthropic
uvicorn monitor_rt.api:app --port 8001   # abre em http://localhost:8001
```

Testes automatizados:
```bash
python3 -m monitor_rt.test_smoke
python3 -m triagem.test_fluxo
node web/src/geo/teste.mjs
```

---

## 📦 O que veio pronto
- Dados, GTFS, scripts de linha de base e avaliação: [builders-day-rio](https://github.com/mattaccioly/builders-day-rio) (SMTR, Prefeitura do Rio de Janeiro)
- Skills do Claude Code `grill-me`, `grilling`, `prototype` e `handoff` ([mattpocock/skills](https://github.com/mattpocock/skills), MIT) e templates de documentação (`docs/`) sem código
- Bibliotecas open-source: FastAPI, Uvicorn, Pydantic, NumPy, pandas, scikit-learn, httpx, Anthropic SDK, Leaflet; serviços públicos Nominatim e OSRM; fontes Saira, Outfit e Doto (Google Fonts)

---

## 👥 Time 1565
- **Ian** — produto, marca, telas do passageiro e da Secretaria, agente do passageiro
- **Nicholas** — dados públicos, plataforma em tempo real, roteamento, infraestrutura e deploy
- **Matheus** — agente de triagem, modos de autonomia, fila e decisões da Secretaria
- **Igor** — modelo de previsão de chegada (HistGB + conformal), avaliação e arquivos de entrega

---
Docs internos: [PRD](docs/PRD.md) · [Contratos](docs/CONTRACTS.md) · [Tarefas](docs/TASKS.md) · [Decisões](docs/DECISIONS.md) · [Regras do evento](docs/EVENTO.md) · [Resumo das frentes](docs/RESUMO-FRENTES.md) · [Marca](docs/marca/DESIGN.md)
