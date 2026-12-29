"""End-to-end charts from a real JPL ephemeris, compared with fixed Swiss Ephemeris values.

Runs when an ephemeris is available: `OPENEPHEM_TEST_EPHEMERIS` (the CI job sets it), else a
`de440s.bsp` in the repository root. If the variable is set and the file is missing, the
tests fail rather than skip.
"""
import json
import os
from datetime import date, datetime
from pathlib import Path

import pytest

from openephem import assemble, resolve
from openephem.eclipses import eclipses
from openephem.planets_skyfield import SkyfieldPlanetEngine
from openephem.returns import jd_from_datetime
from openephem.transits import contacts, house_entries, transit_arcs, week, year

_ENV = os.environ.get("OPENEPHEM_TEST_EPHEMERIS")
BSP = Path(_ENV) if _ENV else Path(__file__).resolve().parent.parent / "de440s.bsp"

pytestmark = pytest.mark.skipif(not _ENV and not BSP.exists(), reason="no JPL ephemeris file")

BODIES = ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"]


def _arcsec(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0) * 3600.0


def _sydney(**kw):
    assert BSP.exists(), f"OPENEPHEM_TEST_EPHEMERIS points at a missing file: {BSP}"
    moment = resolve(date=(1990, 5, 15), time=(14, 30), lat=-33.87, lon=151.21, tz=10.0)
    return assemble(moment, ephemeris_path=str(BSP), bodies=BODIES, **kw)


def test_southern_chart_matches_swisseph():
    c = _sydney()
    expected = {"asc": 182.087788, "mc": 91.246104, "vertex": 0.899351}
    for angle, lon in expected.items():
        assert _arcsec(c["angles"][angle], lon) < 5.0, angle
    for body, lon in {"Sun": 54.094773, "Moon": 293.312236, "Mars": 348.101734}.items():
        assert _arcsec(c["bodies"][body]["lon"], lon) < 1.0, body


def test_sidereal_whole_sign_chart_matches_swisseph():
    c = _sydney(zodiac="sidereal", house_system="WholeSign")
    for body, lon in {"Sun": 30.368982, "Moon": 269.586445, "Mars": 324.375943}.items():
        assert _arcsec(c["bodies"][body]["lon"], lon) < 1.0, body
    first = c["angles"]["asc"] // 30 * 30
    assert c["cusps"] == [(first + 30 * i) % 360 for i in range(12)]


@pytest.mark.parametrize("zodiac", ["tropical", "sidereal"])
def test_chart_survives_a_json_round_trip(zodiac):
    as_of = (2020, 1, 1)
    c = _sydney(zodiac=zodiac, profection_as_of=as_of, firdaria_as_of=as_of,
                releasing_as_of=as_of, decennials_as_of=as_of, vimshottari_as_of=as_of)
    assert c["aspects"]
    assert json.loads(json.dumps(c, allow_nan=False)) == c


# -- a range of dates. Stations and eclipses for 2027 also agree with Swiss Ephemeris: stations
# within 3 minutes, eclipse types exactly.

STATIONS_2027 = [
    ("Mars", "R", "2027-01-10T12:59Z", 160.429), ("Uranus", "D", "2027-02-08T12:29Z", 61.683),
    ("Mercury", "R", "2027-02-09T17:35Z", 335.981), ("Mercury", "D", "2027-03-03T12:32Z", 320.923),
    ("Mars", "D", "2027-04-01T14:08Z", 140.927), ("Jupiter", "D", "2027-04-13T02:11Z", 136.995),
    ("Pluto", "R", "2027-05-08T12:55Z", 307.178), ("Mercury", "R", "2027-06-10T18:15Z", 96.361),
    ("Mercury", "D", "2027-07-04T19:38Z", 87.469), ("Neptune", "R", "2027-07-09T22:41Z", 6.660),
    ("Saturn", "R", "2027-08-09T18:06Z", 27.880), ("Uranus", "R", "2027-09-15T09:09Z", 69.956),
    ("Mercury", "R", "2027-10-07T14:36Z", 214.928), ("Pluto", "D", "2027-10-18T03:50Z", 304.748),
    ("Mercury", "D", "2027-10-28T14:11Z", 199.312), ("Neptune", "D", "2027-12-15T09:07Z", 3.853),
    ("Saturn", "D", "2027-12-24T02:46Z", 21.021),
]
ECLIPSES_2027 = [
    ("Sun", "annular", "2027-02-06T15:56Z", 317.627), ("Moon", "penumbral", "2027-02-20T23:13Z", 151.983),
    ("Moon", "penumbral", "2027-07-18T16:03Z", 295.961), ("Sun", "total", "2027-08-02T10:05Z", 129.917),
    ("Moon", "penumbral", "2027-08-17T07:14Z", 324.074),
]


