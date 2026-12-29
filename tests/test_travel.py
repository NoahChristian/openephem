"""travel(), contacts() and house_entries() on made-up planets whose motion is known exactly."""
import json
from datetime import date

import numpy as np
import pytest

from openephem.houses import whole_sign_cusps
from openephem.returns import jd
from openephem.schema import validate
from openephem.travel import OUTER, PLANETS, contacts, house_entries, month, travel, week, year

T0 = jd(2027, 1, 1)


class FakeSky:
    """Every body goes one degree a day from 0 Aries, except those in ``paths``."""

    def __init__(self, **paths):
        self.paths = paths

    def ecliptic_longitude(self, jds, name):
        days = np.asarray(jds, float) - T0
        return self.paths.get(name, lambda d: d)(days) % 360.0


def _loop(center, size, turn_day, period=100.0):
    """Swings ``size`` degrees either side of ``center``; turns retrograde on ``turn_day``."""
    return lambda d: center + size * np.cos((d - turn_day) * 2 * np.pi / period)


def _travel(start, end, sky=None, **kw):
    return travel(start, end, engine=sky or FakeSky(), include_eclipses=False, **kw)


# -- periods

def test_periods():
    assert year(2027) == (date(2027, 1, 1), date(2027, 12, 31))
    assert month(2028, 2) == (date(2028, 2, 1), date(2028, 2, 29))
    assert week(date(2027, 3, 10)) == (date(2027, 3, 8), date(2027, 3, 14))
    assert week(date(2027, 3, 10), starts="sunday") == (date(2027, 3, 7), date(2027, 3, 13))
    assert week(date(2027, 3, 7), starts="sunday")[0] == date(2027, 3, 7)
    with pytest.raises(ValueError, match="unknown weekday"):
        week(date(2027, 3, 10), starts="noonday")


def test_both_dates_are_included_from_midnight_to_midnight():
    b = _travel(date(2027, 1, 11), date(2027, 1, 12))["bodies"]["Mars"]
    assert b["start_lon"] == pytest.approx(10.0, abs=1e-5)
    assert b["end_lon"] == pytest.approx(12.0, abs=1e-5)


def test_range_follows_the_time_zone():
    b = _travel(date(2027, 1, 11), date(2027, 1, 11), tz="America/Los_Angeles")["bodies"]["Mars"]
    assert b["start_lon"] == pytest.approx(10.0 + 8 / 24, abs=1e-5)
    b = _travel(date(2027, 1, 11), date(2027, 1, 11), tz=-8.0)["bodies"]["Mars"]
    assert b["start_lon"] == pytest.approx(10.0 + 8 / 24, abs=1e-5)


# -- bodies

def test_all_planets_unless_told_otherwise():
    assert tuple(_travel(*month(2027, 1))["bodies"]) == PLANETS
    assert list(_travel(*month(2027, 1), bodies=["Venus", "Sun"])["bodies"]) == ["Venus", "Sun"]
    with pytest.raises(ValueError, match="Vulcan"):
        _travel(*month(2027, 1), bodies=["Vulcan"])
    with pytest.raises(ValueError, match="empty"):
        _travel(*month(2027, 1), bodies=[])


def test_backward_range_is_refused():
    with pytest.raises(ValueError, match="before"):
        _travel(date(2027, 2, 1), date(2027, 1, 1))


# -- paths

def test_station_retrograde_stretch_and_reach():
    sky = FakeSky(Mars=_loop(100.0, 10.0, 20.0))          # R on day 20, D on day 70
    b = _travel(*year(2027), sky=sky, bodies=["Mars"])["bodies"]["Mars"]
    assert [s["kind"] for s in b["stations"]] == ["R", "D", "R", "D", "R", "D", "R"]
    assert b["stations"][0]["lon"] == pytest.approx(110.0, abs=1e-5)
    assert b["stations"][0]["date"] in ("2027-01-20", "2027-01-21")
    assert (b["low"], b["high"]) == (pytest.approx(90.0, abs=1e-5), pytest.approx(110.0, abs=1e-5))
    assert b["retrograde"][0] == [pytest.approx(90.0, abs=1e-5), pytest.approx(110.0, abs=1e-5)]


@pytest.mark.parametrize("start,end", [
    (date(2027, 1, 21), date(2027, 2, 10)),               # turns on the first day
    (date(2027, 1, 5), date(2027, 1, 21)),                # on the last
    (date(2027, 1, 21), date(2027, 1, 21)),               # on the only one
])
def test_station_on_the_edge_of_the_range(start, end):
    sky = FakeSky(Mars=_loop(100.0, 10.0, 20.5))
    b = _travel(start, end, sky=sky, bodies=["Mars"])["bodies"]["Mars"]
    assert [(s["kind"], s["date"]) for s in b["stations"]] == [("R", "2027-01-21")]
    assert len(b["retrograde"]) == 1


def test_station_just_outside_the_range_is_left_out():
    sky = FakeSky(Mars=_loop(100.0, 10.0, 20.5))
    b = _travel(date(2027, 1, 22), date(2027, 1, 30), sky=sky, bodies=["Mars"])["bodies"]["Mars"]
    assert b["stations"] == []
    assert b["retrograde"] == [[b["low"], b["high"]]]      # backward all the way through


def test_arc_across_aries_stays_whole():
    sky = FakeSky(Mars=lambda d: 359.0 + d / 10)
    b = _travel(date(2027, 1, 1), date(2027, 1, 20), sky=sky, bodies=["Mars"])["bodies"]["Mars"]
    assert (b["start_lon"], b["end_lon"]) == (pytest.approx(359.0), pytest.approx(1.0))
    assert (b["low"], b["high"]) == (pytest.approx(359.0), pytest.approx(361.0))
    assert [i["sign"] for i in b["ingresses"]] == ["Aries"]


