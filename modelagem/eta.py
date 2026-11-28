"""Previsão de chegada (Nível 1) — núcleo da modelagem.

Ideia: o gabarito é o instante em que o veículo passa pela posição do ponto ao longo do
traçado (shape). Então prevemos no mesmo referencial:
  1. projeta a última posição disponível do veículo no traçado (distância d0, no instante t0);
  2. soma o tempo típico de cada trecho entre pontos até o ponto pedido, aprendido nas
     chegadas observadas do histórico (perfil de tempo acumulado por shape);
  3. (v2) um modelo de gradient boosting corrige esse tempo com o que se vê agora
     (velocidade recente do veículo, horizonte, atraso do registro etc.).

Regra de disponibilidade respeitada: só usa registros com datetime < feita_em e
minuto_utc < feita_em.

Reaproveita as funções de projeção dos organizadores (scripts/chegadas_observadas.py).
"""
import bisect, collections, csv, gzip, io, os, pickle, sys
import numpy as np
import pandas as pd

DATA = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "builders-day-rio", "mobilidade"))
DATA = os.path.abspath(DATA)
sys.path.insert(0, os.path.join(DATA, "scripts"))
from chegadas_observadas import carrega_gtfs, projeta, pontos_no_shape, xy, ts, iso, le_gps  # noqa: E402

CACHE = os.path.join(os.path.dirname(__file__), "cache")
os.makedirs(CACHE, exist_ok=True)
HORIZONTE = 20 * 60


