# Changelog

All notable changes to **openephem** are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.9.0] — 2026-12-29

### Changed
- **The planetary ephemeris option is called `ephemeris_path` everywhere.** `assemble()`,
  `service.build_chart()` and `service.create_server()` called it `de440`, and
  `SkyfieldAsteroidEngine` called it `planets_ephemeris`. `openephem-serve` and the validation
  scripts now take `--ephemeris-path`. The old names still work; the old keywords give a
  `DeprecationWarning`. The service refuses a request that sets the file under either name.

## [0.8.1] — 2026-12-29

### Added
- **A warning when time sources contradict each other.** Where a bundled rule applies and tzdata
  gives another offset, the chart's warnings now state both. Where no rule applies but one within
  90 km gives another offset, as in Detroit in 1925, the birthplace is flagged too, because city,
  county and zone lines moved over the years. The offset used is the same as before in both cases.
- `AtlasRule.distance_km()` and `tzatlas.nearby()`.

## [0.8.0] — 2026-12-29

### Added
- **Transit arcs over a range of dates**, in `openephem.transits`. `transit_arcs(start, end)` gives each
  planet's start, end and reach, its stations, retrograde stretches and sign changes. It covers all
  ten planets unless `bodies` names some. `year()`, `month()` and `week()` give the dates.
- `contacts()`: when those planets, stations and eclipses meet the points of a birth chart, by
  conjunction and opposition or any other named aspect. `house_entries()`: when each planet enters
  each house, from the chart's cusps in any house system.
- **Eclipses**, in `openephem.eclipses`: solar (partial, annular, total, hybrid) and lunar
  (penumbral, partial, total). For 1950-2049 all 449 match Swiss Ephemeris, except that the barely
  total lunar eclipse of April 4, 2015 is reported as partial.
- `schema.TransitArcs`, and `schema.validate()` accepts a transit arcs dict.

## [0.7.0] — 2026-12-25

### Added
- **Approximate birth times.** `resolve(time_range=((16, 0), (17, 0)))` casts for the middle of
  the range, or for `time` within it. The chart keeps its houses, and `birth_time["range"]` gives
  the Ascendant and MC at both ends.
- `resolve(time="unknown")`, and `unknown_time=` to cast an unknown time for something other than
  noon. The HTTP service takes `time_range` and `unknown_time` too.
- Charts carry `birth_time` (`accuracy`, `time`, `range`) and `notes`.

### Changed
- **An unknown birth time is no longer a warning.** It, and what it leaves out of the chart, moved
  from `warnings` to `notes`. Code that searched `warnings` for it should read
  `birth_time["accuracy"]`.
- Missing asteroid data: the warnings give the command to run.
- **An unknown `zodiac` raises `ValueError`.** `"siderial"` or `"Sidereal"` used to give a tropical
  chart without a word.
- **Koch is refused inside the polar circles**, like Placidus; it used to return meaningless cusps.
  Both now stop at the circle itself (90° minus the obliquity, about 66.56°), where Placidus used
  to stop at 66°.
- Regiomontanus and Campanus charts whose Midheaven is below the horizon carry a warning, because
  Swiss Ephemeris turns the Midheaven and some cusps by 180° there. The difference is documented.

### Fixed
- **`openephem-fetch-kernels` failed for every asteroid** with its default dates, because JPL
  Horizons refuses spans outside 1600-2500. Those are now the defaults.
- `resolve(dst=False)` or `dst=True` under a bundled time rule left the old offset in the `tz`
  label.
- HTTP service: a `/chart.svg` title holding half of a surrogate pair returns a 400 instead
  of dropping the connection.

## [0.6.0] — 2026-12-25

### Security
- **The HTTP service no longer takes file locations from a request.** `de440` and `kernel_dir`
  in a request body are refused with a 400; set them with `openephem-serve --de440` /
  `--kernel-dir` (or `create_server(de440=, kernel_dir=)`). A URL sent as `de440` used to be
  downloaded to the server's disk.

### Fixed
- **Charts are JSON-serializable.** `aspects[].applying` was a `numpy.bool`, so `json.dumps(chart)`
  failed and `POST /chart` dropped the connection. Every number in a chart is now a plain float.
- **Sect** comes from the Sun's position relative to the Ascendant-Descendant axis, not its house
  number. Whole Sign charts with the Sun in the rising or setting sign could get the wrong sect,
  which changed Fortune, firdaria, releasing and decennials.
