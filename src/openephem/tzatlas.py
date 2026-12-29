"""
tzatlas.py - historical civil-time overrides layered on top of IANA tzdata.

Why this exists
---------------
IANA tzdata is the right default, but it is explicitly *not* an atlas of local
historical time. Its scope rule is that each zone is accurate from 1970 on; a
region whose clocks have agreed since 1970 shares one zone, and that zone's
pre-1970 history is the history of its **principal city**. So `America/Chicago`
covers all of Kansas, but its 1946-1966 rules are Chicago's - and Chicago kept
daylight saving time in years when most of Kansas (and Missouri, Iowa, ...) did
not. Before the Uniform Time Act took effect (1967-04-30), US daylight time was
a local option, and before the ICC/DOT boundary moves of the 1960s-70s some
areas sat in a different standard zone than today.

Birth charts are dominated by pre-1970 dates, so a chart engine cannot take the
principal-city history on faith. This module provides:

1. `AtlasRule` - a small, auditable record: a region (bbox or polygon), a local
   date range, and what the clocks actually did there (a fixed offset, "standard
   time of the IANA zone, no DST", or a different IANA zone), plus a citation.
2. `match()` - first-matching-rule lookup for (lat, lon, local date/time).
3. `principal_city_warnings()` - flags moments where the IANA result is known to
   be a principal-city extrapolation, so callers can verify instead of silently
   trusting it.

`bundled_rules()` loads the rules shipped in `data/tzatlas/`. `resolve()` applies them
by default, with a warning; `resolve(atlas=...)` replaces them with a caller's own
rules, or with none (`atlas=[]`). Every rule must carry a primary
source (statute, ordinance, newspaper notice). Commercial atlases (e.g. Shanks/ACS)
are copyrighted and may not be transcribed into this MIT package.
"""

from __future__ import annotations

import importlib.resources as _res
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime

Action = str  # "offset" | "standard" | "zone"

# Uniform Time Act of 1966 took effect on this date; before it, US daylight time
# was a state/local option and IANA's US zones carry principal-city history.
UNIFORM_TIME_ACT_EFFECTIVE = date(1967, 4, 30)
# tzdata's guaranteed-accuracy horizon.
TZDATA_HORIZON = date(1970, 1, 1)

# Zones whose pre-1970 history is a single principal city's while covering
# large US regions with divergent local practice.
US_ZONES = frozenset({
    "America/New_York", "America/Chicago", "America/Denver",
    "America/Los_Angeles", "America/Phoenix", "America/Detroit",
    "America/Boise", "America/Anchorage", "America/Juneau", "America/Sitka",
    "America/Nome", "America/Yakutat", "America/Metlakatla", "America/Adak",
    "America/Menominee", "Pacific/Honolulu",
})
US_ZONE_PREFIXES = ("America/Indiana/", "America/Kentucky/", "America/North_Dakota/")


def is_us_zone(tzname: str) -> bool:
    return tzname in US_ZONES or tzname.startswith(US_ZONE_PREFIXES)


# How close to a rule's region a place is flagged when tzdata and the rule disagree. City and
# county lines moved, so the edge of a region is not exact; the time used is not changed.
NEAR_KM = 90.0

# Rules traced from one dated map, by tag: the date the map shows.
MAP_DATES = {"nbs-c406": date(1935, 3, 20)}


