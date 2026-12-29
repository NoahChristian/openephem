#!/usr/bin/env python3
"""
service.py — minimal HTTP API for natal charts.  [SHIP]

Zero external deps (stdlib http.server), so it runs anywhere Python does —
including shared/cPanel hosting behind the WordPress/WooCommerce site.

Endpoints
---------
GET  /health            -> {"status":"ok"}
POST /chart             -> JSON body -> chart JSON (+ "svg" if svg=true)
POST /chart.svg         -> JSON body -> image/svg+xml

Request body (JSON):
    {
      "date": [1990,5,15],           # required [Y,M,D]
      "time": [14,30],               # [H,M(,S)]; omit or "unknown" => no houses
      "time_range": [[16,0],[17,0]], # optional: an approximate time, instead of "time"
      "unknown_time": [12,0],        # optional: what an unknown time is cast for
      "place": "New York, NY, USA",  # OR "lat"/"lon"
      "lat": 40.7128, "lon": -74.006,
      "tz": null,                    # optional IANA name / fixed offset; else derived
      "house_system": "Placidus",
      "provider": "nominatim",       # or "google" (+ "api_key")
      "svg": true, "theme": "auto"
    }

The ephemeris file and the asteroid kernel folder are server settings (--ephemeris-path,
--kernel-dir). A request that names either is refused: Skyfield opens the path it
is given and downloads it when it is a URL.

Run:  openephem-serve --port 8080
Security: bind to localhost and put behind the web server / a reverse proxy;
add auth there. This service performs no auth itself.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import chart as chartmod
from . import timeplace as tp
from ._compat import ephemeris_path_from

MAX_BODY = 64 * 1024
# File locations: never taken from a request. de440 is the old name of ephemeris_path.
SERVER_ONLY = ("ephemeris_path", "de440", "kernel_dir")


def _render_svg(chart, theme, title):
    """SVG rendering lives in the ephemvis package (optional). Imported lazily so
    openephem stays a pure calculation core with no rendering dependency."""
    try:
        from ephemvis import render_svg
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("SVG rendering requires the 'ephemvis' package "
                           "(pip install ephemvis)") from exc
    return render_svg(chart, theme=theme, title=title)


def build_chart(req: dict, *, ephemeris_path: str = "de440.bsp",
                kernel_dir: str = "./kernels", de440: str | None = None) -> dict:
    ephemeris_path = ephemeris_path_from(ephemeris_path, de440)
    refused = [k for k in SERVER_ONLY if k in req]
    if refused:
        raise ValueError(f"{', '.join(refused)}: set on the server, not in a request")
    if "date" not in req:
        raise ValueError("'date' [Y,M,D] is required")
    resolved = tp.resolve(
        date=tuple(req["date"]),
        time=req.get("time") or None,
        time_range=req.get("time_range"),
        unknown_time=req.get("unknown_time") or (12, 0),
        place=req.get("place"),
        lat=req.get("lat"), lon=req.get("lon"),
        tz=req.get("tz"),
        calendar=req.get("calendar", "auto"),
        fold=int(req.get("fold", 0)),
        provider=req.get("provider", "nominatim"),
        api_key=req.get("api_key"),
        user_agent=req.get("user_agent", "elpis-astrology"),
    )
    return chartmod.assemble(
        resolved,
        house_system=req.get("house_system", "Placidus"),
        ephemeris_path=ephemeris_path,
        kernel_dir=kernel_dir,
        include_minor_aspects=bool(req.get("include_minor_aspects", False)),
        zodiac=req.get("zodiac", "tropical"),
        ayanamsa=req.get("ayanamsa", "lahiri"),
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "ElpisChart/1.0"
    ephemeris_path = "de440.bsp"    # overridden per server by create_server()
    kernel_dir = "./kernels"

    def _send(self, code, payload, ctype="application/json"):
        body = payload if isinstance(payload, (bytes, bytearray)) else \
            json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")  # tighten in prod
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _read_json(self):
        n = int(self.headers.get("Content-Length", 0))
        if n <= 0 or n > MAX_BODY:
            raise ValueError("empty or oversized request body")
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_GET(self):
        if self.path.rstrip("/") == "/health":
            return self._send(200, {"status": "ok"})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")
        try:
            req = self._read_json()
        except Exception as exc:  # noqa: BLE001
            return self._send(400, {"error": f"bad request: {exc}"})
        try:
            chart = build_chart(req, ephemeris_path=self.ephemeris_path,
                                kernel_dir=self.kernel_dir)
        except Exception as exc:  # noqa: BLE001
            return self._send(400, {"error": str(exc)})

        if path == "/chart.svg":
            try:
                svg = _render_svg(chart, req.get("theme", "auto"), req.get("title"))
                body = svg.encode("utf-8")
            except ValueError as exc:       # an unknown theme, or a title UTF-8 cannot encode
                return self._send(400, {"error": str(exc)})
            except RuntimeError as exc:
                return self._send(501, {"error": str(exc)})
            return self._send(200, body, ctype="image/svg+xml")
        if path == "/chart":
            out = dict(chart)
            if req.get("svg", False):   # rendering is optional; requires ephemvis
                try:
                    out["svg"] = _render_svg(chart, req.get("theme", "auto"), req.get("title"))
                except ValueError as exc:
                    return self._send(400, {"error": str(exc)})
                except RuntimeError as exc:
                    out["svg_error"] = str(exc)
            return self._send(200, out)
        return self._send(404, {"error": "not found"})

    def log_message(self, *a):  # quiet by default
        pass


def create_server(host="127.0.0.1", port=8080, *, ephemeris_path="de440.bsp",
                  kernel_dir="./kernels", de440=None):
    ephemeris_path = ephemeris_path_from(ephemeris_path, de440)
    handler = type("Handler", (Handler,),
                   {"ephemeris_path": ephemeris_path, "kernel_dir": kernel_dir})
    return ThreadingHTTPServer((host, port), handler)


def main():
    ap = argparse.ArgumentParser(description="Natal chart HTTP API (stdlib).")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--ephemeris-path", "--de440", default="de440.bsp",
                    help="planetary ephemeris (.bsp) to use; --de440 is the old name")
    ap.add_argument("--kernel-dir", default="./kernels", help="folder of asteroid kernels")
    args = ap.parse_args()
    srv = create_server(args.host, args.port, ephemeris_path=args.ephemeris_path,
                        kernel_dir=args.kernel_dir)
    print(f"chart API on http://{args.host}:{args.port}  (POST /chart, /chart.svg; GET /health)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
