"""Regressions where separately tested pieces meet: sect, lots, cusps, vargas, early dates."""
import importlib.util
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from openephem import chart, houses, resolve, tzatlas, varga, vedic
from openephem import timeplace as tp
from openephem import zodiacal_releasing as zr
from openephem.aspects import cross_aspects

requires_swe = pytest.mark.skipif(importlib.util.find_spec("swisseph") is None,
                                  reason="pyswisseph (AGPL) not installed")


def _have_zones():
    try:
        ZoneInfo("Europe/Rome")
        return True
    except ZoneInfoNotFoundError:
        return False


requires_tzdata = pytest.mark.skipif(not _have_zones(), reason="needs IANA tzdata")

JD = 2451545.0
MOMENT = tp.ResolvedMoment(jd_ut=JD, lat=40.0, lon=-75.0, tz="UTC", offset_hours=0.0,
                           utc_iso=None, time_known=True, address=None, warnings=[])
ASC = houses.houses_from_jd(JD, 40.0, -75.0, "WholeSign").asc


@pytest.fixture
def engines(monkeypatch):
    lons = {"Sun": 50.0, "Moon": 200.0, "Mercury": 45.0, "Venus": 70.0, "Mars": 100.0,
            "Jupiter": 150.0, "Saturn": 250.0}

    class _Planets:
        def __init__(self, *a):
            pass

        def ecliptic_longitude(self, jd, name):
            return lons[name]

    monkeypatch.setattr("openephem.planets_skyfield.SkyfieldPlanetEngine", _Planets)
    monkeypatch.setattr("openephem.asteroids_skyfield.SkyfieldAsteroidEngine", _Planets)
    return lons


# --- vertex -----------------------------------------------------------------------------
@requires_swe
@pytest.mark.parametrize("lat", [-60.0, -33.87, -10.0, -0.5, 0.5, 10.0, 51.5])
def test_vertex_matches_swisseph_in_both_hemispheres(lat):
    import swisseph as swe
    for armc in range(0, 360, 15):
        _, ascmc = swe.houses_armc(armc, lat, 23.44, b"P")
        assert abs((houses.vertex(armc, 23.44, lat) - ascmc[3] + 180) % 360 - 180) < 1e-6


# --- sect -------------------------------------------------------------------------------
@pytest.mark.parametrize("zodiac", ["tropical", "sidereal"])
@pytest.mark.parametrize("from_asc,sect", [(-0.1, "day"), (0.1, "night"),
                                           (179.9, "night"), (180.1, "day")])
@pytest.mark.parametrize("system", ["WholeSign", "Placidus"])
def test_sect_follows_the_horizon(engines, zodiac, from_asc, sect, system):
    engines["Sun"] = (ASC + from_asc) % 360.0
    c = chart.assemble(MOMENT, house_system=system, zodiac=zodiac,
                       bodies=["Sun", "Moon", "PartOfFortune"], firdaria_as_of=(2020, 1, 1))
    assert c["bodies"]["PartOfFortune"]["sect"] == sect
    assert c["firdaria"]["sect"] == sect


# --- lots -------------------------------------------------------------------------------
def test_victory_runs_from_spirit_to_jupiter():
    args = dict(asc=10.0, sun=50.0, moon=80.0, jupiter=200.0)
    # by day Spirit = 10 + 50 - 80 = 340, Victory = 10 + 200 - 340 = 230
    assert zr.hermetic_lots("day", **args)["victory"] == pytest.approx(230.0)
    # by night Spirit = 10 + 80 - 50 = 40, Victory = 10 + 40 - 200 = 210
    assert zr.hermetic_lots("night", **args)["victory"] == pytest.approx(210.0)


def test_lot_with_a_missing_planet_is_omitted_with_a_warning(engines):
    c = chart.assemble(MOMENT, bodies=["Sun", "Moon"], releasing_as_of=(2020, 1, 1),
                       releasing_lot="eros")
    assert "zodiacal_releasing" not in c
    assert any("Eros" in w and "Venus" in w for w in c["warnings"])
    c = chart.assemble(MOMENT, bodies=["Sun", "Moon"], releasing_as_of=(2020, 1, 1))
    assert c["zodiacal_releasing"]["lot"] == "fortune"      # needs only the Sun and Moon


# --- sidereal ---------------------------------------------------------------------------
def test_sidereal_whole_sign_cusps_are_sign_boundaries(engines):
    c = chart.assemble(MOMENT, house_system="WholeSign", zodiac="sidereal", bodies=["Sun"])
    assert all(cusp % 30.0 == 0.0 for cusp in c["cusps"])
    assert 0.0 <= c["angles"]["asc"] - c["cusps"][0] < 30.0
    assert c["bodies"]["Sun"]["lon"] + c["ayanamsa"]["value"] == pytest.approx(50.0, abs=1e-6)