- **Vertex** in the southern hemisphere: the sign of the latitude was dropped.
- **Lot of Victory** was reversed; it is Asc + Jupiter - Spirit by day.
- **Lots with a missing planet** are omitted with a warning. The planet was counted as 0 Aries.
- **Sidereal Whole Sign cusps** are sign boundaries, taken from the sidereal Ascendant.
- **Sidereal longitudes** have nutation removed (up to about 17"), matching swisseph.
  `ayanamsa.value` now includes nutation, so it still equals tropical minus sidereal longitude.
  `vedic.ayanamsa()` stays the mean value; `vedic.true_ayanamsa()` is new.
- **`varga_chart()`** no longer keeps D-1 cusps, MC and aspects: angles are re-mapped, cusps are
  whole signs from the divisional Ascendant, and the aspect lists are empty.
- **Early dates.** `resolve()` accepts BC years and Julian 29 February with a named zone. Before a
  zone adopted standard time it uses local mean time at the birthplace, not the zone's city.
  Julian-calendar dates are converted before the zone lookup, and impossible dates are rejected.
- **NBS Circular 406 rules** now include the national daylight time of 1918 and 1919. Summer
  births then were an hour off.
- **The HTTP service returns a 400 when the renderer rejects a request**, such as a misspelled
  theme. The error was not caught, so the connection dropped.
- `cross_aspects()` no longer fails on charts that include points or lots.
- `schema.py`, the README quick start and several docstrings now match the code.

### Changed
- **`resolve()` applies the bundled `tzatlas` rules by default**, with a warning naming the rule and
  its source. They were opt-in. Charts for births from 1915 to 1966 in the covered US areas can
  move by an hour or more. Pass `atlas=[]` for plain tzdata; a fixed-offset `tz` still wins.

### Added
- A warning when a rule traced from a dated map is used for another year.
- A CI job that builds charts from JPL's DE440s, including a southern and a sidereal Whole Sign one.
- `validation/generate_oracle.py --lat/--lon`, so parity can be run for any birthplace.

## [0.5.0] — 2026-10-05

### Added
- **`tzatlas` rule-data layer.** `tzatlas.load_rules()` parses JSON rules into `AtlasRule`s and
  `tzatlas.bundled_rules()` loads the rules shipped under `openephem/data/tzatlas/` — **opt-in**
  (pass to `resolve(atlas=...)`; never applied on their own). A schema test
  (`tests/test_tzatlas_data.py`) and a backzone cross-check (`tools/tzatlas_backzone_check.py`)
  enforce that every bundled rule cites a primary source and is *additive* vs tzdata.
- **First bundled rule: North Dakota on Central Standard Time, 1946–1966** (opt-in). Per the ICC
  standard-time map in NBS Circular 406 and U.S. DOT order FR 2010-24376, most of ND was Central
  (not Mountain) until the 1968 DOT order; ND also observed no summer DST then. The rule returns
  CST (−6) year-round for the state, correcting tzdata on both sides (western ND wrongly Mountain;
  eastern ND wrongly given Chicago's summer DST). The small SW-corner Mountain area is flagged, not
  carved out. Apply with `resolve(atlas=openephem.tzatlas.bundled_rules())`.
- **Bundled ruleset from NBS Circular 406 (1935)** — `data/tzatlas/circular406.json`, 19 opt-in
  rules extracted from the federal standard-time-zone map (the ICC map in NBS Circular 406, issued
  1935-03-20) by georeferencing the scan and tracing its zone boundaries. Each rule is a
  **geofenced zone region** (the traced boundary) giving the standard offset the 1935 map shows,
  correcting tzdata's pre-1970 principal-city errors: Michigan (Lower + Upper Peninsula, minus
  Detroit; Central until it adopted Eastern in 1936), the Kentucky/Tennessee/Georgia/Ohio eastern
  strips, North Dakota, the western-Plains Mountain counties (KS/NE/SD), and the Utah "Ogden"
  Pacific sliver (the historic SP/UP railroad time junction). Windows run to the 1942 wartime DST
  adoption (Michigan capped 1936). All validated additive vs tzdata. The additivity test now
  samples polygon interiors, not just the centroid.

## [0.4.0] — 2026-10-04

### Fixed
- **Pre-1970 times no longer silently inherit a principal city's history.** IANA tzdata
  only guarantees accuracy from 1970; before that, a zone's rules are its principal city's
  (`America/Chicago` = Chicago). Chicago kept daylight time 1946–1966 while much of the
  Midwest did not, so e.g. a central-Kansas location in July 1955 resolved to CDT (UTC−5)
  instead of CST (UTC−6) — a one-hour error. `resolve()` now emits a warning whenever a US zone applies
  DST before the Uniform Time Act took effect (1967-04-30), and a general warning for any
  coordinate-derived zone before 1970.

### Added
- `resolve(dst=...)` — `False` forces standard time (strips any tzdata DST), `True` forces
  daylight time, `None` (default) trusts tzdata.
- `tzatlas` module + `resolve(atlas=[...])` — sourced, region- and date-bounded historical
  overrides (`AtlasRule`: bbox or polygon; action `standard` / `offset` / `zone`) checked
  before tzdata. Rules require a citation; none are bundled yet.
- `ResolvedMoment.dst_hours` and `ResolvedMoment.atlas_rule`.
- `AtlasRule` and the `tzatlas` module are exported at the top level (`from openephem import
  AtlasRule, tzatlas`) alongside `resolve`/`assemble`.

## [0.3.0] — 2026-09-15

### Added
- **Cross-chart (synastry / transit-to-natal) aspects** — `cross_aspects(chart_a, chart_b,
  …)`, a top-level convenience over the existing `aspects.between()` engine. Runs every body
  of one chart dict against every body of the other (no within-chart pairs) and returns a
  JSON-serialisable list matching `assemble()`'s `aspects` shape plus the source-chart labels
  (`chart_a`/`chart_b`), so identical names (Sun vs Sun) stay distinct. The default orb is a
  **flat 5° for every aspect** (synastry convention; per-aspect `orbs=` overrides and a
  `luminary_bonus=` are available), rather than the per-aspect natal table. This is the data
  ephemvis 0.5.0's bi-wheel and synastry-grid renderers draw.

## [0.2.0] — 2026-09-13

### Added
- **Vedic time-lords & divisional charts** (`vimshottari.py`, `varga.py`): the
  **Vimśottarī daśā** as pure computation — keyed to the Moon's sidereal nakṣatra, with the
  balance of the first Mahādaśā at birth and the nested Mahā / Antar / Pratyantar (and
  deeper) periods, each with dated timelines and the active lords for a date. `assemble()`
  gains `vimshottari_as_of=` (plus `vimshottari_horizon=`, `vimshottari_year=`,
  `vimshottari_levels=`) → a `vimshottari` block (schema `Vimshottari` / `MahaDasha` /
  `DashaPeriod`); each daśā lord is enriched with its natal placement. **Vārga** (divisional
  / aṃśa) charts re-map each body's sidereal longitude to its divisional sign —
  `varga_sign()`, `varga_longitude()`, `varga_chart()` over a rule registry (the everyday
  set ships; the classical Ṣoḍaśavarga slots in beside it). No interpretation.
- **Decennials** (`decennials.py`): Vettius Valens' decennial time-lords as pure
  computation — the seven classical planets rule in turn, each general period a fixed
  **10 years 9 months** (their minor years sum to 129 months), sub-divided into seven
  planetary sub-periods of *minor-years-as-months*. Both the succession of the general
  decennials and the order within them follow the **Chaldean order** (Saturn, Jupiter,
  Mars, Sun, Venus, Mercury, Moon), cycling from the starting planet; each decennial's
  sub-distribution begins with its own general ruler. `assemble()` gains `decennials_as_of=`
  and `decennials_start=` (default: the domicile ruler of the sign holding the Lot of
  Fortune) → a `decennials` block (schema `Decennials`/`DecennialPeriod`). Tropical year,
  consistent with the other time-lords. No interpretation.
- **Zodiacal Releasing** (`zodiacal_releasing.py`): Vettius Valens' releasing as pure
  computation — periods released in zodiacal order from a Hermetic Lot, each sign's
  length its ruler's Lesser Years, cascading through levels L1–L4 (years → months → …).
  The **Loosing of the Bond** (the leap to the sign opposite the level's origin after a
  full circuit, flagged at every level — an L1 loosing is the deepest cut but needs ≈211 yr
  so it never lands in a lifespan, while the L2 loosing ≈17½ yr into a long chapter is the
  one that actually occurs), **peak** periods (signs angular — 1st/4th/7th/10th — from the
  Lot of Fortune) and each period's **angularity** (`angular` = a peak / `succedent` /
  `cadent`, from the Lot) are emitted as data flags, uninterpreted. All seven Hermetic Lots are
  available via `hermetic_lots()` (Fortune, Spirit, Eros, Necessity, Courage, Victory,
  Nemesis), sect-aware. `assemble()` gains `releasing_as_of=` and `releasing_lot=`
  (default `"fortune"`) → a `zodiacal_releasing` block (schema `ZR`/`ZRPeriod`/`ZRLevel`);
  peaks are reckoned from Fortune regardless of which Lot is released. Period lengths use
  the tropical year (consistent with profections and firdaria). No interpretation.
