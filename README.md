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
- **Vídeo de demonstração:** https://github.com/mattaccioly/hack-day-1565/blob/main/pitch/video/ja-chego-unificado-1min.mp4 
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

## 🏗️ Arquitetura de Engenharia, ML Proprietário e Escala

A plataforma unifica em **um único back-end FastAPI** a ingestão da rede inteira, **modelos proprietários de Machine Learning** para previsão de chegada com faixa de incerteza, detecção determinística de anomalias e dois agentes LLM isolados por permissão — garantindo que o passageiro e o operador do CCO enxerguem sempre o mesmo estado da frota e o mesmo relógio.

```mermaid
flowchart TB
    subgraph FONTES["1. Fontes de Dados e Contexto Externo"]
        SMTR["API GPS SMTR (Ao Vivo / Replay)
        Ônibus SPPO · BRT · VLT"]
        GTFS["GTFS Schedule (Prefeitura / MOBI-Rio)
        494 linhas · 7.694 pontos"]
        CTX["Contexto Externo (cache + fallback)
        Alerta Rio · COR · api.dados.rio · Open-Meteo · Fogo Cruzado"]
    end

    subgraph ML_OFFLINE["2. Pipeline Offline — Modelos de ML Proprietários (modelagem/)"]
        HIST["Histórico de Telemetria e Chegadas
        coleta/baixa_sabados.py + adiciona_dia.py"]
        FEAT["Engenharia de 23 Features Espaço-Temporais
        cinemática · ritmo próprio · ritmo da rede · terminal"]
        PERFIL["Modelo Base Proprietário
        Perfil Histórico por Trecho (perfil.pkl)"]
        HISTGB["Modelo ML Proprietário (HistGB · Perda L1)
        Correção Residual em Tempo Real (modelo.pkl · 1,46 MB)"]
        CONF["Calibração Conformal Proprietária
        Faixas P10–P90 por Horizonte (faixas.json)"]
        HIST --> FEAT --> PERFIL --> HISTGB --> CONF
    end

    subgraph CORE_RT["3. Ingestão, Estado em Memória e Motores Core (monitor_rt/)"]
        COLETOR["Coletor Único em Background (frota_ao_vivo.py)
        1 varredura/min · Janela deslizante 12 min · ~3.000+ veículos"]
        RELOGIO["Relógio Unificado e Laço por Minuto
        Ao Vivo / Replay determinístico"]
        INDICE["Saneamento · Map-Matching · Índice Espacial GTFS
        cache pré-aquecido no build Docker"]
        INF_ML["Motor de Inferência ML Proprietário (preve.py)
        Mesmo código de features do treino · CPU em ms"]
        ROTAS["Motor de Rotas A→B (gtfs_index.py)
        Meet-in-the-middle · 0, 1 e 2 baldeações (abaixo de 15 ms)"]
        DETEC["Detectores Determinísticos + Impacto Climático
        atraso · buraco · comboio · desvio · viagem_nao_saiu"]

        SMTR --> COLETOR --> INDICE
        GTFS --> INDICE
        RELOGIO --> COLETOR
        INDICE --> INF_ML
        INDICE --> ROTAS
        INF_ML --> DETEC
        CTX --> DETEC
    end

    CONF -. "artefatos versionados (zero training-serving skew)" .-> INF_ML

    subgraph AGENTES["4. Camada Agêntica e Governança (triagem/ · passageiro/)"]
        TOOLS["Catálogo de 7 Tools com Permissão por Agente
        /rt/ferramentas/schema"]
        AG_TRI["Agente de Triagem CCO (Anthropic SDK)
        Avalia evidência, contexto e casos parecidos (timeout 8 s)"]
        AUTO["Motor de Autonomia Progressiva
        Assistido → Supervisionado → Autônomo
        Críticos sempre exigem humano"]
        AG_PAS["Agente do Passageiro (Anthropic SDK)
        Decide 'Saia em X min', chance de embarque e alternativas"]

        INF_ML --> TOOLS
        ROTAS --> TOOLS
        CTX --> TOOLS
        DETEC --> AG_TRI
        TOOLS --> AG_TRI --> AUTO
        TOOLS --> AG_PAS
    end

    subgraph SAIDAS["5. Persistência, APIs e Aplicações (web/ · infra/)"]
        DB["Persistência SQLite WAL (triagem.db)
        Alertas · Decisões · Ações · Feedback"]
        CCO["Painel CCO / Secretaria (/gestor)
        Fila priorizada · Raciocínio · decisoes.csv"]
        APP["App do Passageiro (/passageiro)
        Direções A→B · Minha Rotina · Alertas"]
        GTFSRT["Feed GTFS-realtime (Protobuf / JSON)
        /gtfs-rt/vehicle-positions"]

        AUTO --> DB
        DB --> CCO
        DB --> APP
        ROTAS --> APP
        AG_PAS --> APP
        INDICE --> GTFSRT
    end

    CCO -. "decisões humanas (concordância >= 85% e casos parecidos)" .-> AUTO
    APP -. "relato anônimo 'ônibus não passou'" .-> DB
    COLETOR -. "telemetria contínua para re-treino" .-> HIST
```

