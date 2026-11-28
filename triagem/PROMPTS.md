# Prompts da frente 2 — Triagem e Secretaria (Matheus)

> Um prompt por agente de código. Cole o bloco inteiro numa sessão nova do Claude Code, na raiz do repo.
> Fonte: `docs/TASKS.md` (2.1 a 2.5), `docs/CONTRACTS.md` (congelado), `docs/PIPELINE.md` (seções "Quem decide o quê", 5a e 6).

## Ordem e paralelismo

| Agente | Prompts | Arquivos que pode tocar | Até |
|---|---|---|---|
| A | 2.1 → 2.3 | `triagem/__init__.py`, `db.py`, `router.py`, `seed.py`, `modos.py`, `ciclo.py`, `dev_server.py` | 13h30 / 14h30 |
| B | 2.2 | `triagem/agente.py`, `ferramentas.py`, `prompt_sistema.md` | 14h30 |
| A ou B (o que terminar antes) | 2.4 | `triagem/indicadores.py`, `exportar.py` | 15h30 |
| Último | 2.5 (primeiro corte) | `triagem/criticos.py`, `solucoes_padrao.py` | 15h30 |

O agente B começa junto com o A. Até o `db.py` existir, ele usa um stub com as funções da "Interface interna" abaixo.

## Interface interna da frente (vale para todos os prompts)

Não está no `CONTRACTS.md` porque só a frente 2 usa. Quem cria o `db.py` (2.1) implementa estas funções com estes nomes; os outros agentes só as chamam.

```python
# triagem/db.py  (SQLite, arquivo em TRIAGEM_DB, padrão triagem/triagem.db, no .gitignore)
salvar_evento(evento: dict) -> bool            # True se o id_evento é novo; colunas de modelo-eventos.csv
salvar_triagem(triagem: dict) -> None          # saída JSON do agente (formato da seção 5a do PIPELINE)
registrar_ferramenta(id_evento, nome, entrada: dict, resumo: str, ok: bool, ms: int) -> None
criar_cartao(cartao: dict) -> str              # formato "Cartão da fila" do contrato; devolve ct-NNN
publicar_alerta(alerta: dict) -> str           # formato "Alerta publicado" do contrato; devolve al-NNN
atualizar_alerta(id_alerta, **campos) -> None
alerta_ativo_do_evento(id_evento) -> dict | None
registrar_decisao(id_cartao, acao, texto_final, operador, decidido_em) -> dict
listar_decisoes(tipo: str | None = None, ultimas: int | None = None) -> list[dict]
get_modo(tipo) -> dict ; set_modo(tipo, modo, operador, motivo) -> None
registrar_feedback(fb: dict) -> None ; contar_feedback(servico, stop_id, desde_utc) -> int
registrar_acao(acao: dict) -> None ; listar_acoes(tipo=None, servico=None) -> list[dict]
```

Tabelas: `eventos`, `triagens`, `chamadas_ferramenta`, `cartoes`, `alertas`, `decisoes`, `modos`, `historico_modos`, `feedback`, `acoes`.

Tipos de evento (os mesmos de `monitor_rt/analisador.py`): `atraso`, `viagem_nao_saiu`, `desvio`, `comboio`, `buraco`.

---

## Prompt 2.1 — Banco SQLite e rotas da triagem (agente A, até 13h30)

