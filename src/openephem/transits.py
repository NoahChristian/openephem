#!/usr/bin/env python3
"""
transits.py — where the planets go over a range of dates.  [SHIP]

`transit_arcs()` gives each planet's path: where it starts and ends, how far it reaches, its stations,
its retrograde stretches and its sign changes, plus the eclipses in the range. `contacts()` and
`house_entries()` set that against one birth chart. All of it is data; drawing it is a
renderer's job.

    from openephem.transits import transit_arcs, year, month, week, contacts, house_entries
    t = transit_arcs(*year(2027), tz="America/Los_Angeles")
    hits = contacts(t, chart)

Longitudes are tropical, geocentric, of date.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from datetime import date, timedelta

import numpy as np

from ._events import Period, bisect, crossings, make_engine, signed, stamp
from .aspects import MAJOR, MINOR
from .eclipses import eclipses as _eclipses

PLANETS = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
           "Uranus", "Neptune", "Pluto")
INNER = ("Mercury", "Venus")
OUTER = ("Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")

_SIGNS = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio",
          "Sagittarius", "Capricorn", "Aquarius", "Pisces")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_SPEED_STEP = 0.1        # days either side of a moment, when measuring speed


# -- periods -----------------------------------------------------------------

def year(y: int) -> tuple[date, date]:
    """January 1 to December 31."""
    return date(y, 1, 1), date(y, 12, 31)


def month(y: int, m: int) -> tuple[date, date]:
    """The first to the last day of a month."""
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def week(day: date, starts: str = "monday") -> tuple[date, date]:
    """The seven days containing ``day``. ``starts`` names the first day of the week."""
    if starts.lower() not in _WEEKDAYS:
        raise ValueError(f"unknown weekday {starts!r}; choose from: {', '.join(_WEEKDAYS)}")
    first = day - timedelta(days=(day.weekday() - _WEEKDAYS.index(starts.lower())) % 7)
    return first, first + timedelta(days=6)


# -- paths -------------------------------------------------------------------

class _Path:
    """One planet over a period, sampled daily, with its stations added to the samples."""

    def __init__(self, engine, name: str, period: Period):
        def lon_at(jds):
            return engine.ecliptic_longitude(jds, name)

        def speed_at(jds):
            return signed(lon_at(jds + _SPEED_STEP) - lon_at(jds - _SPEED_STEP))

        self.name, self.period, self.lon_at = name, period, lon_at
        jds = period.samples()
        self.stations: list[tuple[float, str]] = []
        self.starts_retrograde = False
        if name not in ("Sun", "Moon"):                       # these two never turn
            speed = speed_at(jds)
            turns = np.flatnonzero((speed[:-1] < 0) != (speed[1:] < 0))
            rising = speed[turns] < 0
            found = bisect(speed_at, jds[turns], jds[turns + 1], rising)
            self.stations = [(float(j), "D" if up else "R")
                             for j, up in zip(found, rising, strict=True)]
            self.starts_retrograde = bool(speed_at(np.array([period.jd0]))[0] < 0)
            jds = np.unique(np.concatenate((jds, found)))
        lons = np.asarray(lon_at(jds), float)
        self.jds = jds
        self.path = lons[0] + np.concatenate(([0.0], np.cumsum(signed(np.diff(lons)))))

    def crossings(self, targets) -> list[tuple[float, float, bool]]:
        """When the planet reaches each target longitude, inside the period."""
        return [c for c in crossings(self.lon_at, self.jds, self.path, targets)
                if self.period.contains(c[0])]

    def station_events(self) -> list[dict]:
        return [{"kind": kind, **stamp(jd, self.period.zone), "lon": _lon(self._at(jd))}
                for jd, kind in self.stations if self.period.contains(jd)]

    def _at(self, jd: float) -> float:
        return float(np.interp(jd, self.jds, self.path))      # jd is always one of the samples

    def summary(self) -> dict:
        p = self.period
        inside = (self.jds >= p.jd0) & (self.jds <= p.jd1)
        path = self.path[inside]
        shift = -360.0 * np.floor(path.min() / 360.0)         # so that `low` is in [0, 360)

        # Longitudes at which the direction changes, from the start of the period to its end.
        turns = [(jd, kind) for jd, kind in self.stations if p.contains(jd)]
        retrograde, since = [], self._at(p.jd0) if self.starts_retrograde else None
        for jd, kind in turns:
            if kind == "R":
                since = self._at(jd)
            elif since is not None:
                retrograde.append((self._at(jd), since))
                since = None
        if since is not None:
            retrograde.append((self._at(p.jd1), since))

        ingresses = []
        for jd, edge, forward in self.crossings([30.0 * i for i in range(12)]):
            entered = int(edge // 30) if forward else int(edge // 30) - 1
            ingresses.append({**stamp(jd, p.zone), "sign": _SIGNS[entered % 12]})
        return {
            "start_lon": _lon(path[0]), "end_lon": _lon(path[-1]),
            "low": round(float(path.min() + shift), 6), "high": round(float(path.max() + shift), 6),
            "stations": self.station_events(),
            "retrograde": [[round(float(a + shift), 6), round(float(b + shift), 6)]
                           for a, b in retrograde],
            "ingresses": ingresses,
        }


def _lon(x) -> float:
    return round(float(x) % 360.0, 6) % 360.0


def transit_arcs(start: date, end: date, *, tz: str | float = "UTC",
                 ephemeris_path: str = "de440.bsp", bodies: Iterable[str] | None = None,
                 include_eclipses: bool = True, engine=None) -> dict:
    """Where the planets go from ``start`` to ``end``, both dates included.

    The range runs from 00:00 on the first day to 24:00 on the last, in ``tz``. ``bodies`` is
    any of `PLANETS`; leave it out for all ten. Stations of outer planets that ``bodies`` leaves
    out are still found, and listed in ``station_marks``.

    Returns the JSON-safe dict described as ``TransitArcs`` in schema.py. ``low`` and ``high`` are
    unwrapped, so ``high - low`` is the arc covered even across 0 Aries."""
    names = list(dict.fromkeys(PLANETS if bodies is None else bodies))
    unknown = [n for n in names if n not in PLANETS]
    if unknown or not names:
        raise ValueError(f"unknown bodies {unknown}; choose from: {', '.join(PLANETS)}"
                         if unknown else "bodies is empty")
    period = Period(start, end, tz)
    eng = make_engine(engine, ephemeris_path)
    marks = [{"body": n, **s} for n in OUTER if n not in names
             for s in _Path(eng, n, period).station_events()]
    return {
        "start": start.isoformat(), "end": end.isoformat(), "tz": tz,
        "zodiac": "tropical",
        "bodies": {n: _Path(eng, n, period).summary() for n in names},
        "station_marks": sorted(marks, key=lambda m: m["utc"]),
        "eclipses": _eclipses(start, end, tz=tz, engine=eng) if include_eclipses else [],
        "warnings": [],
    }


# -- against a birth chart ---------------------------------------------------

_AXES = (("Asc", "DC", "asc"), ("MC", "IC", "mc"))
_ANGLE_BODIES = {"Ascendant", "Descendant", "Midheaven", "ImumCoeli"}   # covered by the angles


def _period_of(t: dict, chart: dict) -> Period:
    if chart.get("zodiac", "tropical") != t["zodiac"]:
        raise ValueError(f"the chart is {chart.get('zodiac')} and the transit data {t['zodiac']}")
    return Period(date.fromisoformat(t["start"]), date.fromisoformat(t["end"]), t["tz"])


def _targets(chart: dict, aspects: Iterable[str]) -> list[tuple[float, str, str]]:
    """``(longitude, point, aspect)`` for every place in the zodiac that makes one of
    ``aspects`` to a point of the chart."""
    table = {name: angle for name, (angle, _orb) in {**MAJOR, **MINOR}.items()}
    wanted = list(dict.fromkeys(aspects))
    unknown = [a for a in wanted if a not in table]
    if unknown:
        raise ValueError(f"unknown aspects {unknown}; choose from: {', '.join(table)}")

    def around(lon, point):
        for aspect in wanted:
            for offset in {table[aspect], -table[aspect] % 360.0}:
                yield (lon + offset) % 360.0, point, aspect

    out = [hit for name, body in (chart.get("bodies") or {}).items() if name not in _ANGLE_BODIES
           for hit in around(body["lon"], name)]
    angles = chart.get("angles") or {}
    for near, far, key in _AXES:
        if angles.get(key) is None:
            continue
        # Whatever aspects one end of an axis also aspects the other, so each place is listed
        # once: as a conjunction if it is one, else by the Ascendant or Midheaven.
        both = [*around(angles[key], near), *around(angles[key] + 180.0, far)]
        both.sort(key=lambda hit: hit[2] != "conjunction")
        kept: list[tuple[float, str, str]] = []
        for hit in both:
            if all(abs(signed(hit[0] - k[0])) > 1e-6 for k in kept):
                kept.append(hit)
        out += kept
    return out


def contacts(t: dict, chart: dict, *, aspects: Iterable[str] = ("conjunction", "opposition"),
             station_orb: float = 1.5, eclipse_orb: float = 3.0,
             ephemeris_path: str = "de440.bsp", engine=None) -> list[dict]:
    """When the planets, stations and eclipses of ``t`` meet the points of a birth chart.

    ``t`` is a `transit_arcs()` result and ``chart`` an `assemble()` result. ``aspects`` takes any names
    in ``aspects.MAJOR`` or ``aspects.MINOR``. Planets are listed at the exact moment; a station
    counts within ``station_orb`` degrees and an eclipse within ``eclipse_orb``.

    Each result, in time order, is ``{"event": "planet" | "station" | "eclipse", "body", "aspect",
    "point", "utc", "date", "lon"}``. A planet adds ``retrograde``; a station or eclipse adds its
    ``kind`` and its ``orb``. An unknown birth time leaves out the angles."""
    period = _period_of(t, chart)
    targets = _targets(chart, aspects)
    eng = make_engine(engine, ephemeris_path)
    by_lon: dict[float, list[tuple[str, str]]] = {}
    for lon, point, aspect in targets:
        by_lon.setdefault(lon, []).append((point, aspect))
    found = []
    for name in t["bodies"]:
        for jd, lon, forward in _Path(eng, name, period).crossings(by_lon):
            for point, aspect in by_lon[lon]:
                found.append({
                    "event": "planet", "body": name, "aspect": aspect, "point": point,
                    **stamp(jd, period.zone), "lon": _lon(lon), "retrograde": not forward})

    stations = [{"body": n, **s} for n, b in t["bodies"].items() for s in b["stations"]]
    for event, items, orb in (("station", stations + t["station_marks"], station_orb),
                              ("eclipse", t["eclipses"], eclipse_orb)):
        for item in items:
            for lon, point, aspect in targets:
                off = abs(signed(item["lon"] - lon))
                if off <= orb:
                    found.append({
                        "event": event, "body": item["body"], "kind": item["kind"],
                        "aspect": aspect, "point": point, "utc": item["utc"],
                        "date": item["date"], "lon": item["lon"], "orb": round(float(off), 3)})
    return sorted(found, key=lambda hit: hit["utc"])


def house_entries(t: dict, chart: dict, *, ephemeris_path: str = "de440.bsp",
                  engine=None) -> list[dict]:
    """When each planet of ``t`` enters each house, from the chart's own cusps.

    Each result, in time order, is ``{"body", "house", "utc", "date", "lon", "retrograde"}``. A
    planet moving backward over a cusp enters the house before it. Empty when the birth time is
    unknown, because the chart then has no cusps. For a rising sign with no birth chart, pass
    ``{"cusps": openephem.houses.whole_sign_cusps(120.0)}`` (here Leo)."""
    period = _period_of(t, chart)
    cusps = chart.get("cusps")
    if not cusps:
        return []
    eng = make_engine(engine, ephemeris_path)
    houses = {float(c) % 360.0: i for i, c in enumerate(cusps)}
    out = [{"body": name, "house": (houses[lon] if forward else houses[lon] - 1) % 12 + 1,
            **stamp(jd, period.zone), "lon": _lon(lon), "retrograde": not forward}
           for name in t["bodies"]
           for jd, lon, forward in _Path(eng, name, period).crossings(houses)]
    return sorted(out, key=lambda e: e["utc"])
