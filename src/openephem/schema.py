"""schema.py — the ChartResult data contract.

This is the stable boundary between openephem (which *computes* a chart) and any
consumer (ephemvis, a web app, another renderer). `chart.assemble()` returns a
plain dict with this shape; treat it as the public API and version it with the
package. Renderers should depend on this shape, not on openephem internals — so a
chart produced by any engine that emits this shape can be rendered the same way.

All longitudes are ecliptic longitude in degrees [0, 360). `angles` and `cusps`
are `None` for an unknown birth time (houseless chart).

`warnings` are things that may be wrong or missing. `notes` are expected facts, such as an
unknown birth time and what it leaves out; a renderer should not flag them as problems.

    ChartResult = {
      "jd_ut":    float,                       # Julian Day (UT) of the moment
      "birth_time": BirthTime,
      "utc":      str | None,                  # ISO UTC time; None before 1583
      "lat": float, "lon": float,              # birthplace, degrees (east/north positive)
      "tz":       str, "offset_hours": float,  # zone label; local - UTC
      "zodiac":   "tropical" | "sidereal",
      "house_system": str | None,              # None for a houseless chart
      "ayanamsa": {"system": name, "value": float} | absent,  # sidereal only; value (deg,
                                               #   nutation included) = tropical - sidereal lon
      "angles":   {"asc": float, "mc": float, "vertex": float,
                   "east_point": float, "coasc": float} | None,  # coasc = Koch co-ascendant
      "cusps":    [float] * 12 | None,         # house cusp longitudes, cusp[0] = 1st
      "bodies":   {name: Body},                # name -> body
      "aspects":  [Aspect],
      "star_aspects": [{"star": name, "body": name, "orb": float}],  # optional; present
                                               #   only when fixed stars were selected
      "profections": Profection | absent,      # optional; present only when a
                                               #   profection age / as-of date was given
      "firdaria":    Firdaria | absent,        # optional; present only when a
                                               #   firdaria as-of date was given
      "zodiacal_releasing": ZR | absent,       # optional; present only when a
                                               #   releasing as-of date was given
      "decennials":  Decennials | absent,      # optional; present only when a
                                               #   decennials as-of date was given
      "vimshottari": Vimshottari | absent,     # optional; present only when a
                                               #   vimshottari as-of date was given
      "warnings": [str], "notes": [str],
    }

    BirthTime = {
      "accuracy": "exact" | "approximate" | "unknown",
      "time":     [h, m, s] | None,            # local time the chart is cast for
      "range":    [RangeEnd, RangeEnd],        # approximate only: earliest, latest
    }
    RangeEnd = {"time": [h, m, s], "jd_ut": float,
                "asc": float, "mc": float}     # angles at that time, in the chart's zodiac

    Vimshottari = {                            # Vimśottarī daśā (Vedic time-lords) — pure data
      "system":   "vimshottari",
      "ayanamsa": {"system": name, "value": float},   # ayanamsa that fixed the nakṣatra
      "moon_nakshatra": {"index": int, "name": str, "pada": int, "lord": name},
      "balance":  {"lord": name, "years": float},      # balance of the first Mahādaśā at birth
      "lords":    {name: {"lon": float, "sign": str, "house": int}},  # each daśā lord's natal
                                               #   placement (positional; house only with cusps)
      "age": int, "as_of": "YYYY-MM-DD",       # present with an as-of date
      "current":  {"maha": name, "antar": name, "pratyantar": name,
                   "maha_start": date, "maha_end": date,
                   "antar_start": date, "antar_end": date,
                   "pratyantar_start": date, "pratyantar_end": date},
      "timeline": [MahaDasha],                 # Mahādaśā periods, in order (first = balance)
    }
    MahaDasha = {
      "ruler":     name,                       # the Mahādaśā lord (a graha incl. Rāhu/Ketu)
      "start": date, "end": date,              # ISO dates
      "age_start": float, "age_end": float,
      "subs": [DashaPeriod],                   # Antardaśā sub-periods (9 when whole)
    }
    DashaPeriod = {                            # a sub-period at any level, nested `levels` deep
      "ruler": name, "start": date, "end": date,
      "subs": [DashaPeriod],                   # present until the deepest level (Antar→Pratyantar→…)
    }

    Decennials = {                             # Valens decennial time-lords — pure data
      "start":    name,                        # the first general chronocrator (giver of years)
      "age":      int, "as_of": "YYYY-MM-DD",  # present with an as-of date
      "current":  {"major": name, "sub": name, # the active general/sub lord…
                   "major_start": date, "major_end": date,
                   "sub_start": date, "sub_end": date},
      "timeline": [DecennialPeriod],           # the general periods (each 10y 9m), in order
    }
    DecennialPeriod = {
      "ruler":     name,                       # the general-decennial lord
      "start": date, "end": date,              # ISO dates (span is always 10y 9m)
      "age_start": float, "age_end": float,
      "subs": [{"ruler": name, "start": date, "end": date}],  # 7 sub-periods (minor-years-as-months)
    }

    ZR = {                                     # Zodiacal Releasing (Valens) — pure data
      "lot":       name,                       # which Hermetic Lot was released (default fortune)
      "lot_sign":  str, "lot_lon": float,      # the Lot's sign / longitude
      "peak_from": str,                        # sign the peak-angles are reckoned from (Fortune)
      "age": int, "as_of": "YYYY-MM-DD",       # present with an as-of date
      "current":   {"l1": ZRLevel, "l2": ZRLevel, "l3": ZRLevel, "l4": ZRLevel},
      "timeline":  [ZRPeriod],                 # L1 periods, each with nested l2
    }
    ZRPeriod = {                               # one L1 period
      "sign": str, "sign_index": int, "start": date, "end": date,
      "age_start": float, "age_end": float, "peak": bool,
      "angularity": "angular" | "succedent" | "cadent",   # relation to the Lot (peak == angular)
      "lb": bool,                              # loosing of the bond (flagged at every level)
      "l2": [ZRLevel],                         # its level-2 sub-periods
    }
    ZRLevel = {"sign": str, "start": date, "end": date, "peak": bool,
               "angularity": "angular" | "succedent" | "cadent", "lb": bool}

    Firdaria = {                               # Persian firdaria time-lords — pure data
      "sect":     "day" | "night",             # order depends on the sect
      "age":      int, "as_of": "YYYY-MM-DD",  # present with an as-of date
      "current":  {"major": name, "sub": name, # the active major/sub lord…
                   "major_start": date, "major_end": date,
                   "sub_start": date, "sub_end": date},
      "timeline": [FirdariaPeriod],            # every major period, in order
    }
    FirdariaPeriod = {
      "ruler":     name,                       # the major-period lord
      "start": date, "end": date,              # ISO dates
      "age_start": float, "age_end": float,
      "subs": [{"ruler": name, "start": date, "end": date}],  # 7 sub-periods (nodes optional)
    }

    Profection = {                             # profection — pure data, no meaning
      "method":        "annual" | "annual+monthly+daily",
      "age":           int,                    # whole years of life at the as-of date
      "as_of":         "YYYY-MM-DD",           # present only when derived from a date
      # --- the annual place (top level); its ruler is the Lord of the Year ---
      "profected_house": int,                  # 1-12; 1 = the rising sign (age 0, 12, 24…)
      "profected_sign":  str,                  # the activated whole sign
      "profected_sign_index": int,             # 0=Aries … 11=Pisces
      "profected_sign_lon":   float,           # start longitude of that sign (index*30),
                                               #   active zodiac — anchor for a sign-band highlight
      "ruler":         name,                   # domicile ruler of the profected sign (Lord of the Year)
      "ruler_lon":     float,                  # optional; the lord's natal longitude (positional)
      "ruler_sign":    str,                    # optional; the lord's natal sign (positional)
      "ruler_house":   int,                    # optional; natal house the lord occupies (positional)
      # --- sub-periods (present only with an as-of date); same PeriodBlock shape,
      #     ruler = Lord of the Month / Lord of the Day ---
      "monthly":       PeriodBlock,            # 1/12 of the birthday→birthday year
      "daily":         PeriodBlock,            # 1/12 of the month
    }

    PeriodBlock = {                            # a monthly/daily profection sub-period
      "index":         int,                    # 0-11 within its parent period
      "period_start":  "YYYY-MM-DD",           # inclusive start of this sub-period
      "period_end":    "YYYY-MM-DD",           # start of the next sub-period
      "profected_house": int, "profected_sign": str, "profected_sign_index": int,
      "profected_sign_lon": float, "ruler": name,
      "ruler_lon": float, "ruler_sign": str, "ruler_house": int,   # optional (positional)
    }

    Body = {
      "lon":       float,                      # ecliptic longitude, degrees
      "lat":       float,                      # optional, ecliptic latitude
      "retro":     bool,                       # retrograde
      "speed":     float | None,               # deg/day; None for points, lots and stars
      "sign":      str,   "deg_in_sign": float,  # optional convenience fields
      "house":     int,                        # optional, 1-12
      "nakshatra": {"index": int, "name": str, "pada": int},  # optional, sidereal only
      "sect":      "day" | "night",            # PartOfFortune only
      "kind":      "star",                     # fixed stars only
    }

    Aspect = {
      "a": name, "b": name,                    # body names (keys of `bodies`)
      "aspect": str,                           # "conjunction" | "opposition" | "square"
                                               #  | "trine" | "sextile" | "quincunx"
                                               #  | "semisextile" | "semisquare"
                                               #  | "sesquiquadrate" | "quintile"
      "angle":  float,                         # exact angle of the aspect (deg)
      "orb":    float,                         # signed orb (deg); +applying / -separating sign varies
      "applying": bool | None,                 # None when a speed is unknown
    }

`transits.transit_arcs()` returns a different dict, for a range of dates rather than a moment:

    TransitArcs = {
      "start": date, "end": date,              # both included, from 00:00 to 24:00 in tz
      "tz": str | float, "zodiac": "tropical",
      "bodies": {name: TransitArc},            # the planets asked for
      "station_marks": [StationMark],          # stations of outer planets not in `bodies`
      "eclipses": [Eclipse],
      "warnings": [str],
    }
    TransitArc = {
      "start_lon": float, "end_lon": float,    # degrees [0, 360)
      "low": float, "high": float,             # the reach; unwrapped, so `high` can pass 360
      "stations":   [Station],
      "retrograde": [[float, float]],          # stretches covered while retrograde, unwrapped
      "ingresses":  [{"utc": str, "date": date, "sign": str}],   # the sign entered
    }
    Station = {"kind": "R" | "D", "utc": str, "date": date, "lon": float}   # R turns retrograde
    StationMark = Station + {"body": name}
    Eclipse = {"body": "Sun" | "Moon", "utc": str, "date": date, "lon": float,
               "kind": "penumbral" | "partial" | "annular" | "total" | "hybrid"}

Here "utc" is the exact moment, to the minute, and "date" the local date in `tz`.

SCHEMA_VERSION is bumped on any breaking change to this shape (additive fields are
non-breaking). Renderers may check it for compatibility.
"""

