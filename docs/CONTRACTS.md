# Contratos entre frentes

> Definidos no kickoff, antes de qualquer pessoa começar a codificar. Permitem trabalhar em paralelo com mocks.

## Modelo de dados
```json
{
  "exemplo": {
    "id": "string",
    "campo": "tipo"
  }
}
```

## API (rotas)
| Método | Rota | Entrada | Saída | Dono |
|---|---|---|---|---|
| GET | /api/... | — | `[Exemplo]` | Backend |

## Componentes de UI / telas
| Tela | Dados que consome | Dono |
|---|---|---|

## Mocks
`data/mock.json` segue exatamente o modelo acima — o front usa até a API ficar pronta.
