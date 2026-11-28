"""Passo 3 do pipeline: teste cego (dias com papel teste_cego em dias.csv), rodado depois da escolha
na validação cruzada. Treina cada candidato com todos os dias de treino e mede no teste:
geral, por horizonte, só os pedidos das 11h10 (o instante dos pedidos oficiais) e IC 95% por bootstrap.

Uso: python3 avalia.py   -> resultados/teste.csv
"""
import os, time
import numpy as np, pandas as pd
import eta, modelos
from prepara import dias
from treina import carrega, rotulados, RES


def ic_bootstrap(acerto, n=500, seed=0):
    rng = np.random.default_rng(seed); k = len(acerto)
    b = [acerto[rng.integers(0, k, k)].mean() for _ in range(n)]
    return np.percentile(b, 2.5), np.percentile(b, 97.5)


if __name__ == "__main__":
    lista = dias()
    treino = [d for d, p in lista if p == "treino"]; teste = [d for d, p in lista if p == "teste_cego"]
    ds = carrega(treino + teste)
    tr = rotulados(pd.concat([ds[d] for d in treino]))
    linhas = []
    for m in modelos.candidatos():
        m.fit(tr)
        for d in teste:
            te = ds[d][ds[d].ok == 1]
            prev = modelos.preve(m, te)
            r = modelos.metricas(prev, te)
            y = te["y"].to_numpy(); ok = ~np.isnan(y)
            acerto = (np.abs(prev[ok] - y[ok]) <= 120).astype(float)
            r["ic95_inf"], r["ic95_sup"] = ic_bootstrap(acerto)
            s1110 = (te["T"].to_numpy()[ok] % 3600) == (14 * 3600 + 600) % 3600
            r["pct_2min_11h10"] = float(acerto[s1110].mean())
            r.update(modelo=m.nome, teste=d)
            linhas.append(r)
            print(f"{d} | {m.nome:22s} | 2 min: {r['pct_2min']:.1%} [{r['ic95_inf']:.1%}–{r['ic95_sup']:.1%}] | 11h10: {r['pct_2min_11h10']:.1%} | MAE {r['mae_min']:.2f} | 0-5 {r['pct_0_5']:.1%} 5-10 {r['pct_5_10']:.1%} 10-20 {r['pct_10_20']:.1%}", flush=True)
    pd.DataFrame(linhas).to_csv(os.path.join(RES, "teste.csv"), index=False)