from __future__ import annotations

SCHEMA_VERSION = "1.0"

# Aspect names openephem may emit (renderers can map these to glyphs/colours).
ASPECTS = (
    "conjunction", "opposition", "square", "trine", "sextile",
    "quincunx", "semisextile", "semisquare", "sesquiquadrate", "quintile",
)

try:  # typed views are best-effort; the runtime value is always a plain dict
    from typing import TypedDict

    class Nakshatra(TypedDict, total=False):
        index: int
        name: str
        pada: int

    class Ayanamsa(TypedDict, total=False):
        system: str
        value: float

    class Body(TypedDict, total=False):
        lon: float
        lat: float
        retro: bool
        speed: float | None
        sign: str
        deg_in_sign: float
        house: int
        nakshatra: Nakshatra
        sect: str
        kind: str

    class Aspect(TypedDict, total=False):
        a: str
        b: str
        aspect: str
        angle: float
        orb: float
        applying: bool | None

    class Angles(TypedDict, total=False):
        asc: float
        mc: float
        vertex: float
        east_point: float
        coasc: float

    class PeriodBlock(TypedDict, total=False):
        index: int
        period_start: str
        period_end: str
        profected_house: int
        profected_sign: str
        profected_sign_index: int
        profected_sign_lon: float
        ruler: str
        ruler_lon: float
        ruler_sign: str
        ruler_house: int

    class Profection(TypedDict, total=False):
        method: str
        age: int
        as_of: str
        profected_house: int
        profected_sign: str
        profected_sign_index: int
        profected_sign_lon: float
        ruler: str
        ruler_lon: float
        ruler_sign: str
        ruler_house: int
        monthly: PeriodBlock
        daily: PeriodBlock

    class FirdariaPeriod(TypedDict, total=False):
        ruler: str
        start: str
        end: str
        age_start: float
        age_end: float
        subs: list

    class Firdaria(TypedDict, total=False):
        sect: str
        age: int
        as_of: str
        current: dict
        timeline: list

    class ZRLevel(TypedDict, total=False):
        sign: str
        start: str
        end: str
        peak: bool
        lb: bool

    class ZRPeriod(TypedDict, total=False):
        sign: str
        sign_index: int
        start: str
        end: str
        age_start: float
        age_end: float
        peak: bool
        lb: bool
        l2: list

    class ZR(TypedDict, total=False):
        lot: str
        lot_sign: str
        lot_lon: float
        peak_from: str
        age: int
        as_of: str
        current: dict
        timeline: list

    class DecennialPeriod(TypedDict, total=False):
        ruler: str
        start: str
        end: str
        age_start: float
        age_end: float
        subs: list

    class Decennials(TypedDict, total=False):
        start: str
        age: int
        as_of: str
        current: dict
        timeline: list

    class MahaDasha(TypedDict, total=False):
        ruler: str
        start: str
        end: str
        age_start: float
        age_end: float
        subs: list

    class Vimshottari(TypedDict, total=False):
        system: str
        ayanamsa: dict
        moon_nakshatra: dict
        balance: dict
        lords: dict
        age: int
        as_of: str
        current: dict
        timeline: list

    class BirthTime(TypedDict, total=False):
        accuracy: str
        time: list | None
        range: list

    class ChartResult(TypedDict, total=False):
        jd_ut: float
        birth_time: BirthTime
        utc: str | None
        lat: float
        lon: float
        tz: str
        offset_hours: float
        zodiac: str
        house_system: str | None
        ayanamsa: Ayanamsa
        angles: Angles | None
        cusps: list | None
        bodies: dict
        aspects: list
        star_aspects: list
        profections: Profection
        firdaria: Firdaria
        zodiacal_releasing: ZR
        decennials: Decennials
        vimshottari: Vimshottari
        warnings: list
        notes: list

    class Station(TypedDict, total=False):
        body: str                            # only in TransitArcs.station_marks
        kind: str
        utc: str
        date: str
        lon: float

    class Eclipse(TypedDict, total=False):
        body: str
        kind: str
        utc: str
        date: str
        lon: float

    class TransitArc(TypedDict, total=False):
        start_lon: float
        end_lon: float
        low: float
        high: float
        stations: list[Station]
        retrograde: list[list[float]]
        ingresses: list[dict]

    class TransitArcs(TypedDict, total=False):
        start: str
        end: str
        tz: str | float
        zodiac: str
        bodies: dict[str, TransitArc]
        station_marks: list[Station]
        eclipses: list[Eclipse]
        warnings: list[str]