def epoch_s(serie):
    """ISO 8601 -> segundos desde 1970 (independe da resolução de datas do pandas)."""
    d = pd.to_datetime(serie, utc=True)
    return (d - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()


# ---------------------------------------------------------------- GTFS
class Rede:
    """GTFS + pontos de cada shape projetados no traçado (com cache em disco)."""

    def __init__(self):
        p = os.path.join(CACHE, "gtfs.pkl")
        if os.path.exists(p):
            self.stops, self.seq, self.shapes, self.info, self._pts = pickle.load(open(p, "rb"))
        else:
            self.stops, self.seq, self.shapes, self.info = carrega_gtfs(os.path.join(DATA, "referencias", "gtfs_schedule.zip"))
            self._pts = {}
            for s in list(self.shapes):
                if s in self.seq:
                    self.pts(s)
            pickle.dump((self.stops, self.seq, self.shapes, self.info, self._pts), open(p, "wb"))

    def headway(self, s, T):
        """Intervalo programado (s) do shape no sábado, no horário do Rio de T (epoch UTC). NaN se não houver."""
        if not hasattr(self, "_hw"):
            p = os.path.join(CACHE, "headways.pkl")
            if os.path.exists(p):
                self._hw = pickle.load(open(p, "rb"))
            else:
                import zipfile
                z = zipfile.ZipFile(os.path.join(DATA, "referencias", "gtfs_schedule.zip"))
                rd = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig"))
                sab = {r["service_id"] for r in rd("calendar.txt") if r["saturday"] == "1"}
                trip_shape = {r["trip_id"]: r["shape_id"] for r in rd("trips.txt") if r["service_id"] in sab}
                hms = lambda x: sum(int(a) * b for a, b in zip(x.split(":"), (3600, 60, 1)))
                hw = collections.defaultdict(list)
                for r in rd("frequencies.txt"):
                    sh = trip_shape.get(r["trip_id"])
                    if sh:
                        hw[sh].append((hms(r["start_time"]), hms(r["end_time"]), int(r["headway_secs"])))
                self._hw = dict(hw)
                pickle.dump(self._hw, open(p, "wb"))
        seg = (T - 3 * 3600) % 86400
        cand = [h for a, b, h in self._hw.get(s, []) if a <= seg < b]
        return float(min(cand)) if cand else np.nan

    def pts(self, s):
        """Lista de (stop_sequence, stop_id, nome, distancia_no_shape) em ordem."""
        if s not in self._pts:
            self._pts[s] = pontos_no_shape(self.seq[s], self.stops, self.shapes[s]) if s in self.seq and s in self.shapes else []
        return self._pts[s]


# ---------------------------------------------------------------- perfil de tempo por trecho
def le_chegadas(caminho):
    return pd.read_csv(caminho, dtype=str)


class PerfilTrechos:
    """Tempo típico entre pontos consecutivos de cada shape, aprendido das chegadas observadas."""

    def __init__(self, rede, chegadas: pd.DataFrame, min_obs=2):
        self.rede = rede
        df = chegadas.copy()
        df["t"] = epoch_s(df["chegada_observada"])
        df["stop_sequence"] = df["stop_sequence"].astype(int)
        seg = collections.defaultdict(list)          # (shape, k) -> [dt]
        vel_servico = collections.defaultdict(list)  # servico -> [m/s]
        for (vid, s), g in df.sort_values("t").groupby(["id_veiculo", "shape_id"], sort=False):
            p = rede.pts(s)
            if len(p) < 2:
                continue
            idx = {n: k for k, (n, *_r) in enumerate(p)}
            ks = g["stop_sequence"].map(idx).to_numpy()
            tt = g["t"].to_numpy()
            for a in range(len(ks) - 1):
                k0, k1 = ks[a], ks[a + 1]
                if np.isnan(k0) or np.isnan(k1):
                    continue
                k0, k1 = int(k0), int(k1)
                d = tt[a + 1] - tt[a]
                if k1 == k0 + 1 and 0 < d < 900:
                    seg[(s, k0)].append(d)
                    L = p[k1][3] - p[k0][3]
                    if L > 0:
                        vel_servico[g["servico"].iloc[0]].append(L / d)
        self.med = {k: (float(np.median(v)), len(v)) for k, v in seg.items() if len(v) >= min_obs}
        self.vel_servico = {k: float(np.median(v)) for k, v in vel_servico.items() if len(v) >= 5}
        todas = [x for v in vel_servico.values() for x in v]
        self.vel_global = float(np.median(todas)) if todas else 4.0
        self._perfil = {}

    def perfil(self, s, servico=None):
        """(distancias_dos_pontos, tempo_acumulado, cobertura) para o shape s."""
        if s in self._perfil:
            return self._perfil[s]
        p = self.rede.pts(s)
        dist = np.array([q[3] for q in p], float)
        if len(p) < 2:
            self._perfil[s] = (dist, np.zeros(len(p)), 0.0, self.vel_servico.get(servico, self.vel_global))
            return self._perfil[s]
        # velocidade de reserva: mediana do próprio shape, depois da linha, depois global
        vs = [(dist[k + 1] - dist[k]) / self.med[(s, k)][0] for k in range(len(p) - 1) if (s, k) in self.med and self.med[(s, k)][0] > 0]
        v_res = float(np.median(vs)) if len(vs) >= 3 else self.vel_servico.get(servico, self.vel_global)
        dt_seg = np.empty(len(p) - 1)
        cobertos = 0
        for k in range(len(p) - 1):
            if (s, k) in self.med:
                dt_seg[k] = self.med[(s, k)][0]; cobertos += 1
            else:
                dt_seg[k] = (dist[k + 1] - dist[k]) / v_res
        cum = np.concatenate([[0], np.cumsum(dt_seg)])
        self._perfil[s] = (dist, cum, cobertos / (len(p) - 1), v_res)
        return self._perfil[s]

    def tempo(self, s, servico, d0, d1):
        """Tempo típico para ir da distância d0 até d1 no shape s."""
        dist, cum, cob, v_res = self.perfil(s, servico)
        def T(d):
            if d <= dist[0]:
                return cum[0] - (dist[0] - d) / v_res
            if d >= dist[-1]:
                return cum[-1] + (d - dist[-1]) / v_res
            return float(np.interp(d, dist, cum))
        return T(d1) - T(d0), cob


def segmentos(rede, chegadas: pd.DataFrame):
    """Trechos percorridos: (id_veiculo, servico, shape, k, t_fim, dt) entre pontos consecutivos k -> k+1."""
    df = chegadas.copy()
    df["t"] = epoch_s(df["chegada_observada"])
    df["stop_sequence"] = df["stop_sequence"].astype(int)
    out = []
    for (vid, s), g in df.sort_values("t").groupby(["id_veiculo", "shape_id"], sort=False):
        p = rede.pts(s)
        if len(p) < 2:
            continue
        idx = {n: k for k, (n, *_r) in enumerate(p)}
        ks = g["stop_sequence"].map(idx).to_numpy()
        tt = g["t"].to_numpy(); sv = g["servico"].iloc[0]
        for a in range(len(ks) - 1):
            k0, k1 = ks[a], ks[a + 1]
            if np.isnan(k0) or np.isnan(k1):
                continue
            d = tt[a + 1] - tt[a]
            if int(k1) == int(k0) + 1 and 0 < d < 900:
                out.append((vid, sv, s, int(k0), tt[a + 1], d))
    return out


class AoVivo:
    """Desempenho do dia até T: dos outros ônibus nos trechos à frente e do próprio ônibus,
    como razão entre o tempo observado e o tempo típico do perfil."""

    def __init__(self, rede, perfil, chegadas_dia: pd.DataFrame, lag=60):
        self.perfil = perfil; self.lag = lag
        seg = collections.defaultdict(list); veh = collections.defaultdict(list)
        for vid, sv, s, k, tf, d in segmentos(rede, chegadas_dia):
            dist, cum, _c, _v = perfil.perfil(s, sv)
            esp = cum[k + 1] - cum[k]
            if esp <= 0:
                continue
            seg[(s, k)].append((tf, d / esp)); veh[(vid, s)].append((tf, d, esp))
        self.seg = {}
        for key, v in seg.items():
            v.sort(); self.seg[key] = (np.array([x[0] for x in v]), np.array([x[1] for x in v]))
        self.veh = {key: sorted(v) for key, v in veh.items()}

    def _ritmo(self, s, k0, k1, T, janela):
        lim = T - self.lag; rs = []; cob = 0
        for k in range(max(k0, 0), k1):
            a = self.seg.get((s, k))
            if a is None:
                continue
            i = bisect.bisect_left(a[0], lim); j = bisect.bisect_left(a[0], T - janela)
            if i > j:
                cob += 1; rs.extend(a[1][max(j, i - 3):i])
        return (float(np.median(rs)) if rs else np.nan), len(rs), cob / max(k1 - k0, 1)

    def feats(self, vid, s, k0, k1, T):
        """Ritmo = tempo observado / tempo típico. >1 = mais lento que o normal.
        live_*: outros ônibus nos trechos entre o veículo e o ponto (30 e 15 min, como o STA);
        prox_*: os 3 trechos logo à frente (vizinhança curta); own_*: o próprio ônibus hoje."""
        r30, n30, c30 = self._ritmo(s, k0, k1, T, 1800)
        r15, n15, _ = self._ritmo(s, k0, k1, T, 900)
        rp, np_, _ = self._ritmo(s, k0, min(k0 + 3, k1), T, 1800)
        own = [x for x in self.veh.get((vid, s), []) if x[0] < T - self.lag][-6:]
        return {"live_ratio": r30, "live_n": n30, "live_cob": c30, "live_ratio15": r15, "live_n15": n15,
                "live_tend": (r15 - r30) if (n15 and n30) else np.nan, "prox_ratio": rp, "prox_n": np_,
                "own_ratio": (sum(x[1] for x in own) / sum(x[2] for x in own)) if own else np.nan,
                "own_n": len(own)}


# ---------------------------------------------------------------- estado do veículo em T
class GPS:
    def __init__(self, caminhos):
        tr = collections.defaultdict(list)
        for c in caminhos:
            for v, regs in le_gps(c).items():
                tr[v].extend(regs)
        self.tr = {}
        for v, regs in tr.items():
            regs = sorted(set(regs))
            self.tr[v] = (regs, [r[0] for r in regs])

    def estado(self, rede, vid, T, janela=300):
        """Posição do veículo no traçado com os dados disponíveis em T (ou None)."""
        if vid not in self.tr:
            return None
        regs, tt = self.tr[vid]
        i = bisect.bisect_left(tt, T)
        ant = [r for r in regs[max(0, i - 80):i] if r[6] < T and r[0] >= T - 900]
        if not ant or T - ant[-1][0] > janela:
            return None
        s = ant[-1][3]
        if not s or s not in rede.shapes or s not in rede.seq:
            return {"shape": None, "t0": ant[-1][0], "lat": ant[-1][1], "lon": ant[-1][2], "servico": ant[-1][4]}
        j = len(ant)
        while j > 0 and ant[j - 1][3] == s:
            j -= 1
        run = ant[j:][-12:]
        X, Y = xy([r[1] for r in run], [r[2] for r in run])
        prev = None; off = 999; hist = []
        for q in range(len(run)):
            d, off = projeta(float(X[q]), float(Y[q]), rede.shapes[s], prev)
            if off <= 60:
                prev = d; hist.append((run[q][0], d))
        if prev is None or off > 60:
            return {"shape": None, "t0": ant[-1][0], "lat": ant[-1][1], "lon": ant[-1][2], "servico": ant[-1][4]}
        t0 = run[-1][0]
        # velocidade recente ao longo do traçado (últimos ~3 e ~5 minutos)
        def vel(seg):
            h = [x for x in hist if x[0] >= t0 - seg]
            if len(h) >= 2 and h[-1][0] > h[0][0]:
                return max(0.0, (h[-1][1] - h[0][1]) / (h[-1][0] - h[0][0]))
            return np.nan
        # tempo parado: há quanto tempo andou menos de 30 m
        parado = 0.0
        for tq, dq in reversed(hist):
            if prev - dq > 30:
                break
            parado = t0 - tq
        return {"shape": s, "d0": prev, "t0": t0, "servico": run[-1][4], "v3": vel(180), "v5": vel(300),
                "parado": parado, "n_regs": len(hist), "lat": run[-1][1], "lon": run[-1][2]}


# ---------------------------------------------------------------- pedidos sintéticos (como os oficiais)
def gera_pedidos(rede, gps: GPS, instantes, k=15):
    out = []
    for vid in gps.tr:
        for T in instantes:
            e = gps.estado(rede, vid, T)
            if not e or not e["shape"]:
                continue
            n = 0
            for (num, sid, nome, dist) in rede.pts(e["shape"]):
                if dist > e["d0"] + 30:
                    out.append((T, vid, e["servico"], sid)); n += 1
                    if n >= k:
                        break
    return pd.DataFrame(out, columns=["T", "id_veiculo", "servico", "stop_id"])


# ---------------------------------------------------------------- features de cada pedido
def features(rede, perfil: PerfilTrechos, gps: GPS, pedidos: pd.DataFrame, aovivo=None):
    """Uma linha por pedido, com a previsão do perfil (v1) e as features do modelo (v2)."""
    rows = []
    cache_estado = {}
    for T, vid, sid in zip(pedidos["T"].to_numpy(), pedidos["id_veiculo"].to_numpy(), pedidos["stop_id"].to_numpy()):
        key = (vid, T)
        if key not in cache_estado:
            cache_estado[key] = gps.estado(rede, vid, T)
        e = cache_estado[key]
        r = {"T": T, "id_veiculo": vid, "stop_id": sid, "ok": 0}
        if e and e["shape"]:
            s = e["shape"]; p = rede.pts(s)
            alvo = next(((k, q) for k, q in enumerate(p) if q[1] == sid and q[3] > e["d0"] + 30), None)
            if alvo:
                k, q = alvo
                t_hist, cob = perfil.tempo(s, e["servico"], e["d0"], q[3])
                k_atual = int(np.searchsorted([x[3] for x in p], e["d0"]))
                r.update(ok=1, shape=s, servico=e["servico"], d0=e["d0"], dist_rest=q[3] - e["d0"],
                         n_pontos=k - k_atual + 1, frac_shape=e["d0"] / max(p[-1][3], 1),
                         t_hist=t_hist, cobertura=cob, atraso_reg=T - e["t0"], t0=e["t0"],
                         v3=e["v3"], v5=e["v5"], parado=e["parado"], n_regs=e["n_regs"])
                if aovivo is not None:
                    r.update(aovivo.feats(vid, s, k_atual - 1, k, T))
        rows.append(r)
    f = pd.DataFrame(rows)
    # (e) interação com os outros ônibus da linha: distância até o ônibus à frente e atrás no mesmo traçado,
    #     em metros e em tempo típico; e o intervalo programado (GTFS, sábado) no horário
    pos = collections.defaultdict(list)
    for (vid, T), e in cache_estado.items():
        if e and e.get("shape"):
            pos[(T, e["shape"])].append((e["d0"], vid))
    gap = {}
    for (T, sh), L in pos.items():
        L.sort()
        for i, (d, vid) in enumerate(L):
            fr = L[i + 1][0] - d if i + 1 < len(L) else np.nan
            tr = d - L[i - 1][0] if i > 0 else np.nan
            gap[(vid, T)] = (fr, tr, len(L), rede.headway(sh, T))
    if len(f) and "shape" in f.columns:
        g = [gap.get((v, T), (np.nan,) * 4) for v, T in zip(f["id_veiculo"], f["T"])]
        f["gap_frente_m"], f["gap_tras_m"], f["frota_shape"], f["hw_prog"] = map(list, zip(*g))
    for c in ("t0", "t_hist"):          # nenhum pedido no traçado: colunas ausentes
        if c not in f.columns:
            f[c] = np.nan
    # previsão v1: posição em t0 + tempo típico; nunca antes de T
    f["prev_v1"] = np.where(f["ok"] == 1, np.maximum(f["T"], f["t0"] + f["t_hist"]), np.nan)
    return f


def rotula(f: pd.DataFrame, chegadas: pd.DataFrame):
    """Primeira chegada observada do veículo no ponto em (T, T+20min]."""
    ch = chegadas.copy()
    ch["t"] = epoch_s(ch["chegada_observada"])
    idx = collections.defaultdict(list)
    for v, s, t in zip(ch["id_veiculo"], ch["stop_id"], ch["t"]):
        idx[(v, s)].append(t)
    for k in idx:
        idx[k].sort()
    y = []
    for T, v, s in zip(f["T"], f["id_veiculo"], f["stop_id"]):
        L = idx.get((v, s), [])
        i = bisect.bisect_right(L, T)
        y.append(L[i] if i < len(L) and L[i] <= T + HORIZONTE else np.nan)
    f = f.copy(); f["y"] = y
    return f


def nota(prev, y):
    """Parcela dentro de 2 min entre os pedidos com resposta conhecida (prev ausente = erro)."""
    m = ~np.isnan(y)
    err = np.abs(np.asarray(prev)[m] - np.asarray(y)[m])
    return float(np.mean(np.nan_to_num(err, nan=1e9) <= 120)), int(m.sum())
