# Como levar a frente 3 (Ian) para a `main` sem quebrar o trabalho dos outros

O que vai no PR: `web/` (telas), `passageiro/` (agente do passageiro), `docs/marca/`, `docs/RESUMO-FRENTES.md` e o `README.md` preenchido. Nenhum arquivo de outra frente foi alterado.

## Antes de abrir (2 min, no WhatsApp do time)
1. Pergunte ao **Matheus** se a triagem (`frente/triagem-2-4`) já entrou na `main`. Se não, peça para entrar primeiro: sem ela a tela de Gestão fica vazia.
2. Avise o **Igor** que o `README.md` já foi preenchido na sua branch, para ele editar em cima depois do merge (e não reescrever do zero).
3. Peça ao **Nicholas** o endereço do Railway e confirme que a variável `ANTHROPIC_API_KEY` está lá.

## Abrir o Pull Request (pelo site, sem terminal)
1. Abra https://github.com/mattaccioly/hack-day-1565/compare/main...ian/produto
2. Confira o topo: **base: main** ← **compare: ian/produto**.
3. Se aparecer "Able to merge" (verde), clique em **Create pull request**.
   - Título: `feat(telas): app do passageiro, Já Chego Gestão e agente do passageiro`
   - Na descrição, marque "Respeita CONTRACTS.md: Sim" e "Roda localmente".
4. Clique em **Create pull request** de novo, depois em **Merge pull request** → **Confirm merge**.
5. Se aparecer "Can't automatically merge" (conflito), **não resolva sozinho no site**: me chame aqui e eu resolvo na branch.

## Depois do merge
1. Espere o Railway terminar o deploy (2–4 min; acompanha a `main`).
2. Abra `<link>/passageiro/` e `<link>/gestao/` no celular e no computador.
3. Me mande o link: eu coloco no README e faço o último commit antes das 17h30.

## Atenção
- A pasta `web/public/mock/geo/` (plano B offline da busca de endereço, de antes) não é usada pelas telas. Como "mock" desclassifica, sugiro apagar antes da entrega. Me diga e eu apago.
- O zip e os PNGs `Já Chego – Marca e Protótipos-png` estão na raiz do repositório. Não atrapalham, mas podem ir para `docs/marca/` se quiser o repositório mais limpo.
