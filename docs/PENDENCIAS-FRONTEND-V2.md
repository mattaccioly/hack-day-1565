# Pendências do front — próxima atualização (após os testes no link público)

> Registrado por Ian às 15h31 de 28/11, depois de testar https://monitor-rt-production.up.railway.app
> Explicação dos modos e da confiança: ver seção "Contexto" no fim.

## 1. Gestão — grau de confiança dos alertas (PRIORIDADE)
Hoje aparece só um número solto (ex.: `0,55`) ao lado do cartão, sem título de coluna e sem explicação. O operador e o júri não sabem o que é.
- [ ] **Cabeçalho de coluna** acima dos cartões: "Confiança do agente" (e, se couber, "Linha · Ocorrência · Confiança · Ação").
- [ ] **Rótulo em palavras junto do número**, com cor:
  - abaixo de 0,60 → "Baixa — o agente está em dúvida" (vermelho/âmbar)
  - 0,60 a 0,79 → "Média — precisa de você" (âmbar)
  - 0,80 ou mais → "Alta — pode sair sozinho no supervisionado/autônomo" (verde)
- [ ] **Dica ao passar o mouse (tooltip)** no número: "Quanto o agente confia na própria sugestão, de 0 a 1, depois de consultar GPS, frota, casos parecidos e contexto. A partir de 0,80 o aviso pode sair sozinho nos modos supervisionado e autônomo."
- [ ] **"Ver o raciocínio" deve explicar a confiança**: uma linha fixa no topo — "Confiança 0,55 (média): …" — dizendo o que puxou para cima e o que puxou para baixo (ex.: "1 veículo só, sem confirmação de outro", "metade da frota sem traçado", "caso parecido aceito pelo operador").
  - Back-end (Matheus): pedir ao agente um campo `motivo_confianca` curto no JSON da triagem (`triagem/prompt_sistema.md` + `triagem/agente.py`); o front mostra esse campo. Se não vier, o front monta o texto pelas faixas acima.
- [ ] Mostrar no cartão **por que subiu** (campo `motivo_destino` que já existe), ex.: "confiança 0,55 abaixo de 0,80" ou "modo assistido: toda triagem passa pelo operador".

## 2. Gestão — modos do agente
- [ ] Texto curto abaixo de "Modos do agente": "O modo vale só para ocorrências novas. Para sair sozinho, o alerta precisa de confiança ≥ 0,80, dado bom e ferramentas ok. Críticos e segurança sempre passam por você."
- [ ] Ao trocar o modo, mostrar confirmação: "A partir do próximo minuto, 'ônibus juntos' em autônomo."
- [ ] Avaliar baixar `TRIAGEM_CONFIANCA_MIN` para 0,60 no Railway para o efeito aparecer na demo (Matheus/Nicholas).

## 3. Gestão — excesso de alertas
- [ ] Teste gerou **54 alertas de "ônibus juntos" da 371**, quase todos "Agente sugere não avisar" com confiança 0,50–0,60. Polui a fila.
  - Agrupar "ônibus juntos" da mesma linha numa situação só (como já foi feito com "intervalo longo") — Matheus.
  - Garantir que os "não avisar" fiquem no bloco recolhido com botão de lote, abaixo dos que pedem aviso.
  - Para a demo: escolher trecho do replay com mistura de tipos.

## 4. Passageiro
- [ ] Destino hoje é **código do ponto** → plugar busca de endereço (`web/src/geo/buscaEndereco.js`, já pronto e sem uso).
- [ ] **Mapa** no "Meu ponto" com usuário, ponto e ônibus (`web/src/geo/mapa.js`, já pronto).
- [ ] Agente explicar quando pula o ônibus mais próximo por ser apertado (ex.: "o de 6 min não dá tempo: 4 min a pé + 2 de folga").
- [ ] Alternativas "sem previsão no ponto" → esconder ou dizer "sem ônibus com GPS agora".
- [ ] Agente do passageiro levou **6,0 s** no Railway (limite 8 s): acompanhar.

## 5. Entrega
- [x] README: link do Railway atualizado (15h35)

## Contexto (para quem pegar a tarefa)
- **Confiança** = `confianca_triagem` (0 a 1) que o agente de triagem devolve. Regras em `triagem/modos.py`: abaixo de 0,60 o agente está em dúvida; `CONFIANCA_MIN = 0,80` libera sair sozinho.
- **Modos** por tipo de ocorrência: assistido (tudo sobe), supervisionado (sai sozinho se ≥ 0,80 e vai para revisão), autônomo (sai sozinho; 1 em 5 vai para auditoria). Só a pessoa sobe o modo; o agente desce sozinho se a concordância < 70% ou retirada > 10% nas últimas 10 decisões. Críticos, segurança e dado simulado sempre sobem.
- **Mudar o modo não altera a fila atual**, só as ocorrências do próximo minuto.