except Exception:  # pragma: no cover
    Nakshatra = Ayanamsa = BirthTime = dict  # type: ignore
    Body = Aspect = Angles = Profection = PeriodBlock = dict  # type: ignore
    Firdaria = FirdariaPeriod = ChartResult = dict  # type: ignore
    ZR = ZRPeriod = ZRLevel = dict  # type: ignore
    Decennials = DecennialPeriod = dict  # type: ignore
    Vimshottari = MahaDasha = dict  # type: ignore
    TransitArcs = TransitArc = Station = Eclipse = dict  # type: ignore


def _validate_transits(t: dict) -> list:
    problems = [f"transit arcs dict missing {k!r}" for k in ("start", "end", "tz", "zodiac", "eclipses")
                if k not in t]
    bodies = t.get("bodies")
    if not isinstance(bodies, dict) or not bodies:
        problems.append("'bodies' must be a non-empty dict")
    else:
        needed = {"start_lon", "end_lon", "low", "high", "stations", "retrograde", "ingresses"}
        problems += [f"body {name!r} missing {sorted(needed - set(b))}"
                     for name, b in bodies.items() if needed - set(b)]
    event = {"body", "kind", "utc", "date", "lon"}
    problems += [f"{key} entry missing {sorted(event - set(e))}"
                 for key in ("station_marks", "eclipses") for e in t.get(key) or []
                 if event - set(e)]
    return problems


def validate(chart: dict) -> list:
    """Return a list of human-readable problems with `chart` ([] if it looks valid).

    Takes a chart from `assemble()` or a transit arcs dict from `transits.transit_arcs()`.

    A cheap structural sanity check — not a full schema validator. Useful for
    renderers/tests to fail fast on a malformed dict.
    """
    problems = []
    if not isinstance(chart, dict):
        return ["chart is not a dict"]
    if "station_marks" in chart:
        return _validate_transits(chart)
    bodies = chart.get("bodies")
    if not isinstance(bodies, dict) or not bodies:
        problems.append("'bodies' must be a non-empty dict")
    else:
        for name, b in bodies.items():
            if not isinstance(b, dict) or "lon" not in b:
                problems.append(f"body {name!r} missing 'lon'")
    cusps = chart.get("cusps")
    if cusps is not None and (not isinstance(cusps, (list, tuple)) or len(cusps) != 12):
        problems.append("'cusps' must be None or a length-12 sequence")
    for a in chart.get("aspects") or []:
        if not {"a", "b", "aspect"} <= set(a):
            problems.append(f"aspect missing a/b/aspect: {a!r}")
    return problems
