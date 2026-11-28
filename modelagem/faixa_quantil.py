"""Faixa P10–P90 condicional (dois HistGB de quantil) × faixa atual (só pelo horizonte).
Critério (validação cruzada 07 <-> 14): cobertura perto de 80% com a faixa mais estreita, e cobertura
estável entre situações (horizonte, ritmo ao vivo disponível ou não, ônibus parado).
Uso: python3 faixa_quantil.py  -> resultados/faixa_quantil.csv
"""
import os
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
import modelos
from treina import carrega, rotulados, RES
from exporta import pega

ds = {d: modelos.prepara(rotulados(v)).reset_index(drop=True) for d, v in carrega(["2026-11-07", "2026-11-14"]).items()}
F = modelos.FEATS
BANDAS = [(0, 2), (2, 5), (5, 10), (10, 20)]


def faixa_horizonte(tr, prev_tr, va, prev_va):
    """Atual: P10/P90 do erro no treino por faixa de horizonte previsto."""
    e = tr.y.to_numpy() - prev_tr; h = (prev_tr - tr["T"].to_numpy()) / 60; hv = (prev_va - va["T"].to_numpy()) / 60
    lo = np.zeros(len(va)); hi = np.zeros(len(va))
    for a, b in BANDAS:
        s = (h > a) & (h <= b) if a else (h <= b); sv = (hv > a) & (hv <= b) if a else (hv <= b)
        p10, p90 = np.percentile(e[s], [10, 90]); lo[sv] = prev_va[sv] + p10; hi[sv] = prev_va[sv] + p90
    s = hv > 20; lo[s] = prev_va[s] + p10; hi[s] = prev_va[s] + p90
    return lo, hi


def faixa_quantil(tr, va):
    r = (tr.y - tr.t0) - tr.t_hist
    q = {}
    for a in (0.1, 0.9):
        q[a] = HistGradientBoostingRegressor(loss="quantile", quantile=a, max_iter=300, learning_rate=0.05,
                                             min_samples_leaf=200, random_state=0).fit(tr[F], r)
    base = va.t0.to_numpy() + va.t_hist.to_numpy()
    return base + q[0.1].predict(va[F]), base + q[0.9].predict(va[F]), q


def avalia(nome, lo, hi, va, prev):
    y = va.y.to_numpy(); cob = (y >= lo) & (y <= hi); larg = (hi - lo) / 60
    h = (prev - va["T"].to_numpy()) / 60
    out = {"metodo": nome, "cobertura": cob.mean(), "largura_media_min": larg.mean()}
    for a, b in BANDAS:
        s = (h > a) & (h <= b) if a else (h <= b)
        out[f"cob_{a}_{b}"] = cob[s].mean(); out[f"larg_{a}_{b}"] = larg[s].mean()
    out["cob_sem_ritmo_ao_vivo"] = cob[va.live_ratio.isna().to_numpy()].mean()
    out["cob_parado_>60s"] = cob[(va.parado > 60).to_numpy()].mean()
    return out


linhas = []
for a, b in [("2026-11-07", "2026-11-14"), ("2026-11-14", "2026-11-07")]:
    tr, va = ds[a], ds[b]
    m = pega("HistGB").fit(tr)
    p_tr, p_va = modelos.preve(m, tr), modelos.preve(m, va)
    lo, hi = faixa_horizonte(tr, p_tr, va, p_va); linhas.append({**avalia("por horizonte (atual)", lo, hi, va, p_va), "validacao": b})
    lo, hi, _ = faixa_quantil(tr, va); linhas.append({**avalia("quantil condicional", lo, hi, va, p_va), "validacao": b})
res = pd.DataFrame(linhas).groupby("metodo").mean(numeric_only=True)
res.to_csv(os.path.join(RES, "faixa_quantil.csv"))
print(res.T.to_string(float_format=lambda v: f"{v:.3f}"))