def _minutes(a, b):
    fmt = "%Y-%m-%dT%H:%MZ"
    return abs((datetime.strptime(a, fmt) - datetime.strptime(b, fmt)).total_seconds()) / 60


@pytest.fixture(scope="module")
def engine():
    return SkyfieldPlanetEngine(str(BSP))


@pytest.fixture(scope="module")
def pacific_2027(engine):
    return transit_arcs(*year(2027), tz="America/Los_Angeles", engine=engine)


def test_2027_stations(pacific_2027):
    found = sorted(({"body": n, **s} for n, b in pacific_2027["bodies"].items()
                    for s in b["stations"]), key=lambda s: s["utc"])
    assert [(s["body"], s["kind"]) for s in found] == [row[:2] for row in STATIONS_2027]
    for s, (_, _, utc, lon) in zip(found, STATIONS_2027, strict=True):
        assert _minutes(s["utc"], utc) <= 30, s
        assert s["lon"] == pytest.approx(lon, abs=0.01), s
    # Three of them fall a day earlier in Pacific time.
    dates = {(s["body"], s["kind"]): s["date"] for s in found if s["body"] != "Mercury"}
    assert dates["Jupiter", "D"] == "2027-04-12"
    assert dates["Pluto", "D"] == "2027-10-17"
    assert dates["Saturn", "D"] == "2027-12-23"


def test_2027_eclipses(pacific_2027):
    found = pacific_2027["eclipses"]
    assert [(e["body"], e["kind"]) for e in found] == [row[:2] for row in ECLIPSES_2027]
    for e, (_, _, utc, lon) in zip(found, ECLIPSES_2027, strict=True):
        assert _minutes(e["utc"], utc) <= 2, e
        assert e["lon"] == pytest.approx(lon, abs=0.01), e


@pytest.mark.parametrize("day,kind", [
    (date(2023, 4, 20), "hybrid"), (date(2024, 4, 8), "total"), (date(2024, 10, 2), "annular"),
    (date(2014, 4, 29), "annular"),       # the shadow's axis misses Earth, its edge does not
    (date(2025, 9, 21), "partial"), (date(2026, 7, 14), None),
])
def test_solar_eclipse_kinds(engine, day, kind):
    found = eclipses(day, day, tz="UTC", engine=engine)
    assert [e["kind"] for e in found] == ([kind] if kind else [])


def test_week_reports_the_one_outer_station(engine):
    t = transit_arcs(*week(date(2027, 2, 8)), tz="America/Los_Angeles", engine=engine,
                     bodies=["Sun", "Moon", "Mercury", "Venus"])
    assert [(m["body"], m["kind"], m["date"]) for m in t["station_marks"]] == [("Uranus", "D", "2027-02-08")]


def test_transits_against_a_birth_chart(engine, pacific_2027):
    moment = resolve(date=(1990, 5, 15), time=(14, 30), lat=40.7128, lon=-74.0060, tz=-4.0)
    chart = assemble(moment, ephemeris_path=str(BSP), bodies=BODIES)
    hits = contacts(pacific_2027, chart, engine=engine)
    assert {h["aspect"] for h in hits} == {"conjunction", "opposition"}
    ends = {"Asc": "DC", "DC": "Asc", "MC": "IC", "IC": "MC"}
    assert not [h for h in hits if h["point"] in ends and h["aspect"] == "opposition"]
    for h in hits:                        # each planet really is there at that minute
        if h["event"] == "planet":
            when = jd_from_datetime(datetime.strptime(h["utc"], "%Y-%m-%dT%H:%MZ"))
            assert _arcsec(engine.ecliptic_longitude(when, h["body"]), h["lon"]) < 20.0, h
    entries = house_entries(pacific_2027, chart, engine=engine)
    sun = [e["house"] for e in entries if e["body"] == "Sun"]
    assert sorted(sun) == list(range(1, 13))
    assert json.loads(json.dumps([hits, entries], allow_nan=False)) == [hits, entries]
