"""The HTTP service, over a real socket with fake engines (no ephemeris, no network)."""
import json
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest

from openephem import assemble, resolve, service

BODY = {"date": [1990, 5, 15], "time": [14, 30], "lat": 40.7, "lon": -74.0, "tz": -4.0}


@pytest.fixture
def server(monkeypatch):
    opened = []

    class _Planets:
        def __init__(self, path):
            opened.append(path)

        def ecliptic_longitude(self, jd, name):
            return np.float64((len(name) * 40.0 + (jd - 2448000.0)) % 360.0)

    class _Asteroids:
        def __init__(self, path, kernel_dir):
            opened.append(kernel_dir)

        def ecliptic_longitude(self, jd, name):
            return np.float64(15.0)

    monkeypatch.setattr("openephem.planets_skyfield.SkyfieldPlanetEngine", _Planets)
    monkeypatch.setattr("openephem.asteroids_skyfield.SkyfieldAsteroidEngine", _Asteroids)
    srv = service.create_server(port=0, ephemeris_path="server.bsp", kernel_dir="server-kernels")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", opened
    srv.shutdown()
    srv.server_close()


def _post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_chart_is_served_from_numpy_engines(server):
    url, opened = server
    status, chart = _post(url + "/chart", BODY)
    assert status == 200
    assert any(isinstance(a["applying"], bool) for a in chart["aspects"])
    assert opened == ["server.bsp", "server-kernels"]


@pytest.mark.parametrize("key,value", [("ephemeris_path", "http://127.0.0.1:9/x.bsp"),
                                       ("de440", "http://127.0.0.1:9/x.bsp"),
                                       ("kernel_dir", "../elsewhere")])
def test_request_cannot_choose_ephemeris_files(server, key, value):
    url, opened = server
    status, reply = _post(url + "/chart", BODY | {key: value})
    assert status == 400 and key in reply["error"]
    assert opened == []                 # refused before any engine was opened


def test_old_name_of_the_ephemeris_option_still_works(server):
    _, opened = server
    with pytest.warns(DeprecationWarning, match="ephemeris_path"):
        service.build_chart(BODY, de440="old.bsp", kernel_dir="k")
    assert opened == ["old.bsp", "k"]
    moment = resolve(date=(1990, 5, 15), time=(14, 30), lat=40.7, lon=-74.0, tz=-4.0)
    with pytest.warns(DeprecationWarning, match="ephemeris_path") as caught:
        assemble(moment, de440="old.bsp")
    assert opened[2] == "old.bsp" and caught[0].filename == __file__
    with pytest.warns(DeprecationWarning, match="ephemeris_path"):
        srv = service.create_server(port=0, de440="old.bsp")
    srv.server_close()
    assert srv.RequestHandlerClass.ephemeris_path == "old.bsp"
    with pytest.raises(TypeError, match="not both"):
        assemble(moment, ephemeris_path="new.bsp", de440="old.bsp")


def test_old_name_of_the_asteroid_engine_option_still_works():
    from openephem._compat import ephemeris_path_from
    with pytest.warns(DeprecationWarning, match="planets_ephemeris= is now ephemeris_path="):
        assert ephemeris_path_from("de440.bsp", "old.bsp", "planets_ephemeris") == "old.bsp"
    assert ephemeris_path_from("new.bsp", None, "planets_ephemeris") == "new.bsp"


@pytest.mark.parametrize("path,extra", [("/chart.svg", {}), ("/chart", {"svg": True})])
def test_value_the_renderer_rejects_is_a_400(server, monkeypatch, path, extra):
    def reject(chart, theme, title):
        raise ValueError(f"unknown theme {theme!r}")

    monkeypatch.setattr(service, "_render_svg", reject)
    status, reply = _post(server[0] + path, BODY | extra | {"theme": "drak"})
    assert status == 400 and "drak" in reply["error"]


def test_title_that_cannot_be_encoded_is_a_400(server, monkeypatch):
    monkeypatch.setattr(service, "_render_svg", lambda chart, theme, title: f"<svg>{title}</svg>")
    status, reply = _post(server[0] + "/chart.svg", BODY | {"title": "half an emoji \ud83d"})
    assert status == 400 and "surrogate" in reply["error"]


def test_approximate_and_unknown_times(server):
    url = server[0] + "/chart"
    untimed = {k: v for k, v in BODY.items() if k != "time"}
    _, c = _post(url, untimed | {"time_range": [[16, 0], [17, 0]]})
    assert c["birth_time"]["time"] == [16, 30, 0] and c["angles"]
    _, c = _post(url, untimed | {"time": "unknown", "unknown_time": [6, 0]})
    assert c["birth_time"] == {"accuracy": "unknown", "time": [6, 0, 0]} and c["warnings"] == []
    status, reply = _post(url, untimed | {"time": "teatime"})
    assert status == 400 and "teatime" in reply["error"]