- **Firdaria** (`firdaria.py`): Persian firdaria (alfridaria) time-lords as pure
  computation — the sect-based 75-year sequence of planetary periods, each split into
  seven sub-periods (node periods subdivided too by default), with a dated timeline and
  the active major/sub lord for a date. `assemble()` gains `firdaria_as_of=` (sect is
  derived from the chart — Sun above/below the horizon) → a `firdaria` block (schema
  `Firdaria`/`FirdariaPeriod`). No interpretation.
- **Profections** (`profections.py`): annual, monthly, and daily profections as pure
  computation — the activated whole-sign house, its sign, and the sign's domicile
  ruler (Lord of the Year / Month / Day). `assemble()` gains `profection_age=` (annual
  only) and `profection_as_of=` (a date → the full annual+monthly+daily set), returning
  a `profections` block on the chart dict (schema `Profection`/`PeriodBlock`); each
  lord is enriched with its natal placement. No interpretation (dignity/condition/
  meaning) — that stays out of scope per the README and belongs to the consuming app.

### Validation
- **Extended the swisseph parity range to 1500 BC – 2500 AD** (was 0–2500):
  12169 instants over ~4000 years against the full JPL DE441 kernel. Median error
  ~0.15″, p95 ~2″; worst-case tails (Moon < 80″, Mercury < 14″, Castor < 52″) are
  documented DE431-vs-DE441 vintage drift and fixed-star proper-motion accumulation
  that grow with the baseline — astrologically negligible, not code errors.
