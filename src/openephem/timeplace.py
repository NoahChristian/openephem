#!/usr/bin/env python3
"""
timeplace.py - birth date/time/place -> JD(UT).  [SHIP]

Roadmap #3 (the real-world accuracy layer). Converts a local civil birth moment
into the JD(UT) the ephemeris/house engines need, handling the things that
actually dominate chart accuracy:

  * timezone + DST + historical offsets + pre-standard Local Mean Time (LMT),
    via the IANA tz database (public domain) through Python's stdlib `zoneinfo`;
  * coordinate -> timezone lookup, offline, via `timezonefinder` (MIT; bundled
    OSM/ODbL polygon data - attribution required, see references.txt);
  * place -> coordinates via `geopy` (MIT connector), defaulting to free OSM
    Nominatim, with optional Google Maps (`provider='google'`, needs api_key);
  * Julian vs Gregorian calendar for pre-1582 dates;
  * exact, approximate (a range) and unknown birth times, recorded as notes;
  * ambiguous/nonexistent (DST) local times, as warnings.

Birth-time and timezone errors here dwarf every ephemeris arcsecond - this layer
is where correctness lives.

Deps (all permissive):  pip install tzdata geopy timezonefinder
Attribution obligations: OSM/ODbL (timezonefinder data, Nominatim results);
Google ToS if you use provider='google'. See references.txt.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date as _date
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from . import tzatlas

# --------------------------------------------------------------------------- #
# Calendar -> Julian Day (Meeus, ch. 7)
# --------------------------------------------------------------------------- #

def _is_gregorian(year: int, month: int, day: int, calendar: str) -> bool:
    if calendar == "gregorian":
        return True
    if calendar == "julian":
        return False
    return (year, month, day) >= (1582, 10, 15)   # 'auto': Gregorian reform


def julian_day(year: int, month: int, day: int, hour: float = 0.0,
               minute: float = 0.0, second: float = 0.0,
               calendar: str = "auto") -> float:
    """Julian Day for a civil date/time (interpreted in whatever timescale the
    fields are in - pass UT fields to get JD(UT)). Handles Julian/Gregorian."""
    d = day + (hour + minute / 60.0 + second / 3600.0) / 24.0
    y, m = year, month
    if m <= 2:
        y -= 1
        m += 12
    if _is_gregorian(year, month, day, calendar):
        a = y // 100
        b = 2 - a + a // 4
    else:
        b = 0
    return (math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1))
            + d + b - 1524.5)


def _check_civil(year, month, day, hour, minute, second, calendar) -> None:
    """Reject impossible dates and times; 29 Feb follows the calendar in force."""
    if not 1 <= month <= 12:
        raise ValueError(f"month must be in 1..12, not {month}")
    leap = year % 4 == 0
    if _is_gregorian(year, month, day, calendar):
        leap = leap and (year % 100 != 0 or year % 400 == 0)
    days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]
    if not 1 <= day <= days:
        raise ValueError(f"day {day} is out of range for {year}-{month:02d}")
    if not (0 <= hour < 24 and 0 <= minute < 60 and 0 <= second < 60):
        raise ValueError(f"time {hour}:{minute}:{second} is out of range")


def _gregorian_date(year, month, day, calendar) -> _date | None:
    """The same day as a proleptic-Gregorian `date` (what `zoneinfo` and the atlas
    use), or None outside the years 1..9999."""
    ordinal = math.floor(julian_day(year, month, day, calendar=calendar) + 0.5) - 1721425
    if not 1 <= ordinal <= _date.max.toordinal():
        return None
    return _date.fromordinal(ordinal)


# --------------------------------------------------------------------------- #
# Timezone offset (DST / historical / LMT), with ambiguity + gap detection
# --------------------------------------------------------------------------- #

_FIXED_OFFSET_RE = re.compile(r"^\s*([+-]?)(\d{1,2})(?::?(\d{2}))?\s*$")


def _parse_fixed_offset(tz) -> float | None:
    """Accept a numeric offset (hours) or strings like '+5:30', '-04:00', 'UTC'."""
    if isinstance(tz, (int, float)):
        return float(tz)
    if isinstance(tz, str):
        s = tz.strip()
        if s.upper() in ("UTC", "GMT", "Z"):
            return 0.0
        m = _FIXED_OFFSET_RE.match(s)
        if m and (m.group(1) or m.group(3) is not None):  # avoid matching bare zone digits
            sign = -1.0 if m.group(1) == "-" else 1.0
            hh = int(m.group(2))
            mm = int(m.group(3) or 0)
            return sign * (hh + mm / 60.0)
    return None


def zone_offset(year, month, day, hour, minute, second, tzname, fold=0):
    """Offset for a local civil moment in an IANA zone, split into parts.
    Returns (offset_hours, dst_hours, warnings) where dst_hours is the DST
    component tzdata applied (0 on standard time). Detects folds and gaps."""
    warnings: list[str] = []
    zi = ZoneInfo(tzname)
    base = datetime(year, month, day, hour, minute, int(second))
    dt0 = base.replace(fold=0, tzinfo=zi)
    dt1 = base.replace(fold=1, tzinfo=zi)
    if dt0.utcoffset() != dt1.utcoffset():
        warnings.append(
            f"ambiguous local time (DST fold) - both offsets exist; using fold={fold}")
    chosen = dt1 if fold else dt0
    off = chosen.utcoffset()
    dst = chosen.dst()
    # Gap (nonexistent) detection: round-trip through UTC and back.
    rt = chosen.astimezone(timezone.utc).astimezone(zi)
    if (rt.hour, rt.minute) != (base.hour, base.minute):
        warnings.append(
            "nonexistent local time (DST spring-forward gap) - offset approximated")
    assert off is not None
    dst_h = dst.total_seconds() / 3600.0 if dst is not None else 0.0
    return off.total_seconds() / 3600.0, dst_h, warnings


# No IANA zone leaves local mean time before this year.
_FIRST_STANDARD_YEAR = 1800


def _local_mean_time(when: _date | None, hour, minute, second, tzname, fold,
                     lon: float) -> float | None:
    """The birthplace's local mean time offset (hours) if the zone was still on local
    mean time then, else None.

    tzdata's own value belongs to the zone's city. The whole-day part of that value is
    kept, because Alaska and the Philippines once kept the opposite calendar date."""
    zi = ZoneInfo(tzname)
    if when is None or when.year < _FIRST_STANDARD_YEAR:
        city_dt = datetime(_FIRST_STANDARD_YEAR, 1, 1, 12, tzinfo=zi)
    else:
        city_dt = datetime(when.year, when.month, when.day, hour, minute, int(second),
                           fold=fold, tzinfo=zi)
    city = city_dt.utcoffset()
    if city_dt.tzname() != "LMT" or city is None:
        return None
    own = lon / 15.0
    return own + 24.0 * round((city.total_seconds() / 3600.0 - own) / 24.0)


def _contradictions(rule, rules, lat, lon, when, clock, tz, fold, used) -> list[str]:
    """Warn when tzdata and an atlas rule give this moment different offsets: the rule that was
    applied, or, when none covers the place, the nearest one close by. ``used`` is not changed."""
    def utc(hours):
        return f"UTC{hours:+.4g}"

    hour, minute, second = clock

    if rule is not None:
        plain = _local_mean_time(when, hour, minute, second, tz, fold, lon)
        if plain is None:
            plain = zone_offset(when.year, when.month, when.day, hour, minute, second, tz, fold)[0]
        if plain == used:
            return []
        return [f"time sources contradict each other: {rule.name} gives {utc(used)}, tzdata ({tz}) gives "
                f"{utc(plain)}. Used {utc(used)}. Verify the time kept at the birthplace."]
    for km, near in tzatlas.nearby(rules, lat, lon, when):
        if near.action != "offset":
            continue
        theirs = _offset_rule(near, when, hour, minute, second, fold)[0]
        if theirs != used:
            return [f"time sources may contradict each other: about {max(1, round(km))} km away, {near.name} gives "
                    f"{utc(theirs)}; tzdata ({tz}) gives {utc(used)}. Used {utc(used)}. City, county and zone "
                    "lines moved over the years, so verify the time kept at the birthplace."]
    return []


def _offset_rule(rule: tzatlas.AtlasRule, when: _date, hour, minute, second, fold):
    """(offset_hours, dst_hours, warnings) for an "offset" rule. A US zone-boundary rule
    gives standard time, so the national daylight time of 1918 and 1919 is added; Chicago
    kept exactly the national dates in those two years."""
    assert rule.offset_hours is not None
    if "us-zone-boundary" in rule.tags and when.year in (1918, 1919):
        _, dst_h, w = zone_offset(when.year, when.month, when.day, hour, minute, second,
                                  "America/Chicago", fold)
        return rule.offset_hours + dst_h, dst_h, w
    return rule.offset_hours, 0.0, []


@lru_cache(maxsize=1)
def _bundled_rules() -> tuple[tzatlas.AtlasRule, ...]:
    return tuple(tzatlas.bundled_rules())


def utc_offset_hours(year, month, day, hour, minute, second, tzname, fold=0):
    """Offset (local - UTC, in hours) for a local civil moment in an IANA zone.
    Returns (offset_hours, warnings). Detects DST ambiguity (fold) and gaps."""
    off, _dst, warnings = zone_offset(year, month, day, hour, minute, second,
                                      tzname, fold)
    return off, warnings


# --------------------------------------------------------------------------- #
# Coordinate -> timezone (offline atlas) and place -> coordinate (geocoder)
# --------------------------------------------------------------------------- #

def tz_for_coords(lat: float, lon: float) -> str | None:
    """IANA zone for a coordinate, offline. Requires `timezonefinder`."""
    try:
        from timezonefinder import TimezoneFinder
    except ImportError as exc:
        raise RuntimeError("pip install timezonefinder (or pass tz= explicitly)") from exc
    tf = TimezoneFinder()
    return tf.timezone_at(lat=lat, lng=lon) or tf.certain_timezone_at(lat=lat, lng=lon)


def geocode(query: str, provider: str = "nominatim", api_key: str | None = None,
            user_agent: str = "elpis-astrology", timeout: float = 10.0):
    """Place string -> (lat, lon, resolved_address). Default = free OSM Nominatim
    (1 req/s policy, set a real user_agent). provider='google' needs api_key."""
    # Note: there may be slight variations to other software, open source or otherwise,
    # re: placements due to slight variations in the lookup atlas.
    try:
        from geopy.geocoders import GoogleV3, Nominatim
    except ImportError as exc:
        raise RuntimeError("pip install geopy (or pass lat=/lon= explicitly)") from exc
    if provider == "google":
        if not api_key:
            raise ValueError("provider='google' requires api_key")
        coder = GoogleV3(api_key=api_key)
    else:
        coder = Nominatim(user_agent=user_agent)
    loc = coder.geocode(query, timeout=timeout)
    if not loc:
        raise ValueError(f"no geocoding result for {query!r}")
    return loc.latitude, loc.longitude, loc.address


# --------------------------------------------------------------------------- #
# Full pipeline
# --------------------------------------------------------------------------- #

@dataclass
class ResolvedMoment:
    jd_ut: float
    lat: float
    lon: float
    tz: str                 # IANA name or fixed-offset string used
    offset_hours: float
    utc_iso: str | None     # readable UTC (modern dates only)
    time_known: bool
    address: str | None
    warnings: list[str] = field(default_factory=list)
    dst_hours: float = 0.0          # DST component included in offset_hours
    atlas_rule: str | None = None   # name of the tzatlas rule applied, if any
    notes: list[str] = field(default_factory=list)   # expected facts, not problems
    time_accuracy: str = ""         # "exact", "approximate" or "unknown"
    local_time: tuple | None = None          # (H, M, S) the moment was cast for
    time_range: list[dict] | None = None     # approximate: {"time", "jd_ut"} at each end


def _hms(t) -> tuple[int, int, float]:
    if isinstance(t, str) or not 1 <= len(t) <= 3:
        raise ValueError(f"a time must be (H, M[, S]), not {t!r}")
    hour, minute, second = (list(t) + [0, 0])[:3]
    return hour, minute, second


def _seconds(t) -> float:
    return t[0] * 3600 + t[1] * 60 + t[2]


def _hhmm(t) -> str:
    return f"{t[0]:02d}:{t[1]:02d}" + (f":{int(t[2]):02d}" if t[2] else "")


def resolve(*, date, time=None, place=None, lat=None, lon=None, tz=None,
            calendar="auto", fold=0, provider="nominatim", api_key=None,
            user_agent="elpis-astrology", dst=None, atlas=None,
            time_range=None, unknown_time=(12, 0)) -> ResolvedMoment:
    """date=(Y,M,D); time=(H,M[,S]), or None / "unknown"; give place OR lat/lon; tz optional
    (IANA name / fixed offset / None to derive from coords). Years are astronomical:
    0 is 1 BC, -43 is 44 BC. Before a zone adopted standard time, the offset is local
    mean time at the birthplace's longitude.

    time_range: ((H,M), (H,M)) for an approximate time, both on `date`. The moment is cast
    for `time` if that is given too, else for the middle of the range, and keeps its houses;
    the chart reports the Ascendant and MC at both ends.
    unknown_time: the local time to cast for when the time is unknown (default noon). Such
    a chart has no houses or angles.
    Neither case is a warning: each adds an entry to `notes`.

    dst: None = trust the zone's rules; False = force standard time (strip any
    DST tzdata applies); True = force daylight time (+1h if tzdata has none).
    atlas: sequence of `tzatlas.AtlasRule` historical overrides; None = the
    bundled rules, [] = none (plain tzdata). They are checked (first match wins) before the IANA zone. Neither applies when tz
    is a fixed offset - a fixed offset is already the caller's final answer.
    A rule that is applied always adds a warning naming it and its source."""
    if dst not in (None, True, False):
        raise ValueError("dst must be None, True or False")
    warnings: list[str] = []
    notes: list[str] = []
    year, month, day = date

    # 1) coordinates
    address = None
    if lat is None or lon is None:
        if not place:
            raise ValueError("provide place=... or both lat= and lon=")
        lat, lon, address = geocode(place, provider, api_key, user_agent)

    # 2) timezone
    derived = tz is None
    if tz is None:
        tz = tz_for_coords(lat, lon)
        if not tz:
            raise ValueError("could not determine timezone from coordinates; pass tz=")

    # 3) time (may be approximate or unknown)
    if isinstance(time, str):
        if time.strip().lower() != "unknown":
            raise ValueError(f'time must be (H, M[, S]), None or "unknown", not {time!r}')
        time = None
    ends = None
    local: tuple[int, int, float]
    if time_range is not None:
        if isinstance(time_range, str) or len(time_range) != 2:
            raise ValueError("time_range must be two times: ((H, M), (H, M))")
        ends = [_hms(t) for t in time_range]
        for t in ends:
            _check_civil(year, month, day, *t, calendar)
        first, last = _seconds(ends[0]), _seconds(ends[1])
        if first >= last:
            raise ValueError("time_range must run from an earlier to a later time on the same date")
        if time is None:
            mid = int((first + last) // 2)
            local = (mid // 3600, mid % 3600 // 60, mid % 60)
        else:
            local = _hms(time)
            if not first <= _seconds(local) <= last:
                raise ValueError("time must lie within time_range")
        accuracy = "approximate"
        notes.append(f"birth time approximate: cast for {_hhmm(local)} local, "
                     f"between {_hhmm(ends[0])} and {_hhmm(ends[1])}")
    elif time is None:
        local = _hms(unknown_time)
        accuracy = "unknown"
        notes.append(f"birth time unknown: cast for {_hhmm(local)} local")
    else:
        local = _hms(time)
        accuracy = "exact"
    hour, minute, second = local
    time_known = accuracy != "unknown"
    _check_civil(year, month, day, hour, minute, second, calendar)
    when = _gregorian_date(year, month, day, calendar)

    # 4) UTC offset
    dst_h = 0.0
    on_lmt = False
    rule = None
    fixed = _parse_fixed_offset(tz)
    if fixed is not None:
        offset = fixed
        tz_label = f"UTC{offset:+g}"
    else:
        if when is None and year > 1:
            raise ValueError("dates after year 9999 need a fixed-offset tz")
        rules = _bundled_rules() if atlas is None else atlas
        if when is not None:
            rule = tzatlas.match(rules, lat, lon, when)
        zone = rule.zone if (rule and rule.zone) else tz
        if rule and rule.action == "offset":
            assert when is not None         # a rule only matches a real date
            offset, dst_h, w = _offset_rule(rule, when, hour, minute, second, fold)
            warnings += w
            tz_label = ""                   # set below, once dst= has had its say
        elif (lmt := _local_mean_time(when, hour, minute, second, zone, fold, lon)) is not None:
            offset = lmt
            tz_label = zone
            on_lmt = True
            warnings.append(f"before standard time in {zone}: used local mean time for the "
                            f"birthplace's own longitude (UTC{offset:+.4f}h)")
        else:
            assert when is not None         # out-of-range years are always local mean time
            offset, dst_h, w = zone_offset(when.year, when.month, when.day,
                                           hour, minute, second, zone, fold)
            warnings += w
            tz_label = zone
            if rule and rule.action == "standard" and dst_h:
                offset -= dst_h
                dst_h = 0.0
        if rule:
            warnings.append(f"historical atlas rule applied: {rule.name} "
                            f"(source: {rule.source})"
                            + (". Pass atlas=[] to use tzdata instead." if atlas is None else ""))
            assert when is not None
            warnings += tzatlas.map_date_warnings(rule, when)
        if when is not None:
            warnings += _contradictions(rule, rules, lat, lon, when, (hour, minute, second), tz,
                                        fold, offset)
        if dst is False and dst_h:
            offset -= dst_h
            warnings.append(f"dst=False: removed {dst_h:+g}h DST that tzdata applies "
                            f"for {zone} on this date")
            dst_h = 0.0
        elif dst is True and not dst_h:
            offset += 1.0
            dst_h = 1.0
            warnings.append(f"dst=True: added +1h daylight time to {zone} standard time")
        tz_label = tz_label or f"UTC{offset:+g}"
        if rule is None and dst is None and when is not None and not on_lmt:
            warnings += tzatlas.principal_city_warnings(
                zone, when, dst_hours=dst_h, derived=derived)


    # 5) JD(UT) = JD(local civil) - offset/24  (continuous; calendar-correct)
    jd_local = julian_day(year, month, day, hour, minute, second, calendar)
    jd_ut = jd_local - offset / 24.0

    # readable UTC for modern dates (proleptic-Gregorian datetime is safe there)
    utc_iso = None
    if year >= 1583 and when is not None:
        try:
            local_naive = datetime(when.year, when.month, when.day, hour, minute, int(second))
            utc_dt = local_naive - timedelta(hours=offset)
            utc_iso = utc_dt.replace(tzinfo=timezone.utc).isoformat()
        except (ValueError, OverflowError):
            pass

    span = None
    if ends is not None:        # each end gets its own offset: a clock change may fall between them
        span = [{"time": list(t),
                 "jd_ut": resolve(date=date, time=t, lat=lat, lon=lon, tz=tz, calendar=calendar,
                                  fold=fold, dst=dst, atlas=atlas).jd_ut} for t in ends]

    return ResolvedMoment(jd_ut=jd_ut, lat=lat, lon=lon, tz=tz_label,
                          offset_hours=offset, utc_iso=utc_iso,
                          time_known=time_known, address=address, warnings=warnings,
                          dst_hours=dst_h, atlas_rule=rule.name if rule else None,
                          notes=notes, time_accuracy=accuracy, local_time=local,
                          time_range=span)


if __name__ == "__main__":
    # Offline test (explicit coords, no network): NYC, 1990-05-15 14:30 -> EDT.
    r = resolve(date=(1990, 5, 15), time=(14, 30),
                lat=40.7128, lon=-74.0060)
    print("tz", r.tz, "offset", r.offset_hours, "jd_ut", round(r.jd_ut, 6))
    print("utc", r.utc_iso, "warnings", r.warnings)
    # Unknown-time case
    r2 = resolve(date=(1985, 11, 3), lat=51.5074, lon=-0.1278)
    print("\nunknown-time:", r2.tz, r2.offset_hours, "known?", r2.time_known)
    print("notes", r2.notes)
