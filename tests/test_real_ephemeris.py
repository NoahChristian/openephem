"""End-to-end charts from a real JPL ephemeris, compared with fixed Swiss Ephemeris values.

Runs when an ephemeris is available: `OPENEPHEM_TEST_EPHEMERIS` (the CI job sets it), else a
`de440s.bsp` in the repository root. If the variable is set and the file is missing, the
tests fail rather than skip.
"""
import json
import os
from pathlib import Path

import pytest

from openephem import assemble, resolve

_ENV = os.environ.get("OPENEPHEM_TEST_EPHEMERIS")
BSP = Path(_ENV) if _ENV else Path(__file__).resolve().parent.parent / "de440s.bsp"

pytestmark = pytest.mark.skipif(not _ENV and not BSP.exists(), reason="no JPL ephemeris file")

BODIES = ["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"]


def _arcsec(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0) * 3600.0


def _sydney(**kw):
    assert BSP.exists(), f"OPENEPHEM_TEST_EPHEMERIS points at a missing file: {BSP}"
    moment = resolve(date=(1990, 5, 15), time=(14, 30), lat=-33.87, lon=151.21, tz=10.0)
    return assemble(moment, de440=str(BSP), bodies=BODIES, **kw)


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
