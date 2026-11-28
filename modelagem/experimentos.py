"""Experimentos do HistGB, todos na validação cruzada por sábado (07 <-> 14). O teste cego não é usado aqui.
1. features: base × base + interação com a linha (ônibus à frente/atrás, intervalo programado);
2. seleção: retira as de importância ~0;
3. hiperparâmetros: busca pequena em grade.
Uso: python3 experimentos.py  -> resultados/experimentos.csv
"""
import itertools, os, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
import modelos
from treina import carrega, rotulados, RES

ds = {d: rotulados(v).reset_index(drop=True) for d, v in carrega(["2026-11-07", "2026-11-14"]).items()}
dobras = [("2026-11-07", "2026-11-14"), ("2026-11-14", "2026-11-07")]
BASE = list(modelos.FEATS)
POUCO = ["terminal", "own_n", "live_n", "live_cob", "n_regs"]


def cv(feats, **hp):
    p = dict(loss="absolute_error", max_iter=400, learning_rate=0.05, min_samples_leaf=200, random_state=0)
    p.update(hp)
    r = []
    for a, b in dobras:
        tr, va = ds[a], ds[b]
        m = HistGradientBoostingRegressor(**p).fit(tr[feats], (tr.y - tr.t0) - tr.t_hist)
        prev = np.maximum(va["T"], va.t0 + va.t_hist + m.predict(va[feats]))
        e = np.abs(prev - va.y)
        h = (va.y - va["T"]) / 60
        r.append((np.mean(e <= 120), np.mean(e[(h > 10)] <= 120), e.mean() / 60))
    return np.mean(r, axis=0)


linhas = []
def roda(nome, feats, **hp):
    t = time.time(); a, a10, mae = cv(feats, **hp)
    linhas.append({"experimento": nome, "pct_2min": a, "pct_10_20": a10, "mae_min": mae, "n_feats": len(feats), **hp})
    print(f"{nome:45s} | ≤2 min {a:.2%} | 10–20 {a10:.2%} | MAE {mae:.3f} [{time.time()-t:.0f}s]", flush=True)
    return a

roda("base (atual)", BASE)
NOVAS = BASE + modelos.FEATS_NOVAS
roda("base + interação com a linha", NOVAS)
roda("base + interação − pouco importantes", [f for f in NOVAS if f not in POUCO])
roda("base − pouco importantes", [f for f in BASE if f not in POUCO])

melhor_feats = max([("base", BASE), ("novas", NOVAS), ("novas-sel", [f for f in NOVAS if f not in POUCO]), ("base-sel", [f for f in BASE if f not in POUCO])],
                   key=lambda kv: next(l["pct_2min"] for l in linhas if l["n_feats"] == len(kv[1])))
print("conjunto de features escolhido:", melhor_feats[0])
F = melhor_feats[1]
for lr, leaf, depth, l2 in itertools.product([0.05, 0.1], [100, 400], [None, 8], [0.0, 1.0]):
    roda(f"HP lr={lr} leaf={leaf} depth={depth} l2={l2}", F, learning_rate=lr, min_samples_leaf=leaf, max_depth=depth, l2_regularization=l2,
         max_iter=600 if lr == 0.05 else 300)
pd.DataFrame(linhas).to_csv(os.path.join(RES, "experimentos.csv"), index=False)
best = max(linhas, key=lambda l: l["pct_2min"])
print("\nMELHOR NA VALIDAÇÃO:", best)
