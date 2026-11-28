# Demo do caso crítico (tarefa 2.5)

Sinal: **veículo parado com lentidão no sentido** (regra-retencao-v1 + índice de lentidão do sentido ≥ 1,65
ou atraso de corredor no mesmo minuto). Código em `triagem/criticos.py`, tabela em `triagem/solucoes_padrao.py`.

## É real do replay (não é SIMULADO)

Varri minuto a minuto todas as fontes de replay (caso-adicional, linha-629, 557, 483, 867, 863).
O sinal só aparece de verdade na **linha-483**, sentido General Osório (shape bh49), veículo B31085:

| Relógio (UTC) | Rio | Parado | Índice do sentido | Ponto |
|---|---|---|---|---|
| **2026-11-21T14:04:00Z** (usar este) | 11:04 | 8,7 min | 2,04 (19 veículos) | Rodrigues Alves (`mivb`) |
| 2026-11-21T14:05:00Z | 11:05 | 8,7 min | 1,87 | Igrejinha |
| 2026-11-21T14:09:00Z | 11:09 | 8,7 min | 1,72 | Bela |
| 2026-11-21T14:10:00Z | 11:10 | 8,7 min | 2,70 | Refinaria de Manguinhos |

No caso-adicional (371) não há: o mais perto é 14:09Z, com 4 veículos parados e índice 1,51.

**Cuidado ao apresentar:** a lentidão do sentido é real (vários veículos), mas o "parado há 8,7 min" do
B31085 parece artefato do detector (a posição e o ponto mudam a cada minuto e o tempo parado fica em ~522 s).
Use o minuto 14:04 e não dê zoom na trajetória do veículo. Diga "o detector marcou o veículo como parado".

## Como reproduzir (pelo link público)

1. Pausar e posicionar o relógio um minuto antes:
   ```bash
   curl -X POST $URL/relogio -H 'content-type: application/json' -d '{"acao":"pausar"}'
   curl -X POST $URL/relogio -H 'content-type: application/json' \
        -d '{"acao":"resetar","fonte":"linha-483","hora_utc":"2026-11-21T14:03:00Z"}'
   ```
2. Avançar 1 minuto (o laço chama `triagem.processar`):
   ```bash
   curl -X POST $URL/relogio -H 'content-type: application/json' -d '{"acao":"avancar","minutos":1}'
   ```
3. `GET $URL/fila` → em `criticos` aparece o cartão com:
   - situação: "Veículo B31085 da linha 483 (General Osório) parado há 8,7 min perto de Rodrigues Alves; o sentido
     está 2,04x mais lento que o típico (19 veículos)…"
   - envio: "Agente de trânsito no local"; local: Rodrigues Alves (`mivb`, -22.897022, -43.2065)
   - alerta público pronto; origem `tabela_padrao` e "sem casos anteriores" na primeira vez.
4. Na tela do operador, **Enviar** (ou `POST /decisao` com `{"id_cartao":"ct-…","acao":"enviar","operador":"…"}`):
   o alerta sai em `/avisos?servico=483` com selo `confirmado` e a decisão vai para `acoes`.
   O sistema registra; não despacha ninguém.
5. Para mostrar a recorrência: `resetar` em 14:08Z e avançar até 14:09 ou 14:10. O cartão novo traz o
   caso de 14:04 em `casos_parecidos` (decisão, operador, quanto durou) e origem `casos_parecidos`.
   (Às 14:05 a situação ainda é a mesma do 14:04: atualiza, não abre cartão novo.)
6. `python3 -m triagem.exportar_acoes --saida triagem/acoes.csv` gera o registro das ações.

Observações:
- O caso vai para `criticos` em qualquer modo, inclusive autônomo; "aceitar" num cartão crítico dá 422.
- A decisão de um crítico não entra no `decisoes.csv` (só em `acoes`).
- `criticos.py` usa a fonte do `/relogio`. O agente de triagem usa `TRIAGEM_FONTE` (padrão `caso-adicional`):
  para o agente consultar a linha-483 certa, rode o servidor com `TRIAGEM_FONTE=linha-483` na demo.

## Reserva SIMULADA (só se o replay falhar)

`python3 -c "from triagem import criticos; print(criticos.injetar_demo())"` injeta um caso com
`simulado: true`: o cartão, a situação e o alerta saem com "SIMULADO". Nunca apresentar como ao vivo.
