#!/usr/bin/env python3
"""
eclipses.py — solar and lunar eclipses in a range of dates.  [SHIP]

Eclipses anywhere on Earth, not for one place: whether a given town sees one is a separate
question. Longitudes are tropical, of date.

- A solar eclipse is dated at the new moon, a lunar one at maximum eclipse. Published solar
  times are usually for greatest eclipse, a few minutes to either side of the new moon.
- Solar kinds: partial, annular, total, hybrid. Lunar kinds: penumbral, partial, total.
"""

from __future__ import annotations

from datetime import date

import numpy as np

from ._events import Period, crossings, make_engine, stamp

_EARTH_KM = 6378.137
_POLAR = 1.0 - 1.0 / 298.257       # Earth's polar radius over its equatorial radius
_SUN_KM = 696000.0
_MOON_KM = 1737.4
_MAX_LATITUDE = 1.65               # deg; a new moon further from the ecliptic cannot eclipse


def eclipses(start: date, end: date, *, tz: str | float = "UTC",
             ephemeris_path: str = "de440.bsp", engine=None) -> list[dict]:
    """Every eclipse from ``start`` to ``end``, both dates included, in time order.

    Each is ``{"body": "Sun" | "Moon", "kind", "utc", "date", "lon"}``; ``date`` is the local
    date in ``tz``."""
    period = Period(start, end, tz)
    eng = make_engine(engine, ephemeris_path)
    found = [(jd, "Sun", kind) for jd, kind in _solar(eng, period)]
    found += [(jd, "Moon", kind) for jd, kind in _lunar(eng, period)]
    return [{"body": body, "kind": kind, **stamp(jd, period.zone),
             "lon": round(float(eng.ecliptic_longitude(jd, body)), 6)}
            for jd, body, kind in sorted(found)]


def _lunar(eng, period: Period) -> list[tuple[float, str]]:
    from skyfield import eclipselib
    # The search steps five days at a time, so it needs room on both sides of a short range.
    times, codes, _ = eclipselib.lunar_eclipses(eng._t(period.jd0 - 10.0),
                                                eng._t(period.jd1 + 10.0), eng._eph)
    return [(float(jd), eclipselib.LUNAR_ECLIPSES[code].lower())
            for jd, code in zip(np.atleast_1d(times.ut1), np.atleast_1d(codes), strict=True)
            if period.contains(float(jd))]


def _solar(eng, period: Period) -> list[tuple[float, str]]:
    def elongation(jds):
        return eng.ecliptic_longitude(jds, "Moon") - eng.ecliptic_longitude(jds, "Sun")

    jds = period.samples()
    path = np.degrees(np.unwrap(np.radians(elongation(jds))))
    out = []
    for jd, _lon, _up in crossings(elongation, jds, path, [0.0]):
        if period.contains(jd) and abs(_moon_latitude(eng, jd)) < _MAX_LATITUDE:
            kind = _solar_kind(eng, jd)
            if kind:
                out.append((jd, kind))
    return out


def _moon_latitude(eng, jd: float) -> float:
    t = eng._t(jd)
    return float(eng._earth.at(t).observe(eng._moon).apparent().ecliptic_latlon(epoch=t)[0].degrees)


def _solar_kind(eng, new_moon: float) -> str | None:
    """What the Moon's shadow does to Earth around ``new_moon``, or None if it misses.

    Follows the shadow's axis minute by minute. Earth is made a sphere by stretching the polar
    direction, the usual shortcut in eclipse work."""
    t = eng._t(new_moon + np.arange(-240, 241) / 1440.0)
    at = eng._earth.at(t)
    stretch = np.array([[1.0], [1.0], [1.0 / _POLAR]])
    moon = at.observe(eng._moon).apparent().position.km * stretch
    sun = at.observe(eng._eph["sun"]).apparent().position.km * stretch
    axis = moon - sun
    gap = np.linalg.norm(axis, axis=0)                         # Sun to Moon
    along = -np.sum(moon * axis, axis=0) / gap                 # Moon to the point nearest Earth's center
    miss = np.sqrt(np.maximum(np.sum(moon**2, axis=0) - along**2, 0.0))
    umbra = _MOON_KM * gap / (_SUN_KM - _MOON_KM)              # length of the full-shadow cone

    i = int(np.argmin(miss))
    penumbra_radius = _MOON_KM + (_SUN_KM + _MOON_KM) / gap[i] * along[i]
    if miss[i] > _EARTH_KM + penumbra_radius:
        return None
    if miss[i] >= _EARTH_KM:                                   # the axis passes Earth by
        cone_radius = abs(umbra[i] - along[i]) * _MOON_KM / umbra[i]
        if miss[i] > _EARTH_KM + cone_radius:
            return "partial"
        return "total" if umbra[i] > along[i] else "annular"
    if umbra[i] <= along[i] - np.sqrt(_EARTH_KM**2 - miss[i]**2):
        return "annular"
    # Total where the axis runs deepest. At each end of the track the ground is further from the
    # Moon, and if the shadow falls short there the eclipse is a hybrid.
    on_earth = np.flatnonzero(miss < _EARTH_KM)
    ends = on_earth[[0, -1]]
    return "hybrid" if np.any(umbra[ends] < along[ends]) else "total"