@dataclass(frozen=True)
class AtlasRule:
    """One historical civil-time fact for a region and local date range.

    region: either a bbox ``(min_lat, min_lon, max_lat, max_lon)`` or a polygon
        given as a sequence of ``(lat, lon)`` vertices (first vertex need not
        repeat). Exactly one of ``bbox`` / ``polygon`` must be set.
    start / end: local civil dates, inclusive start, exclusive end.
    action:
        "offset"   - clocks ran at ``offset_hours`` (local - UTC), no DST. The one
                     exception: `resolve` adds the national daylight time of 1918 and
                     1919 to rules tagged "us-zone-boundary", which give a zone's
                     standard offset.
        "standard" - clocks ran on the *standard* offset of the IANA zone in
                     effect (``zone`` if given, else the resolved zone); any DST
                     tzdata applies for that date is removed.
        "zone"     - clocks followed IANA ``zone`` instead (e.g. a county that
                     was on Mountain time: ``zone="America/Denver"``).
    source: citation for the rule (required - unsourced rules are rejected).
    """
    name: str
    start: date
    end: date
    action: Action
    source: str
    bbox: tuple[float, float, float, float] | None = None
    polygon: tuple[tuple[float, float], ...] | None = None
    offset_hours: float | None = None
    zone: str | None = None
    note: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    as_of: date | None = None       # date of the source, when it is a snapshot (a map)

    def __post_init__(self):
        if (self.bbox is None) == (self.polygon is None):
            raise ValueError(f"{self.name}: set exactly one of bbox= or polygon=")
        if self.polygon is not None and len(self.polygon) < 3:
            raise ValueError(f"{self.name}: polygon needs at least 3 vertices")
        if not self.source.strip():
            raise ValueError(f"{self.name}: a source citation is required")
        if self.end <= self.start:
            raise ValueError(f"{self.name}: end must be after start")
        if self.action == "offset":
            if self.offset_hours is None:
                raise ValueError(f"{self.name}: action='offset' needs offset_hours")
        elif self.action == "zone":
            if not self.zone:
                raise ValueError(f"{self.name}: action='zone' needs zone=")
        elif self.action != "standard":
            raise ValueError(f"{self.name}: unknown action {self.action!r}")

    def contains(self, lat: float, lon: float) -> bool:
        if self.bbox is not None:
            a, b, c, d = self.bbox
            return a <= lat <= c and b <= lon <= d
        assert self.polygon is not None
        return _point_in_polygon(lat, lon, self.polygon)

    def distance_km(self, lat: float, lon: float) -> float:
        """Distance from a place to this region, 0 inside it. Flat-earth, so for short distances."""
        if self.contains(lat, lon):
            return 0.0
        if self.bbox is not None:
            a, b, c, d = self.bbox
            ring: tuple[tuple[float, float], ...] = ((a, b), (a, d), (c, d), (c, b))
        else:
            assert self.polygon is not None
            ring = self.polygon
        ky, kx = 111.2, 111.2 * math.cos(math.radians(lat))
        pts = [((x - lon) * kx, (y - lat) * ky) for y, x in ring]
        best = math.inf
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True):
            dx, dy = x2 - x1, y2 - y1
            length = dx * dx + dy * dy
            t = min(1.0, max(0.0, -(x1 * dx + y1 * dy) / length)) if length else 0.0
            best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
        return best

    def applies(self, lat: float, lon: float, when: date) -> bool:
        return self.start <= when < self.end and self.contains(lat, lon)


def _point_in_polygon(lat: float, lon: float, poly) -> bool:
    """Even-odd ray cast in (lon, lat) plane. Boundary points count as inside."""
    inside = False
    n = len(poly)
    for i in range(n):
        y1, x1 = poly[i]
        y2, x2 = poly[(i + 1) % n]
        # on-segment check (collinear and within bounds)
        cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1)
        if abs(cross) < 1e-12 and min(x1, x2) <= lon <= max(x1, x2) \
                and min(y1, y2) <= lat <= max(y1, y2):
            return True
        if (y1 > lat) != (y2 > lat):
            x_at = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_at:
                inside = not inside
    return inside


def match(rules, lat: float, lon: float, when: date | datetime) -> AtlasRule | None:
    """First rule (in the given order) covering this place and local date."""
    d = when.date() if isinstance(when, datetime) else when
    for r in rules or ():
        if r.applies(lat, lon, d):
            return r
    return None


def nearby(rules, lat: float, lon: float, when: date | datetime,
           within_km: float = NEAR_KM) -> list[tuple[float, AtlasRule]]:
    """``(distance in km, rule)`` for rules in force on this date whose region is close to this
    place without covering it, nearest first."""
    d = when.date() if isinstance(when, datetime) else when
    found = [(r.distance_km(lat, lon), r) for r in rules or () if r.start <= d < r.end]
    return sorted(((km, r) for km, r in found if 0.0 < km <= within_km), key=lambda x: x[0])


def map_date_warnings(rule: AtlasRule, when: date) -> list[str]:
    """Warn when a rule traced from a dated map is used for a different year."""
    if rule.as_of is None or when.year == rule.as_of.year:
        return []
    return [f"zone boundary taken from a map dated {rule.as_of.isoformat()}, not from {when.year}: "
            "boundaries were changed from time to time, so verify the zone for a birthplace "
            "near one."]


