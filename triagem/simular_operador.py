"""SÓ PARA ENSAIO, nunca para a entrega: decide cartões como operador "ensaio" para mostrar a
proposta de subir de modo aparecendo em GET /modos. Essas decisões ficam fora do decisoes.csv.

Uso:
    python3 -m triagem.simular_operador --n 12 --tipo comboio [--rejeitar 3]

Decide primeiro os cartões pendentes do tipo (subiram → aceitar, revisar → manter). Se faltar
cartão, cria cartões de ensaio (simulado, recomendação "não avisar", nada vai para /avisos).
"""
from __future__ import annotations

import argparse
import json

from . import db, indicadores
from .router import DecisaoIn, post_decisao

OPERADOR = "ensaio"
ACEITA = {"subiram": "aceitar", "revisar": "manter"}
REJEITA = {"subiram": "rejeitar", "revisar": "retirar"}


def _cartao_de_ensaio(tipo: str) -> str:
    return db.criar_cartao({
        "lista": "subiram", "id_evento": f"ensaio-{tipo}-{db._one('SELECT COUNT(*) AS n FROM cartoes')['n'] + 1}",
        "classe": "rotina", "tipo": tipo, "servico": "371", "modo": db.get_modo(tipo)["modo"],
        "recomendacao": "nao_avisar", "confianca_triagem": 0.9, "texto_sugerido": "",
        "justificativa": "ENSAIO: cartão criado por simular_operador, não é evento do replay.",
        "simulado": True,
    })


def simular(n: int, tipo: str, rejeitar: int = 0) -> list[dict]:
    feitas = []
    modo = db.get_modo(tipo)["modo"]
    pendentes = [c for c in db._query(
        "SELECT * FROM cartoes WHERE acao IS NULL AND tipo = ? AND modo = ? AND lista IN ('subiram','revisar') ORDER BY seq",
        (tipo, modo),
    )]
    for i in range(n):
        c = pendentes.pop(0) if pendentes else db.get_cartao(_cartao_de_ensaio(tipo), interno=True)
        acao = (REJEITA if i < rejeitar else ACEITA)[c["lista"]]
        post_decisao(DecisaoIn(id_cartao=c["id"], acao=acao, texto_final=None, operador=OPERADOR))
        feitas.append({"id_cartao": c["id"], "acao": acao})
    return feitas


def main() -> None:
    p = argparse.ArgumentParser(description="Ensaio: decide cartões como operador 'ensaio'")
    p.add_argument("--n", type=int, default=12)
    p.add_argument("--tipo", default="comboio", choices=db.TIPOS)
    p.add_argument("--rejeitar", type=int, default=0, help="quantas das n decisões são rejeição")
    a = p.parse_args()
    feitas = simular(a.n, a.tipo, a.rejeitar)
    print(f"{len(feitas)} decisões de ensaio em {a.tipo}")
    print(json.dumps({a.tipo: indicadores.modos()[a.tipo]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
