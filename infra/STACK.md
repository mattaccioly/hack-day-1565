# Deploy proposto: Vercel + Railway + Supabase

## Responsabilidades

| Serviço | Responsabilidade |
| --- | --- |
| Vercel | Telas do operador e passageiro; chamadas HTTPS para a API |
| Railway | Container FastAPI, ferramentas de tempo real, relógio/replay e agentes |
| Supabase | PostgreSQL para eventos, triagens, decisões, alertas e feedback; Auth para contas e sessões |

Fluxo: navegador → telas Vercel → API Railway → PostgreSQL Supabase. A rede GTFS processada e os perfis históricos podem ser carregados do Supabase na inicialização; GPS de replay e arquivos de avaliação continuam locais. As chaves Anthropic, Fogo Cruzado e credenciais do banco ficam no backend.

O banco e a autenticação Supabase estão configurados. As migrações estão em `supabase/migrations/`. `triagem/db.py` usa PostgreSQL quando `DATABASE_URL` está definida; sem ela mantém SQLite para desenvolvimento local. O adaptador preserva as funções usadas pelos agentes. As rotas de triagem e as telas das demais frentes ainda precisam ser integradas ao checkout principal.

## Railway

1. Criar ou selecionar o projeto e serviço da API, usando este repositório.
2. Manter a raiz do serviço na raiz do repositório e selecionar `/infra/railway.json` como arquivo de configuração. Ele aponta para `infra/Dockerfile` e `/health`.
3. Garantir que `builders-day-rio` esteja preenchido no contexto enviado ao build. Se o checkout Git do provedor não resolver o submódulo, preparar um checkout recursivo e enviar esse contexto pela CLI ou publicar a imagem via CI. O build falha com uma mensagem explícita se os dados faltarem.
4. Manter uma réplica, sem suspensão automática enquanto o laço contínuo estiver ativo. O comando da imagem já usa um worker e lê `PORT`.
5. Cadastrar `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` e `CORS_ORIGINS`, além das chaves dos agentes. `SUPABASE_SECRET_KEY` fica restrita ao backend e é usada pelo verificador de integração; não é necessária no navegador nem na autenticação das requisições.
6. Gerar o domínio HTTPS e conferir `/health`, `/docs` e o replay antes de ligar as telas.

Não é necessário ter Docker instalado no computador para o Railway construir a imagem. A imagem ainda precisa passar pelo primeiro build remoto.

## Supabase

Projeto conectado: `xcpguncdfvshvhfeuepj`. Migrações aplicadas: banco operacional, perfis, rotinas com RLS e permissões do event trigger. As tabelas operacionais só podem ser acessadas pelo backend; perfis são legíveis apenas pelo próprio usuário, e rotinas só podem ser lidas ou alteradas por seu dono.

No `.env`, use `DATABASE_URL` com a URI real de **Connect → Session pooler**, incluindo a senha PostgreSQL. A chave `SUPABASE_SECRET_KEY` é uma chave HTTP e não substitui a senha do banco. Caracteres especiais da senha precisam de percent-encoding na URI. A conexão exige TLS. O arquivo `.env` está ignorado pelo Git.

`/conta` oferece cadastro, login, logout e recuperação de senha. `GET /auth/config` expõe somente URL e chave pública; `GET /auth/me` valida a sessão no Supabase e lê o papel de `perfis`, que o usuário não pode editar. `GET/POST /rotinas` salva a rotina da conta, usando o JWT do próprio usuário e RLS.

`/fila`, `/decisao`, `/modos`, `/rt/cco/*` e alterações em `/relogio` exigem `Authorization: Bearer <access_token>` de operador ou administrador. Consultas de transporte e leitura do relógio continuam públicas. O middleware protege essas rotas mesmo quando seus roteadores forem integrados posteriormente. Ao registrar decisões, use a identidade validada em `request.state.usuario` para atribuir o operador; o campo textual enviado pelo cliente não comprova identidade. Chamadas HTTP de agentes a rotas protegidas também precisam encaminhar a sessão do operador.

Todo cadastro começa como passageiro, inclusive quando alguém envia `papel=admin` nos metadados. Para liberar um operador depois que ele criar a conta, execute no SQL Editor (substitua o e-mail):

```sql
UPDATE public.perfis
SET papel = 'operador'
WHERE id = (SELECT id FROM auth.users WHERE email = 'email-do-operador@exemplo.com');
```

Antes de publicar, cadastre a URL real das telas em **Authentication → URL Configuration → Site URL / Redirect URLs**, incluindo o callback `/conta`, e configure o envio de e-mails de confirmação/recuperação. O domínio ainda não está definido neste checkout. O verificador usa contas confirmadas temporárias e não envia e-mails.

