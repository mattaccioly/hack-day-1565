"""Passo 2 do pipeline: validação cruzada deixando um sábado de treino de fora por vez.
Escolhe pelo % dentro de 2 min (a métrica do júri). NÃO toca no teste cego.

Uso: python3 treina.py   -> resultados/validacao.csv
"""
import os, time
import numpy as np, pandas as pd
import eta, modelos
from prepara import dias

AQUI = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(AQUI, "resultados"); os.makedirs(RES, exist_ok=True)


def carrega(lista):
    return {d: modelos.prepara(pd.read_parquet(os.path.join(eta.CACHE, f"ds-{d}.parquet")))
            for d in lista if os.path.exists(os.path.join(eta.CACHE, f"ds-{d}.parquet"))}


def rotulados(f):
    return f[(f.ok == 1) & f.y.notna()]


if __name__ == "__main__":
    treino = [d for d, p in dias() if p == "treino"]
    ds = carrega(treino)
    linhas = []
    for fora in ds:
        tr = rotulados(pd.concat([ds[d] for d in ds if d != fora]))
        va = ds[fora]
        for m in modelos.candidatos():
            t = time.time()
            m.fit(tr)
            r = modelos.metricas(modelos.preve(m, va[va.ok == 1]), va[va.ok == 1])
            r.update(modelo=m.nome, validacao=fora, seg=round(time.time() - t, 1))
            linhas.append(r)
            print(f"val {fora} | {m.nome:22s} | 2 min: {r['pct_2min']:.1%} | MAE {r['mae_min']:.2f} | 10-20: {r['pct_10_20']:.1%} [{r['seg']}s]", flush=True)
    res = pd.DataFrame(linhas)
    res.to_csv(os.path.join(RES, "validacao.csv"), index=False)
    resumo = res.groupby("modelo")[["pct_2min", "mae_min", "rmse_min", "pct_0_5", "pct_5_10", "pct_10_20", "seg"]].mean().sort_values("pct_2min", ascending=False)
    print("\nMÉDIA DA VALIDAÇÃO CRUZADA\n" + resumo.to_string(float_format=lambda x: f"{x:.3f}"))
