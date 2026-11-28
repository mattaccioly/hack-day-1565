"""Candidatos do pipeline. Todos prevêem o tempo de viagem a partir do último registro (y - t0);
os que aprendem o resíduo somam o tempo típico do perfil (t_hist).

Referências: 1,3 min por ponto (regra de bolso dos organizadores) e v1 (perfil por trecho).
Base learners: regressão linear, GLM (Gamma, log), CART, Random Forest, HistGB, LightGBM, XGBoost,
Kalman (fusão bayesiana do ritmo: prior histórico + ritmo do próprio ônibus + ritmo da rede).
"""
import numpy as np, pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression, TweedieRegressor
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor

FEATS = ["t_hist", "dist_rest", "n_pontos", "frac_shape", "cobertura", "atraso_reg",
         "v3", "v5", "parado", "n_regs", "v_hist", "razao_v3", "razao_v5",
         "live_ratio", "live_n", "live_cob", "live_ratio15", "live_tend", "prox_ratio", "prox_n",
         "own_ratio", "own_n", "terminal"]
FEATS_NOVAS = ["gap_frente_m", "gap_tras_m", "frota_shape", "hw_prog", "gap_frente_rel"]


def prepara(f):
    f = f.copy()
    f["v_hist"] = f["dist_rest"] / f["t_hist"].clip(lower=1)
    f["razao_v3"] = f["v3"] / f["v_hist"]
    f["razao_v5"] = f["v5"] / f["v_hist"]
    # (d) regime de terminal: no começo do traçado e parado há mais de 1 min
    f["terminal"] = ((f["frac_shape"] < 0.05) & (f["parado"] > 60)).astype(float)
    if "gap_frente_m" in f.columns:
        # buraco à frente relativo ao normal: distância ao ônibus da frente ÷ (velocidade típica × intervalo programado)
        f["gap_frente_rel"] = f["gap_frente_m"] / (f["v_hist"] * f["hw_prog"]).clip(lower=1)
    return f


def alvo_viagem(f):
    return (f["y"] - f["t0"]).to_numpy()


def _imp():
    return SimpleImputer(strategy="median", add_indicator=True)


class Residuo:
    """Envolve um regressor que aprende o resíduo (y - t0) - t_hist."""
    def __init__(self, nome, est):
        self.nome, self.est = nome, est
    def fit(self, f):
        self.est.fit(f[FEATS], alvo_viagem(f) - f["t_hist"].to_numpy()); return self
    def viagem(self, f):
        return f["t_hist"].to_numpy() + self.est.predict(f[FEATS])


class GLMGamma:
    nome = "GLM (Gamma, log)"
    def fit(self, f):
        X = f[FEATS].assign(log_t_hist=np.log(f["t_hist"].clip(lower=5)))
        self.cols = list(X.columns)
        self.est = make_pipeline(_imp(), StandardScaler(), TweedieRegressor(power=2, link="log", alpha=1e-4, max_iter=500))
        self.est.fit(X, np.clip(alvo_viagem(f), 10, None)); return self
    def viagem(self, f):
        X = f[FEATS].assign(log_t_hist=np.log(f["t_hist"].clip(lower=5)))[self.cols]
        return self.est.predict(X)


class Kalman:
    """Atualização bayesiana do ritmo (tempo real / tempo típico): começa no prior 1 (histórico)
    e combina as observações do próprio ônibus e da rede, pesadas pelo inverso da variância
    medida no treino (equivalente a um passo de atualização do filtro de Kalman)."""
    nome = "Kalman (ritmo)"
    fontes = ["own_ratio", "live_ratio", "prox_ratio"]
    def fit(self, f):
        r = alvo_viagem(f) / f["t_hist"].clip(lower=5).to_numpy()
        ok = np.isfinite(r) & (r > 0.2) & (r < 5)
        self.var0 = np.var(r[ok] - 1)
        self.var = {}
        for c in self.fontes:
            m = ok & np.isfinite(f[c].to_numpy())
            self.var[c] = np.var(r[m] - f[c].to_numpy()[m]) if m.sum() > 100 else np.inf
        return self
    def viagem(self, f):
        num = np.full(len(f), 1.0 / self.var0); den = num.copy()
        for c in self.fontes:
            x = f[c].to_numpy(); m = np.isfinite(x)
            num[m] += x[m] / self.var[c]; den[m] += 1.0 / self.var[c]
        return f["t_hist"].to_numpy() * np.clip(num / den, 0.3, 3)


class Ref:
    def __init__(self, nome, fn):
        self.nome, self.fn = nome, fn
    def fit(self, f):
        return self
    def viagem(self, f):
        return self.fn(f)


def candidatos():
    import lightgbm as lgb, xgboost as xgb   # só no treino
    return [
        Ref("1,3 min por ponto", lambda f: 78.0 * f["n_pontos"].to_numpy() - (f["T"] - f["t0"]).to_numpy()),
        Ref("v1 perfil por trecho", lambda f: f["t_hist"].to_numpy()),
        Kalman(),
        Residuo("Regressão linear", make_pipeline(_imp(), StandardScaler(), LinearRegression())),
        GLMGamma(),
        Residuo("CART", make_pipeline(_imp(), DecisionTreeRegressor(max_depth=10, min_samples_leaf=200, random_state=0))),
        Residuo("Random Forest", make_pipeline(_imp(), RandomForestRegressor(n_estimators=120, min_samples_leaf=50, max_samples=0.3, max_features=0.5, n_jobs=2, random_state=0))),
        Residuo("HistGB", HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=0.05, min_samples_leaf=200, random_state=0)),
        Residuo("LightGBM", lgb.LGBMRegressor(objective="l1", n_estimators=400, learning_rate=0.05, num_leaves=63, min_child_samples=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, n_jobs=2, verbose=-1, random_state=0)),
        Residuo("XGBoost", xgb.XGBRegressor(objective="reg:absoluteerror", n_estimators=400, learning_rate=0.05, max_depth=7, min_child_weight=200, subsample=0.8, colsample_bytree=0.9, tree_method="hist", n_jobs=2, random_state=0)),
    ]


def preve(modelo, f):
    """Instante previsto de chegada (nunca antes de feita_em)."""
    return np.maximum(f["T"].to_numpy(), f["t0"].to_numpy() + modelo.viagem(f))


def metricas(prev, f):
    y = f["y"].to_numpy(); m = ~np.isnan(y)
    e = np.abs(np.nan_to_num(prev[m], nan=1e9) - y[m])
    h = (y[m] - f["T"].to_numpy()[m]) / 60
    out = {"n": int(m.sum()), "pct_2min": float(np.mean(e <= 120)), "mae_min": float(np.mean(np.minimum(e, 3600)) / 60),
           "rmse_min": float(np.sqrt(np.mean(np.minimum(e, 3600) ** 2)) / 60)}
    for a, b in [(0, 5), (5, 10), (10, 20)]:
        s = (h > a) & (h <= b)
        out[f"pct_{a}_{b}"] = float(np.mean(e[s] <= 120)) if s.any() else np.nan
    return out
