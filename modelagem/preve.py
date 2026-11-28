"""Previsão de chegada para o sistema ao vivo (monitor_rt): mesmo código de features do treino.

    from modelagem.preve import previsor
    p = previsor()                      # carrega artefatos/atual uma vez (None se faltar algo)
    r = p.prever(por_veiculo, T)        # {vid: {stop_id: {"chegada_ts", "eta_s", "p10_ts", "p90_ts", "modelo"}}}

por_veiculo: {id_veiculo: [registros]} de UMA linha, no formato do monitor_rt
             (dicts com t, minuto_ts, latitude, longitude, shape_id, servico, modo).
T:           instante da previsão (epoch s). Só usa registros com t < T e minuto_ts < T.
alvos:       {id_veiculo: [stop_id, ...]} opcional; padrão = os próximos 15 pontos de cada veículo.

O ritmo ao vivo (outros ônibus nos trechos à frente e o próprio ônibus) vem das chegadas calculadas
com o script oficial sobre os registros recebidos (só até T - 60 s), com cache por linha e minuto.
A faixa P10/P90 vem do erro medido no teste cego, por horizonte (artefatos/atual/faixas.json).
"""
import json, os, pickle, sys, threading
import numpy as np, pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import eta, modelos  # noqa: E402
from chegadas_observadas import chegadas as _chegadas_oficial  # noqa: E402  (eta põe scripts/ no path)

ARTEFATOS = os.environ.get("MODELAGEM_ARTEFATOS", os.path.join(AQUI, "artefatos", "atual"))


class Previsor:
    def __init__(self, pasta=ARTEFATOS):
        self.modelo = pickle.load(open(os.path.join(pasta, "modelo.pkl"), "rb"))
        meta = json.load(open(os.path.join(pasta, "faixas.json"), encoding="utf-8"))
        self.versao, self.nome, self.faixas = meta["versao"], meta["modelo"], meta["faixas"]
        self.rede = eta.Rede()
        p = pickle.load(open(os.path.join(pasta, "perfil.pkl"), "rb"))
        self.perfil = eta.PerfilTrechos.__new__(eta.PerfilTrechos)
        self.perfil.rede, self.perfil.med = self.rede, p["med"]
        self.perfil.vel_servico, self.perfil.vel_global, self.perfil._perfil = p["vel_servico"], p["vel_global"], {}
        self._cache, self._lock = {}, threading.Lock()

    # ---------------------------------------------------------------- utilidades
    @staticmethod
    def _tupla(r):
        return (float(r["t"]), r["latitude"], r["longitude"], r.get("shape_id") or "", r.get("servico") or "",
                r.get("modo") or "", float(r.get("minuto_ts", r["t"])))

    def faixa(self, eta_s):
        """(p10, p90) do erro em segundos para uma previsão a eta_s segundos."""
        h = eta_s / 60
        for f in self.faixas:
            if h <= f["horizonte_min"][1]:
                return 60 * f["p10_min"], 60 * f["p90_min"]
        # além de 20 min não há medida (os pedidos do case vão até 20 min): extrapola a última faixa
        # proporcionalmente ao horizonte, para não prometer precisão de 20 min numa chegada de 40
        k = h / self.faixas[-1]["horizonte_min"][1]
        return 60 * k * self.faixas[-1]["p10_min"], 60 * k * self.faixas[-1]["p90_min"]

    def _aovivo(self, chave, gps, T):
        k = (chave, int(T // 60))
        with self._lock:
            if k in self._cache:
                return self._cache[k]
        ant = {v: [r for r in regs if r[0] < T - 60 and r[6] < T] for v, regs in gps.items()}
        ch, _ = _chegadas_oficial(ant, self.rede.stops, self.rede.seq, self.rede.shapes, self.rede.info)
        aov = None
        if ch:
            df = pd.DataFrame([(c[0], c[2], c[3], str(c[6]), c[7], eta.iso(c[9])) for c in ch],
                              columns=["id_veiculo", "servico", "shape_id", "stop_sequence", "stop_id", "chegada_observada"])
            aov = eta.AoVivo(self.rede, self.perfil, df)
        with self._lock:
            if len(self._cache) > 500:
                self._cache.clear()
            self._cache[k] = aov
        return aov

    # ---------------------------------------------------------------- previsão
    def prever(self, por_veiculo, T, alvos=None, k=15, chave=None):
        gps = eta.GPS.__new__(eta.GPS)
        gps.tr = {}
        for vid, regs in por_veiculo.items():
            tup = sorted(set(self._tupla(r) for r in regs if r.get("latitude") is not None))
            if tup:
                gps.tr[vid] = (tup, [x[0] for x in tup])
        ped = []
        for vid in gps.tr:
            if alvos is not None:
                ped += [(T, vid, s) for s in alvos.get(vid, [])]
                continue
            e = gps.estado(self.rede, vid, T)
            if not e or not e["shape"]:
                continue
            n = 0
            for (_n, sid, _nome, dist) in self.rede.pts(e["shape"]):
                if dist > e["d0"] + 30:
                    ped.append((T, vid, sid)); n += 1
                    if n >= k:
                        break
        if not ped:
            return {}
        ped = pd.DataFrame(ped, columns=["T", "id_veiculo", "stop_id"])
        aov = self._aovivo(chave or ",".join(sorted(gps.tr))[:200], {v: x[0] for v, x in gps.tr.items()}, T)
        f = eta.features(self.rede, self.perfil, gps, ped, aov)
        for c in modelos.FEATS:
            if c not in f.columns and c not in ("v_hist", "razao_v3", "razao_v5", "terminal"):
                f[c] = np.nan
        f = f[f["ok"] == 1]
        if f.empty:
            return {}
        fm = modelos.prepara(f)
        prev = modelos.preve(self.modelo, fm)
        out = {}
        for (vid, sid, chegada) in zip(fm["id_veiculo"], fm["stop_id"], prev):
            eta_s = float(chegada - T)
            p10, p90 = self.faixa(eta_s)
            out.setdefault(vid, {})[sid] = {"chegada_ts": float(chegada), "eta_s": eta_s,
                                            "p10_ts": float(chegada + p10), "p90_ts": float(chegada + p90),
                                            "modelo": f"{self.nome} v{self.versao}"}
        return out


_PREVISOR, _ERRO = None, None


def previsor():
    """Singleton; devolve None (e guarda o erro) se os artefatos ou o GTFS não estiverem disponíveis."""
    global _PREVISOR, _ERRO
    if _PREVISOR is None and _ERRO is None:
        try:
            _PREVISOR = Previsor()
        except Exception as e:  # o monitor_rt segue com a previsão v1 própria
            _ERRO = repr(e)
    return _PREVISOR