```
Você está na frente 2 (Triagem e Secretaria) do hackathon 1565 Builders Day. Dono: Matheus.
Leia antes de escrever código: CLAUDE.md, docs/TASKS.md (frente 2), docs/CONTRACTS.md (CONGELADO),
docs/PIPELINE.md (seções "Quem decide o quê", "5a" e "6"), triagem/PROMPTS.md ("Interface interna"),
builders-day-rio/mobilidade/referencias/modelo-eventos.csv e modelo-decisoes.csv,
e monitor_rt/api.py (só para ver o estilo FastAPI; NÃO edite esse arquivo, ele é do Nickolas).

Tarefa 2.1: criar o banco e as rotas da triagem, com dados de exemplo, para a frente 3 (Ian)
trocar o mock pelas rotas reais às 13h30.

O que construir (só dentro de triagem/):
1. triagem/__init__.py exportando `processar(eventos: list[dict], agora_utc: str) -> None`
   (assinatura do contrato). Nesta tarefa é um stub: grava cada evento com db.salvar_evento
   e cria um cartão em "subiram" com o texto da regra (descricao do evento), recomendacao
   "avisar" e marca "sem triagem" na justificativa. A 2.2 e a 2.3 trocam o miolo depois.
2. triagem/db.py: SQLite com sqlite3 da biblioteca padrão (sem ORM), check_same_thread=False
   e um lock, porque o laço do Nickolas e as rotas rodam em threads diferentes. Caminho em
   TRIAGEM_DB (padrão triagem/triagem.db). Criar as tabelas na importação se não existirem.
   Implementar TODAS as funções da "Interface interna" de triagem/PROMPTS.md com esses nomes.
   Campos JSON (stop_ids, ferramentas_usadas, casos_parecidos, solucao_proposta, evidencia)
   guardados como texto JSON e devolvidos já decodificados.
   IDs: cartões ct-001, ct-002…; alertas al-001…; todos os IDs e `servico` sempre como texto.
3. triagem/router.py: `router = APIRouter(tags=["Triagem"])` com as rotas EXATAS do contrato:
   - GET  /avisos?servico=&stop_id=  → lista de alertas com status "ativo" (filtros opcionais;
     stop_id casa com qualquer item de stop_ids). Formato "Alerta publicado".
   - GET  /fila → {"criticos": [...], "subiram": [...], "revisar": [...]}, cartões ainda sem
     decisão, mais novos primeiro. Formato "Cartão da fila".
   - POST /decisao {id_cartao, acao, texto_final, operador} → valida que a ação é permitida
     para a lista do cartão (subiram: aceitar|rejeitar|ajustar; revisar: manter|corrigir|retirar;
     criticos: enviar|nao_enviar|outra). 404 se o cartão não existe, 409 se já foi decidido,
     422 se a ação não vale para aquela lista. Grava a decisão e devolve o cartão atualizado.
     Efeitos mínimos nesta tarefa (a 2.3 completa o ciclo): aceitar/ajustar em "subiram"
     publica o alerta com selo "confirmado" e texto_final (ou texto_sugerido se vier vazio);
     retirar em "revisar" põe o alerta em status "retirado"; corrigir troca o texto e o selo
     vira "confirmado".
   - GET  /modos e POST /modos {tipo, modo, operador} → formato do contrato. Começa com os 5
     tipos em "assistido", teto "supervisionado", concordancia/retirada/n calculados das
     decisões (0 quando não há), proposta null. Recusar com 422 modo acima do teto?
     NÃO: o operador define o teto; se ele pedir um modo acima do teto, o teto sobe junto.
     O agente nunca chama POST /modos. Toda troca vai para historico_modos com operador e motivo.
   - GET  /indicadores → {concordancia, retirada, tempo_ate_alerta_s, previsao_2min, n_decisoes}.
     Nesta tarefa pode calcular só concordância, retirada e n; os outros com null. A 2.4 completa.
   - POST /feedback {servico, stop_id, tipo, enviado_em} → grava sem identificação, responde
     {"ok": true}. Aceitar tipo em {"nao_passou","peguei","perdi","lotado"}.
   Pydantic v2 para os corpos dos POST. Datas sempre ISO 8601 UTC com "Z".
4. triagem/seed.py: `python3 -m triagem.seed` limpa o banco e grava dados de exemplo da linha
   371 no formato do contrato: 2 alertas ativos (um "automatico", um "confirmado"), 1 cartão em
   cada lista (subiram, revisar, criticos), modos dos 5 tipos e 1 feedback. Use os stop_ids e
   textos de modelo-eventos.csv / CONTRACTS.md. Marcar tudo do seed com simulado: true.
5. triagem/dev_server.py: app FastAPI local que faz `from monitor_rt.api import app` e
   `app.include_router(router)`, para testar sem mexer no api.py. Rodar com
   `uvicorn triagem.dev_server:app --port 8001`.
6. Adicionar `triagem/triagem.db` ao .gitignore (só essa linha).

Regras:
- Não edite nada fora de triagem/ (exceto a linha do .gitignore). Não altere docs/CONTRACTS.md.
  Se achar que falta algo no contrato, pare e me avise; não invente outro formato.
- Sem refatoração, sem testes extensos. Caminho feliz da demo primeiro.
- Commits pequenos: `feat(triagem): ...`, com `git pull --rebase` antes do push. Conflito em
  arquivo de outra frente: pare e avise.

Critérios de aceite (rode cada um e me mostre a saída):
- [ ] `python3 -m triagem.seed` roda sem erro e é idempotente (rodar 2× dá o mesmo estado).
- [ ] Com `uvicorn triagem.dev_server:app --port 8001` no ar, `curl` em GET /avisos, /fila,
      /modos e /indicadores devolve JSON com exatamente as chaves do CONTRACTS.md (compare
      campo a campo e liste qualquer diferença).
- [ ] GET /avisos?servico=371&stop_id=4124O00003C0 filtra certo; servico inexistente → [].
- [ ] POST /decisao com aceitar num cartão de "subiram" → o alerta aparece em GET /avisos com
      selo "confirmado"; repetir a mesma decisão → 409; acao "enviar" num cartão de "subiram" → 422.
- [ ] POST /decisao retirar num cartão de "revisar" → o alerta some de GET /avisos.
- [ ] POST /modos {"tipo":"comboio","modo":"supervisionado","operador":"Matheus"} → GET /modos
      mostra comboio em supervisionado e há uma linha em historico_modos.
- [ ] POST /feedback grava e não guarda IP nem identificador.
- [ ] `from triagem import processar; processar([evento_do_modelo], "2026-01-03T14:08:40Z")`
      grava o evento e cria um cartão em /fila; chamar de novo com o mesmo id_evento não duplica.
- [ ] `python3 -m monitor_rt.test_smoke` continua passando.
- [ ] Mensagem pronta para eu mandar ao Nickolas: a linha exata para incluir o router no
      monitor_rt/api.py (`from triagem.router import router as triagem_router` +
      `app.include_router(triagem_router)`) e o aviso de que `processar` já existe.
```

