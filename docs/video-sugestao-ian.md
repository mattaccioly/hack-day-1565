# SUGESTÃO DO IAN — Prompt do vídeo de demonstração do Já Chego

> **Status:** sugestão do Ian (28/11, 14h40), para comparar com as sugestões do Nicholas e do Igor. Ainda não é o plano escolhido pelo time.
> Executar só quando o front estiver finalizado e o time tiver decidido o plano.

> Copie tudo abaixo da linha e cole na próxima conversa.
> Antes de colar, preencha os 2 campos em [COLCHETES].

---

Vamos produzir agora o vídeo de demonstração do **Já Chego** para o Builders Day Rio (trilha Mobilidade da Prefeitura). O front-end está finalizado e na `main`.

**Dados para preencher:**
- Link público do app: [URL_RAILWAY]
- Áudio: **sem narração**. O vídeo é explicado só por legendas na tela, com música de fundo baixa.
- Horário-limite para o vídeo estar pronto: [EX.: 17h05]

## Regras de trabalho (economia de tokens)
- Responda no chat só com o mínimo (status em 1–2 linhas). Tudo o que for longo (roteiro, decisões, relatórios) vai em arquivos `.md` na pasta `C:\Users\ianpe\Downloads\CLAUDE\1565\video\`.
- Não sou programador: instruções simples e prontas para copiar e colar.
- Use uma lista de tarefas e me mande o primeiro rascunho do vídeo assim que existir, para eu corrigir cedo.
- **Não mexa no código do app** nem faça commit no repositório sem eu pedir.

## Contexto (leia antes de começar, nesta ordem)
Pasta do projeto: `C:\Users\ianpe\Downloads\CLAUDE\1565\hack-day-1565\`
1. `anexo-i-desafio-rio-2025.md` → as **dores oficiais** do desafio (o vídeo precisa resolver estas dores na tela)
2. `docs/RESUMO-FRENTES.md` → o que cada frente fez e as rotas da API
3. `pitch/ROTEIRO.md` → números do modelo (81% ≤ 2 min; 95,6% até 5 min; erro médio 1,3 min; linha de base 40%) e a ideia de vídeo do Igor
4. `triagem/DEMO.md` → **caso crítico real** do replay: linha 483, relógio `2026-11-21T14:04:00Z` (11:04 no Rio), ponto Rodrigues Alves. Seguir os cuidados descritos lá (não dar zoom na trajetória do veículo; dizer "o detector marcou o veículo como parado")
5. `docs/marca/DESIGN.md` + `docs/branding.md` → identidade visual
6. Telas de referência: `Já Chego – Marca e Protótipos-png/` e `../Claude outputs/*.png`
7. Front: `web/` (passageiro, gestao, operador)

## Skills a usar
- **Locais (instalar dos pacotes em `C:\Users\ianpe\Downloads\CLAUDE\1565\SKILLS\SKILLS DESING\_PACOTES_INSTALACAO\`):**
  - `easy-nai-design-kit.plugin` → `choreograph`, `animation-performance`, `design-md-referencias`, `web-design-guidelines`
  - `easy-nai-taste.plugin` → `taste-skill` (garantir que o visual não tenha "cara de IA")
  - `easy-nai-marketing-video.plugin` → apenas `video-director` e `shot-qc` (as skills de ComfyUI/LoRA/troca de personagem **não** se aplicam: nada de imagem gerada por IA)
- **Do Claude:** `video-making` (ler antes de começar), `hyperframes-captions` (legendas — elemento principal do vídeo), `hyperframes-music` (trilha de fundo), `video-use`.

## Formato do vídeo: misto (animação + app real)
O júri vai receber o link e testar sozinho. O vídeo explica **as dores e como cada cliente as resolve**. Como o desafio desclassifica mock, **as telas do app no vídeo são gravações do app real publicado**, não recriações. A animação é usada só para a abertura (dores) e o fechamento (como os agentes funcionam).

Personagens:
- **Ana** — passageira; rotina salva "Casa → Trabalho".
- **Carla** — operadora da Secretaria (COR/SMTR), no painel de gestão.

### Roteiro (2:00 no total)
| Tempo | Tipo | Cena |
|---|---|---|
| 0:00–0:20 | Animação | As dores (do Anexo I): passageira sem saber se o ônibus vem; viagem que não saiu; comboio e buraco de intervalo; Secretaria descobre o problema tarde. Logo Já Chego |
| 0:20–0:45 | App real (celular 390×844) | Ana: rotina → "saia em X min" com faixa ± → próximas chegadas de ônibus/BRT/VLT |
| 0:45–1:05 | App real (painel 1920×1080) | Relógio do replay em 14:04Z da linha 483 → **o agente detecta o evento sozinho**, com hora, linha, veículo e evidência |
| 1:05–1:25 | App real (painel) | Agente de triagem consulta ferramentas, recomenda e escreve o texto → Carla **Publica / Ajusta / Rejeita** → decisão registrada |
| 1:25–1:40 | App real, **tela dividida** | Carla publica ‖ o aviso chega no celular da Ana com rota alternativa (o "ciclo fechado") |
| 1:40–1:52 | Animação + painel | Indicadores + números do modelo (81% / 95,6% / 1,3 min), medidos em dia que o modelo nunca viu |
| 1:52–2:00 | Animação | Fluxo dos agentes (dados SMTR → previsão → detector → triagem → operador → passageiro) + link + QR code |

## Como fazer (passo a passo técnico)
1. **Testar o link** (`/health`, `/relogio`, telas `passageiro`, `gestao`, `operador`). Se algo quebrar, pare e me avise em 1 linha. Não grave tela com erro.
2. **Gravar o app real com roteiro de cliques automatizado** (Playwright, gravação de vídeo nativa), no link público:
   - posicionar o relógio pelo `POST /relogio` no minuto do caso crítico;
   - cliques com pausas legíveis (1–2 s), cursor visível, sem digitação lenta;
   - celular em 390×844 (escala 2x); painel em 1920×1080;
   - 2 tomadas de cada cena; escolher a melhor.
3. **Animações** de abertura e fechamento em HTML → vídeo, seguindo a marca.
4. **Montagem**: cortes, zoom/destaque onde o jurado deve olhar, tela dividida sincronizada no clique "Publicar", música baixa.
5. **Legendas (sem narração — elas contam a história)**:
   - frases curtas, no máximo 2 linhas e ~8 palavras por linha, em português;
   - cada legenda fica no mínimo 2,5 s na tela (tempo para ler);
   - posição fixa, sem cobrir botões ou números que o jurado precisa ver;
   - nome de quem está agindo no início da cena ("Ana, passageira" / "Carla, Secretaria");
   - legendas fazem parte do vídeo (gravadas na imagem), não só no arquivo .srt;
   - escrever o texto de todas as legendas primeiro em `video/LEGENDAS-ROTEIRO.md` e me mandar para aprovar antes de montar.
6. **QA**: `shot-qc` em cada cena + conferir a checklist abaixo.

## Regras de marca e honestidade (obrigatórias)
- Branco e azul do manual da Prefeitura do Rio; **sem fundos escuros** (sem preto, sem azul-marinho).
- Informações de ônibus e trajetos em **amarelo de letreiro**.
- Nada com "cara de IA" (ícones, gradientes, brilhos e tipografias genéricas de IA).
- **Nenhum dado inventado**: só números de `pitch/ROTEIRO.md` e telas reais. Se a tela mostrar o rótulo SIMULADO (replay), mantenha e explique na legenda: "replay de um sábado real da SMTR".
- O URL público aparece na barra do navegador pelo menos uma vez.

## Entregas (em `C:\Users\ianpe\Downloads\CLAUDE\1565\video\`)
- `ja-chego-demo-2min.mp4` (1920×1080, 30 fps, ≤ 2:00)
- `ja-chego-demo-60s.mp4` (versão curta para o README)
- `legendas.srt`
- `capitulos-youtube.txt` (0:00 Dores · 0:20 Passageira · 0:45 Agente detecta · 1:05 Secretaria decide · 1:25 Ciclo fechado · 1:40 Resultados · 1:52 Teste você)
- GIFs de 5–8 s para o README: `gif-passageira.gif`, `gif-agente-detecta.gif`, `gif-operador-publica.gif`
- `qrcode-app.png`
- `RELATORIO-VIDEO.md`: o que foi feito, o que ficou de fora e por quê

## Checklist final
- [ ] Duração ≤ 2:00; entendível só pelas legendas, sem som e sem narração
- [ ] As dores do Anexo I aparecem e cada uma tem resposta na tela
- [ ] Os dois clientes aparecem (Ana e Carla) e o ciclo fechado em tela dividida
- [ ] O agente age sozinho (detecção) e o humano decide (publicar/ajustar/rejeitar)
- [ ] URL pública visível; nenhum dado inventado
- [ ] Marca respeitada; sem fundo escuro; sem cara de IA
- [ ] Arquivos salvos em `1565\video\` e me avise em 1 linha
