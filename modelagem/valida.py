"""Relatório de validação (teste cego 21/11, modelos treinados só com os dias de treino):
1. desempenho com IC 95% (bootstrap) + comparação pareada entre modelos (bootstrap da diferença e McNemar);
2. importância das features por permutação (HistGB), individual e por grupo (a)–(d).

Uso: python3 valida.py   -> resultados/validacao_ic.csv, resultados/comparacao_pareada.csv, resultados/importancia.csv
"""
import os
import numpy as np, pandas as pd
from scipy.stats import binomtest
import modelos
from prepara import dias
from treina import carrega, rotulados, RES

rng = np.random.default_rng(0)
B = 1000


def boot_ic(x):
    idx = rng.integers(0, len(x), (B, len(x)))
    m = x[idx].mean(axis=1)
    return np.percentile(m, [2.5, 97.5])


def mcnemar(a, b):
    n01 = int(np.sum(~a & b)); n10 = int(np.sum(a & ~b))
    return n01, n10, (binomtest(n10, n01 + n10).pvalue if n01 + n10 else 1.0)


if __name__ == "__main__":
    lista = dias()
    treino = [d for d, p in lista if p == "treino"]; teste = [d for d, p in lista if p == "teste_cego"]
    ds = carrega(treino + teste)
    tr = rotulados(pd.concat([ds[d] for d in treino]))
    te = rotulados(pd.concat([ds[d] for d in teste])).reset_index(drop=True)
    y = te["y"].to_numpy()

    acertos, linhas, ajustados = {}, [], {}
    for m in modelos.candidatos():
        m.fit(tr); ajustados[m.nome] = m
        p = modelos.preve(m, te); e = np.abs(p - y)
        a = e <= 120; acertos[m.nome] = a
        lo, hi = boot_ic(a.astype(float))
        mae_lo, mae_hi = boot_ic(np.minimum(e, 3600) / 60)
        linhas.append({"modelo": m.nome, "pct_2min": a.mean(), "ic_inf": lo, "ic_sup": hi,
                       "mae_min": np.minimum(e, 3600).mean() / 60, "mae_ic_inf": mae_lo, "mae_ic_sup": mae_hi,
                       "rmse_min": np.sqrt(np.mean(np.minimum(e, 3600) ** 2)) / 60, "n": len(a)})
    tab = pd.DataFrame(linhas).sort_values("pct_2min", ascending=False)
    tab.to_csv(os.path.join(RES, "validacao_ic.csv"), index=False)
    print(tab.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    ref = "HistGB"; comp = []
    for outro in ["LightGBM", "XGBoost", "Random Forest", "CART", "Kalman (ritmo)", "v1 perfil por trecho"]:
        d = acertos[ref].astype(float) - acertos[outro].astype(float)
        lo, hi = boot_ic(d)
        n01, n10, pv = mcnemar(acertos[ref], acertos[outro])
        comp.append({"comparacao": f"{ref} - {outro}", "diferenca_pp": 100 * d.mean(), "ic_inf_pp": 100 * lo, "ic_sup_pp": 100 * hi,
                     "so_HistGB_acerta": n10, "so_outro_acerta": n01, "p_mcnemar": pv})
    comp = pd.DataFrame(comp); comp.to_csv(os.path.join(RES, "comparacao_pareada.csv"), index=False)
    print("\n" + comp.to_string(index=False, float_format=lambda v: f"{v:.4g}"))

    # importância por permutação (amostra de 60 mil pedidos, 3 repetições)
    m = ajustados[ref]
    amostra = te.sample(min(60000, len(te)), random_state=0).reset_index(drop=True)
    ya = amostra["y"].to_numpy()
    base = np.mean(np.abs(modelos.preve(m, amostra) - ya) <= 120)
    grupos = {
        "(a) ônibus agora": ["dist_rest", "n_pontos", "frac_shape", "atraso_reg", "v3", "v5", "parado", "n_regs", "razao_v3", "razao_v5"],
        "(b) próprio ônibus hoje": ["own_ratio", "own_n"],
        "(c) rede agora": ["live_ratio", "live_n", "live_cob", "live_ratio15", "live_tend", "prox_ratio", "prox_n"],
        "(d) terminal": ["terminal"],
        "perfil histórico": ["t_hist", "v_hist", "cobertura"],
    }
    imp = []
    def queda(cols):
        q = []
        for r in range(3):
            x = amostra.copy()
            perm = rng.permutation(len(x))
            for c in cols:
                x[c] = x[c].to_numpy()[perm]
            q.append(base - np.mean(np.abs(modelos.preve(m, x) - ya) <= 120))
        return np.mean(q), np.std(q)
    for g, cols in grupos.items():
        mu, sd = queda(cols); imp.append({"tipo": "grupo", "nome": g, "queda_pp": 100 * mu, "dp_pp": 100 * sd})
    for c in modelos.FEATS:
        mu, sd = queda([c]); imp.append({"tipo": "feature", "nome": c, "queda_pp": 100 * mu, "dp_pp": 100 * sd})
    imp = pd.DataFrame(imp).sort_values(["tipo", "queda_pp"], ascending=[True, False])
    imp.to_csv(os.path.join(RES, "importancia.csv"), index=False)
    print(f"\nbase (amostra) = {base:.4f}\n" + imp.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
