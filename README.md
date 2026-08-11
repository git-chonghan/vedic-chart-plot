# vedic-chart-plot

A jyotiṣa (Vedic astrology) birth-chart engine and renderer, in Python. It
computes a D1 *rāśi* (sign) chart, *nakṣatra* (lunar-mansion) and *pāda*
(quarter) placement, and the Vimśottarī *daśā* (planetary-period) sequence,
then renders North and South Indian diagrams and exports a Markdown report
or a copyable LLM prompt.

The deployed site runs this same engine client-side, under Pyodide — see
[Privacy](#privacy) below.

## Screenshots

North Indian (diamond) layout:

![North Indian chart, diamond layout, with lagna, grahas, and the active ChartConfig stated in the header](assets/chart-north-indian.png)

South Indian (fixed-grid) layout — same chart, same data:

![South Indian chart, fixed grid layout, same birth data as the North Indian screenshot](assets/chart-south-indian.png)

The LLM-prompt export — one self-contained, copyable prompt with verified
positions, cited rule cards, and an explicit list of what the engine does
not compute:

![The LLM prompt tab, showing the generated prompt text with birth data, ChartConfig, and the opening framing paragraph](assets/llm-prompt.png)

## What this is, and is not

**Two sources of truth, kept apart on purpose.** Astronomy — planetary
positions, time, precession — comes from the Swiss Ephemeris and nowhere
else. *Rāśi*, *bhāva* (house), *nakṣatra* and *daśā* rules come from a
private research wiki maintained alongside this project, which cites
classical texts by verse (`BJ` = *Bṛhajjātaka*, `BPHS` = *Bṛhat Parāśara
Horā Śāstra*), not by line number in some other program. The wiki stays
private because it holds a restricted-licence source text, but a reader of
this repository loses nothing essential by not having it: those verse
references are independently checkable against public editions of the
Sanskrit sources, and every rule in the code carries its own verse
citation in a comment. Neither side borrows from the other, and every rule
in the code traces to a specific verse.

**Three things the classical texts do not decide.** *Ayanāṃśa* (the
sidereal offset), house division, and diagram layout are not settled by any
source consulted — and that absence was checked, not assumed:
*ayanāṃśa* occurs 0 times in the *Bṛhat Parāśara Horā Śāstra*; neither
*Bṛhajjātaka* ch. 20 nor *Bṛhat Parāśara Horā Śāstra* ch. 11 (titled
*bhāva-viveka*, which sounds promising) specifies a house-division scheme;
no source consulted attributes any diagram to Varāhamihira or to the
*Bṛhat Parāśara Horā Śāstra*. Because nothing in the texts picks a default,
this project doesn't pick a silent one either — *ayanāṃśa*, node mode,
house system and *daśā* year length are explicit `ChartConfig` fields, and
every SVG, Markdown report, prompt, and CLI invocation states which were in
force. A chart that doesn't say which settings produced it is not
reproducible.

**What it does not compute.** *Dṛṣṭi* (graha-to-graha aspects), dignity
(exaltation, debilitation, *mūlatrikoṇa*), *ṣoḍaśavarga* (the sixteen
divisional charts), *yoga* (planetary combinations), *aṣṭakavarga*, and
*āyurdāya* (longevity calculation) are all out of scope. This is a D1 chart,
*nakṣatra*/*pāda*, and Vimśottarī *daśā* only — the tool says so in its own
output rather than implying completeness.

**It is a research and self-exploration tool**, not a consultation. Where
the output touches interpretation, it is framed as one system's view — "in
the Parāśarī system…" — rather than asserted as settled fact. This mirrors
the wiki's own "attribute, don't assert" convention, and it matters more
here than in most software projects: astrology is a tradition people hold
real beliefs about, and this project's job is to compute the mechanics
correctly and cite where each rule comes from, not to make claims on the
tradition's behalf.

### Privacy

The site runs the Python engine directly in the browser via Pyodide — there
is no server-side component and no JavaScript port of the astrology (a port
would be a second implementation to keep correct, and the whole correctness
story here rests on there being one). Birth data lives only in the device's
memory while the page is open; it is never uploaded, written to a server,
or logged. The only network requests the page makes are for the Pyodide
runtime and the site's own vendored assets (engine wheel, Swiss Ephemeris
data, map library) — and, only after the user explicitly opens the location
picker, OpenStreetMap map tiles and Nominatim place search.

## Quick start

Requires Python 3.11+.

```bash
pip install -e .
```

Cast a chart as a Markdown report (the default format):

```bash
python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090
```

As a self-contained LLM prompt:

```bash
python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090 \
    --format prompt
```

Scoped to one topic, which sharpens the answer considerably:

```bash
python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090 \
    --format prompt --focus career --focus timing
```

Both text formats carry a **birth-time fragility** block. The engine recasts the
chart at ±15 and ±30 minutes and reports what actually moved, and it measures —
from the rate of motion at that moment, not by sampling — how wrong the clock
would have to be for the lagna's rāśi to turn over (about two hours, and it takes
every bhāva with it) and for the navāṃśa lagna to change (minutes). It also
reports how far the Vimśottarī daśā dates drift, which is the finding most charts
share: half an hour of clock error moves every period boundary by months, even
when no placement changes at all. Pass `--no-fragility` to skip the extra casts.

As a standalone South Indian SVG diagram, written to a file:

```bash
python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090 \
    --format svg --style south --out chart.svg
```

All dates in examples are synthetic — see [Testing](#testing) for why real
birth data never appears in this repository.

By default the CLI expects the bundled Swiss Ephemeris `.se1` files on
`swisseph`'s configured path; point `--ephe-path` at a directory containing
`sepl_*.se1`/`semo_*.se1` (for example `docs/vendor/ephe`, once the site has
been built — see below) if it can't find them, or the engine will refuse to
run rather than silently degrade to the lower-precision Moshier ephemeris.

As a library:

```python
from vedic.chart import cast
from vedic.types import BirthInput
import datetime

birth = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45),
    tz_name="Asia/Kolkata",
    latitude=28.6139,
    longitude=77.2090,
)
chart = cast(birth, ephe_path="docs/vendor/ephe")
chart.lagna       # RasiPlacement
chart.grahas       # per-planet placements
```

`vedic/render.py` (`to_svg`), `vedic/markdown.py` (`to_markdown`) and
`vedic/prompt.py` (`build_prompt`) each take the resulting `Chart` and
produce one of the three output formats above.

## Building the site

The site under `docs/` runs the same Python engine as the CLI, under
Pyodide, rather than a JavaScript port. That normally requires every
dependency to be a pure-Python wheel, since those are the only ones
`micropip` can install — but `pyswisseph` is a C extension with no
emscripten wheel on PyPI, so it is cross-compiled from source here. The
build is split into two scripts with very different cost profiles:

```bash
python build_wheels.py            # expensive, rarely-run: third-party payload
python build_wheels.py --force    # ignore all caches and redo everything

python build_site.py              # cheap, run after every engine/docs edit
```

`build_wheels.py` produces, under `docs/vendor/`:

- `pyswisseph-2.10.3.2-cp312-cp312-pyodide_2024_0_wasm32.whl` — cross-compiled
  from the `astrorigin/pyswisseph` git tag `v2.10.03.2` (PyPI ships no sdist
  for this version) against pinned `pyodide-build`/xbuildenv/emsdk versions.
- `tzdata-2026.3-py2.py3-none-any.whl` — Pyodide's runtime does not bundle
  the IANA database that `zoneinfo` needs for historical UTC offsets.
- `ephe/sepl_18.se1`, `ephe/semo_18.se1` — Swiss Ephemeris data files
  (Sun/Mercury…Pluto and Moon, 1801–2400 CE). Without these, Swiss Ephemeris
  silently falls back to the lower-precision Moshier method.

It also writes `docs/wheels.json` — deliberately *outside* `docs/vendor/` —
a manifest of the vendored wheels with content-keyed cache-busting query
strings (`docs/_headers` marks `vendor/*` immutable for a year; a wheel's
filename does not change when its contents do). The manifest cannot live
under `docs/vendor/` itself: Cloudflare Pages appends the headers of every
rule that matches a path rather than letting a more specific rule override
a broader one, so nesting it under the immutable `/vendor/*` rule would
ship `immutable` and `no-cache` on the same response.

`build_site.py` wheels up `vedic/` itself (pure Python, a few seconds),
merges it into that same manifest, and writes `docs/build.json`. It is
meant to be run on every engine change; `build_wheels.py` is the expensive
half and should rarely need to run again once its cache is warm.

Two pins here are load-bearing and easy to get wrong:

- **`USE_LEGACY_PLATFORM=1` is mandatory** when building `pyswisseph`.
  Without it, `pyodide-build` 0.39 emits a `pyemscripten_*_wasm32` tag that
  Pyodide 0.27.7's micropip does not recognise — the wheel **builds
  successfully and then fails to install**, with an error that does not
  point at the fix.
- The wasm wheel's platform ABI tag is welded to the exact Pyodide/Emscripten
  pair it was built against (`pyodide-build==0.39.0`, xbuildenv `0.27.7`,
  emsdk `3.1.58`). **A Pyodide version bump on the site requires a full
  rebuild** of this wheel — the old one is rejected by micropip at page-load
  time with a version-mismatch `ValueError`.

Every pin in `build_wheels.py` is explained in its own module docstring;
read that before changing any version number there.

## Testing

```bash
PYTHONPATH=. python3 -m pytest -q       # 217 unit tests
.venv/bin/python parity_check.py        # cross-engine diff vs pyjhora
node site_check.mjs                     # site bridge under real Pyodide
node browser_check.mjs                  # the real page in headless Chromium
```

The unit suite mirrors verification checklists in the wiki pages, but it
cannot catch a systematic misreading of a rule — the tests and the engine
were written from the same wiki pages, so a shared misunderstanding would
pass both. `parity_check.py` is the guard against that class of error: it
diffs this engine's output against **`pyjhora`**, a Python port of JHora
written by other people from other sources (P.V.R. Narasimha Rao's book,
not this project's wiki). It has already settled two textual questions
that the wiki page itself flagged as open: the *Bṛhat Parāśara Horā
Śāstra* 46.15 emendation (the transmitted text prints Mercury's daśā
length as 19 years twice; internal evidence suggests 17, and pyjhora
agrees), and the ÷9 remainder-to-lord convention for the Vimśottarī
starting lord.

`site_check.mjs` runs the engine inside a real Pyodide instance to catch
anything that only breaks under wasm. `browser_check.mjs` drives the actual
page in headless Chromium at desktop and phone viewports, checking for
layout breakage, console errors, and stale output after an edit — it is
also what produced the screenshots above (`npx playwright install
chromium` is needed once).

## Licence

**AGPL-3.0-or-later.** The Swiss Ephemeris is dual-licensed AGPL /
commercial, and this project takes the free option — which requires that
the corresponding source be made available to anyone who uses the software
over a network, including the deployed site. That's satisfied by this
repository being public.

`pyjhora` (used only by `parity_check.py`, for the independent-implementation
diff above) is itself AGPL-3.0 and is a **dev-only** dependency — it is
never imported by the shipped engine in `vedic/`.

Also bundled:

- Timezone-boundary lookup data ported from `@photostructure/tz-lookup`
  (CC0-1.0), itself derived from Evan Siroky's `timezone-boundary-builder`.
- [Leaflet](https://leafletjs.com/) (BSD-2-Clause), vendored under
  `docs/lib/leaflet/` for the opt-in location picker.

See `LICENSE` and `CLAUDE.md`'s licence section for the full text and what
it implies for contributions and dependencies.
