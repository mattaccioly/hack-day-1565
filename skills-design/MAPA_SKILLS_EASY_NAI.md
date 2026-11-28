# Mapa de Skills — EA$Y hoje, NAI amanhã

Instalado em 23/11/2026 a partir da pasta `EASY SITE COMPLETO\SKILLS DESING`.
Nenhum arquivo do projeto EA$Y ou da NAI foi alterado.

## 1. O que foi instalado

São três pacotes (plugins), cada um com um botão de aceitar no chat:

| Pacote | O que tem | Tamanho |
|---|---|---|
| **easy-nai-design-kit** | 31 skills: design e UX, movimento, React/Next, publicação, testes, textos | 3 MB |
| **easy-nai-taste** | 1 skill: tasteskill (sites institucionais e landing pages sem "cara de IA") | 30 MB |
| **easy-nai-marketing-video** | 55 skills: vídeo com IA, edição de vídeo e áudio, imagem, vetor, legendas, motion, e-mail marketing | 4 MB |

Depois de aceitos, os três ficam na sua conta Claude: funcionam no computador (Cowork), no chat e no celular.
Cópias de segurança dos dois pacotes ficaram em `SKILLS DESING\_PACOTES_INSTALACAO\`.

**Onde cada skill roda:** quase todas são guias de conhecimento e funcionam em qualquer lugar.
As que rodam programas (marcadas com 💻 abaixo) funcionam melhor no computador, porque precisam de Node, Chrome ou de uma ferramenta instalada.

## 2. Como usar

Basta pedir em português citando o nome da skill. Exemplos:
- "Use a skill **impeccable** e faça um **audit** da página EASY Quant."
- "Com a **review-animations**, revise as animações do ranking."
- "Rode a **web-design-guidelines** no index_factor_hosp.html."

Para chamar direto: `/easy-nai-design-kit:impeccable audit` (o nome do pacote vem antes dos dois-pontos).
Em dúvida sobre qual usar, peça: "Qual skill do kit serve para ___?" (a **ask-emil** faz essa triagem nas skills de movimento e UI).

**Regra que vale para todas:** as regras da marca vêm primeiro. Na EA$Y o verde é a cor predominante em tabelas, quadros e ícones; diga isso no pedido sempre que a skill for mexer em cor. A impeccable segue o que o pedido define ("the brief wins").

## 3. Mapa por objetivo

### A. Revisar e profissionalizar o que já existe (EASY Quant, Factor, Social Invest)

| Skill | Para que serve | Pedido de exemplo |
|---|---|---|
| **impeccable** 💻 | Diretor de design completo, com 24 comandos: `audit` (acessibilidade, performance, responsivo), `critique` (nota de UX), `polish` (acabamento final), `layout`, `typeset`, `clarify` (textos de botões e erros), `harden` (erros, casos extremos), `onboard` (primeiro acesso e telas vazias), `adapt` (celular), `optimize` | "impeccable polish na página EASY Quant, sem trocar o verde" |
| **web-design-guidelines** | Checklist da Vercel de boas práticas de interface; devolve a lista de problemas com arquivo e linha | "Revise o EASY Quant contra a web-design-guidelines" |
| **modern-web-guidance** | Guias do time do Chrome: acessibilidade, performance, formulários, CSS moderno | "Use a modern-web-guidance para deixar o simulador acessível" |
| **break-ui** | Testa a tela com dados extremos (nomes enormes, zero itens, valores gigantes, emoji) | "Quebre a tabela do ranking com dados extremos" |
| **mobile-native** | Ajustes para o site parecer aplicativo no celular (100vh, zoom em campos, toque) | "Deixe o Portfólio com cara de app no celular" |
| **emil-design-eng** | Os detalhes invisíveis que deixam a interface caprichada | "Revise os botões e cards com a emil-design-eng" |

### B. Identidade visual e design system da NAI

| Skill | Para que serve | Pedido de exemplo |
|---|---|---|
| **impeccable** (`init`, `document`, `extract`) | Cria PRODUCT.md e DESIGN.md, extrai cores, fontes e componentes do código atual para um sistema de design | "impeccable document no EASY Quant para virar base do DESIGN.md da NAI" |
| **design-md-referencias** | 70+ DESIGN.md de produtos como Stripe, Mercury, Revolut, Linear e Vercel, como modelo de estrutura | "Monte o DESIGN.md da NAI usando a estrutura de Mercury e Stripe como referência" |
| **learn-taste** | Transforma as suas correções de design em regras fixas no DESIGN.md | "Guarde as correções de hoje como regras com a learn-taste" |
| **apple-design** | Princípios da Apple de movimento físico e fluido, traduzidos para web | "Aplique a apple-design no menu lateral" |

### C. Site institucional e landing pages (NAI e páginas públicas da EA$Y)

| Skill | Para que serve | Pedido de exemplo |
|---|---|---|
| **design-taste-frontend** (pacote easy-nai-taste) 💻 | Sites de empresa no nível de figma.com, com biblioteca de efeitos, ícones, fundos e checagem no navegador | "Crie a landing page da NAI com a design-taste-frontend" |
| **impeccable** (modo Persuade, `bolder`, `delight`, `overdrive`) | Página de venda com personalidade | "impeccable bolder na home da EA$Y" |
| **prototype** | Cria várias versões diferentes de um bloco e mostra um seletor para escolher a melhor | "Faça 4 versões do hero da NAI com a prototype" |

### D. Animações e movimento

| Skill | Para que serve |
|---|---|
| **animate** | Cria uma animação do zero tomando as decisões certas (curva, duração, interrupção) |
| **choreograph** | Coordena vários elementos que se movem juntos (cards do feed, gráficos entrando) |
| **find-animation-opportunities** | Só aponta onde faltaria movimento, com valores exatos; não mexe no código |
| **review-animations** | Revisão exigente das animações existentes |
| **improve-animations** | Auditoria e plano priorizado de melhorias de movimento |
| **remove-animations** | Remove animações que atrapalham (em dados financeiros, atalhos, telas usadas o tempo todo) |
| **animation-performance** | Resolve animação travando ou pesada |
| **animation-vocabulary** | Descubra o nome técnico de um efeito ("aquele quique quando abre") |
| **gestures** | Arrastar, deslizar e gavetas no celular |

Pedido de exemplo: "find-animation-opportunities no EASY Quant, sem animar números de cotação".

### E. Migração para a NAI em React/Next

| Skill | Para que serve |
|---|---|
| **vercel-react-best-practices** | Regras de performance de React e Next.js da Vercel |
| **vercel-composition-patterns** | Como organizar componentes para o código crescer sem bagunça |
| **vercel-react-view-transitions** | Transições suaves entre páginas e estados |
| **pick-ui-library** | Escolhe a biblioteca certa (gráficos, tabelas grandes, toasts, menus) |
| **ask-sonner** | Guia da biblioteca de avisos (toasts) Sonner |
| **astryx** 💻 | Design system da Meta (React 19 + StyleX); instala o comando `astryx` quando for usado |

### F. Publicação, performance e testes

| Skill | Para que serve |
|---|---|
| **deploy-to-vercel** 💻 | Publica o site e devolve o link (alternativa ao Firebase para a NAI) |
| **vercel-cli-with-tokens** 💻 | Publicação e variáveis de ambiente na Vercel usando token |
| **vercel-optimize** 💻 | Reduz custo e melhora velocidade de projetos já publicados na Vercel |
| **playwright-cli** 💻 | Abre o site num navegador automático, clica, preenche e grava testes: ideal para conferir cada versão do EASY Quant antes de publicar |

### G. Textos

| Skill | Para que serve |
|---|---|
| **writing-guidelines** | Revisa textos e documentação pelo guia de escrita da Vercel (busca as regras na internet a cada uso) |
| **impeccable clarify** | Melhora rótulos, botões e mensagens de erro |

### H. Marketing, vídeo, motion e redes sociais (pacote easy-nai-marketing-video)

**Produção de vídeo com IA (37 skills, open-higgsfield).** 💻 Todas precisam de um servidor ComfyUI: placa de vídeo no computador, Google Colab ou ComfyUI alugado. Os modelos são de código aberto e baixados por você; nenhuma skill cobra por uso, o custo é só a máquina. Há pausas para a sua aprovação no roteiro, nos planos e no gasto.

| Skill | Para que serve |
|---|---|
| **video-director** | A diretora: de uma frase ("vídeo de 30 s apresentando a NAI") até o filme pronto; chama as outras |
| **story-bible** · **shot-planning** | Roteiro, personagens, estilo e lista de cenas com custo e tempo estimados |
| **flux3-klein-stills** · **image-edit** · **relighting** · **background-matte** · **still-qa** | Imagens-chave, edição, luz, recorte de fundo e checagem de qualidade |
| **ltx25-image-to-video** · **camera-control** · **camera-lens-lut** · **control-to-video** · **audio-driven-motion** · **restyle** · **one-take-vfx** · **shot-transitions** · **frame-interpolation** | Animar imagens, movimentos de câmera, cor de cinema, efeitos, transições, câmera lenta |
| **voiceover** · **music-sfx** · **lip-sync** | Narração em português, trilha e efeitos sonoros, personagem falando |
| **subtitles-captions** · **reframe-aspect** · **film-assembly** · **video-upscale** · **shot-qc** · **continuity-check** | Legendas, versão 9:16 para TikTok/Reels, montagem final, nitidez e controle de qualidade |
| **comfyui-connect** · **comfyui-preflight** · **google-colab-runner** · **multi-gpu-dispatch** | Ligação com o ComfyUI e execução no Google Colab |
| **video-inpaint-remove** · **character-swap-h3** · **image-to-3d** · **lora-training** · **previs-control-passes** · **ltx-iclora-utils** · **effect-recipe-read** | Recursos avançados: remover objetos, trocar personagem, 3D, treinar o estilo visual da marca |

Atenção: **character-swap-h3** e **lip-sync** mexem com rosto e voz. Use só com pessoas que autorizaram por escrito e nunca com figuras públicas. Em vídeo da EA$Y ou da NAI sobre investimentos, a regra educacional continua valendo no roteiro e na narração.

**Edição, design e divulgação (18 skills, CLI-Anything).** 💻 Cada uma instala uma ferramenta de linha de comando (pip) e, quando é o caso, pede o programa no computador.

| Skill | Para que serve | Precisa de |
|---|---|---|
| **cli-hub-matrix-video-creation** | Mapa de produção de vídeo: escolhe a ferramenta certa para cada etapa | — |
| **cli-hub-matrix-image-design** | O mesmo para peças de imagem (posts, banners, carrosséis) | — |
| **cli-hub-meta-skill** | Catálogo para achar e instalar outras ferramentas | — |
| **cli-anything-kdenlive** · **cli-anything-shotcut** | Edição de vídeo | Kdenlive ou Shotcut |
| **cli-anything-openscreen** · **cli-anything-obs-studio** | Gravação e edição de tela (demonstração do EASY Quant, tutoriais) | OBS / Openscreen |
| **cli-anything-videocaptioner** | Transcreve, traduz e queima legenda no vídeo | — |
| **cli-anything-audacity** | Áudio e narração | Audacity |
| **cli-anything-gimp** · **cli-anything-krita** · **cli-anything-inkscape** | Imagem, ilustração e vetor (logo e peças da NAI) | o programa |
| **cli-anything-comfyui** | Fila de geração de imagens no ComfyUI | ComfyUI |
| **cli-anything-mermaid** · **cli-anything-drawio** | Diagramas e fluxos (apresentações comerciais) | draw.io para o segundo |
| **cli-anything-mailchimp** | Campanhas de e-mail marketing | sua chave Mailchimp |
| **cli-anything-minimax** | Narração por voz sintética (pago, por uso) | sua chave MiniMax |
| **cli-anything-anygen** | Slides, documentos e páginas por IA (pago, por uso) | sua chave AnyGen |

**Já estavam na sua conta e se somam a este kit:** video-making, video-use, manim-video (animação de gráficos e explicações financeiras), hyperframes-music e hyperframes-captions (legenda e música em vídeo), ads-create, ads-creative, ads-dna, ads-landing e copywriting.

Pedido de exemplo: "Com a video-director, faça um vídeo de 30 s em 9:16 apresentando a NAI, narração em português, legendado, roteiro para eu aprovar antes."

## 4. Sequência sugerida

0. **Próxima conversa:** colar o prompt da OP-13 (`REDE_NEURAL_EASY/OPERACOES/PROMPT-OP13-EASY-QUANT-FRONTEND.md`, também no Projeto).
1. **Agora (fechamento do EASY Quant):** impeccable `critique` → `audit` → `polish`; depois web-design-guidelines e break-ui na tabela e nos filtros; playwright-cli para conferir antes de publicar.
2. **Base da NAI:** impeccable `document` no EASY Quant + design-md-referencias para escrever o DESIGN.md da NAI quando o branding estiver pronto; learn-taste para fixar as suas correções.
3. **Site da NAI:** design-taste-frontend ou impeccable (Persuade) + prototype para escolher o hero.
4. **Plataforma em React:** vercel-react-best-practices, vercel-composition-patterns, pick-ui-library; publicar com deploy-to-vercel; otimizar com vercel-optimize.

## 5. Ajustes de segurança feitos

- **impeccable:** entrou só a skill. Ficaram de fora os gatilhos automáticos que rodavam um programa baixado do GitHub a cada edição e ao fim de cada resposta. O comando dela baixa o motor do GitHub na primeira vez que for usado, conferindo a assinatura; sem ele, a skill lê as referências direto.
- **design-taste-frontend:** removi o gatilho que rodava a checagem no navegador (até 10 min) ao fim de toda resposta. A checagem continua disponível quando você pedir.
- Nenhuma skill do kit pede senha, chave ou envia dados para fora. As da Vercel só usam token se você mesmo configurar.

## 6. Guardadas na pasta, mas não habilitadas

Continuam nos zips originais em `SKILLS DESING` e podem entrar num pacote quando fizer sentido. Fora do kit porque não servem ao site ou dependem de programas que não existem no chat:

| Origem | Quantas | Por que ficou de fora |
|---|---|---|
| CLI-Anything | ~75 | As 18 de marketing, vídeo, imagem e diagramas entraram no easy-nai-marketing-video. Ficaram as de 3D, CAD, jogos, música em partitura, depuração e ferramentas de servidor. Podem valer depois: obsidian (segundo cérebro), n8n, zotero |
| agent-desktop | 6 | Automação do desktop; precisa de um programa próprio instalado |
| modern-web-guidance-src | 13 | Skills internas de manutenção daquele repositório |
| skills-main | 2 | write-swift e animate-expo (apps iOS e React Native) |
| agent-skills-main | 1 | react-native-skills (app nativo, não planejado) |
| modern-web-guidance | 1 | chrome-extensions (extensões do Chrome) |
| playwright-cli, impeccable | — | Skill de manutenção do repositório e cópias da impeccable para outros editores |
| xtool | 0 | Ferramenta de apps iOS, sem skills |
| SKILL.md solto na pasta | 1 | É a mesma web-design-guidelines, já incluída com as regras completas |

Para habilitar alguma: "Adicione a skill ___ ao easy-nai-design-kit".

## 7. Observação

Ficou uma sobra de compactação (cópia incompleta, 3 MB) em `_PACOTES_INSTALACAO\_to_delete\zipISPdy`. Pode apagar.
