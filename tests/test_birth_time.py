"""Exact, approximate and unknown birth times, and the asteroid install messages."""
import json

import pytest

from openephem import assemble, asteroids_skyfield, fetch_kernels, resolve, varga
from openephem import houses as H

AT = dict(date=(1990, 5, 15), lat=40.7, lon=-74.0, tz=-4.0)
FOUR_TO_FIVE = ((16, 0), (17, 0))


@pytest.fixture(autouse=True)
def engines(monkeypatch):
    class _Engine:
        def __init__(self, *a):
            pass

        def ecliptic_longitude(self, jd, name):
            return (len(name) * 40.0 + jd - 2448000.0) % 360.0

    monkeypatch.setattr("openephem.planets_skyfield.SkyfieldPlanetEngine", _Engine)
    monkeypatch.setattr("openephem.asteroids_skyfield.SkyfieldAsteroidEngine", _Engine)


def test_range_is_cast_for_its_middle_and_keeps_houses():
    c = assemble(resolve(**AT, time_range=FOUR_TO_FIVE))
    exact = assemble(resolve(**AT, time=(16, 30)))
    assert c["angles"] == exact["angles"] and c["cusps"] == exact["cusps"]
    assert c["birth_time"]["accuracy"] == "approximate" and c["birth_time"]["time"] == [16, 30, 0]
    assert c["warnings"] == [] and "between 16:00 and 17:00" in c["notes"][0]
    assert exact["birth_time"] == {"accuracy": "exact", "time": [16, 30, 0]}
    assert exact["notes"] == []
    assert json.loads(json.dumps(c)) == c


@pytest.mark.parametrize("zodiac", ["tropical", "sidereal"])
def test_range_reports_the_angles_at_both_ends(zodiac):
    c = assemble(resolve(**AT, time_range=FOUR_TO_FIVE), zodiac=zodiac)
    for end, t in zip(c["birth_time"]["range"], FOUR_TO_FIVE, strict=True):
        at_end = assemble(resolve(**AT, time=t), zodiac=zodiac)
        assert end["jd_ut"] == at_end["jd_ut"]
        assert end["asc"] == pytest.approx(at_end["angles"]["asc"], abs=1e-9)
        assert end["mc"] == pytest.approx(at_end["angles"]["mc"], abs=1e-9)


def test_varga_remaps_the_range():
    d1 = assemble(resolve(**AT, time_range=FOUR_TO_FIVE), zodiac="sidereal")
    d9 = varga.varga_chart(d1, 9)
    for a, b in zip(d1["birth_time"]["range"], d9["birth_time"]["range"], strict=True):
        assert b["asc"] == varga.varga_longitude(a["asc"], 9)


def test_a_time_can_be_chosen_within_the_range():
    assert resolve(**AT, time=(16, 10), time_range=FOUR_TO_FIVE).local_time == (16, 10, 0)
    with pytest.raises(ValueError, match="within"):
        resolve(**AT, time=(18, 0), time_range=FOUR_TO_FIVE)


@pytest.mark.parametrize("bad", [((17, 0), (16, 0)), ((16, 0), (16, 0)), ((16, 0),),
                                 ((16, 0), (25, 0)), "16-17"])
def test_bad_ranges_are_rejected(bad):
    with pytest.raises(ValueError):
        resolve(**AT, time_range=bad)


def test_unknown_time_is_noon_by_default_and_never_a_warning():
    r = resolve(**AT, time="unknown")
    assert r.jd_ut == resolve(**AT).jd_ut == resolve(**AT, time=(12, 0)).jd_ut
    c = assemble(r, bodies=["Sun", "Moon", "Ascendant", "PartOfFortune"], profection_age=30,
                 firdaria_as_of=(2020, 1, 1), releasing_as_of=(2020, 1, 1),
                 decennials_as_of=(2020, 1, 1), vimshottari_as_of=(2020, 1, 1))
    assert c["angles"] is None and c["warnings"] == [] and len(c["notes"]) == 9
    assert c["birth_time"] == {"accuracy": "unknown", "time": [12, 0, 0]}


def test_unknown_time_can_be_cast_for_another_hour():
    r = resolve(**AT, time="Unknown", unknown_time=(6, 0))
    assert not r.time_known and r.jd_ut == resolve(**AT, time=(6, 0)).jd_ut


def test_other_words_are_not_a_time():
    with pytest.raises(ValueError, match="unknown"):
        resolve(**AT, time="teatime")


def test_a_real_problem_is_still_a_warning_when_the_time_is_unknown():
    c = assemble(resolve(**AT), bodies=["Sun", "Nonexistent"])
    assert len(c["warnings"]) == 1 and "unknown body" in c["warnings"][0]


def test_houses_agree_with_the_range_helper():
    r = resolve(**AT, time_range=FOUR_TO_FIVE)
    c = assemble(r)
    asc = H.houses_from_jd(r.time_range[0]["jd_ut"], r.lat, r.lon, "Placidus").asc
    assert c["birth_time"]["range"][0]["asc"] == pytest.approx(asc)


# --- asteroid data ----------------------------------------------------------------------
def test_fetch_defaults_stay_inside_what_horizons_accepts():
    args = fetch_kernels.parse_args([])
    assert args.start >= "1600-01-01" and args.stop <= "2500-01-01"
    assert len(fetch_kernels._import_table()) == len(asteroids_skyfield.ASTEROID_TABLE)


def test_missing_spiceypy_names_the_install_command(monkeypatch):
    def missing(*a):
        raise ModuleNotFoundError("No module named 'spiceypy'", name="spiceypy")

    monkeypatch.setattr("openephem.asteroids_skyfield.SkyfieldAsteroidEngine", missing)
    (warning,) = assemble(resolve(**AT, time=(12, 0)))["warnings"]
    assert warning.startswith("asteroid engine unavailable:")
    assert 'pip install "openephem[asteroids]"' in warning
