"""Feed GTFS-realtime de Vehicle Positions a partir do estado da rede (bônus da frente 1).

Lê o mesmo GPS saneado que as outras rotas usam (replay no relógio da plataforma ou ao vivo),
pega a última posição de cada veículo e monta um FeedMessage GTFS-RT 2.0 (FULL_DATASET).

O protobuf é codificado à mão (só os campos de VehiclePosition), para não adicionar
dependência no deploy. Números de campo conforme gtfs-realtime.proto:
  FeedMessage{header=1, entity=2}
  FeedHeader{gtfs_realtime_version=1, incrementality=2, timestamp=3}
  FeedEntity{id=1, vehicle=4}
  VehiclePosition{trip=1, position=2, timestamp=5, vehicle=8}
  TripDescriptor{trip_id=1, route_id=5, direction_id=6}
  Position{latitude=1, longitude=2, bearing=3, speed=5}   (float32, speed em m/s)
  VehicleDescriptor{id=1, label=2}
"""
from __future__ import annotations

import math
import struct
from typing import Any

from .coletor import to_iso_utc

GTFS_RT_VERSION = "2.0"
# Posição mais velha que isso (em relação ao instante do feed) não entra.
MAX_IDADE_S = 300.0


# ---------- codificação protobuf mínima ----------

def _varint(n: int) -> bytes:
    out = bytearray()
    n &= (1 << 64) - 1
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _tag(campo: int, tipo: int) -> bytes:
    return _varint((campo << 3) | tipo)


def _f_varint(campo: int, v: int) -> bytes:
    return _tag(campo, 0) + _varint(int(v))


def _f_bytes(campo: int, b: bytes) -> bytes:
    return _tag(campo, 2) + _varint(len(b)) + b


def _f_str(campo: int, s: str) -> bytes:
    return _f_bytes(campo, s.encode("utf-8"))


def _f_float(campo: int, v: float) -> bytes:
    return _tag(campo, 5) + struct.pack("<f", float(v))


def _encode_trip(t: dict[str, Any]) -> bytes:
    b = b""
    if t.get("trip_id"):
        b += _f_str(1, t["trip_id"])
    if t.get("route_id"):
        b += _f_str(5, t["route_id"])
    if t.get("direction_id") is not None:
        b += _f_varint(6, t["direction_id"])
    return b


def _encode_position(p: dict[str, Any]) -> bytes:
    b = _f_float(1, p["latitude"]) + _f_float(2, p["longitude"])
    if p.get("bearing") is not None:
        b += _f_float(3, p["bearing"])
    if p.get("speed") is not None:
        b += _f_float(5, p["speed"])
    return b


def _encode_vehicle(v: dict[str, Any]) -> bytes:
    b = b""
    if v.get("trip"):
        b += _f_bytes(1, _encode_trip(v["trip"]))
    b += _f_bytes(2, _encode_position(v["position"]))
    b += _f_varint(5, v["timestamp"])
    desc = _f_str(1, v["vehicle"]["id"])
    if v["vehicle"].get("label"):
        desc += _f_str(2, v["vehicle"]["label"])
    b += _f_bytes(8, desc)
    return b


def codificar_feed(feed: dict[str, Any]) -> bytes:
    """Serializa o dict (formato JSON do GTFS-RT) em protobuf binário."""
    h = feed["header"]
    header = _f_str(1, h["gtfs_realtime_version"]) + _f_varint(2, 0) + _f_varint(3, h["timestamp"])
    out = _f_bytes(1, header)
    for ent in feed["entity"]:
        e = _f_str(1, ent["id"]) + _f_bytes(4, _encode_vehicle(ent["vehicle"]))
        out += _f_bytes(2, e)
    return out


# ---------- estado da rede -> feed ----------

def _rumo(lat1: float, lon1: float, lat2: float, lon2: float) -> float | None:
    """Rumo (graus a partir do norte, sentido horário) entre duas posições; None se parado."""
    if abs(lat2 - lat1) < 1e-6 and abs(lon2 - lon1) < 1e-6:
        return None
    f1, f2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(f2)
    y = math.cos(f1) * math.sin(f2) - math.sin(f1) * math.cos(f2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def _direction_id(valor: Any) -> int | None:
    try:
        return int(valor) if valor not in (None, "") else None
    except (TypeError, ValueError):
        return None


def montar_feed(
    rede: Any,
    t_ref: float,
    por_veiculo: dict[str, list[dict[str, Any]]],
    modo: str | None = None,
) -> dict[str, Any]:
    """Monta o FeedMessage (formato JSON do GTFS-RT) com a última posição de cada veículo."""
    info_shape: dict[str, dict[str, Any]] = getattr(rede, "info_shape", {}) or {}
    entidades: list[dict[str, Any]] = []
    for vid in sorted(por_veiculo):
        regs = [r for r in por_veiculo[vid] if r["t"] < t_ref]
        if not regs:
            continue
        ult = regs[-1]
        if t_ref - ult["t"] > MAX_IDADE_S:
            continue
        if modo and ult.get("modo") != modo:
            continue

        shp = info_shape.get(ult.get("shape_id") or "", {})
        trip = {
            "trip_id": ult.get("trip_id") or None,
            "route_id": ult.get("route_id") or shp.get("route_id") or None,
            "direction_id": _direction_id(ult.get("direction_id"))
            if ult.get("direction_id") not in (None, "")
            else _direction_id(shp.get("direction_id")),
        }
        trip = {k: v for k, v in trip.items() if v is not None}

        bearing = ult.get("direcao")
        if bearing is None and len(regs) >= 2:
            ant = regs[-2]
            bearing = _rumo(ant["latitude"], ant["longitude"], ult["latitude"], ult["longitude"])
        position: dict[str, Any] = {"latitude": ult["latitude"], "longitude": ult["longitude"]}
        if bearing is not None:
            position["bearing"] = round(float(bearing), 1)
        if ult.get("velocidade") is not None:
            position["speed"] = round(float(ult["velocidade"]) / 3.6, 2)  # km/h -> m/s

        veiculo: dict[str, Any] = {
            "position": position,
            "timestamp": int(ult["t"]),
            "vehicle": {"id": vid, "label": ult.get("servico") or ""},
        }
        if trip:
            veiculo["trip"] = trip
        entidades.append({"id": vid, "vehicle": veiculo})

    return {
        "header": {
            "gtfs_realtime_version": GTFS_RT_VERSION,
            "incrementality": "FULL_DATASET",
            "timestamp": int(t_ref),
        },
        "entity": entidades,
        "_referencia_utc": to_iso_utc(t_ref),
    }