def test_backward_ingress_names_the_sign_entered():
    sky = FakeSky(Mars=lambda d: 31.0 - d / 10)
    b = _travel(date(2027, 1, 1), date(2027, 1, 20), sky=sky, bodies=["Mars"])["bodies"]["Mars"]
    assert [i["sign"] for i in b["ingresses"]] == ["Aries"]


def test_skipped_outer_planets_still_report_stations():
    sky = FakeSky(**{n: _loop(100.0, 10.0, 20.5) for n in OUTER})
    t = _travel(date(2027, 1, 18), date(2027, 1, 24), sky=sky, bodies=["Sun", "Mars"])
    assert {m["body"] for m in t["station_marks"]} == set(OUTER) - {"Mars"}
    assert t["bodies"]["Mars"]["stations"]


def test_result_is_json_and_valid():
    t = _travel(*month(2027, 1))
    assert json.loads(json.dumps(t, allow_nan=False)) == t
    assert validate(t) == []
    assert validate({**t, "bodies": {"Mars": {"start_lon": 1.0}}})
    assert validate({**t, "eclipses": [{"body": "Sun"}]})


# -- against a birth chart

def _hits(chart, sky=None, start=date(2027, 1, 1), end=date(2027, 12, 31), **kw):
    sky = sky or FakeSky()
    t = _travel(start, end, sky=sky, bodies=["Mars"])
    return [(h["aspect"], h["point"], round(h["lon"])) for h in contacts(t, chart, engine=sky, **kw)]


def test_contacts_default_to_conjunction_and_opposition():
    assert _hits({"bodies": {"Venus": {"lon": 40.0}}}) == [
        ("conjunction", "Venus", 40), ("opposition", "Venus", 220)]


def test_contacts_with_other_aspects():
    chart = {"bodies": {"Venus": {"lon": 40.0}}}
    assert _hits(chart, aspects=["square"]) == [("square", "Venus", 130), ("square", "Venus", 310)]
    assert len(_hits(chart, aspects=["quincunx", "trine"])) == 4
    with pytest.raises(ValueError, match="novile"):
        _hits(chart, aspects=["novile"])


def test_each_angle_is_listed_once():
    chart = {"bodies": {}, "angles": {"asc": 10.0, "mc": 280.0}}
    assert _hits(chart) == [("conjunction", "Asc", 10), ("conjunction", "IC", 100),
                            ("conjunction", "DC", 190), ("conjunction", "MC", 280)]
    # Square the Ascendant is square the Descendant too, and trine one is sextile the other.
    asc_only = {"bodies": {}, "angles": {"asc": 10.0}}
    assert _hits(asc_only, aspects=["square"]) == [("square", "Asc", 100), ("square", "Asc", 280)]
    assert len(_hits(asc_only, aspects=["trine", "sextile"])) == 4


def test_contact_three_times_over_a_retrograde_loop():
    sky = FakeSky(Mars=lambda d: 100.0 + d / 10 + 10.0 * np.sin(d * 2 * np.pi / 100.0))
    t = _travel(date(2027, 1, 1), date(2027, 4, 30), sky=sky, bodies=["Mars"])
    hits = contacts(t, {"bodies": {"Venus": {"lon": 104.0}}}, aspects=["conjunction"], engine=sky)
    assert [h["retrograde"] for h in hits] == [False, True, False]


def test_stations_and_eclipses_count_within_their_orbs():
    sky = FakeSky(Mars=_loop(100.0, 10.0, 20.5))
    t = _travel(date(2027, 1, 15), date(2027, 1, 25), sky=sky, bodies=["Mars"])
    t["eclipses"] = [{"body": "Moon", "kind": "total", "utc": "2027-01-16T00:00Z",
                      "date": "2027-01-16", "lon": 293.0}]
    chart = {"bodies": {"Venus": {"lon": 111.0}}}
    hits = contacts(t, chart, engine=sky)
    assert [(h["event"], h["body"], h["aspect"], h["orb"]) for h in hits] == [
        ("eclipse", "Moon", "opposition", 2.0), ("station", "Mars", "conjunction", 1.0)]
    assert contacts(t, chart, engine=sky, station_orb=0.5, eclipse_orb=1.0) == []


def test_house_entries_forward_and_backward():
    cusps = {"cusps": whole_sign_cusps(120.0)}
    forward = FakeSky(Mars=lambda d: 119.0 + d / 10)
    t = _travel(date(2027, 1, 1), date(2027, 1, 20), sky=forward, bodies=["Mars"])
    assert [(e["house"], e["retrograde"]) for e in house_entries(t, cusps, engine=forward)] == [(1, False)]
    backward = FakeSky(Mars=lambda d: 121.0 - d / 10)
    t = _travel(date(2027, 1, 1), date(2027, 1, 20), sky=backward, bodies=["Mars"])
    assert [(e["house"], e["retrograde"]) for e in house_entries(t, cusps, engine=backward)] == [(12, True)]


def test_unknown_birth_time_leaves_out_angles_and_houses():
    chart = {"bodies": {"Venus": {"lon": 40.0}}, "angles": None, "cusps": None}
    assert {point for _, point, _ in _hits(chart)} == {"Venus"}
    assert house_entries(_travel(*month(2027, 1)), chart) == []


def test_mixed_zodiacs_are_refused():
    t = _travel(*month(2027, 1))
    for f in (contacts, house_entries):
        with pytest.raises(ValueError, match="sidereal"):
            f(t, {"zodiac": "sidereal", "bodies": {}, "cusps": [0.0] * 12})
