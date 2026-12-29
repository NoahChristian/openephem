from datetime import date, datetime

import pytest

from openephem import tzatlas as ta
from openephem.timeplace import resolve

SQUARE = ((0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0))


def _rule(**kw):
    base = dict(name="r", start=date(1950, 1, 1), end=date(1960, 1, 1),
                action="standard", source="fixture", polygon=SQUARE)
    base.update(kw)
    return ta.AtlasRule(**base)


def test_polygon_contains():
    r = _rule()
    assert r.contains(5, 5)
    assert r.contains(0, 5)          # boundary counts as inside
    assert not r.contains(11, 5)
    assert not r.contains(5, -1)


def test_concave_polygon():
    # L-shape: notch at top-right
    poly = ((0, 0), (0, 10), (5, 10), (5, 5), (10, 5), (10, 0))
    r = _rule(polygon=poly)
    assert r.contains(2, 8)
    assert r.contains(8, 2)
    assert not r.contains(8, 8)


def test_bbox_and_dates():
    r = _rule(polygon=None, bbox=(0, 0, 10, 10))
    assert r.applies(5, 5, date(1955, 6, 1))
    assert not r.applies(5, 5, date(1960, 1, 1))   # end exclusive
    assert r.applies(5, 5, date(1950, 1, 1))       # start inclusive


def test_match_first_wins_and_datetime():
    a = _rule(name="a")
    b = _rule(name="b")
    assert ta.match([a, b], 5, 5, datetime(1955, 1, 1, 12)).name == "a"
    assert ta.match([a, b], 50, 5, date(1955, 1, 1)) is None
    assert ta.match(None, 5, 5, date(1955, 1, 1)) is None


@pytest.mark.parametrize("kw", [
    dict(polygon=None),                                   # no region
    dict(bbox=(0, 0, 1, 1)),                              # both regions
    dict(polygon=((0, 0), (1, 1))),                       # degenerate polygon
    dict(source="  "),                                    # unsourced
    dict(end=date(1940, 1, 1)),                           # inverted range
    dict(action="offset"),                                # missing offset
    dict(action="zone"),                                  # missing zone
    dict(action="bogus"),
])
def test_validation(kw):
    with pytest.raises(ValueError):
        _rule(**kw)


def test_is_us_zone():
    assert ta.is_us_zone("America/Chicago")
    assert ta.is_us_zone("America/Indiana/Knox")
    assert not ta.is_us_zone("America/Toronto")


def test_principal_city_warnings():
    d = date(1955, 7, 15)
    w = ta.principal_city_warnings("America/Chicago", d, dst_hours=1.0, derived=False)
    assert w and "dst=False" in w[0]
    w = ta.principal_city_warnings("America/Chicago", d, dst_hours=0.0, derived=False)
    assert w and "principal city" in w[0]
    # non-US: only when the zone was derived
    assert ta.principal_city_warnings("Europe/Paris", d, dst_hours=0, derived=False) == []
    assert ta.principal_city_warnings("Europe/Paris", d, dst_hours=0, derived=True)
    # 1967-1969 US: Uniform Time Act in force; generic note only if derived
    assert ta.principal_city_warnings("America/Chicago", date(1968, 7, 1),
                                      dst_hours=1, derived=False) == []
    # post-1970: silent
    assert ta.principal_city_warnings("America/Chicago", date(1990, 7, 1),
                                      dst_hours=1, derived=True) == []


# --------------------------------------------------------------------------- #
# tzdata and the rules contradict each other
# --------------------------------------------------------------------------- #
def _contradiction(lat, lon, day, tz, **kw):
    r = resolve(date=day, time=(12, 0), lat=lat, lon=lon, tz=tz, **kw)
    return r, [w for w in r.warnings if "contradict" in w]


def test_contradiction_is_flagged_where_a_rule_applies():
    r, w = _contradiction(42.96, -85.67, (1925, 1, 15), "America/Detroit")          # Grand Rapids
    assert r.offset_hours == -6.0 and r.atlas_rule
    assert len(w) == 1 and "gives UTC-6," in w[0] and "gives UTC-5." in w[0]


def test_contradiction_is_flagged_beside_a_rule_without_changing_the_time():
    r, w = _contradiction(42.33, -83.05, (1925, 1, 15), "America/Detroit")          # Detroit
    assert r.offset_hours == -5.0 and r.atlas_rule is None
    assert len(w) == 1 and "Used UTC-5." in w[0]
    assert _contradiction(42.33, -83.05, (1925, 1, 15), "America/Detroit", atlas=[])[1] == []


@pytest.mark.parametrize("lat,lon,day,tz", [
    (42.33, -83.05, (1940, 1, 15), "America/Detroit"),         # after the Michigan rule ends
    (40.71, -74.01, (1925, 1, 15), "America/New_York"),        # far from every rule
    (45.11, -87.61, (1925, 1, 15), "America/Menominee"),       # the rule and tzdata agree
])
def test_no_contradiction_no_warning(lat, lon, day, tz):
    assert _contradiction(lat, lon, day, tz)[1] == []


def test_distance_to_a_region():
    box = ta.AtlasRule(name="b", start=date(1920, 1, 1), end=date(1930, 1, 1), action="offset",
                       offset_hours=-6.0, bbox=(40.0, -90.0, 41.0, -89.0), source="fixture")
    assert box.distance_km(40.5, -89.5) == 0.0
    assert box.distance_km(42.0, -89.5) == pytest.approx(111.2, abs=0.1)
    assert ta.nearby([box], 41.5, -89.5, date(1925, 1, 1))[0][0] == pytest.approx(55.6, abs=0.1)
    assert ta.nearby([box], 41.5, -89.5, date(1935, 1, 1)) == []