### 🧠 Modelos de Machine Learning Proprietários

Diferente de soluções baseadas apenas em heurísticas estáticas, APIs de terceiros ou prompts puros de LLM, o núcleo preditivo do **Já Chego** é movido por **modelos de Machine Learning proprietários**, projetados, treinados e validados de ponta a ponta pelo Time 1565 sobre a telemetria real da SMTR ([modelagem/README.md](modelagem/README.md)):

- **Arquitetura proprietária residual em 2 estágios:** combina um **perfil histórico por trecho (`perfil.pkl`)** (mediana de tempo entre pontos consecutivos com hierarquia de fallback por linha e rede) com um modelo **HistGradientBoostingRegressor com perda L1 (`modelo.pkl`, 1,46 MB)** que aprende o resíduo em tempo real a partir de **23 features espaço-temporais proprietárias** — incluindo cinemática instantânea (`v3`, `v5`, tempo parado), ritmo recente do próprio veículo, ritmo ao vivo dos demais veículos nos trechos à frente (janelas de 15 e 30 min) e detecção de regime de terminal.
- **Incerteza calibrada com Predição Conformal (`faixas.json`):** em vez de exibir um ETA pontual enganoso, uma camada proprietária de **calibração conformal fora da amostra** produz intervalos **P10–P90** por horizonte temporal com cobertura empírica comprovada de **79,4%** (meta nominal 80%) e **94,9%** (meta 95%).
- **Seleção científica rigorosa e zero *training-serving skew*:** o modelo em produção foi escolhido entre **10 arquiteturas avaliadas** (Regressão Linear, GLM Gamma, Filtro de Kalman Bayesiano, CART, Random Forest, HistGB, LightGBM e XGBoost) via validação cruzada temporal (*leave-one-day-out*) e teste cego em **117.910 previsões** (80,6% ≤ 2 min; MAE de 1,28 min contra 2,81 min do baseline). O módulo online ([modelagem/preve.py](modelagem/preve.py)) reutiliza exatamente o mesmo extrator de features do treino ([modelagem/eta.py](modelagem/eta.py)) e carrega artefatos leves apenas com `scikit-learn` (sem dependências pesadas de treino ou GPU em produção).
- **Retreino contínuo automatizado:** o pipeline completo (`modelagem/pipeline.py` + `adiciona_dia.py`) ingere novos dias de GPS, recalibra as faixas conformais e publica novos artefatos versionados em um único comando.

### 🚀 Potencial de Escala (Técnica, Operacional e Multi-Cidade)

A engenharia foi concebida desde o primeiro dia para sair do protótipo do evento e **escalar para toda a população de uma metrópole — e para múltiplas cidades — com custo previsível**:

