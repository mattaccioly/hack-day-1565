"""Tabelas 3 (calibração) e 4 (indicadores detalhados) no teste cego, modelo treinado só nos sábados de treino.
Uso: python3 indicadores.py -> resultados/indicadores_melhor_modelo.csv
"""
import os
import numpy as np, pandas as pd
import modelos
from treina import carrega, rotulados, RES
from exporta import pega
from prepara import dias

treino = [d for d, p in dias() if p == "treino"]; teste = [d for d, p in dias() if p == "teste_cego"][0]
ds = carrega(treino + [teste]); te = rotulados(ds[teste]).reset_index(drop=True)
m = pega("HistGB").fit(rotulados(pd.concat([ds[d] for d in treino])))
prev = {"HistGB": modelos.preve(m, te), "v1 perfil por trecho": te["prev_v1"].to_numpy()}
y, T = te.y.to_numpy(), te["T"].to_numpy()
hor = (y - T) / 60
ind = {}
for nome, p in prev.items():
    e = (y - p) / 60; a = np.abs(e); ok = a <= 2
    obs, pr = (y - T) / 60, (p - T) / 60
    b, c = np.polyfit(pr, obs, 1); r2 = np.corrcoef(pr, obs)[0, 1] ** 2
    t11 = (pd.to_datetime(T, unit="s").strftime("%H:%M") == "14:10")
    por_linha = pd.Series(ok).groupby(te.servico.to_numpy()).agg(["mean", "size"]); por_linha = por_linha[por_linha["size"] >= 30]["mean"] * 100
    r = {"% ≤2 min": ok.mean() * 100, "% ≤1 min": (a <= 1).mean() * 100, "% ≤3 min": (a <= 3).mean() * 100,
         "% ≤2 min às 11h10": ok[t11].mean() * 100,
         "erro médio absoluto (min)": a.mean(), "erro mediano absoluto (min)": np.median(a), "P90 do erro absoluto (min)": np.percentile(a, 90),
         "RMSE (min)": np.sqrt((e ** 2).mean()), "viés médio (obs−prev, min)": e.mean(),
         "% chegou >2 min antes": (e < -2).mean() * 100, "% chegou >2 min depois": (e > 2).mean() * 100,
         "calib. intercepto (min)": c, "calib. inclinação": b, "R² (obs~prev)": r2,
         "linhas: mediana do % ≤2 min": por_linha.median(),
         "linhas: P10–P90": f"{np.percentile(por_linha,10):.1f}–{np.percentile(por_linha,90):.1f}",
         "linhas ≥90%": int((por_linha >= 90).sum()), "linhas avaliadas": len(por_linha)}
    for lo, hi in [(0, 2), (2, 5), (5, 10), (10, 15), (15, 20)]:
        s = (hor > lo) & (hor <= hi) if lo else (hor <= hi)
        r[f"% ≤2 min, horizonte {lo}–{hi} min"] = ok[s].mean() * 100
    ind[nome] = r
out = pd.DataFrame(ind); out.to_csv(os.path.join(RES, "indicadores_melhor_modelo.csv"))
print(out.to_string())
melhora = (pd.Series(np.abs(y - prev["HistGB"]) <= 120).groupby(te.servico.to_numpy()).mean() >
           pd.Series(np.abs(y - prev["v1 perfil por trecho"]) <= 120).groupby(te.servico.to_numpy()).mean()).sum()
print("linhas em que o HistGB melhora sobre o v1:", melhora)