@requires_swe
def test_sidereal_longitude_matches_swisseph():
    import swisseph as swe
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    flags = swe.FLG_MOSEPH
    for jd in range(2430000, 2465000, 1700):
        trop = swe.calc_ut(jd, swe.SUN, flags)[0][0]
        sid = swe.calc_ut(jd, swe.SUN, flags | swe.FLG_SIDEREAL)[0][0]
        assert abs(vedic.to_sidereal(trop, jd) - sid) * 3600.0 < 0.5


# --- vargas -----------------------------------------------------------------------------
def test_varga_chart_carries_no_d1_houses_or_aspects(engines):
    d1 = chart.assemble(MOMENT, zodiac="sidereal", bodies=["Sun", "Moon", "Venus", "Saturn"])
    d9 = varga.varga_chart(d1, 9)
    assert d9["cusps"][0] == varga.varga_sign(d1["angles"]["asc"], 9) * 30.0
    assert d9["house_system"] == "WholeSign"
    assert d9["angles"]["mc"] == varga.varga_longitude(d1["angles"]["mc"], 9)
    assert d1["aspects"] and d9["aspects"] == []
    same = varga.varga_chart(d1, 1)                         # D-1 is the birth chart itself
    assert same["cusps"] == d1["cusps"] and same["aspects"] == d1["aspects"]


# --- aspects ----------------------------------------------------------------------------
def test_cross_aspects_accepts_points_without_speed():
    a = {"bodies": {"Ascendant": {"lon": 10.0, "speed": None}}}
    b = {"bodies": {"Sun": {"lon": 11.0, "speed": 1.0}}}
    assert cross_aspects(a, b)[0]["applying"] is None


# --- early dates ------------------------------------------------------------------------
@requires_tzdata
@pytest.mark.parametrize("ymd", [(-43, 3, 15), (0, 2, 29), (1, 1, 1), (1500, 2, 29)])
def test_early_dates_use_birthplace_local_mean_time(ymd):
    r = resolve(date=ymd, time=(12, 0), lat=41.9, lon=12.5, tz="Europe/Rome")
    assert r.offset_hours == pytest.approx(12.5 / 15.0)
    assert r.jd_ut == pytest.approx(tp.julian_day(*ymd, 12) - 12.5 / 360.0)
    assert any("local mean time" in w for w in r.warnings)


@requires_tzdata
def test_local_mean_time_ends_when_the_zone_adopts_standard_time():
    kw = dict(time=(12, 0), lat=39.0, lon=-99.0, tz="America/Chicago")
    assert resolve(date=(1883, 11, 17), **kw).offset_hours == pytest.approx(-6.6)
    assert resolve(date=(1883, 11, 19), **kw).offset_hours == -6.0


@requires_tzdata
def test_local_mean_time_keeps_the_old_calendar_date_side():
    # Manila kept the American date until the end of 1844: about -15:56, not +8:04
    r = resolve(date=(1840, 1, 1), time=(12, 0), lat=14.6, lon=121.0, tz="Asia/Manila")
    assert r.offset_hours == pytest.approx(121.0 / 15.0 - 24.0)


@requires_tzdata
def test_julian_calendar_dates_use_the_gregorian_day_for_zone_rules():
    kw = dict(time=(12, 0), lat=40.7, lon=-74.0, tz="America/New_York")
    old = resolve(date=(1990, 4, 1), calendar="julian", **kw)      # = 14 April Gregorian
    new = resolve(date=(1990, 4, 14), **kw)
    assert (old.jd_ut, old.offset_hours, old.utc_iso) == (new.jd_ut, new.offset_hours, new.utc_iso)


@pytest.mark.parametrize("ymd,hms", [((1900, 2, 29), (12, 0)), ((2000, 13, 1), (12, 0)),
                                     ((2000, 4, 31), (12, 0)), ((2000, 1, 1), (24, 0))])
def test_impossible_dates_are_rejected(ymd, hms):
    with pytest.raises(ValueError):
        resolve(date=ymd, time=hms, lat=0.0, lon=0.0, tz=0.0)


# --- bundled time rules -----------------------------------------------------------------
WEST_KANSAS = dict(lat=39.0, lon=-101.0, tz="America/Chicago")    # Mountain on the map


@requires_tzdata
@pytest.mark.parametrize("ymd,offset,dst", [
    ((1918, 7, 1), -6.0, 1.0), ((1919, 7, 1), -6.0, 1.0),         # national daylight time
    ((1918, 12, 1), -7.0, 0.0), ((1919, 10, 27), -7.0, 0.0), ((1925, 7, 1), -7.0, 0.0)])