---

## Prompt 2.2 — Agente de triagem com ferramentas (agente B, até 14h30)

```
Você está na frente 2 (Triagem e Secretaria) do hackathon 1565 Builders Day. Dono: Matheus.
Antes de codar, leia: CLAUDE.md, docs/TASKS.md (frente 2), docs/CONTRACTS.md (CONGELADO),
docs/PIPELINE.md (seções "Quem decide o quê", "5a. Agente de triagem", "C1" e "C2"),
docs/EVENTO.md (critério "Fluxo agêntico" e o que NÃO conta), triagem/PROMPTS.md
("Interface interna"), monitor_rt/api.py (a função _catalogo_ferramentas e as rotas /rt/*;
NÃO edite) e builders-day-rio/mobilidade/referencias/modelo-decisoes.csv.
Use a skill claude-api antes de escrever a chamada ao modelo (SDK `anthropic`, tool use).

Tarefa 2.2: o agente de triagem. Para cada evento candidato do detector, um modelo de
linguagem (modelo diferente do detector por regras, como a Prefeitura pede) chama ferramentas,
decide e devolve uma triagem em JSON. Isso é o que o júri pontua em "fluxo agêntico" (20 pts):
o agente escolhe as ferramentas, cada decisão é rastreável e ele sabe quando chamar o humano.
Uma sequência fixa de chamadas NÃO conta.

Arquivos (só estes): triagem/agente.py, triagem/ferramentas.py, triagem/prompt_sistema.md.
Se triagem/db.py ainda não existir, crie triagem/_stub_db.py com as funções da Interface
interna e importe com fallback; não crie nem edite o db.py (é do agente A).

1. triagem/ferramentas.py
   - Carrega o catálogo de `_catalogo_ferramentas()` filtrado por agente "triagem"
     (o mesmo que GET /rt/ferramentas/schema?agente=triagem) e converte para o formato de
     tools da API da Anthropic (name, description, input_schema).
   - REMOVA `fonte` e `hora_simulada` do input_schema que o modelo vê, e injete esses dois
     valores no executor a partir do relógio (agora_utc) e da fonte do replay
     (variável TRIAGEM_FONTE, padrão "caso-adicional"). O modelo não escolhe a hora nem a fonte.
   - Executor: monta a rota a partir de "endpoint" (ex.: "GET /rt/linha/{servico}") e chama
     o próprio app em processo com httpx.Client(transport=httpx.ASGITransport(app=...)) ou
     fastapi.testclient — NUNCA HTTP para o próprio servidor de dentro do laço (trava).
     Import tardio de monitor_rt.api para evitar import circular.
   - Duas ferramentas locais da frente 2, lidas do banco: `casos_parecidos(tipo, servico)`
     (decisões anteriores do operador para o mesmo tipo e linha: decisão, texto final,
     concordou ou não) e `feedback_passageiros(servico, stop_id)` (quantos "não passou" nos
     últimos 30 min do relógio).
   - Cada resposta de ferramenta é resumida antes de voltar ao modelo (corte de tamanho,
     ~3 KB; nunca devolver listas enormes de registros). O agente nunca lê GPS bruto.
   - Cada chamada é gravada com db.registrar_ferramenta(id_evento, nome, entrada, resumo, ok, ms).
     O `resumo` é uma frase curta para a tela do operador (ex.: "9 de 11 com traçado").
2. triagem/prompt_sistema.md — prompt de sistema do agente, em português, com:
   - Papel: triagem do Centro de Operações da Prefeitura; decide se o evento vira aviso ao
     passageiro, com que confiança e texto.
   - As decisões que ele toma (seção 5a do PIPELINE): avisar ou não (comboio sem buraco atrás
     não avisa); é falta de dado? (pouca linha com traçado → rebaixa a confiança e diz);
     agrupar eventos da mesma linha e trecho em 10 min; rotina ou crítico (crítico = precisa
     de envio ou envolve risco a pessoas); nível de comunicação (generico ou ativo).
   - Regras duras: contexto externo só vale ao vivo (em replay vem disponivel=false e ele
     registra isso); se uma ferramenta vier com simulado=true, o texto diz "SIMULADO";
     ocorrência de segurança no contexto → classe "critico"; nunca inventar número que não
     veio de ferramenta; texto do aviso em até 200 caracteres, linguagem de passageiro,
     com o próximo ônibus quando houver previsão.
   - Pelo menos 3 exemplos curtos tirados de modelo-decisoes.csv (avisar, não avisar,
     desvio duvidoso) e, em tempo de execução, os casos parecidos reais do banco.
   - Formato de saída: SÓ um objeto JSON com as chaves abaixo.
3. triagem/agente.py — `triar(evento: dict, agora_utc: str) -> dict`
   - Laço de tool use: o modelo recebe o evento (colunas de modelo-eventos.csv) e escolhe as
     ferramentas; máximo de 6 chamadas de ferramenta; repete até ter o suficiente.
   - Modelo em TRIAGEM_MODELO (padrão claude-sonnet-5-5, pelo limite de tempo; confirme o ID
     na skill claude-api). Chave em ANTHROPIC_API_KEY lida do .env (python-dotenv ou os.environ).
   - Limite de 8 s no total (timeout do cliente + relógio de parede no laço). Se estourar,
     der erro de API, faltar a chave ou o JSON vier inválido: devolve a triagem de reserva
     com recomendacao "avisar", texto_sugerido = descricao do evento (texto da regra),
     confianca_triagem = confianca do detector, justificativa começando com "sem triagem: <motivo>",
     destino "subiu". Nada é publicado nesse caso.
   - Saída (vira linha de decisoes.csv e cartão da fila), validada com Pydantic:
     { id_evento, avaliado_em, modelo_triagem, confianca_triagem (0–1), recomendacao
       ("avisar"|"nao_avisar"), texto_sugerido, justificativa, agrupa: [id_evento...],
       prioridade (0–1), ferramentas_usadas: [{nome, entrada, resumo}], nivel_comunicacao
       ("generico"|"ativo"), classe ("rotina"|"critico"), qualidade_ok (bool: ≥ metade da
       frota com traçado, tirado da ferramenta de estado da linha), ferramentas_ok (bool:
       todas responderam), seguranca (bool), simulado (bool) }
     `avaliado_em` = agora_utc do relógio simulado, não a hora da máquina.
     `modo`, `destino` e `motivo_destino` NÃO são decididos pelo modelo: quem preenche é a
     regra de autonomia (2.3). Deixe a função pura: não publica nem cria cartão.
   - Grava a triagem com db.salvar_triagem.
4. Um script `python3 -m triagem.agente --servico 371 --fonte caso-adicional --hora <ISO>`
   que pega o primeiro evento de GET /rt/linha/371/eventos nessa hora, roda triar() e imprime
   o JSON e a lista de ferramentas chamadas com o tempo de cada uma. É o teste de mão
   enquanto o laço do Nickolas (1.2) não chama processar.

Regras: só os 3 arquivos acima. Não altere docs/CONTRACTS.md nem monitor_rt/. Chave só no .env,
nunca no código nem no commit. Commits `feat(triagem): ...` com `git pull --rebase` antes.

Critérios de aceite (rode e me mostre):
- [ ] O script de mão, com a chave no .env, transforma um evento real do replay da 371 numa
      triagem JSON válida, e o modelo chamou pelo menos 2 ferramentas DIFERENTES escolhidas
      por ele (mostre o log das tool_use). Rode com 2 eventos de tipos diferentes e mostre que
      as ferramentas escolhidas mudam.
- [ ] Todas as chamadas aparecem na tabela chamadas_ferramenta com entrada, resumo e ms.
- [ ] As chamadas às ferramentas usaram a fonte do replay e hora_simulada = agora_utc, sem o
      modelo ter passado esses campos.
- [ ] Com ANTHROPIC_API_KEY vazia → triagem de reserva com "sem triagem: ..." em < 1 s.
- [ ] Forçando TRIAGEM_TIMEOUT_S=0.5 → triagem de reserva em menos de 1,5 s, sem exceção.
- [ ] Em replay, o contexto externo volta disponivel=false e a justificativa diz que decidiu sem ele.
- [ ] Tempo total típico de uma triagem bem-sucedida < 8 s (mostre 3 medições).
- [ ] O texto_sugerido de um buraco cita o próximo ônibus em minutos quando a ferramenta de
      previsão respondeu; nenhum número no texto que não esteja nas respostas das ferramentas.
- [ ] Nenhuma alteração fora de triagem/agente.py, ferramentas.py, prompt_sistema.md.
```

