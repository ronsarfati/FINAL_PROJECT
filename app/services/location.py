"""Location rule: is the phone in the zone, clearly outside, or impossible to say? Pure logic."""
from __future__ import annotations

import math
from dataclasses import dataclass

RADIUS_M = 200


@dataclass(frozen=True)
class Position:
    lat: float
    lon: float
    accuracy_m: float = 0.0  # the phone's own margin of error

    @classmethod
    def parse(cls, raw: object) -> Position | None:
        """None for anything that is not a real position on Earth."""
        if not isinstance(raw, dict):
            return None
        values = [raw.get(key) for key in ("lat", "lon", "accuracy")]
        if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
            return None
        lat, lon, accuracy = map(float, values)
        return cls(lat, lon, accuracy) if abs(lat) <= 90 and abs(lon) <= 180 and accuracy >= 0 else None


def distance_m(a: Position, b: Position) -> float:
    """Great-circle distance (haversine)."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin(math.radians(b.lon - a.lon) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(math.sqrt(min(1.0, h)))


def rounded(distance: float) -> int:
    """Only an approximate distance is ever stored."""
    step = 50 if distance < 1000 else 1000
    return int(distance / step + 0.5) * step


def judge(room: Position | None, phone: Position | None) -> tuple[str, str, int | None]:
    """(status, reason, rounded distance). Refuses only when the phone is outside even with its margin of error."""
    if room is None:
        return "present", "ok", None
    if phone is None:
        return "review", "no_position", None
    distance = distance_m(room, phone)
    if distance - phone.accuracy_m > RADIUS_M:
        return "refused", "far", rounded(distance)
    if distance > RADIUS_M or phone.accuracy_m > RADIUS_M:
        return "review", "vague", rounded(distance)
    return "present", "ok", rounded(distance)