def _rule_from_dict(d: dict) -> AtlasRule:
    """Build one AtlasRule from a plain dict (a JSON rule object).

    Dates are ISO strings (``"YYYY-MM-DD"``). The region is either
    ``"bbox": [min_lat, min_lon, max_lat, max_lon]`` or
    ``"polygon": [[lat, lon], ...]``. An optional ``"source_url"`` is appended to the
    required ``"source"`` citation. ``"as_of"`` is the date of a map source; a tag listed
    in ``MAP_DATES`` supplies it when absent. Unknown keys are ignored."""
    source = d["source"]
    if d.get("source_url"):
        source = f"{source} <{d['source_url']}>"
    bbox = tuple(d["bbox"]) if d.get("bbox") is not None else None
    polygon = (tuple((float(a), float(b)) for a, b in d["polygon"])
               if d.get("polygon") is not None else None)
    tags = tuple(d.get("tags", ()))
    as_of = (date.fromisoformat(d["as_of"]) if d.get("as_of")
             else next((MAP_DATES[t] for t in tags if t in MAP_DATES), None))
    return AtlasRule(
        name=d["name"],
        start=date.fromisoformat(d["start"]),
        end=date.fromisoformat(d["end"]),
        action=d["action"],
        source=source,
        bbox=bbox,  # type: ignore[arg-type]
        polygon=polygon,
        offset_hours=d.get("offset_hours"),
        zone=d.get("zone"),
        note=d.get("note", ""),
        tags=tags,
        as_of=as_of,
    )


def load_rules(data) -> list[AtlasRule]:
    """Parse atlas rules from JSON into validated :class:`AtlasRule` objects.

    ``data`` is a JSON string/bytes or an already-parsed object; the JSON is either a
    list of rule objects or an object with a ``"rules"`` list (so a file can carry
    ``"$schema"`` / notes alongside). Each rule is validated by ``AtlasRule`` (region,
    dates, action, required source)."""
    if isinstance(data, (str, bytes)):
        data = json.loads(data)
    if isinstance(data, dict):
        data = data.get("rules", [])
    return [_rule_from_dict(d) for d in data]


def bundled_rules(*, tags: tuple[str, ...] | None = None) -> list[AtlasRule]:
    """The atlas rules bundled with openephem (``openephem/data/tzatlas/*.json``).

    ``resolve()`` applies these by default. To add rules of your own, pass
    ``atlas=[*my_rules, *bundled_rules()]``; ``atlas=[]`` applies none. Every bundled rule is tied to a primary source (statute,
    ordinance, Federal Register order). ``tags`` optionally keeps only rules carrying
    at least one of the given tags. Returns ``[]`` when nothing is bundled yet."""
    root = _res.files("openephem").joinpath("data").joinpath("tzatlas")
    out: list[AtlasRule] = []
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except (FileNotFoundError, NotADirectoryError):
        return out
    for entry in entries:
        if entry.name.endswith(".json"):
            out.extend(load_rules(entry.read_text(encoding="utf-8")))
    if tags:
        want = set(tags)
        out = [r for r in out if want & set(r.tags)]
    return out


def principal_city_warnings(tzname: str, when: date | datetime, *,
                            dst_hours: float, derived: bool) -> list[str]:
    """Warnings for moments where an IANA result is a principal-city
    extrapolation. ``dst_hours`` is the DST component tzdata applied;
    ``derived`` is True when the zone came from a coordinate lookup rather
    than from the caller."""
    d = when.date() if isinstance(when, datetime) else when
    out: list[str] = []
    if d >= TZDATA_HORIZON:
        return out
    if is_us_zone(tzname) and d < UNIFORM_TIME_ACT_EFFECTIVE:
        if dst_hours:
            out.append(
                f"pre-1967 US daylight time: tzdata applied {dst_hours:+g}h DST from "
                f"{tzname}'s principal-city history, but DST was a local option "
                "before the Uniform Time Act (1967-04-30) and many areas did not "
                "observe it. Verify local practice; pass dst=False for standard time.")
        else:
            out.append(
                f"pre-1967 US date: {tzname} reflects its principal city; local "
                "practice (DST, and in some areas the standard zone itself) may differ.")
    elif derived:
        out.append(
            f"pre-1970 date: zone {tzname} was derived from coordinates; tzdata only "
            "guarantees accuracy from 1970, earlier rules follow the zone's principal "
            "city. Verify local civil time for this place and date.")
    return out