Validação local (sem rede):

```bash
python -m unittest autenticacao.test_auth -v
```

Validação no projeto conectado (requer as variáveis do `.env`; cria e remove duas contas temporárias):

```bash
python -m infra.verificar_supabase
```

## Vercel

A pasta `web/` ainda não existia quando esta preparação foi escrita. Configurar o projeto quando a frente de telas entregar seu framework e comando de build; a raiz deve corresponder ao projeto frontend real. Não há `vercel.json` ativo para uma estrutura ainda não definida.

O frontend precisa de uma URL base para a API Railway, usando a variável que seu framework e código definirem. A URL é pública; as chaves privadas ficam no backend. Alinhar as origens permitidas no CORS da API com o domínio de produção e a política escolhida para previews. Hoje `monitor_rt/api.py` permite todas as origens.

## Ordem de integração

1. API Railway respondendo `/health` e replay.
2. Executar o verificador Supabase e integrar as rotas da frente de triagem usando `triagem/db.py`.
3. Telas Vercel consumindo a API.
4. Conferir pelo link público: evento → triagem → decisão → aviso ao passageiro, e persistência após reiniciar a API.

SQLite permanece disponível somente quando `DATABASE_URL` está ausente. Em produção, defina a URI do Supabase para que as gravações persistam fora do container.

Referências oficiais: [Railway: configuração em código](https://docs.railway.com/config-as-code/reference), [Railway: Dockerfile](https://docs.railway.com/builds/dockerfiles), [Supabase: conexões PostgreSQL](https://supabase.com/docs/guides/database/connecting-to-postgres) e [Vercel: configuração do build](https://vercel.com/docs/builds/configure-a-build).

## Transferência das bases de referência

Centralizamos a rede usada pelo app no schema privado `referencia`: pontos, linhas, traçados com geometria completa e de exibição, sequência de paradas, frequências e perfis históricos por trecho e por linha. As tabelas operacionais `public.eventos`, `public.decisoes` etc. continuam separadas; a importação não cria ocorrências nem decisões fictícias.

A origem é o `gtfs_schedule.zip` do submódulo e os arquivos de chegadas históricas de 07, 14 e 21/11. A importação reconstrói o índice em cache temporário, registra os SHA-256 das fontes e confere todas as linhas transferidas por contagem e hash. A versão só é ativada ao fim da mesma transação; uma falha reverte toda a tentativa. Repetir a mesma importação confere a versão existente sem duplicar dados. Versões anteriores são preservadas.

```bash
# Inspecionar o que será transferido, sem rede nem alterações no banco:
python -m infra.importar_referencia --planejar
# Importar e ativar após validar a leitura integral:
python -m infra.importar_referencia --aplicar --relatorio supabase/importacao_referencia.json
# Conferir o carregamento no app e executar o replay:
python -m infra.verificar_referencia
```

Use `REDE_FONTE=supabase` no backend para carregar a versão ativa durante a inicialização. Depois disso, cálculos e buscas usam os índices em memória. `REDE_VERSAO=<hash>` permite fixar uma versão; ao alterá-la ou ativar uma nova, reinicie os processos para atualizar o índice em memória. `REDE_FONTE=arquivos` mantém o caminho de desenvolvimento com arquivos/cache. Quando a fonte selecionada é Supabase, falhas de conexão são reportadas; não há troca silenciosa para outra versão local. `/health` informa `rede_fonte` e `rede_versao`.

Os números e hashes da transferência estão em `supabase/importacao_referencia.json`. IDs de linhas e pontos permanecem texto, incluindo zeros à esquerda. O carregamento preserva os arrays de geometria e a precisão numérica do índice original. O schema não é exposto ao navegador; o acesso segue pela API do app.

O conjunto é a **rede operacional processada**, e não uma cópia integral de todas as tabelas do GTFS. Tarifas e campos que o app não utiliza não foram importados. VLT não consta no GTFS fornecido: o catálogo fixo e o processamento ao vivo permanecem no código existente.

GPS bruto, casos de replay, gabaritos de validação/teste e CSVs de entrega continuam nos arquivos existentes. Eles não são necessários no banco operacional. O perfil histórico importado inclui 21/11, como já fazia o monitor operacional; não deve ser usado para alegar desempenho no teste cego dessa mesma data. A modelagem mantém seu protocolo de treino/avaliação separado.

Validação em 28/11: carga e leitura integral por hash, reexecução sem duplicar, reconstrução dos índices espaciais e smoke de `/health`, previsão, replay e alternativas passaram usando a versão importada. O `.env` local foi configurado com `REDE_FONTE=supabase`; configure a mesma variável no Railway ao publicar e reinicie o serviço para carregar a rede.
