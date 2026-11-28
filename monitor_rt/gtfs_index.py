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

    def __init__(self, data_dir: str = DATA_DIR, carregar_historico: bool = True, fonte: str | None = None):
        self.data_dir = data_dir
        self.gtfs_path = os.path.join(data_dir, "referencias", "gtfs_schedule.zip")
        fonte = fonte or os.getenv("REDE_FONTE", "arquivos")
        if fonte == "supabase":
            from .referencia_supabase import carregar
            carregar(self, carregar_historico=carregar_historico)
            return
        if fonte != "arquivos":
            raise ValueError("REDE_FONTE deve ser 'arquivos' ou 'supabase'.")
        self.fonte_rede = "arquivos"
        self.versao_rede = None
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
                emb: tuple[int, int, str, str] | None = None  # (caminhada, índice, stop_id, nome)
                for i, (_, st_id, nome_pt, _, _) in enumerate(pts):
                    if st_id in dist_destino and emb is not None and i > emb[1]:
                        total = emb[0] + dist_destino[st_id]
                        if melhor is None or total < melhor["_total"]:
                            info_shp = self.info_shape.get(shp, {})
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
                            }
                    if st_id in dist_origem and (emb is None or dist_origem[st_id] <= emb[0]):
                        emb = (dist_origem[st_id], i, st_id, nome_pt)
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