| Dimensão de Escala | Como a engenharia atual viabiliza | Evolução direta para escala massiva |
|---|---|---|
| **Carga de Usuários (B2C)** | **Desacoplamento O(1) da fonte de GPS:** o coletor único (`frota_ao_vivo.py`) faz apenas **1 varredura/minuto** na SMTR (~14 mil registros/min, 3.000+ veículos) e serve toda a rede em memória. De 10 a 100.000 passageiros simultâneos, a pressão sobre a API da Prefeitura permanece constante. | Mover o coletor para um worker dedicado publicando em **Redis** e escalar horizontalmente réplicas *stateless* da API FastAPI atrás de load balancer. |
| **Inferência ML & Roteamento** | Modelo ML proprietário de **1,46 MB** roda vetorizado em **CPU comum em milissegundos** (sem GPU), com cache thread-safe por linha/minuto; roteador multimodal *meet-in-the-middle* resolve 0/1/2 baldeações em **< 15 ms** usando índice GTFS pré-aquecido no build Docker. | Particionar inferência/roteamento por corredor ou região metropolitana e pré-computar ETAs em lote a cada tick de 30–60 s para resposta instantânea em cache. |
| **Custo e Latência de IA (LLMs)** | **IA generativa acionada apenas por exceção:** 100% da frota é monitorada pelos modelos ML proprietários e detectores determinísticos a custo marginal próximo de zero. Os agentes LLM só atuam em anomalias filtradas ou rotinas ativas, com timeout rígido (8 s) e fallback determinístico transparente. | Roteamento híbrido de modelos (modelos menores/locais para rotina e frontier models só para incidentes complexos) com fila assíncrona. |
| **Operação do CCO (Escala Humana)** | **Autonomia progressiva auditável:** cada tipo de evento sobe de *assistido → supervisionado → autônomo* ao atingir ≥ 85% de concordância humana (e recua sozinho se degradar), permitindo que uma mesma equipe do CCO monitore muito mais linhas mantendo humanos nos casos críticos. | Escala por corredor/operadora com governança multi-tenant, integrando despacho real de equipes e canais ativos (WhatsApp/push/painéis de ponto). |
| **Expansão Multi-Modal e Multi-Cidade** | **Núcleo agnóstico baseado em padrões abertos (GTFS + GPS + GTFS-RT):** já opera simultaneamente sobre **Ônibus SPPO, BRT e VLT** e expõe feed padrão **GTFS-realtime (protobuf)** consumível por Google Maps, Moovit e painéis públicos. | Onboarding de qualquer nova cidade ou modal (barcas, trens, metrô, frotas regionais) apenas plugando o GTFS + stream de GPS e executando o pipeline de treino dos modelos proprietários, sem reescrever a plataforma. |
| **Persistência & Flywheel de Dados** | Camada de dados isolada (`triagem/db.py`, SQLite em modo WAL) registra decisões (`decisoes.csv`, `acoes.csv`) e relatos anônimos (*"ônibus não passou"*), criando um ciclo de retroalimentação contínua para a triagem e para o re-treino dos modelos de ML. | Troca direta do SQLite por **PostgreSQL + PostGIS/TimescaleDB** para séries históricas longas, *re-training* semanal automático e busca vetorial/estruturada de incidentes similares. |

### Governança, Resiliência e Processo de Construção

- **Onde entra a decisão humana:** no modo *assistido*, todo alerta sugerido pelo agente passa pelo operador (publicar, ajustar ou rejeitar); casos críticos (segurança / envio de equipe) **sempre** exigem aprovação humana. As decisões alimentam o indicador de concordância que permite promover (ou rebaixar) a autonomia por tipo de ocorrência.
- **Resiliência:** se `ANTHROPIC_API_KEY` não estiver ativa ou a LLM exceder o timeout (8 s), os dois agentes degradam de forma transparente para regras determinísticas indicando isso na interface.

#### Como a IA foi usada para construir o projeto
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
- **Ian** — Builder
- **Nicholas** — Desenvolvedor
- **Matheus** — Data Analyst e Builder
- **Igor** — PhD, Professor
---
Docs internos: [PRD](docs/PRD.md) · [Contratos](docs/CONTRACTS.md) · [Tarefas](docs/TASKS.md) · [Decisões](docs/DECISIONS.md) · [Regras do evento](docs/EVENTO.md) · [Resumo das frentes](docs/RESUMO-FRENTES.md) · [Marca](docs/marca/DESIGN.md)
