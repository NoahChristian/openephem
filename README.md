# openephem

[![CI](https://github.com/NoahChristian/openephem/actions/workflows/ci.yml/badge.svg)](https://github.com/NoahChristian/openephem/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/openephem.svg)](https://pypi.org/project/openephem/)
[![Python](https://img.shields.io/pypi/pyversions/openephem.svg)](https://pypi.org/project/openephem/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/NoahChristian/openephem/blob/main/LICENSE)

**A permissive, Swiss-Ephemeris-validated ephemeris & chart engine.**
MIT-licensed, no AGPL — validated to arcseconds against Swiss Ephemeris across
**1500 BC – 2500 AD**.

Most "open" astrology libraries wrap `pyswisseph`, which is **AGPL**: use it in a
network service and you must publish your whole app's source (or buy a commercial
license). `openephem` is built entirely on **permissive / public-domain** sources
(Skyfield MIT, JPL/NASA public domain, ESA Hipparcos, IANA tzdata, OSM), so you
can ship it in a closed-source product with no copyleft obligation — and it's
checked against swisseph so you don't sacrifice accuracy for freedom.

## Install

```bash
pip install "openephem[full]"    # everything below
pip install openephem            # core: planets + chart math
```
| Extra | Adds |
|---|---|
| `openephem[geo]` | place name → lat/lon → time zone; also the time zone database, which Windows lacks |
| `openephem[asteroids]` | Chiron, Ceres, Pallas, Juno, Vesta and more |
| `openephem[full]` | both of those, plus fixed stars (which need pandas) |

openephem itself is pure Python.

Ephemeris **data** is not shipped. Skyfield downloads JPL DE440 (~114 MB, years 1550–2650)
and the Hipparcos star catalog into the working directory on first use. For dates outside that
range, download DE441 (3.3 GB, link under **Development & validation**) and pass
`assemble(..., ephemeris_path="de441.bsp")`. Asteroid positions need one extra step, once:

```bash
openephem-fetch-kernels     # from JPL Horizons into ./kernels: 1600-2500, about 180 MB
```
`--only Chiron Ceres` fetches a subset. `assemble()` looks in `./kernels`; pass `kernel_dir=`
if you put them elsewhere.

## Quick start

```bash
pip install "openephem[full]" ephemvis
```
```python
from openephem import resolve, assemble
from ephemvis import render_svg      # separate package

moment = resolve(date=(1990, 5, 15), time=(14, 30), place="New York, NY")
chart  = assemble(moment, house_system="Placidus")     # tropical
svg    = render_svg(chart, title="Natal chart")

vedic  = assemble(moment, zodiac="sidereal", ayanamsa="lahiri")  # nakshatras + rashis
```
Missing data does not stop a chart: without asteroid files you get everything else, and without
the planetary ephemeris you still get houses and angles. `chart["warnings"]` says what is missing.

### Approximate and unknown birth times

```python
resolve(..., time_range=((16, 0), (17, 0)))    # "between 4 and 5": cast for 16:30
resolve(..., time=(16, 10), time_range=((16, 0), (17, 0)))    # your pick within the range
resolve(..., time="unknown")                   # cast for noon, no houses or angles
resolve(..., time="unknown", unknown_time=(6, 0))             # or for another time
```
An approximate time gives a full chart, and `chart["birth_time"]["range"]` holds the Ascendant
and MC at both ends, to help decide the time. These cases are recorded in `chart["notes"]`, not
in `chart["warnings"]`, which is kept for things that may be wrong or missing.

### Polar latitudes

Placidus and Koch are undefined inside the polar circles, so the chart comes back without houses
or angles and with a warning. The other systems work. For Regiomontanus and Campanus, Swiss
Ephemeris turns the MC and some cusps by 180° when the MC is below the horizon; openephem keeps
the same MC for every house system, and warns on those charts.

### Planets over a range of dates

```python
from openephem.transits import transit_arcs, year, month, week, contacts, house_entries

t = transit_arcs(*year(2027), tz="America/New_York")  # or month(2027, 3), week(date(2027, 3, 10))
t["bodies"]["Mars"]["stations"]                    # turns retrograde Jan 10, direct Apr 1
t["eclipses"]                                      # five in 2027

contacts(t, chart)                                 # conjunctions and oppositions to a birth chart
contacts(t, chart, aspects=["square", "trine"])    # or any other aspects
house_entries(t, chart)                            # when each planet enters each house
```

All ten planets are included; pass `bodies=["Mars", "Saturn"]` for some of them. The result is a
plain dict, described in `schema.py`, and is tropical only.

## What it computes

| | |
|---|---|
| **Bodies** | Sun–Pluto, Moon, mean/true Node, mean/osculating Lilith, **11 asteroids and minor planets** (Chiron, Ceres, Pallas, Juno, Vesta, Astraea, Hygeia, Eros, Eris, Sedna, 1181 Lilith), 32 named fixed stars, 11 hypothetical bodies (the eight Uranian planets, Transpluto, Vulcan, White Moon), Part of Fortune |
| **Houses** | Placidus, Koch, Regiomontanus, Campanus, Whole Sign, Equal, Porphyry, + Asc/MC/Vertex/East Point/co-ascendant |
| **Aspects** | majors + optional minors, configurable orbs, applying/separating |
| **Profections** | annual/monthly/daily profected place + sign + domicile ruler (Lord of the Year/Month/Day) — pure data, no interpretation |
| **Firdaria** | Persian firdaria time-lords (sect-based order), major + sub periods with a dated timeline and the active lord(s) — pure data |
| **Zodiacal Releasing** | Valens releasing from any of the seven Hermetic Lots (Fortune default), L1–L4 periods with Loosing-of-the-Bond and peak (angular-from-Fortune) flags — pure data |
| **Decennials** | Valens decennial time-lords — seven 10y-9m general periods (Chaldean order from a start planet, default the Lot of Fortune's ruler), each sub-divided into planetary minor-year sub-periods — pure data |
| **Vimśottarī daśā** | Vedic Moon-nakṣatra time-lords — balance at birth + nested Mahā/Antar/Pratyantar (and deeper) periods with dated timelines and the active lords — pure data |
| **Vārga charts** | divisional (aṃśa) charts re-mapping each body's sidereal longitude to its divisional sign (D-9 navāṃśa, etc.) for 16 divisions, over an extensible rule registry — pure data |
| **Dates** | stations, retrograde stretches, sign changes, house entries and contacts to a birth chart (`openephem.transits`), eclipses (`openephem.eclipses`) |
| **Comparisons** | aspects between two charts (`cross_aspects`), solar/lunar/planetary returns (`openephem.returns`), midpoint helpers for Davison and composite charts (`openephem.derived`) |
| **Zodiacs** | tropical **and** Vedic sidereal (Lahiri, Fagan-Bradley, Krishnamurti, Raman) + nakshatras/padas/rashis |
| **Time & place** | timezone/DST/historical/LMT (IANA tzdata), pre-1970 principal-city warnings, `dst=` override, bundled historical `tzatlas` rules for parts of the US (applied by default with a warning; `atlas=[]` turns them off), Julian↔Gregorian calendar, offline coord→timezone, place geocoding |
| **Output** | JSON-serializable chart dict, zero-dep **HTTP API**; SVG charts through the separate [ephemvis](https://pypi.org/project/ephemvis/) package |

## Validation — parity vs swisseph: **PASS (1500 BC – 2500 AD)**

**12169 instants over ~4000 years**, Skyfield candidate vs swisseph authority with
ΔT aligned so the test isolates the ephemeris. Candidate ephemeris: JPL **DE441**
(covers −13200…+17191), so a single kernel spans the whole range. Across the full
span the median error is **~0.15"** and the 95th percentile **~2"**; the table
below is the *worst case* per group over the full 4000 years:

| Group | max err | Group | max err |
|-------|---------|-------|---------|
| Sun + Jupiter–Pluto | **< 3.5"** | Mean / True Node | 8.5" / 38.6" |
| Mercury / Venus / Mars | < 14" | Mean / Oscu Lilith | 51" / 4" |
| Moon | < 80" *(note)* | 32 fixed stars | < 52" *(Castor)* |
| Chiron + Ceres/Pallas/Juno/Vesta | < 11" *(kernel range only, note)* | Houses (all 7) | **< 21"** |

Zero real sign-flips. **Within 1900–2100 the whole set agrees to milliarcsec–
tenths** (Sun max 0.002", Moon 0.003", houses < 3.5", Castor 1.5" — the tight
`--profile modern` gate); the table is the *worst case over 4000 years*, dominated
by physical / documented antiquity effects (all astrologically negligible — 80" is
0.022° — none a code error), which grow with the baseline and so are larger than
the year-0 figures:

* **ΔT** diverges past ~2100 (extrapolation) and is ~3 h by year 0 (larger before)
  — a real timekeeping uncertainty, aligned out in the parity test; production uses
  Skyfield's ΔT (agrees with swisseph 1900–2100).
* **Moon / inner planets** in deep antiquity — DE431 (swisseph) vs DE441
  (candidate) ephemeris-vintage divergence, ~2–3× the year-0 size over a 3500-yr
  baseline.
* **Asteroids** — validated over their JPL-Horizons kernel range (Horizons serves
  1600–2500 only), JPL vs swisseph *different orbit solutions* drifting
  ≤ 11" (0.003°) over centuries.
* **Fixed stars** — high-proper-motion multiples (Castor, Altair) as swisseph's
  vs Hipparcos's proper motions accumulate ~linearly over the 3500-yr baseline
  (Castor 29"→52", Altair 16"→46").

The extended range uses the widened-but-documented `--profile ancient` tolerances
(the tight defaults still gate the modern 0–2500 run). Pre-1 AD sidereal time uses
a dedicated long-term correction branch in `houses.py` — the modern polynomial
diverges if extrapolated past year 0.

How the tricky quantities match swisseph (all coefficients fit **offline** vs
swisseph — the numbers are astronomical facts, not copyrightable):
osculating Node/Lilith from Skyfield's of-date ecliptic; mean Node/Lilith =
Meeus mean elements + nutation-in-longitude (+ the `2·(perigee−node)` term for
Lilith); houses use apparent sidereal time (with a long-term precession
correction) + true obliquity; asteroids read Horizons SPK **type 21** (which
jplephem can't) via `spiceypy`, then Skyfield does the of-date conversion.

Reproduce it yourself — see **Development & validation** below.

## Chart API + SVG

```bash
openephem-serve --port 8080          # zero-dependency stdlib HTTP service
```
`POST /chart` → chart JSON (`"svg": true` embeds the SVG); `POST /chart.svg` → image;
`GET /health`. Body:
```json
{"date":[1990,5,15],"time":[14,30],"place":"New York, NY","house_system":"Placidus",
 "zodiac":"tropical"}
```
`"time"` may be `"unknown"`; `"time_range": [[16,0],[17,0]]` gives an approximate time.
SVG output needs `ephemvis` installed. The ephemeris file and asteroid kernel folder
are server settings (`--ephemeris-path`, `--kernel-dir`); a request that names either is refused.
Run it behind your web server and add auth there — the service does none itself.

## Layout

```
src/openephem/        # the installable, MIT, swisseph-free package
  planets_skyfield  asteroids_skyfield  fixed_stars  hypothetical   # position engines
  bodies                                              # registry of everything selectable
  houses  aspects  vedic  varga                       # chart math (pure stdlib)
  profections  firdaria  zodiacal_releasing  decennials  vimshottari   # time-lords
  transits  eclipses                                  # what happens over a range of dates
  returns  derived                                    # charts made from other charts
  timeplace  tzatlas                                  # birth time, place, time zone history
  chart  schema  service  fetch_kernels               # pipeline + output
validation/           # dev tools — NOT installed; import pyswisseph (AGPL)
  generate_oracle.py  run_parity.py
tools/                # maintenance scripts — not installed
```

## Development & validation

The validation harness compares the permissive engines against swisseph. It is
**not** part of the shipped package; running it is your own choice and needs
`pyswisseph` (AGPL) installed separately:

```bash
pip install -e ".[full]" pyswisseph        # editable install + swisseph, locally
openephem-fetch-kernels --out ./kernels    # asteroid SPK kernels (Horizons)

# Modern range (0–2500), tight default tolerances. Run by hand; CI does not run it.
# Needs DE441 (DE440 only covers 1550–2650):
python validation/generate_oracle.py --ephe-path ./ephe --fixed-stars \
    --start 0 --end 2500 --step-days 120 --out ./fixtures
python validation/run_parity.py --fixtures ./fixtures --ephemeris-path de441.bsp --kernel-dir ./kernels

# Repeat for a southern birthplace (add --lat/--lon; the default is London):
python validation/generate_oracle.py --ephe-path ./ephe --lat -33.87 --lon 151.21 \
    --start 0 --end 2500 --step-days 120 --out ./fixtures_sydney
python validation/run_parity.py --fixtures ./fixtures_sydney --ephemeris-path de441.bsp --kernel-dir ./kernels

# Extended range (1500 BC – 2500 AD): needs the full JPL DE441 kernel and the
# swisseph BC ".se1" files (…m06/m12/m18); use the widened, documented tolerances:
#   curl -O https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de441.bsp   # 3.3 GB, covers −13200…+17191
python validation/generate_oracle.py --ephe-path ./ephe --fixed-stars \
    --start -1499 --end 2499 --step-days 120 --out ./fixtures_1500bc
python validation/run_parity.py --fixtures ./fixtures_1500bc --ephemeris-path de441.bsp \
    --kernel-dir ./kernels --profile ancient
```
Swiss Ephemeris `.se1` data (AD blocks `_00…_24` **and** the BC "minus" blocks
`…m06/m12/m18` for the ancient range) and `sefstars.txt` are **not** included —
download them from the swisseph distribution. Asteroids are validated over their
Horizons-kernel range only, and the 3.3 GB DE441 exceeds CSPICE's 2 GB file limit, so
the commands above skip them: use the smaller `de440s.bsp` for an asteroid pass. No
AGPL code or data is redistributed in this repo.

## Tests

```bash
pip install -e ".[test]" && pytest
```
A fast, **offline, data-free** suite (houses, aspects, vedic, timeplace,
chart — no network, no ephemeris files). Exactness tests that compare the house
systems against `swe_houses` run automatically **when `pyswisseph` is installed**
and skip otherwise, so the MIT test run needs no AGPL dependency. CI (GitHub
Actions) runs it on Python 3.10–3.13 on Linux and 3.12 on Windows, and proves the wheel
builds and installs. A separate CI job runs `tests/test_real_ephemeris.py` against
JPL's DE440s; to run it locally, set `OPENEPHEM_TEST_EPHEMERIS` to a `.bsp` path.

## Licensing

MIT (see [`LICENSE`](https://github.com/NoahChristian/openephem/blob/main/LICENSE)). Third-party libraries/data keep their own
licenses (Skyfield MIT, spiceypy/CSPICE, JPL/NASA PD, ESA Hipparcos,
OpenStreetMap ODbL, IANA tzdata PD) — full notices in `references.txt`.
**Swiss Ephemeris (AGPL) is not distributed here**; it is used only by the
optional offline validation tools.

## Out of scope (by design)

* **Interpretation / "reading" layer** — turning a computed chart into meaning is
  editorial content, not computation; it belongs to the consuming application.
* **Site integration** (WordPress, auth, hosting) — this is a self-contained
  engine + service; wiring it into a website is the consumer's job.

## Authors

© 2026 **Elizabeth Huston, Ph.D.** and **Noah Christian, Ph.D.**  
Contact: elpisastrology@gmail.com · elpisastrology.com