- `run_parity.py` gains `--profile {modern,ancient}`: the tight default still gates
  the modern 0–2500 run; `ancient` applies widened, documented tolerances for the
  extended range. The production era 1900–2100 remains sub-milliarcsecond.

### Fixed
- `houses.py`: the long-term sidereal-time correction (`_ST_CORR`) was a degree-5
  polynomial fit only over years 0–2600 and diverged catastrophically when
  extrapolated before year 0 (~−1.4° by 1500 BC, flipping whole-sign cusps by a
  full sign). Added a dedicated **ancient branch** (degree-6, fit over 1550 BC–300
  AD, max fit error < 5″), applied piecewise for dates before year 0. **Modern-era
  house accuracy is unchanged.**

## [0.1.0] — 2026-07-24

Initial public release.

### Ephemerides & bodies
- Skyfield + DE440/DE441 planetary engine — geocentric apparent, ecliptic of date;
  validated to arcseconds against Swiss Ephemeris across the years 0–2500.
- Asteroids / TNOs via JPL Horizons SPK kernels: Chiron, Ceres, Pallas, Juno,
  Vesta, Astraea, Hygeia, Eros, Eris, Sedna, asteroid Lilith.
- Mean & true lunar node; mean & osculating Black Moon Lilith.
- Fixed stars (Hipparcos, precessed to date) + a tight-orb star-conjunction pass.
- Hypothetical bodies: the eight Uranians + Trans-Pluto, Vulcan, and White Moon /
  Selena — osculating-element engine, < 0.1″ vs Swiss Ephemeris.
- Master body registry (`available_bodies()`); bodies are selectable per chart.

### Charts
- Tropical & sidereal zodiacs (Lahiri / Fagan-Bradley / KP / Raman ayanamsas,
  nakshatras / padas / rashis).
- House systems: Placidus, Koch, Regiomontanus, Campanus, Whole Sign, Equal,
  Porphyry (quadrant systems validated < 1e-6° vs `swe_houses`).
- Angles & points: Ascendant, MC, Vertex, East Point, Descendant, Imum Coeli,
  Aries/Libra Point, South Node, Co-Ascendant (Koch); Part of Fortune (sect-aware).
- Aspects, synastry (`aspects.between`), and solar / lunar / planetary returns.
- `ChartResult` is a stable, documented dict contract (`openephem.schema`).

### Packaging & quality
- Pure-Python, MIT-licensed, **no AGPL dependencies**.
- Optional extras: `[asteroids]`, `[geo]`, `[full]`, `[test]`.
- CI gates: ruff (lint) + mypy (types) + pytest with an 85% coverage gate on the
  pure-computation core, on Python 3.10–3.13 (Linux) and 3.12 (Windows).

[Unreleased]: https://github.com/NoahChristian/openephem/compare/v0.9.0...HEAD
[0.9.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.9.0
[0.8.1]: https://github.com/NoahChristian/openephem/releases/tag/v0.8.1
[0.8.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.8.0
[0.7.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.7.0
[0.6.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.6.0
[0.5.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.5.0
[0.4.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.4.0
[0.3.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.3.0
[0.2.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.2.0
[0.1.0]: https://github.com/NoahChristian/openephem/releases/tag/v0.1.0