---

## Prompt 2.3 — Modos de autonomia e ciclo do alerta (agente A, depois da 2.1, até 14h30)

```
Você está na frente 2 (Triagem e Secretaria) do hackathon 1565 Builders Day. Dono: Matheus.
Leia: CLAUDE.md, docs/CONTRACTS.md (CONGELADO), docs/PIPELINE.md (seções "Modos de autonomia",
"5a" e "6. Operador"), triagem/PROMPTS.md (Interface interna) e o código já existente em
triagem/ (db.py, router.py, __init__.py; e agente.py se já existir).

Tarefa 2.3: a regra que decide, para cada triagem, se o alerta sai sozinho ou sobe para o
operador, por tipo de evento; e o ciclo de vida do alerta (publicar, atualizar, encerrar).
Pronto quando: trocar "comboio" para supervisionado faz o próximo alerta de comboio sair
sem clique, e em assistido o mesmo alerta sobe para a fila.

Arquivos: triagem/modos.py, triagem/ciclo.py e o miolo de triagem/__init__.py (processar).
Ajustes pequenos em router.py/db.py são permitidos (você é o dono). NÃO edite agente.py nem
ferramentas.py (agente B): só chame `triar(evento, agora_utc)`. Se ainda não existir, use um
stub que devolve a triagem de reserva.

1. triagem/modos.py — `decidir_destino(triagem: dict, modo: str) -> (destino, motivo_destino)`
   Destinos: "critico", "subiu", "publicado", "nao_avisar".
   Ordem das regras (escreva o motivo em português, ele aparece na tela):
   a. classe "critico" OU seguranca → "critico", em qualquer modo.
   b. simulado → nunca publica sozinho → "subiu" ("dado simulado precisa de uma pessoa").
   c. modo "assistido" → "subiu" (inclusive recomendacao nao_avisar, para o operador aceitar
      o "não avisar" — é assim que modelo-decisoes.csv tem linhas nao_avisar com decisão).
   d. supervisionado ou autônomo: regra de autonomia por alerta = confianca_triagem ≥ 0,80
      E qualidade_ok E ferramentas_ok. Passou e recomendacao "avisar" → "publicado";
      passou e "nao_avisar" → "nao_avisar" (vai para revisar no supervisionado);
      não passou → "subiu" com o motivo exato (ex.: "confiança 0,62 abaixo de 0,80").
   e. justificativa começando com "sem triagem" → sempre "subiu".
   Limiares em constantes no topo do arquivo (valores iniciais, a tela diz isso).
   - `reduzir_autonomia(tipo, agora_utc)`: desce um degrau sozinho, com motivo em
     historico_modos (operador "agente"), quando a concordância do tipo cai abaixo de 0,70
     nas últimas 10 decisões, a retirada passa de 0,10, ou mais de 30% das triagens do último
     ciclo vieram com qualidade_ok false. O agente NUNCA sobe o próprio modo.
2. triagem/ciclo.py
   - publicar(triagem, destino): "publicado" → db.publicar_alerta com selo "automatico",
     status "ativo", nivel_comunicacao da triagem, proximo_onibus_min se veio da ferramenta,
     simulado; e no supervisionado cria cartão em "revisar". No autônomo, só 1 em cada 5
     publicados vai para "revisar" (amostra de auditoria, contador por tipo).
     "subiu" → cartão em "subiram"; "critico" → cartão em "criticos"; "nao_avisar" →
     cartão em "revisar" no supervisionado, nada no autônomo.
   - atualizar: evento com o mesmo id_evento (ou mesmo tipo+servico+stop_id com alerta ativo)
     que reaparece no laço → se o próximo ônibus mudou ≥ 2 min, atualiza texto,
     proximo_onibus_min e atualizado_em, sem criar cartão novo e sem chamar o modelo de novo
     (o texto é refeito com a regra, trocando o número).
   - encerrar: alerta ativo cujo evento não aparece em 2 minutos seguidos do relógio →
     status "encerrado", atualizado_em = agora. Sem esperar ninguém.
   - Efeitos das decisões do operador (completar o que a 2.1 começou em POST /decisao):
     subiram: aceitar → publica com selo "confirmado" (se recomendacao era nao_avisar, aceitar
     = não publica); ajustar → publica texto_final com selo "confirmado"; rejeitar → não publica
     (se a recomendação era nao_avisar e veio texto_final, publica o texto do operador, como
     ev-0003 do modelo). revisar: manter → selo vira "confirmado"; corrigir → troca o texto,
     selo "confirmado"; retirar → status "retirado".
3. triagem/__init__.py — processar(eventos, agora_utc) de verdade:
   - Para cada evento: db.salvar_evento; se novo → triar → modo do tipo → decidir_destino →
     ciclo.publicar; se repetido → ciclo.atualizar. No fim: ciclo.encerrar e reduzir_autonomia.
   - Triagens de eventos novos em paralelo (ThreadPoolExecutor, até 4), para um minuto com
     vários eventos não passar de ~10 s. Exceção num evento não derruba os outros nem o laço
     do Nickolas: loga e segue.
   - Agrupamento: se a triagem trouxe `agrupa`, os outros id_evento não geram cartão próprio.
   - Grava em cada cartão/alerta o modo vigente e o motivo_destino.

Regras: não edite fora de triagem/ nem docs/CONTRACTS.md. Commits `feat(triagem): ...`,
`git pull --rebase` antes do push.

Critérios de aceite (rode e me mostre; pode usar stub de triar com confiança fixa onde
precisar tornar o teste determinístico, mas mostre também um caso com o agente real):
- [ ] Com comboio em "assistido", processar um evento de comboio → cartão em /fila "subiram",
      nada em /avisos.
- [ ] POST /modos comboio → supervisionado; processar outro comboio com confiança ≥ 0,80 e
      qualidade boa → aparece em /avisos com selo "automatico" SEM nenhum POST /decisao, e um
      cartão em "revisar".
- [ ] Mesmo modo, confiança 0,60 → sobe com motivo_destino citando a confiança.
- [ ] Triagem com seguranca=true em modo autônomo → cartão em "criticos", nada publicado.
- [ ] Triagem simulada em supervisionado → sobe, não publica.
- [ ] Reprocessar o mesmo evento com previsão diferente → alerta atualizado (atualizado_em
      muda, publicado_em não), nenhum cartão novo.
- [ ] Dois minutos de processar sem o evento → alerta "encerrado" e fora de /avisos.
- [ ] Revisar → retirar tira o alerta de /avisos; manter muda o selo para "confirmado".
- [ ] Forçar concordância < 0,70 nas últimas 10 decisões de um tipo em supervisionado →
      o tipo desce para assistido com operador "agente" e motivo no histórico.
- [ ] Um processar com 5 eventos novos termina em < 15 s com o agente real.
- [ ] Ponta a ponta pelo laço do Nickolas (quando o 1.2 existir): avançar o relógio no replay
      gera triagens no banco sem chamar nada à mão. Se o 1.2 ainda não existir, mostre com
      eventos de GET /rt/linha/371/eventos chamados à mão.
```

