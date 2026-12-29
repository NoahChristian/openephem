"""_events.py — shared by transits.py and eclipses.py: date ranges, and finding when a longitude
is reached. Works on whole arrays of moments, which is what makes a year quick."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

import numpy as np

from .returns import datetime_from_jd, jd_from_datetime
from .timeplace import _parse_fixed_offset


def zone_of(tz: str | float) -> tzinfo:
    """An IANA name, or a fixed offset in the forms ``resolve()`` takes."""
    offset = _parse_fixed_offset(tz)
    return ZoneInfo(str(tz)) if offset is None else timezone(timedelta(hours=offset))


def stamp(jd: float, zone: tzinfo) -> dict:
    """``utc`` to the nearest minute, and the local ``date``."""
    when = datetime_from_jd(jd)
    nearest = (when + timedelta(seconds=30)).replace(tzinfo=None)
    return {"utc": nearest.isoformat(timespec="minutes") + "Z",
            "date": when.astimezone(zone).date().isoformat()}


class Period:
    """Local 00:00 on ``start`` to local 24:00 on ``end``."""

    def __init__(self, start: date, end: date, tz: str | float):
        if end < start:
            raise ValueError(f"end {end} is before start {start}")
        self.start, self.end, self.zone = start, end, zone_of(tz)
        self.jd0 = self._midnight(start)
        self.jd1 = self._midnight(end + timedelta(days=1))

    def _midnight(self, d: date) -> float:
        return jd_from_datetime(datetime(d.year, d.month, d.day, tzinfo=self.zone))

    def contains(self, jd: float) -> bool:
        return self.jd0 <= jd < self.jd1

    def samples(self) -> np.ndarray:
        """About one moment a day, both ends exactly, and one more day past each end so that an
        event on the first or last day has a sample on either side."""
        days = (self.end - self.start).days + 1
        inside = np.linspace(self.jd0, self.jd1, days + 1)
        return np.concatenate(([self.jd0 - 1.0], inside, [self.jd1 + 1.0]))


def make_engine(engine, ephemeris_path: str):
    if engine is not None:
        return engine
    from .planets_skyfield import SkyfieldPlanetEngine
    return SkyfieldPlanetEngine(ephemeris_path)


def bisect(f, lo, hi, rising, steps: int = 24) -> np.ndarray:
    """Where ``f`` crosses zero in each ``[lo, hi]``, all at once. ``rising``: ``f`` goes from
    negative to positive there. 24 halvings of a day leave under 0.01 seconds."""
    lo, hi, rising = np.array(lo, float), np.array(hi, float), np.array(rising, bool)
    if not lo.size:
        return lo
    for _ in range(steps):
        mid = (lo + hi) / 2.0
        past = (f(mid) >= 0.0) == rising
        lo, hi = np.where(past, lo, mid), np.where(past, mid, hi)
    return (lo + hi) / 2.0


def signed(x):
    """An angle, or an array of them, brought into [-180, 180)."""
    return (x + 180.0) % 360.0 - 180.0


def crossings(lon_at, jds, path, targets) -> list[tuple[float, float, bool]]:
    """Every ``(jd, target, forward)`` at which a longitude reaches one of ``targets``.

    ``path`` is the unwrapped longitude at ``jds``. Between neighboring samples it must move
    one way only, so the caller includes the stations among the samples."""
    lo, hi, goal, up = [], [], [], []
    for i in range(len(path) - 1):
        a, b = float(path[i]), float(path[i + 1])
        for target in targets:
            # Half-open, so that a sample exactly on the target is counted once.
            first = math.floor((min(a, b) - target) / 360.0) + 1
            last = math.floor((max(a, b) - target) / 360.0)
            for _ in range(first, last + 1):
                lo.append(jds[i])
                hi.append(jds[i + 1])
                goal.append(target)
                up.append(b > a)
    goals = np.array(goal, float)
    found = bisect(lambda t: signed(lon_at(t) - goals), lo, hi, up)
    return sorted((float(j), g, u) for j, g, u in zip(found, goal, up, strict=True))