def test_map_rules_apply_with_national_daylight_time_and_a_warning(ymd, offset, dst):
    r = resolve(date=ymd, time=(12, 0), **WEST_KANSAS)
    assert (r.offset_hours, r.dst_hours) == (offset, dst)
    assert r.atlas_rule.startswith("KS on Mountain")
    assert any("map dated 1935-03-20" in w for w in r.warnings)


@requires_tzdata
def test_map_rule_in_the_map_year_has_no_date_warning():
    r = resolve(date=(1935, 7, 1), time=(12, 0), **WEST_KANSAS)
    assert r.offset_hours == -7.0 and not any("map dated" in w for w in r.warnings)


@requires_tzdata
def test_bundled_rules_are_the_default_and_can_be_replaced():
    kw = dict(date=(1925, 1, 1), time=(12, 0), **WEST_KANSAS)
    r = resolve(**kw)
    assert r.offset_hours == -7.0
    assert any("atlas rule applied" in w and "atlas=[]" in w for w in r.warnings)
    plain = resolve(**kw, atlas=[])
    assert plain.offset_hours == -6.0 and plain.atlas_rule is None
    own = tzatlas.AtlasRule(name="own", start=date(1920, 1, 1), end=date(1930, 1, 1),
                            action="offset", offset_hours=-6.5, bbox=(38, -102, 40, -100),
                            source="fixture")
    assert resolve(**kw, atlas=[own, *tzatlas.bundled_rules()]).atlas_rule == "own"
    assert resolve(**(kw | {"tz": -6.0})).atlas_rule is None         # a fixed offset wins
    assert resolve(**(kw | {"date": (1975, 1, 1)})).atlas_rule is None


@requires_tzdata
@pytest.mark.parametrize("dst,offset", [(None, -6.0), (False, -7.0), (True, -6.0)])
def test_rule_label_matches_the_offset(dst, offset):
    r = resolve(date=(1918, 7, 1), time=(12, 0), dst=dst, **WEST_KANSAS)
    assert (r.offset_hours, r.tz) == (offset, f"UTC{offset:+g}")
    r = resolve(date=(1925, 7, 1), time=(12, 0), dst=True, **WEST_KANSAS)
    assert (r.offset_hours, r.tz) == (-6.0, "UTC-6")


# --- zodiac names -----------------------------------------------------------------------
@pytest.mark.parametrize("name", ["siderial", "Sidereal", "", None])
def test_unknown_zodiac_is_rejected(engines, name):
    with pytest.raises(ValueError, match="unknown zodiac"):
        chart.assemble(MOMENT, zodiac=name)


# --- polar latitudes --------------------------------------------------------------------
@pytest.mark.parametrize("system", ["Placidus", "Koch"])
@pytest.mark.parametrize("sign", [1, -1])
def test_placidus_and_koch_stop_at_the_polar_circle(system, sign):
    houses.compute(100.0, 23.44, sign * 66.55, system)
    with pytest.raises(ValueError, match="polar"):
        houses.compute(100.0, 23.44, sign * 66.57, system)


@requires_swe
@pytest.mark.parametrize("system,code", [("Regiomontanus", b"R"), ("Campanus", b"C")])
@pytest.mark.parametrize("lat", [-80.0, -69.0, 60.0, 69.0, 80.0])
def test_midheaven_differs_from_swisseph_only_when_below_the_horizon(system, code, lat):
    import swisseph as swe
    seen = set()
    for armc in range(3, 360, 6):
        cusps, ascmc = swe.houses_armc(armc, lat, 23.44, code)
        h = houses.compute(armc, 23.44, lat, system)
        same = all(abs((a - b + 180) % 360 - 180) < 1e-6 for a, b in zip(h.cusps, cusps, strict=True))
        assert same != h.mc_below_horizon
        assert (abs((h.mc - ascmc[1] + 180) % 360 - 180) < 1e-6) == same
        seen.add(same)
    assert seen == ({True} if lat == 60.0 else {True, False})


def test_polar_chart_warns_when_the_midheaven_is_below_the_horizon(engines):
    moments = [tp.ResolvedMoment(**(vars(MOMENT) | {"lat": 70.0, "lon": float(lon)}))
               for lon in range(-180, 180, 30)]
    below = [houses.houses_from_jd(JD, 70.0, m.lon, "Campanus").mc_below_horizon for m in moments]
    charts = [chart.assemble(m, house_system="Campanus", bodies=["Sun"]) for m in moments]
    assert [any("below the horizon" in w for w in c["warnings"]) for c in charts] == below
    assert True in below and False in below
    koch = chart.assemble(moments[0], house_system="Koch", bodies=["Sun"])
    assert koch["cusps"] is None and any("Koch is undefined" in w for w in koch["warnings"])
