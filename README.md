# vedic-chart-plot

A Jyotiṣa (Vedic astrology) chart-casting engine in Python, with an SVG/HTML
renderer. Sibling to `bazi-generator` and `ziwei-chart-plot` — same shape,
different physics: astronomy comes from Swiss Ephemeris, rāśi/bhāva/nakṣatra/
daśā rules come from the wiki at
`../my-llm-wiki/domains/vedic-astrology/`, and the two are never mixed. See
`CLAUDE.md` for the full architecture, the source-of-truth split, and the
non-negotiable rules (in particular: always check `rflags` on ephemeris
calls, or a missing data file silently degrades every chart with no error).

## Building the wasm payload

The site under `docs/` runs the same Python engine as the CLI, under
Pyodide, rather than a JavaScript port — see `CLAUDE.md`'s Website section
for why. Unlike the Chinese sibling projects, not every dependency here is a
pure-Python wheel: `pyswisseph` is a C extension with no emscripten wheel on
PyPI, so it is cross-compiled from source.

```bash
python build_wheels.py            # build/fetch the third-party payload
python build_wheels.py --force    # ignore all caches and redo everything
```

This produces, under `docs/vendor/`:

- `pyswisseph-2.10.3.2-cp312-cp312-pyodide_2024_0_wasm32.whl` — cross-compiled
  from the `astrorigin/pyswisseph` git tag `v2.10.03.2` (PyPI ships no sdist
  for this version) against pinned `pyodide-build`/xbuildenv/emsdk versions.
- `tzdata-2026.3-py2.py3-none-any.whl` — Pyodide's runtime does not bundle
  the IANA database that `zoneinfo` needs for historical UTC offsets.
- `ephe/sepl_18.se1`, `ephe/semo_18.se1` — Swiss Ephemeris data files
  (Sun/Mercury…Pluto and Moon, 1801–2400 CE). Without these, Swiss Ephemeris
  silently falls back to the lower-precision Moshier method.
- `wheels.json` — a manifest of the vendored wheels with content-keyed
  cache-busting query strings (`docs/_headers` marks `vendor/*` immutable
  for a year; a wheel's filename does not change when its contents do).

Every pin in `build_wheels.py` is load-bearing and explained in its module
docstring — read it before changing any version number there.

This script is deliberately the *expensive, rarely-run* half of the site
build. The sibling `build_site.py` (added later, alongside `vedic/`) wheels
up the engine itself and appends it to the same manifest; it is cheap and
meant to be run on every engine change, so the two stay separate scripts.

## Licence

AGPL-3.0-or-later — see `LICENSE` and `CLAUDE.md`'s licence section for what
that implies for contributions and dependencies.
