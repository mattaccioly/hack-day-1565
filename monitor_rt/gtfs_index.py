"""Índice GTFS + perfis históricos de trecho para ônibus e BRT (MOBI-Rio).

Reaproveita o GTFS oficial (builders-day-rio/mobilidade/referencias/gtfs_schedule.zip)
e os tempos medianos históricos do histórico de chegadas observadas, adicionando:
  - índice espacial de pontos próximos (para o B2C e consultas por coordenada);
  - intervalos programados (frequencies.txt) por faixa horária e dia da semana;
  - tempos relativos do stop_times.txt como fallback (útil para BRT e trechos sem histórico);
  - map-matching (inferência de shape_id) para BRT e veículos sem shape_id válido.
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import io
import math
import os
import pickle
import zipfile
from typing import Any

import numpy as np
import pandas as pd

LAT0 = -22.9
KX = 111320.0 * math.cos(math.radians(LAT0))
KY = 110540.0

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.abspath(
    os.environ.get("DATA_DIR", os.path.join(REPO_ROOT, "builders-day-rio", "mobilidade"))
)
CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)


def xy(lat: Any, lon: Any) -> tuple[np.ndarray, np.ndarray]:
    return (np.asarray(lon, float) + 43.2) * KX, (np.asarray(lat, float) - LAT0) * KY


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def projeta(
    px: float,
    py: float,
    shp: tuple[np.ndarray, np.ndarray, np.ndarray],
    prev: float | None = None,
    janela: tuple[float, float] = (-150.0, 2500.0),
) -> tuple[float, float]:
    """Projeta (px, py) sobre a polilinha do shape -> (distancia_ao_longo_m, afastamento_m)."""
    x, y, d = shp
    ax, ay, bx, by = x[:-1], y[:-1], x[1:], y[1:]
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    l2[l2 == 0] = 1e-9
    t = np.clip(((px - ax) * vx + (py - ay) * vy) / l2, 0.0, 1.0)
    qx, qy = ax + t * vx, ay + t * vy
    off = np.hypot(px - qx, py - qy)
    along = d[:-1] + t * np.sqrt(l2)
    if prev is not None:
        m = (along >= prev + janela[0]) & (along <= prev + janela[1])
        if m.any() and off[m].min() <= 80.0:
            i = int(np.flatnonzero(m)[int(np.argmin(off[m]))])
            return float(along[i]), float(off[i])
    i = int(np.argmin(off))
    return float(along[i]), float(off[i])


def _hms_para_seg(hms: str) -> int | None:
    if not hms:
        return None
    partes = hms.strip().split(":")
    if len(partes) != 3:
        return None
    try:
        return int(partes[0]) * 3600 + int(partes[1]) * 60 + int(partes[2])
    except ValueError:
        return None


def _pontos_no_shape(
    seq: list[tuple[int, str, int | None]],
    stops: dict[str, tuple[str, float, float]],
    shp: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> list[tuple[int, str, str, float, float | None]]:
    """Lista ordenada: (stop_sequence, stop_id, nome, dist_m, rel_gtfs_s)."""
    out: list[tuple[int, str, str, float, float | None]] = []
    prev: float | None = None
    t_base: int | None = None
    for n, sid, arr_s in sorted(seq, key=lambda r: r[0]):
        if sid not in stops:
            continue
        nome, la, lo = stops[sid]
        px, py = xy(la, lo)
        dist, off = projeta(float(px), float(py), shp, prev, janela=(-50.0, 6000.0))
        if off > 100.0:
            continue
        if prev is not None and dist <= prev:
            continue
        if t_base is None and arr_s is not None:
            t_base = arr_s
        rel_s = float(arr_s - t_base) if (arr_s is not None and t_base is not None and arr_s >= t_base) else None
        out.append((n, sid, nome, dist, rel_s))
        prev = dist
    return out


def _modo_por_route(route_type: str, agency_id: str) -> str:
    if agency_id == "20001" or route_type == "702":
        return "brt"
    return "onibus"


class IndiceRedeRT:
    """Índice completo da rede GTFS + perfis históricos de velocidade/tempo."""

    CACHE_VERSION = 2

    def __init__(self, data_dir: str = DATA_DIR, carregar_historico: bool = True):
        self.data_dir = data_dir
        self.gtfs_path = os.path.join(data_dir, "referencias", "gtfs_schedule.zip")
        self._carregar_gtfs()
        self._carregar_perfil_historico(carregar_historico)

    def _carregar_gtfs(self) -> None:
        cache_path = os.path.join(CACHE_DIR, f"gtfs_rt_v{self.CACHE_VERSION}.pkl")
        if os.path.exists(cache_path):
            with open(cache_path, "rb") as f:
                data = pickle.load(f)
            self.__dict__.update(data)
            return

        with zipfile.ZipFile(self.gtfs_path) as z:
            def rd(nome: str):
                with z.open(nome) as fp:
                    yield from csv.DictReader(io.TextIOWrapper(fp, "utf-8-sig"))

            agencies = {r["agency_id"]: r["agency_name"] for r in rd("agency.txt")}
            routes = {
                r["route_id"]: {
                    "route_id": r["route_id"],
                    "servico": r["route_short_name"],
                    "nome_linha": r["route_long_name"],
                    "agency_id": r["agency_id"],
                    "operadora": agencies.get(r["agency_id"], ""),
                    "route_type": r.get("route_type", ""),
                    "modo": _modo_por_route(r.get("route_type", ""), r["agency_id"]),
                }
                for r in rd("routes.txt")
            }
            stops = {
                r["stop_id"]: (r["stop_name"], float(r["stop_lat"]), float(r["stop_lon"]))
                for r in rd("stops.txt")
            }
            cal_dias: dict[str, set[str]] = {}
            dias_cols = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
            for r in rd("calendar.txt"):
                cal_dias[r["service_id"]] = {d for d in dias_cols if r.get(d) == "1"}

            trip_por_shape: dict[str, str] = {}
            trip_meta: dict[str, tuple[str, str]] = {}  # trip_id -> (shape_id, service_id)
            info_shape: dict[str, dict[str, Any]] = {}
            shapes_por_servico: dict[str, list[str]] = collections.defaultdict(list)
            servicos_info: dict[str, dict[str, Any]] = {}

            for r in rd("trips.txt"):
                sid = r["shape_id"]
                tid = r["trip_id"]
                rid = r["route_id"]
                rt = routes.get(rid, {})
                servico = (r.get("trip_short_name") or rt.get("servico") or "").strip()
                trip_meta[tid] = (sid, r["service_id"])
                trip_por_shape.setdefault(sid, tid)
                if sid not in info_shape:
                    info_shape[sid] = {
                        "shape_id": sid,
                        "servico": servico,
                        "route_id": rid,
                        "nome_linha": rt.get("nome_linha", ""),
                        "operadora": rt.get("operadora", ""),
                        "modo": rt.get("modo", "onibus"),
                        "direction_id": r.get("direction_id", ""),
                        "destino": r.get("trip_headsign", ""),
                    }
                if servico and sid not in shapes_por_servico[servico]:
                    shapes_por_servico[servico].append(sid)
                if servico and servico not in servicos_info:
                    servicos_info[servico] = {
                        "servico": servico,
                        "nome_linha": rt.get("nome_linha", ""),
                        "operadora": rt.get("operadora", ""),
                        "modo": rt.get("modo", "onibus"),
                    }

            # Frequências por (shape_id, dia) -> lista de (start_s, end_s, headway_secs)
            headways: dict[tuple[str, str], list[tuple[int, int, int]]] = collections.defaultdict(list)
            for r in rd("frequencies.txt"):
                meta = trip_meta.get(r["trip_id"])
                if not meta:
                    continue
                sid, svc_id = meta
                st_s = _hms_para_seg(r["start_time"])
                en_s = _hms_para_seg(r["end_time"])
                hw = int(float(r["headway_secs"])) if r.get("headway_secs") else 0
                if st_s is None or en_s is None or hw <= 0:
                    continue
                for dia in cal_dias.get(svc_id, set()):
                    headways[(sid, dia)].append((st_s, en_s, hw))
            for k in headways:
                headways[k] = sorted(set(headways[k]))

            # Sequência de pontos da viagem representativa de cada shape
            alvo_trips = {t: s for s, t in trip_por_shape.items()}
            seq_raw: dict[str, list[tuple[int, str, int | None]]] = collections.defaultdict(list)
            for r in rd("stop_times.txt"):
                sid = alvo_trips.get(r["trip_id"])
                if sid:
                    seq_raw[sid].append(
                        (int(r["stop_sequence"]), r["stop_id"], _hms_para_seg(r.get("arrival_time", "")))
                    )

            # Geometria dos shapes
            pts_shp: dict[str, list[tuple[int, float, float]]] = collections.defaultdict(list)
            for r in rd("shapes.txt"):
                pts_shp[r["shape_id"]].append(
                    (int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"]))
                )

            shapes: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
            shapes_latlon: dict[str, list[list[float]]] = {}
            for s, p in pts_shp.items():
                p.sort()
                arr = np.array([(q[1], q[2]) for q in p], float)
                x, y = xy(arr[:, 0], arr[:, 1])
                d = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
                shapes[s] = (x, y, d)
                # Polilinha simplificada (máx ~120 pontos) para payloads rápidos
                passo = max(1, len(p) // 120)
                coords = [[round(q[1], 6), round(q[2], 6)] for q in p[::passo]]
                if coords[-1] != [round(p[-1][1], 6), round(p[-1][2], 6)]:
                    coords.append([round(p[-1][1], 6), round(p[-1][2], 6)])
                shapes_latlon[s] = coords

            pts_por_shape: dict[str, list[tuple[int, str, str, float, float | None]]] = {}
            servicos_por_stop: dict[str, set[str]] = collections.defaultdict(set)
            shapes_por_stop: dict[str, list[str]] = collections.defaultdict(list)

            for s in shapes:
                if s in seq_raw:
                    pts = _pontos_no_shape(seq_raw[s], stops, shapes[s])
                    pts_por_shape[s] = pts
                    svc = info_shape.get(s, {}).get("servico", "")
                    for _, stop_id, _, _, _ in pts:
                        if svc:
                            servicos_por_stop[stop_id].add(svc)
                        shapes_por_stop[stop_id].append(s)

            # Arrays para busca espacial rápida de pontos próximos
            stop_ids = list(stops.keys())
            stop_lats = np.array([stops[s][1] for s in stop_ids], float)
            stop_lons = np.array([stops[s][2] for s in stop_ids], float)
            stop_x, stop_y = xy(stop_lats, stop_lons)

        payload = {
            "stops": stops,
            "info_shape": info_shape,
            "shapes_por_servico": dict(shapes_por_servico),
            "servicos_info": servicos_info,
            "headways": dict(headways),
            "shapes": shapes,
            "shapes_latlon": shapes_latlon,
            "pts_por_shape": pts_por_shape,
            "servicos_por_stop": {k: sorted(v) for k, v in servicos_por_stop.items()},
            "shapes_por_stop": dict(shapes_por_stop),
            "stop_ids": stop_ids,
            "stop_x": stop_x,
            "stop_y": stop_y,
        }
        self.__dict__.update(payload)
        with open(cache_path, "wb") as f:
            pickle.dump(payload, f)

    def _carregar_perfil_historico(self, carregar_historico: bool) -> None:
        cache_path = os.path.join(CACHE_DIR, f"perfil_hist_v{self.CACHE_VERSION}.pkl")
        if os.path.exists(cache_path):
            with open(cache_path, "rb") as f:
                data = pickle.load(f)
            self.med_trecho: dict[tuple[str, int], tuple[float, int]] = data["med_trecho"]
            self.vel_servico: dict[str, float] = data["vel_servico"]
            self.vel_global: float = data["vel_global"]
            self._perfil_cache: dict[str, tuple[np.ndarray, np.ndarray, float, float]] = {}
            return

        self.med_trecho = {}
        self.vel_servico = {}
        self.vel_global = 4.5
        self._perfil_cache = {}
        if not carregar_historico:
            return

        hist_dir = os.path.join(self.data_dir, "historico")
        if not os.path.isdir(hist_dir):
            return

        arqs = sorted(
            os.path.join(hist_dir, f)
            for f in os.listdir(hist_dir)
            if f.startswith("chegadas-observadas-") and f.endswith(".csv.gz")
        )
        if not arqs:
            return

        dfs = [pd.read_csv(a, dtype=str) for a in arqs]
        df = pd.concat(dfs, ignore_index=True)
        d_dt = pd.to_datetime(df["chegada_observada"], utc=True)
        df["t"] = (d_dt - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
        df["stop_sequence"] = df["stop_sequence"].astype(int)

        seg: dict[tuple[str, int], list[float]] = collections.defaultdict(list)
        vel_svc: dict[str, list[float]] = collections.defaultdict(list)
        for (_, s), g in df.sort_values("t").groupby(["id_veiculo", "shape_id"], sort=False):
            p = self.pts_por_shape.get(s, [])
            if len(p) < 2:
                continue
            idx = {n: k for k, (n, *_r) in enumerate(p)}
            ks = g["stop_sequence"].map(idx).to_numpy()
            tt = g["t"].to_numpy()
            svc = g["servico"].iloc[0]
            for a in range(len(ks) - 1):
                k0, k1 = ks[a], ks[a + 1]
                if np.isnan(k0) or np.isnan(k1):
                    continue
                k0, k1 = int(k0), int(k1)
                delta = tt[a + 1] - tt[a]
                if k1 == k0 + 1 and 0 < delta < 900:
                    seg[(s, k0)].append(float(delta))
                    dist_seg = p[k1][3] - p[k0][3]
                    if dist_seg > 0:
                        vel_svc[svc].append(float(dist_seg / delta))

        self.med_trecho = {k: (float(np.median(v)), len(v)) for k, v in seg.items() if len(v) >= 2}
        self.vel_servico = {k: float(np.median(v)) for k, v in vel_svc.items() if len(v) >= 5}
        todas = [x for v in vel_svc.values() for x in v]
        self.vel_global = float(np.median(todas)) if todas else 4.5

        with open(cache_path, "wb") as f:
            pickle.dump(
                {
                    "med_trecho": self.med_trecho,
                    "vel_servico": self.vel_servico,
                    "vel_global": self.vel_global,
                },
                f,
            )

    def perfil_shape(self, shape_id: str, servico: str | None = None) -> tuple[np.ndarray, np.ndarray, float, float]:
        """Retorna (distancias_pontos, tempo_acumulado_s, cobertura_hist, vel_reserva_ms)."""
        if shape_id in self._perfil_cache:
            return self._perfil_cache[shape_id]
        p = self.pts_por_shape.get(shape_id, [])
        dist = np.array([q[3] for q in p], float)
        modo = self.info_shape.get(shape_id, {}).get("modo", "onibus")
        vel_default = 7.5 if modo == "brt" else self.vel_global  # BRT em corredor exclusivo ~27 km/h
        if len(p) < 2:
            res = (dist, np.zeros(len(p)), 0.0, self.vel_servico.get(servico or "", vel_default))
            self._perfil_cache[shape_id] = res
            return res

        vs = [
            (dist[k + 1] - dist[k]) / self.med_trecho[(shape_id, k)][0]
            for k in range(len(p) - 1)
            if (shape_id, k) in self.med_trecho and self.med_trecho[(shape_id, k)][0] > 0
        ]
        v_res = float(np.median(vs)) if len(vs) >= 3 else self.vel_servico.get(servico or "", vel_default)

        dt_seg = np.empty(len(p) - 1, float)
        cobertos = 0
        for k in range(len(p) - 1):
            if (shape_id, k) in self.med_trecho:
                dt_seg[k] = self.med_trecho[(shape_id, k)][0]
                cobertos += 1
            elif p[k][4] is not None and p[k + 1][4] is not None and p[k + 1][4] > p[k][4]:
                # Fallback GTFS stop_times (essencial para BRT!)
                dt_seg[k] = float(p[k + 1][4] - p[k][4])
            else:
                dt_seg[k] = max(5.0, (dist[k + 1] - dist[k]) / max(v_res, 1.5))

        cum = np.concatenate([[0.0], np.cumsum(dt_seg)])
        res = (dist, cum, cobertos / max(1, len(p) - 1), v_res)
        self._perfil_cache[shape_id] = res
        return res

    def tempo_tipico(self, shape_id: str, servico: str | None, d0: float, d1: float) -> tuple[float, float]:
        """Tempo típico em segundos entre distâncias d0 e d1 no shape_id."""
        dist, cum, cob, v_res = self.perfil_shape(shape_id, servico)
        if len(dist) == 0:
            return max(0.0, (d1 - d0) / max(v_res, 2.0)), 0.0

        def _interp(d: float) -> float:
            if d <= dist[0]:
                return float(cum[0] - (dist[0] - d) / max(v_res, 1.5))
            if d >= dist[-1]:
                return float(cum[-1] + (d - dist[-1]) / max(v_res, 1.5))
            return float(np.interp(d, dist, cum))

        return max(0.0, _interp(d1) - _interp(d0)), cob

    def headway_programado(self, shape_id: str, ts_utc: float) -> int | None:
        """Retorna headway programado em segundos (frequencies.txt) para o horário do Rio (UTC-3)."""
        rio_dt = dt.datetime.fromtimestamp(ts_utc, dt.timezone.utc) - dt.timedelta(hours=3)
        dia_nome = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[rio_dt.weekday()]
        segs_dia = rio_dt.hour * 3600 + rio_dt.minute * 60 + rio_dt.second
        faixas = self.headways.get((shape_id, dia_nome)) or self.headways.get((shape_id, "saturday")) or []
        for st_s, en_s, hw in faixas:
            if st_s <= segs_dia <= en_s:
                return hw
        return None

    def inferir_shape(
        self,
        servico: str,
        pontos_gps: list[tuple[float, float, float]],  # [(t, lat, lon), ...]
        sentido_texto: str | None = None,
        direcao_graus: float | None = None,
    ) -> tuple[str | None, float]:
        """Infere o shape_id mais provável quando o GPS não traz shape_id válido (BRT + 22% ônibus).

        Retorna (shape_id, afastamento_ultimo_m).
        """
        candidatos = self.shapes_por_servico.get(servico, [])
        if not candidatos or not pontos_gps:
            return None, 9999.0

        melhor_shape: str | None = None
        melhor_score = float("inf")
        melhor_off = 9999.0

        lats = [p[1] for p in pontos_gps]
        lons = [p[2] for p in pontos_gps]
        xs, ys = xy(lats, lons)

        for s in candidatos:
            shp = self.shapes.get(s)
            if shp is None:
                continue
            prev: float | None = None
            dists = []
            offs = []
            for k in range(len(pontos_gps)):
                d, off = projeta(float(xs[k]), float(ys[k]), shp, prev)
                dists.append(d)
                offs.append(off)
                if off <= 120.0:
                    prev = d
            off_med = float(np.median(offs))
            off_ult = float(offs[-1])
            if off_ult > 250.0 and off_med > 250.0:
                continue

            # Penaliza fortemente se o veículo estiver andando de ré neste shape
            penalidade = 0.0
            if len(dists) >= 2:
                avanco = dists[-1] - dists[0]
                if avanco < -40.0:
                    penalidade += 500.0
                elif avanco > 20.0:
                    penalidade -= 25.0
            elif direcao_graus is not None:
                # Verifica alinhamento com tangente local do shape
                x_s, y_s, d_s = shp
                idx = int(np.clip(np.searchsorted(d_s, dists[-1]), 1, len(d_s) - 1))
                dx, dy = float(x_s[idx] - x_s[idx - 1]), float(y_s[idx] - y_s[idx - 1])
                if dx * dx + dy * dy > 1.0:
                    # bearing geográfico: 0=Norte (+y), 90=Leste (+x)
                    ang_shape = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
                    diff = abs((direcao_graus - ang_shape + 180.0) % 360.0 - 180.0)
                    if diff > 105.0:
                        penalidade += 300.0

            score = off_ult + 0.5 * off_med + penalidade
            if score < melhor_score:
                melhor_score = score
                melhor_shape = s
                melhor_off = off_ult

        if melhor_shape is None or melhor_off > 350.0:
            return None, melhor_off
        return melhor_shape, melhor_off

    def pontos_proximos(
        self,
        lat: float,
        lon: float,
        raio_m: float = 500.0,
        limite: int = 15,
        modo: str | None = None,
    ) -> list[dict[str, Any]]:
        """Busca pontos GTFS num raio em metros a partir de (lat, lon)."""
        px, py = xy(lat, lon)
        dists = np.hypot(self.stop_x - float(px), self.stop_y - float(py))
        cand_idx = np.flatnonzero(dists <= raio_m)
        cand_idx = cand_idx[np.argsort(dists[cand_idx])]
        out = []
        for idx in cand_idx:
            sid = self.stop_ids[int(idx)]
            linhas = self.servicos_por_stop.get(sid, [])
            if not linhas:
                continue
            modos = sorted({self.servicos_info.get(l, {}).get("modo", "onibus") for l in linhas})
            if modo and modo not in modos:
                continue
            nome, s_lat, s_lon = self.stops[sid]
            out.append(
                {
                    "stop_id": sid,
                    "stop_name": nome,
                    "lat": round(s_lat, 6),
                    "lon": round(s_lon, 6),
                    "dist_m": round(float(dists[int(idx)])),
                    "modos": modos,
                    "linhas": linhas,
                }
            )
            if len(out) >= limite:
                break
        return out

    def listar_linhas(self, modo: str | None = None, busca: str | None = None, limite: int = 50) -> list[dict[str, Any]]:
        termo = (busca or "").strip().lower()
        out = []
        for svc, info in sorted(self.servicos_info.items()):
            if modo and info["modo"] != modo:
                continue
            if termo and termo not in svc.lower() and termo not in info["nome_linha"].lower():
                continue
            out.append(
                {
                    **info,
                    "qtd_tracados": len(self.shapes_por_servico.get(svc, [])),
                }
            )
            if len(out) >= limite:
                break
        return out

    def linhas_na_area(self, lat: float, lon: float, raio_m: float = 1500.0, limite: int = 25) -> list[dict[str, Any]]:
        """Identifica todas as linhas (ônibus e BRT) com paradas dentro de um raio (para CCO/alagamento)."""
        px, py = xy(lat, lon)
        dists = np.hypot(self.stop_x - float(px), self.stop_y - float(py))
        idxs = np.flatnonzero(dists <= raio_m)
        contagem: dict[str, int] = collections.Counter()
        min_dist: dict[str, float] = {}
        amostra_ponto: dict[str, str] = {}

        for idx in idxs:
            sid = self.stop_ids[int(idx)]
            d = float(dists[int(idx)])
            nome_pt = self.stops[sid][0]
            for svc in self.servicos_por_stop.get(sid, []):
                contagem[svc] += 1
                if svc not in min_dist or d < min_dist[svc]:
                    min_dist[svc] = d
                    amostra_ponto[svc] = nome_pt

        ranqueadas = sorted(contagem.items(), key=lambda kv: (-kv[1], min_dist[kv[0]]))[:limite]
        out = []
        for svc, qtd_pts in ranqueadas:
            info = self.servicos_info.get(svc, {})
            out.append(
                {
                    "servico": svc,
                    "modo": info.get("modo", "onibus"),
                    "nome_linha": info.get("nome_linha", svc),
                    "operadora": info.get("operadora", ""),
                    "paradas_na_area": qtd_pts,
                    "distancia_min_m": round(min_dist[svc]),
                    "ponto_referencia": amostra_ponto[svc],
                }
            )
        return out

    def linhas_alternativas(
        self,
        servico: str,
        stop_id: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        raio_m: float = 400.0,
        limite: int = 8,
        stop_id_destino: str | None = None,
        destino_lat: float | None = None,
        destino_lon: float | None = None,
        raio_destino_m: float = 400.0,
    ) -> dict[str, Any]:
        """Sugere linhas alternativas (ônibus/BRT) a poucos minutos de caminhada.

        Com destino: só entra a linha que tem, **no mesmo traçado**, um ponto perto da origem
        antes de um ponto perto do destino (confere destino e sentido).
        Sem destino: ordena por pontos em comum com a linha original e marca ``confere_destino: False``.
        """
        if stop_id and stop_id in self.stops:
            nome_ref, ref_lat, ref_lon = self.stops[stop_id]
        elif lat is not None and lon is not None:
            nome_ref, ref_lat, ref_lon = "coordenada informada", lat, lon
        else:
            # Usa ponto médio do primeiro shape da linha como referência
            shapes_svc = self.shapes_por_servico.get(servico, [])
            if not shapes_svc or not self.pts_por_shape.get(shapes_svc[0]):
                return {"servico_base": servico, "referencia": None, "destino": None, "confere_destino": False, "alternativas": []}
            pts0 = self.pts_por_shape[shapes_svc[0]]
            mid = pts0[len(pts0) // 2]
            nome_ref, ref_lat, ref_lon = self.stops[mid[1]]

        destino: dict[str, Any] | None = None
        if stop_id_destino and stop_id_destino in self.stops:
            nome_d, d_lat, d_lon = self.stops[stop_id_destino]
            destino = {"nome": nome_d, "lat": round(d_lat, 6), "lon": round(d_lon, 6), "raio_m": raio_destino_m}
        elif destino_lat is not None and destino_lon is not None:
            destino = {"nome": "coordenada informada", "lat": destino_lat, "lon": destino_lon, "raio_m": raio_destino_m}

        # Conjunto de stop_ids atendidos pela linha original (para medir sobreposição de corredor)
        stops_da_linha: set[str] = set()
        for sid_shp in self.shapes_por_servico.get(servico, []):
            for _, st_id, _, _, _ in self.pts_por_shape.get(sid_shp, []):
                stops_da_linha.add(st_id)

        pts_prox = self.pontos_proximos(ref_lat, ref_lon, raio_m=raio_m, limite=60)
        dist_origem = {pt["stop_id"]: pt["dist_m"] for pt in pts_prox}
        dist_destino: dict[str, int] = {}
        if destino:
            dist_destino = {
                pt["stop_id"]: pt["dist_m"]
                for pt in self.pontos_proximos(destino["lat"], destino["lon"], raio_m=raio_destino_m, limite=60)
            }

        def melhor_viagem(svc: str) -> dict[str, Any] | None:
            """Melhor par (embarque, desembarque) da linha no mesmo traçado, com o embarque antes."""
            melhor: dict[str, Any] | None = None
            for shp in self.shapes_por_servico.get(svc, []):
                pts = self.pts_por_shape.get(shp, [])
                emb: tuple[int, int, str, str, float] | None = None  # (caminhada, índice, stop_id, nome, dist_m)
                for i, (_, st_id, nome_pt, d_pt, _) in enumerate(pts):
                    if st_id in dist_destino and emb is not None and i > emb[1]:
                        total = emb[0] + dist_destino[st_id]
                        if melhor is None or total < melhor["_total"]:
                            info_shp = self.info_shape.get(shp, {})
                            t_viag_s, _ = self.tempo_tipico(shp, svc, emb[4], float(d_pt))
                            melhor = {
                                "_total": total,
                                "shape_id": shp,
                                "sentido_destino": info_shp.get("destino", ""),
                                "stop_id_embarque": emb[2],
                                "stop_name_embarque": emb[3],
                                "caminhada_m": emb[0],
                                "stop_id_desembarque": st_id,
                                "stop_name_desembarque": nome_pt,
                                "caminhada_destino_m": dist_destino[st_id],
                                "paradas_no_trecho": i - emb[1],
                                "viagem_min": round(max(1.0, t_viag_s / 60.0), 1),
                            }
                    if st_id in dist_origem and (emb is None or dist_origem[st_id] <= emb[0]):
                        emb = (dist_origem[st_id], i, st_id, nome_pt, float(d_pt))
            return melhor

        linha_base_atende_destino = bool(destino) and melhor_viagem(servico) is not None

        candidatos: dict[str, dict[str, Any]] = {}
        for pt in pts_prox:
            for svc in pt["linhas"]:
                if svc == servico or svc in candidatos:
                    continue
                info = self.servicos_info.get(svc, {})
                stops_alt: set[str] = set()
                for shp_alt in self.shapes_por_servico.get(svc, []):
                    for _, st_id, _, _, _ in self.pts_por_shape.get(shp_alt, []):
                        stops_alt.add(st_id)
                item = {
                    "servico": svc,
                    "modo": info.get("modo", "onibus"),
                    "nome_linha": info.get("nome_linha", svc),
                    "operadora": info.get("operadora", ""),
                    "stop_id_embarque": pt["stop_id"],
                    "stop_name_embarque": pt["stop_name"],
                    "caminhada_m": pt["dist_m"],
                    "caminhada_min": round(pt["dist_m"] / 72.0, 1),  # ~1,2 m/s
                    "paradas_em_comum_corredor": len(stops_da_linha & stops_alt),
                    "confere_destino": False,
                }
                if destino:
                    viagem = melhor_viagem(svc)
                    if viagem is None:
                        continue  # não chega ao destino nesse sentido
                    viagem.pop("_total")
                    item.update(viagem)
                    item["caminhada_min"] = round(item["caminhada_m"] / 72.0, 1)
                    item["caminhada_destino_min"] = round(item["caminhada_destino_m"] / 72.0, 1)
                    item["confere_destino"] = True
                candidatos[svc] = item

        if destino:
            # Menos caminhada total primeiro; BRT desempata
            chave = lambda x: (x["caminhada_m"] + x["caminhada_destino_m"], 0 if x["modo"] == "brt" else 1, x["paradas_no_trecho"])
        else:
            # Mais paradas em comum no corredor, desempatando por BRT e menor caminhada
            chave = lambda x: (-x["paradas_em_comum_corredor"], 0 if x["modo"] == "brt" else 1, x["caminhada_m"])
        alternativas = sorted(candidatos.values(), key=chave)[:limite]
        return {
            "servico_base": servico,
            "referencia": {"nome": nome_ref, "lat": round(ref_lat, 6), "lon": round(ref_lon, 6), "raio_m": raio_m},
            "destino": destino,
            "confere_destino": bool(destino),
            "linha_base_atende_destino": linha_base_atende_destino if destino else None,
            "aviso": None
            if destino
            else "Destino não informado: a lista não confere destino nem sentido. Não prometa a alternativa ao passageiro sem informar o destino.",
            "alternativas": alternativas,
        }

    def _vizinhos_paradas(self, raio_m: float) -> dict[str, list[tuple[str, float]]]:
        """Mapa lazy-cached stop_id -> [(stop_vizinho, dist_m)] dentro de raio_m (inclui o próprio ponto)."""
        cache = getattr(self, "_cache_vizinhos", None)
        if cache is None:
            cache = {}
            self._cache_vizinhos = cache
        chave = int(round(raio_m))
        if chave in cache:
            return cache[chave]

        cell = max(80.0, float(raio_m))
        coords: dict[str, tuple[float, float]] = {}
        grid: dict[tuple[int, int], list[tuple[str, float, float]]] = collections.defaultdict(list)
        for st_id, (_, la, lo) in self.stops.items():
            px = (lo + 43.2) * KX
            py = (la - LAT0) * KY
            coords[st_id] = (px, py)
            grid[(int(px // cell), int(py // cell))].append((st_id, px, py))

        viz: dict[str, list[tuple[str, float]]] = {}
        for st_id, (x1, y1) in coords.items():
            gx, gy = int(x1 // cell), int(y1 // cell)
            lista: list[tuple[str, float]] = [(st_id, 0.0)]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for st2, x2, y2 in grid.get((gx + dx, gy + dy), ()):
                        if st2 == st_id:
                            continue
                        d = math.hypot(x2 - x1, y2 - y1)
                        if d <= raio_m:
                            lista.append((st2, d))
            viz[st_id] = lista
        cache[chave] = viz
        return viz

    def planejar_rotas(
        self,
        origem_lat: float,
        origem_lon: float,
        destino_lat: float,
        destino_lon: float,
        raio_m: float = 900.0,
        raio_destino_m: float = 900.0,
        raio_baldeacao_m: float = 250.0,
        incluir_baldeacao: bool = True,
        max_baldeacoes: int = 2,
        modo: str | None = None,
        limite: int = 6,
    ) -> dict[str, Any]:
        """Planeja rotas completas A -> B (diretas, 1 baldeação e até 2 baldeações / 3 linhas) na rede GTFS.

        Usa busca em camadas (diretas + 1 baldeação + meet-in-the-middle para 2 baldeações)
        com tempos de viagem calibrados pelo histórico observado do hackathon.
        """
        raio_o = float(raio_m)
        raio_d = float(raio_destino_m)
        pts_o = self.pontos_proximos(origem_lat, origem_lon, raio_m=raio_o, limite=80, modo=modo)
        if not pts_o and raio_o < 1600.0:
            raio_o = 1600.0
            pts_o = self.pontos_proximos(origem_lat, origem_lon, raio_m=raio_o, limite=80, modo=modo)

        pts_d = self.pontos_proximos(destino_lat, destino_lon, raio_m=raio_d, limite=80, modo=modo)
        if not pts_d and raio_d < 1600.0:
            raio_d = 1600.0
            pts_d = self.pontos_proximos(destino_lat, destino_lon, raio_m=raio_d, limite=80, modo=modo)

        dist_o = {pt["stop_id"]: int(pt["dist_m"]) for pt in pts_o}
        dist_d = {pt["stop_id"]: int(pt["dist_m"]) for pt in pts_d}
        if not dist_o or not dist_d:
            return {
                "origem": {"lat": round(origem_lat, 6), "lon": round(origem_lon, 6), "raio_m": raio_o},
                "destino": {"lat": round(destino_lat, 6), "lon": round(destino_lon, 6), "raio_m": raio_d},
                "total": 0,
                "total_diretas": 0,
                "total_baldeacoes": 0,
                "rotas": [],
            }

        def _penalidade_noturna(svc: str) -> float:
            # Linhas SN* (Serviço Noturno) só rodam de madrugada; desempata em favor das diurnas
            return 14.0 if svc.upper().startswith("SN") else 0.0

        def _permitido(svc: str) -> bool:
            if modo is None:
                return True
            return self.servicos_info.get(svc, {}).get("modo", "onibus") == modo

        def _montar_trecho(
            svc: str,
            shp: str,
            emb: tuple[int, str, str, float],
            des: tuple[int, str, str, float],
        ) -> dict[str, Any]:
            info = self.servicos_info.get(svc, {})
            info_shp = self.info_shape.get(shp, {})
            _, emb_lat, emb_lon = self.stops[emb[1]]
            _, des_lat, des_lon = self.stops[des[1]]
            t_viag_s, _ = self.tempo_tipico(shp, svc, emb[3], des[3])
            return {
                "servico": svc,
                "modo": info.get("modo", "onibus"),
                "nome_linha": info.get("nome_linha", svc),
                "operadora": info.get("operadora", ""),
                "shape_id": shp,
                "sentido_destino": info_shp.get("destino", ""),
                "stop_id_embarque": emb[1],
                "stop_name_embarque": emb[2],
                "emb_lat": round(emb_lat, 6),
                "emb_lon": round(emb_lon, 6),
                "stop_id_desembarque": des[1],
                "stop_name_desembarque": des[2],
                "des_lat": round(des_lat, 6),
                "des_lon": round(des_lon, 6),
                "paradas_no_trecho": int(des[0] - emb[0]),
                "viagem_min": round(max(1.0, t_viag_s / 60.0), 1),
            }

        def _est_viag_min(svc: str, d_ini: float, d_fim: float, r_ini: float | None, r_fim: float | None) -> float:
            if r_ini is not None and r_fim is not None and r_fim > r_ini:
                return max(1.0, (r_fim - r_ini) / 60.0)
            vel_m_min = 466.0 if self.servicos_info.get(svc, {}).get("modo") == "brt" else 300.0
            return max(1.0, (d_fim - d_ini) / vel_m_min)

        svcs_o = sorted({svc for pt in pts_o for svc in pt["linhas"] if _permitido(svc)})
        svcs_d = sorted({svc for pt in pts_d for svc in pt["linhas"] if _permitido(svc)})

        # Rodada 1: rotas diretas (0 baldeações)
        diretas_raw: list[dict[str, Any]] = []
        svcs_diretos: set[str] = set()
        for svc in svcs_o:
            melhor: tuple[float, str, tuple[int, str, str, float], tuple[int, str, str, float], int, int] | None = None
            for shp in self.shapes_por_servico.get(svc, []):
                pts = self.pts_por_shape.get(shp, [])
                emb: tuple[int, str, str, float, float | None, int] | None = None
                for i, (_, st_id, nome_pt, d_pt, rel_s) in enumerate(pts):
                    if st_id in dist_d and emb is not None and i > emb[0]:
                        cam_o = emb[5] / 72.0
                        cam_d = dist_d[st_id] / 72.0
                        est = cam_o + _est_viag_min(svc, emb[3], float(d_pt), emb[4], rel_s) + cam_d
                        if melhor is None or est < melhor[0]:
                            melhor = (
                                est,
                                shp,
                                (emb[0], emb[1], emb[2], emb[3]),
                                (i, st_id, nome_pt, float(d_pt)),
                                emb[5],
                                dist_d[st_id],
                            )
                    if st_id in dist_o and (emb is None or dist_o[st_id] <= emb[5]):
                        emb = (i, st_id, nome_pt, float(d_pt), rel_s, dist_o[st_id])
            if melhor is None:
                continue
            _, shp, emb_t, des_t, dm_o, dm_d = melhor
            trecho = _montar_trecho(svc, shp, emb_t, des_t)
            cam_o_min = round(dm_o / 72.0, 1)
            cam_d_min = round(dm_d / 72.0, 1)
            tempo_total = round(cam_o_min + trecho["viagem_min"] + cam_d_min, 1)
            svcs_diretos.add(svc)
            diretas_raw.append(
                {
                    "tipo": "direta",
                    "baldeacoes": 0,
                    "caminhada_origem_m": dm_o,
                    "caminhada_origem_min": cam_o_min,
                    "caminhada_baldeacao_m": 0,
                    "caminhada_baldeacao_min": 0.0,
                    "caminhadas_baldeacao": [],
                    "caminhada_destino_m": dm_d,
                    "caminhada_destino_min": cam_d_min,
                    "espera_baldeacao_min": 0.0,
                    "tempo_estimado_min": tempo_total,
                    "trechos": [trecho],
                }
            )

        diretas_raw.sort(
            key=lambda r: (
                r["tempo_estimado_min"] + _penalidade_noturna(r["trechos"][0]["servico"]),
                0 if r["trechos"][0]["modo"] == "brt" else 1,
                r["caminhada_origem_m"] + r["caminhada_destino_m"],
            )
        )

        # Rodada 2: rotas com 1 baldeação
        baldeacoes_raw: list[dict[str, Any]] = []
        if incluir_baldeacao and (len(diretas_raw) < limite or len(diretas_raw) < 3):
            # Varredura de ida: top 3 serviços distintos alcançando cada parada intermediária
            leg1_por_stop: dict[str, list[tuple[float, str, str, tuple[int, str, str, float], tuple[int, str, str, float], int]]] = {}
            for svc1 in svcs_o:
                pen1 = _penalidade_noturna(svc1)
                for shp1 in self.shapes_por_servico.get(svc1, []):
                    pts = self.pts_por_shape.get(shp1, [])
                    emb1: tuple[int, str, str, float, float | None, int] | None = None
                    for i, (_, st_id, nome_pt, d_pt, rel_s) in enumerate(pts):
                        if st_id in dist_o and (emb1 is None or dist_o[st_id] < emb1[5]):
                            emb1 = (i, st_id, nome_pt, float(d_pt), rel_s, dist_o[st_id])
                            continue
                        if emb1 is None or i <= emb1[0]:
                            continue
                        custo1 = emb1[5] / 72.0 + _est_viag_min(svc1, emb1[3], float(d_pt), emb1[4], rel_s) + pen1
                        cand = (
                            custo1,
                            svc1,
                            shp1,
                            (emb1[0], emb1[1], emb1[2], emb1[3]),
                            (i, st_id, nome_pt, float(d_pt)),
                            emb1[5],
                        )
                        atual = leg1_por_stop.get(st_id)
                        if atual is None:
                            leg1_por_stop[st_id] = [cand]
                        else:
                            substituido = False
                            for k, ex in enumerate(atual):
                                if ex[1] == svc1:
                                    if custo1 < ex[0]:
                                        atual[k] = cand
                                    substituido = True
                                    break
                            if not substituido:
                                if len(atual) < 3:
                                    atual.append(cand)
                                else:
                                    idx_pior = max(range(len(atual)), key=lambda idx: atual[idx][0])
                                    if custo1 < atual[idx_pior][0]:
                                        atual[idx_pior] = cand

            # Varredura de volta: top 3 serviços distintos saindo de cada parada intermediária até destino
            leg2_por_stop: dict[str, list[tuple[float, str, str, tuple[int, str, str, float], tuple[int, str, str, float], int]]] = {}
            for svc2 in svcs_d:
                pen2 = _penalidade_noturna(svc2)
                for shp2 in self.shapes_por_servico.get(svc2, []):
                    pts = self.pts_por_shape.get(shp2, [])
                    des2: tuple[int, str, str, float, float | None, int] | None = None
                    for i in range(len(pts) - 1, -1, -1):
                        _, st_id, nome_pt, d_pt, rel_s = pts[i]
                        if st_id in dist_d and (des2 is None or dist_d[st_id] < des2[5]):
                            des2 = (i, st_id, nome_pt, float(d_pt), rel_s, dist_d[st_id])
                            continue
                        if des2 is None or i >= des2[0]:
                            continue
                        custo2 = _est_viag_min(svc2, float(d_pt), des2[3], rel_s, des2[4]) + des2[5] / 72.0 + pen2
                        cand = (
                            custo2,
                            svc2,
                            shp2,
                            (i, st_id, nome_pt, float(d_pt)),
                            (des2[0], des2[1], des2[2], des2[3]),
                            des2[5],
                        )
                        atual = leg2_por_stop.get(st_id)
                        if atual is None:
                            leg2_por_stop[st_id] = [cand]
                        else:
                            substituido = False
                            for k, ex in enumerate(atual):
                                if ex[1] == svc2:
                                    if custo2 < ex[0]:
                                        atual[k] = cand
                                    substituido = True
                                    break
                            if not substituido:
                                if len(atual) < 3:
                                    atual.append(cand)
                                else:
                                    idx_pior = max(range(len(atual)), key=lambda idx: atual[idx][0])
                                    if custo2 < atual[idx_pior][0]:
                                        atual[idx_pior] = cand

            def _buscar_pares(raio_b: float) -> dict[tuple[str, str], tuple[float, Any, Any, float]]:
                cell = max(80.0, float(raio_b))
                grid: dict[tuple[int, int], list[tuple[str, float, float]]] = collections.defaultdict(list)
                for st2 in leg2_por_stop:
                    info_st2 = self.stops.get(st2)
                    if not info_st2:
                        continue
                    _, la2, lo2 = info_st2
                    x2 = (lo2 + 43.2) * KX
                    y2 = (la2 - LAT0) * KY
                    grid[(int(x2 // cell), int(y2 // cell))].append((st2, x2, y2))

                melhores_pares: dict[tuple[str, str], tuple[float, Any, Any, float]] = {}
                for st1, cands1 in leg1_por_stop.items():
                    info_st1 = self.stops.get(st1)
                    if not info_st1:
                        continue
                    _, la1, lo1 = info_st1
                    x1 = (lo1 + 43.2) * KX
                    y1 = (la1 - LAT0) * KY
                    gx, gy = int(x1 // cell), int(y1 // cell)
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            for st2, x2, y2 in grid.get((gx + dx, gy + dy), ()):
                                d_trans = 0.0 if st1 == st2 else math.hypot(x2 - x1, y2 - y1)
                                if d_trans > raio_b:
                                    continue
                                walk_b = 0.0 if st1 == st2 else d_trans / 72.0
                                for c1 in cands1:
                                    for c2 in leg2_por_stop[st2]:
                                        if c1[1] == c2[1]:
                                            continue
                                        if diretas_raw and (c1[1] in svcs_diretos or c2[1] in svcs_diretos):
                                            continue
                                        est_total = c1[0] + walk_b + 5.0 + c2[0]
                                        chave_par = (c1[1], c2[1])
                                        prev_par = melhores_pares.get(chave_par)
                                        if prev_par is None or est_total < prev_par[0]:
                                            melhores_pares[chave_par] = (est_total, c1, c2, d_trans)
                return melhores_pares

            pares = _buscar_pares(float(raio_baldeacao_m))
            if not pares and not diretas_raw and raio_baldeacao_m < 450.0:
                pares = _buscar_pares(450.0)

            melhor_direta_min = diretas_raw[0]["tempo_estimado_min"] if diretas_raw else None
            top_pares = sorted(pares.values(), key=lambda x: x[0])[:24]
            for _, c1, c2, d_trans in top_pares:
                t1 = _montar_trecho(c1[1], c1[2], c1[3], c1[4])
                t2 = _montar_trecho(c2[1], c2[2], c2[3], c2[4])
                cam_o_min = round(c1[5] / 72.0, 1)
                cam_b_m = int(round(d_trans))
                cam_b_min = 0.0 if cam_b_m == 0 else round(cam_b_m / 72.0, 1)
                cam_d_min = round(c2[5] / 72.0, 1)
                espera_b_min = 5.0
                tempo_total = round(
                    cam_o_min + t1["viagem_min"] + cam_b_min + espera_b_min + t2["viagem_min"] + cam_d_min,
                    1,
                )
                if melhor_direta_min is not None and tempo_total > melhor_direta_min * 1.45:
                    continue
                baldeacoes_raw.append(
                    {
                        "tipo": "baldeacao",
                        "baldeacoes": 1,
                        "caminhada_origem_m": c1[5],
                        "caminhada_origem_min": cam_o_min,
                        "caminhada_baldeacao_m": cam_b_m,
                        "caminhada_baldeacao_min": cam_b_min,
                        "caminhadas_baldeacao": [{"m": cam_b_m, "min": cam_b_min}],
                        "caminhada_destino_m": c2[5],
                        "caminhada_destino_min": cam_d_min,
                        "espera_baldeacao_min": espera_b_min,
                        "tempo_estimado_min": tempo_total,
                        "trechos": [t1, t2],
                    }
                )
            baldeacoes_raw.sort(
                key=lambda r: (
                    r["tempo_estimado_min"] + sum(_penalidade_noturna(t["servico"]) for t in r["trechos"]),
                    0 if any(t["modo"] == "brt" for t in r["trechos"]) else 1,
                    r["caminhada_baldeacao_m"],
                )
            )

            # Rodada 3: rotas com 2 baldeações (3 linhas) via meet-in-the-middle
            # Roda quando não há direta e (faltam opções de 1 baldeação OU a melhor de 1 baldeação é longa > 75 min)
            if max_baldeacoes >= 2 and not diretas_raw and (
                len(baldeacoes_raw) < limite
                or (baldeacoes_raw and baldeacoes_raw[0]["tempo_estimado_min"] > 75.0)
            ):
                def _buscar_triplas(raio_b: float) -> dict[tuple[str, str, str], tuple[float, Any, Any, Any, float, float]]:
                    viz = self._vizinhos_paradas(raio_b)
                    alcan_1: dict[str, tuple[float, Any, float]] = {}
                    for st1, cands1 in leg1_por_stop.items():
                        c1 = min(cands1, key=lambda x: x[0])
                        for st_m, d_m in viz.get(st1, ((st1, 0.0),)):
                            custo = c1[0] + (0.0 if d_m == 0.0 else d_m / 72.0)
                            prev = alcan_1.get(st_m)
                            if prev is None or custo < prev[0]:
                                alcan_1[st_m] = (custo, c1, d_m)

                    chega_3: dict[str, tuple[float, Any, float]] = {}
                    for st3, cands3 in leg2_por_stop.items():
                        c3 = min(cands3, key=lambda x: x[0])
                        for st_m, d_m in viz.get(st3, ((st3, 0.0),)):
                            custo = c3[0] + (0.0 if d_m == 0.0 else d_m / 72.0)
                            prev = chega_3.get(st_m)
                            if prev is None or custo < prev[0]:
                                chega_3[st_m] = (custo, c3, d_m)

                    if not alcan_1 or not chega_3:
                        return {}

                    melhores_triplas: dict[tuple[str, str, str], tuple[float, Any, Any, Any, float, float]] = {}
                    for svc_m, shps_m in self.shapes_por_servico.items():
                        if not _permitido(svc_m):
                            continue
                        pen_m = _penalidade_noturna(svc_m)
                        vel_m = 466.0 if self.servicos_info.get(svc_m, {}).get("modo") == "brt" else 300.0
                        for shp_m in shps_m:
                            pts = self.pts_por_shape.get(shp_m, [])
                            if len(pts) < 2:
                                continue
                            melhor_emb: tuple[float, int, str, str, float, Any, float, float] | None = None
                            for i, (_, st_id, nome_pt, d_pt, _) in enumerate(pts):
                                d_f = float(d_pt)
                                # Checa se dá para descer aqui e pegar a 3ª perna
                                ch3 = chega_3.get(st_id)
                                if ch3 is not None and melhor_emb is not None and i > melhor_emb[1]:
                                    c1 = melhor_emb[5]
                                    c3 = ch3[1]
                                    if svc_m != c1[1] and svc_m != c3[1] and c1[1] != c3[1]:
                                        mid_viag = max(1.0, (d_f - melhor_emb[4]) / vel_m)
                                        est_total = melhor_emb[7] + 5.0 + mid_viag + pen_m + 5.0 + ch3[0]
                                        chave_t = (c1[1], svc_m, c3[1])
                                        prev_t = melhores_triplas.get(chave_t)
                                        if prev_t is None or est_total < prev_t[0]:
                                            mid_info = (
                                                svc_m,
                                                shp_m,
                                                (melhor_emb[1], melhor_emb[2], melhor_emb[3], melhor_emb[4]),
                                                (i, st_id, nome_pt, d_f),
                                            )
                                            melhores_triplas[chave_t] = (est_total, c1, mid_info, c3, melhor_emb[6], ch3[2])

                                # Atualiza melhor embarque na perna do meio visto até agora
                                a1 = alcan_1.get(st_id)
                                if a1 is not None:
                                    score_adj = a1[0] - d_f / vel_m
                                    if melhor_emb is None or score_adj < melhor_emb[0]:
                                        melhor_emb = (score_adj, i, st_id, nome_pt, d_f, a1[1], a1[2], a1[0])
                    return melhores_triplas

                triplas = _buscar_triplas(float(raio_baldeacao_m))
                if not triplas and not baldeacoes_raw and raio_baldeacao_m < 450.0:
                    triplas = _buscar_triplas(450.0)

                melhor_1b_min = baldeacoes_raw[0]["tempo_estimado_min"] if baldeacoes_raw else None
                baldeacoes2_raw: list[dict[str, Any]] = []
                for _, c1, mid_info, c3, d_t1, d_t2 in sorted(triplas.values(), key=lambda x: x[0])[:18]:
                    t1 = _montar_trecho(c1[1], c1[2], c1[3], c1[4])
                    t2 = _montar_trecho(mid_info[0], mid_info[1], mid_info[2], mid_info[3])
                    t3 = _montar_trecho(c3[1], c3[2], c3[3], c3[4])
                    cam_o_min = round(c1[5] / 72.0, 1)
                    cam_b1_m = int(round(d_t1))
                    cam_b1_min = 0.0 if cam_b1_m == 0 else round(cam_b1_m / 72.0, 1)
                    cam_b2_m = int(round(d_t2))
                    cam_b2_min = 0.0 if cam_b2_m == 0 else round(cam_b2_m / 72.0, 1)
                    cam_d_min = round(c3[5] / 72.0, 1)
                    espera_b_min = 10.0  # 2 baldeações (~5 min cada)
                    tempo_total = round(
                        cam_o_min
                        + t1["viagem_min"]
                        + cam_b1_min
                        + t2["viagem_min"]
                        + cam_b2_min
                        + espera_b_min
                        + t3["viagem_min"]
                        + cam_d_min,
                        1,
                    )
                    if melhor_1b_min is not None and tempo_total > melhor_1b_min * 1.25:
                        continue
                    baldeacoes2_raw.append(
                        {
                            "tipo": "baldeacao",
                            "baldeacoes": 2,
                            "caminhada_origem_m": c1[5],
                            "caminhada_origem_min": cam_o_min,
                            "caminhada_baldeacao_m": cam_b1_m + cam_b2_m,
                            "caminhada_baldeacao_min": round(cam_b1_min + cam_b2_min, 1),
                            "caminhadas_baldeacao": [
                                {"m": cam_b1_m, "min": cam_b1_min},
                                {"m": cam_b2_m, "min": cam_b2_min},
                            ],
                            "caminhada_destino_m": c3[5],
                            "caminhada_destino_min": cam_d_min,
                            "espera_baldeacao_min": espera_b_min,
                            "tempo_estimado_min": tempo_total,
                            "trechos": [t1, t2, t3],
                        }
                    )
                baldeacoes2_raw.sort(
                    key=lambda r: (
                        r["tempo_estimado_min"] + sum(_penalidade_noturna(t["servico"]) for t in r["trechos"]),
                        0 if any(t["modo"] == "brt" for t in r["trechos"]) else 1,
                        r["caminhada_baldeacao_m"],
                    )
                )
                baldeacoes_raw = (baldeacoes_raw + baldeacoes2_raw[:limite])

        # Combina priorizando menos baldeações (leve bônus de conveniência de 5 min por baldeação)
        combinadas = diretas_raw[:limite] + baldeacoes_raw[: limite * 2]
        combinadas.sort(
            key=lambda r: (
                r["tempo_estimado_min"]
                + (5.0 * r["baldeacoes"])
                + sum(_penalidade_noturna(t["servico"]) for t in r["trechos"]),
                r["baldeacoes"],
            )
        )
        rotas = combinadas[:limite]
        return {
            "origem": {"lat": round(origem_lat, 6), "lon": round(origem_lon, 6), "raio_m": raio_o},
            "destino": {"lat": round(destino_lat, 6), "lon": round(destino_lon, 6), "raio_m": raio_d},
            "total": len(rotas),
            "total_diretas": sum(1 for r in rotas if r["baldeacoes"] == 0),
            "total_baldeacoes": sum(1 for r in rotas if r["baldeacoes"] > 0),
            "rotas": rotas,
        }