---

## Prompt 2.4 — decisoes.csv, indicadores e proposta de subir de modo (até 15h30)

```
Você está na frente 2 (Triagem e Secretaria) do hackathon 1565 Builders Day. Dono: Matheus.
Leia: CLAUDE.md, docs/CONTRACTS.md (formatos de /modos e /indicadores, CONGELADO),
docs/EVENTO.md (o decisoes.csv pesa na nota), docs/PIPELINE.md (seção "6. Operador" e
"Modos de autonomia"), builders-day-rio/mobilidade/referencias/modelo-decisoes.csv e o
código de triagem/ (db.py, router.py, modos.py).

Tarefa 2.4: exportar o decisoes.csv do banco, calcular os indicadores de verdade e propor
subir de modo depois de 10 decisões.

Arquivos: triagem/exportar.py, triagem/indicadores.py, e as rotas GET /modos e
GET /indicadores em triagem/router.py passam a usar indicadores.py.

1. triagem/exportar.py — `python3 -m triagem.exportar --saida entregas/decisoes.csv`
   - Cabeçalho EXATAMENTE igual a modelo-decisoes.csv:
     id_evento,avaliado_em,modelo_triagem,confianca_triagem,recomendacao,texto_sugerido,
     justificativa,decisao_humana,operador,decidido_em,texto_final
   - Só linhas com decisão de uma pessoa (cartões de "subiram" e "revisar"). Decisão do
     operador "agente" ou cartão sem decisão não entra. Casos críticos não entram (vão para
     acoes.csv, na 2.5).
   - Mapeamento: aceitar/manter → "aceitou"; ajustar/corrigir → "ajustou";
     rejeitar/retirar → "rejeitou".
   - Um id_evento por linha (se houver mais de uma decisão, vale a última). Datas UTC com "Z",
     confiança com 2 casas, IDs como texto, CSV com aspas onde precisar (módulo csv).
   - texto_final vazio quando a decisão foi aceitar um nao_avisar (como ev-0002 do modelo).
   - Opção `--eventos-ids entregas/eventos.csv`: avisa (stderr) quais id_evento do decisoes.csv
     não existem no eventos.csv do Nickolas — os dois arquivos precisam casar.
   - Não comite em entregas/ (pasta do Igor): o Igor gera a versão final na 4.5. Só me diga
     o comando.
2. triagem/indicadores.py
   - concordancia = decisões aceitou ÷ decisões humanas (aceitar e manter contam; ajustar,
     corrigir, rejeitar e retirar não).
   - retirada = alertas com selo automático retirados ÷ alertas automáticos revisados.
   - tempo_ate_alerta_s = mediana de (criado_em do cartão ou publicado_em do alerta,
     o que vier primeiro) − detectado_em do evento, em segundos, no relógio simulado.
     É o "alerta disponível para triagem" do Anexo; a meta é ≤ 120 s.
   - previsao_2min: lê de um arquivo de métrica medida (ex.: modelagem/metricas.json do Igor,
     se existir) e, se não existir, usa 0.771 com a origem "teste cego v1, modelagem/README.md"
     num campo extra só no log. Não é número ao vivo e não pode ser apresentado como tal.
   - n_decisoes = total de decisões humanas.
   - Por tipo (para /modos): concordancia, retirada e n nas últimas 10 decisões (janela da
     demo; constante JANELA_DEMO = 10, e a real seria 30).
   - proposta: se n ≥ 10, concordância ≥ 0,85 e retirada ≤ 0,05 e o modo atual não é o
     último → proposta = próximo modo (assistido → supervisionado → autonomo), respeitando
     o teto (proposta acima do teto continua aparecendo, porque é o operador quem sobe o teto).
     Senão proposta null. A proposta só aparece; quem confirma é o POST /modos do operador.
3. GET /modos e GET /indicadores com esses cálculos, no formato exato do contrato.
4. `python3 -m triagem.simular_operador --n 12 --tipo comboio` (só para ensaio, nunca para a
   entrega): decide os cartões pendentes como operador "ensaio", para mostrar a proposta
   aparecendo. Linhas do operador "ensaio" NÃO entram no decisoes.csv (filtro no exportar).

Critérios de aceite (rode e me mostre):
- [ ] `python3 -m triagem.exportar --saida /tmp/x.csv` gera um CSV cujo cabeçalho é idêntico
      ao do modelo (mostre `diff <(head -1 modelo) <(head -1 /tmp/x.csv)` vazio).
- [ ] Carregar o CSV com pandas lendo tudo como texto: nenhuma linha sem decisao_humana ou
      operador; decisao_humana ∈ {aceitou, ajustou, rejeitou}; id_evento únicos.
- [ ] Um ajuste feito pela tela/rota aparece como "ajustou" com o texto_final do operador.
- [ ] GET /indicadores devolve as 5 chaves do contrato com números (nada null depois de
      algumas decisões); tempo_ate_alerta_s usa o relógio simulado.
- [ ] Depois de 10 decisões "aceitar" em comboio, GET /modos mostra comboio com
      proposta "supervisionado"; com 3 rejeições nas 10, proposta null.
- [ ] POST /modos confirmando a proposta muda o modo e a proposta passa para o próximo degrau
      só depois de mais 10 decisões.
- [ ] Decisões do operador "ensaio" e "agente" ficam fora do CSV.
```

---

## Prompt 2.5 — Caso crítico com solução proposta e casos parecidos (PRIMEIRO CORTE, até 15h30)

```
Você está na frente 2 (Triagem e Secretaria) do hackathon 1565 Builders Day. Dono: Matheus.
ATENÇÃO: esta é a primeira tarefa da lista de corte. Só comece se 2.1 a 2.4 estiverem prontas
e o checkpoint das 14h30 passou. Se às 15h30 não estiver pronta, pare e me avise.
Leia: CLAUDE.md, docs/PIPELINE.md (seção "Casos críticos: a solução já vem pronta" e a tabela
de soluções padrão), docs/CONTRACTS.md (Cartão da fila: solucao_proposta e casos_parecidos;
Decisão: enviar | nao_enviar | outra), docs/EVENTO.md (regra que desclassifica resultado fixo
apresentado como ao vivo) e o código de triagem/.

Tarefa 2.5: um caso crítico na fila do operador, "veículo parado com lentidão no sentido",
com a solução já proposta, os casos parecidos e a decisão em 1 clique.

Arquivos: triagem/criticos.py, triagem/solucoes_padrao.py; ganchos pequenos em
triagem/__init__.py e router.py. Não edite agente.py/ferramentas.py: se precisar que o modelo
preencha a solução, me diga o que mudar e eu passo ao agente B.

1. triagem/solucoes_padrao.py — a tabela de soluções padrão do PIPELINE como dados
   (sinal, leitura provável, tipo de envio, texto do alerta público). Comentário dizendo que
   é proposta inicial a validar com quem opera.
2. triagem/criticos.py
   - Detecção do sinal "veículo parado com lentidão no sentido": evento de atraso por
     retenção (parado ≥ 3,5 min no meio do trajeto) na mesma linha e sentido em que o estado
     da linha mostra índice de lentidão ≥ 1,65 (ou um atraso de corredor no mesmo minuto).
     Com isso a classe vira "critico" mesmo que o modelo tenha dito rotina (o código manda;
     o modelo não rebaixa um crítico).
   - solucao_proposta = {"situacao": frase com a evidência (veículo, há quanto tempo parado,
     índice de lentidão, ponto), "envio": "Agente de trânsito no local", "local": ponto/trecho
     com stop_id e coordenadas, "alerta_publico": texto pronto de atraso, "origem":
     "casos_parecidos" | "tabela_padrao"}.
   - casos_parecidos = acoes anteriores do mesmo tipo de sinal e linha (e, se houver poucas,
     de qualquer linha), com decisão, quem decidiu e o que aconteceu. Sem histórico: lista
     vazia e o cartão diz "sem casos anteriores".
   - POST /decisao com enviar | nao_enviar | outra num cartão crítico → db.registrar_acao
     (id_evento, sinal, envio proposto, decisão, operador, decidido_em, texto_final). Enviar
     publica o alerta público com selo "confirmado". O sistema registra; NÃO despacha nada.
   - `python3 -m triagem.exportar_acoes --saida triagem/acoes.csv` (registro nosso, fora da
     entrega oficial).
3. Para a demo: procure no replay do caso-adicional (e nas fontes linha-629, linha-557…)
   um minuto em que o sinal aparece de verdade e anote fonte + hora em triagem/DEMO.md.
   Se não existir em nenhum replay, crie um gatilho de demo explícito que injeta o evento com
   simulado: true e rótulo "SIMULADO" no cartão e no alerta. Nunca apresentar um caso
   injetado como se fosse ao vivo (desclassifica).

Critérios de aceite (rode e me mostre):
- [ ] Um evento com o sinal gera cartão em /fila "criticos" com solucao_proposta completa
      (situação com números vindos do estado da linha, envio, local, alerta_publico, origem).
- [ ] Sem histórico, casos_parecidos = [] e origem "tabela_padrao"; depois de decidir 1 caso,
      o próximo do mesmo sinal traz esse caso em casos_parecidos e origem "casos_parecidos".
- [ ] enviar → linha em acoes, alerta em /avisos com selo "confirmado"; nao_enviar → linha em
      acoes, nada publicado; "aceitar" num cartão crítico → 422.
- [ ] Em modo autônomo o caso continua indo para "criticos" (nunca publica sozinho).
- [ ] O caso crítico NÃO aparece no decisoes.csv.
- [ ] triagem/DEMO.md diz como reproduzir o cartão na demo (fonte, hora do relógio, cliques)
      e se é real do replay ou SIMULADO.
```

---

## Checklist da frente para o checkpoint das 14h30

- [ ] Nickolas incluiu `triagem.router` no `monitor_rt/api.py` e o laço chama `triagem.processar`.
- [ ] Pelo link público: avançar o relógio → evento → triagem com ferramentas → cartão em `/fila` → decisão do Ian na tela → alerta em `/avisos` → passageiro vê.
- [ ] `ANTHROPIC_API_KEY` está no `.env` do servidor (não no repo).
- [ ] O Ian sabe que os campos de `/fila` e `/avisos` estão iguais ao contrato (mandar o `curl` de exemplo).
