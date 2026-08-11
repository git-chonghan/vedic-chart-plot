# CLAUDE.md

Jyotiṣa (Vedic astrology) chart-casting engine in Python, with an SVG/HTML renderer.

## Source of truth — and there are two of them

Unlike a purely table-driven divination system, jyotiṣa needs real astronomy as well as
rules. That gives this project two authorities rather than one. Keep the halves apart.

| Layer | Authority | Never taken from |
|---|---|---|
| **Astronomy** — positions, time, precession | Swiss Ephemeris | the wiki, memory, or classical algorithms |
| **Jyotiṣa rules** — rāśi, bhāva, nakṣatra, daśā | a private research wiki maintained alongside this project | Swiss Ephemeris, other software, memory |

The wiki is private — it holds a restricted-licence source text and cannot be published — but
nothing essential is lost by not having it, because it cites classical texts **by verse**
(`BJ 2.01` = Bṛhajjātaka ch. 2 v. 1; `BPHS 46.15`), never by line number in a source file, and
those verse references are independently checkable against public editions of the Sanskrit
sources. Every rule in this codebase carries its verse citation in a comment for exactly this
reason. Never invent a rule from memory — every rule must trace to a wiki page, and cite the
same way in code comments.

Pages that matter, in order of usefulness:

| Page | Holds |
|---|---|
| `wiki/syntheses/chart-calculation-pipeline.md` | The engine spec: pipeline ①–⑨, verified Swiss Ephemeris constants, house-system codes, the minimum viable chart, 8-item verification checklist |
| `wiki/concepts/chart-layout.md` | The renderer spec: North/South/East Indian geometry, cell contents, abbreviation hazards, 7-item verification checklist |
| `wiki/concepts/ayanamsa.md` | Sidereal offset — the `SE_SIDM_*` table, why Lahiri is the default, what must be printed on output |
| `wiki/concepts/dasa.md` | Vimśottarī (BPHS 46.12–16) and Aṣṭottarī; the BJ naisargika scheme; the 46.15 emendation |
| `wiki/concepts/naksatra.md`, `rasi.md`, `bhava.md`, `graha.md` | The rule tables themselves |
| `wiki/_domain.md` | Naming convention (English prose + Sanskrit IAST terms), privacy rule |

**Two page classes, do not confuse them.** Most wiki pages are verse-cited from Sanskrit
sources. `ayanamsa.md` and `chart-layout.md` are **not** — the classics are silent on the
sidereal offset and prescribe no diagram at all, so those two rest on modern references and
say so at the top. Both are legitimate; the distinction must stay visible in our output too.

## What the texts do not decide

Three things a chart plotter must choose, which no source in the domain settles. Each is a
`ChartConfig` field, never a silent default, and each must be **named in the output**:

1. **Ayanāṃśa.** 0 occurrences in BPHS; the Bṛhajjātaka is a *horā* text and does not address
   it. Lahiri / Raman / KP are competing standards, not degrees of correctness.
2. **House division.** Neither BJ ch. 20 nor BPHS ch. 11 (titled *bhāva-viveka*, which sounds
   promising) specifies one. Verified across 11 Devanagari spelling variants — 0 occurrences.
   We default to whole sign (`W`).
3. **Diagram layout.** No source consulted attributes any diagram to Varāhamihira or BPHS.
   North/South/East Indian are regional drawing conventions.

## Deliberately not implemented

**`āyurdāya` (longevity) is not computed, and that is a decision, not a gap.** Its wiki page
exists and is tagged `engine`, so this needs saying explicitly or a future session will
reasonably build it. The page's own recommendation:

> a generator should not surface a single computed "lifespan" number to an end user at all

The reasoning is textual, not squeamishness. BJ ch. 7 is a **survey of competing schools that
Varāhamihira himself criticises** (BJ 7.08) — Maya, the Yavanas, Maṇittha, Śakti, Satya and
others — so "the Bṛhajjātaka longevity method" is a category error; there is no single
algorithm to implement. Presenting a computed lifespan next to a planetary longitude would
imply a parity of confidence that does not exist. If this is ever exposed, it must be framed
as *what a named historical scheme states*, attributed and hedged, never as engine output.

**`aṣṭakavarga` is blocked on a known data gap, not on effort.** The BJ ch. 9 contribution
table, as recovered, sums to **333 rather than 337** — Mercury and Venus each short two
points, traced to OCR damage in Iyer's scan. Shipping it would make every chart's Mercury and
Venus bhinnāṣṭakavarga quietly wrong. Close the gap against an independent source first
(`parity_check.py` is the natural route, as it was for BPHS 46.15's Mercury = 17). Also note
BPHS 66.69 makes *bindu* inauspicious and *rekhā* auspicious — the **reverse** of modern
convention, so a naive implementation inverts every judgement.

## Contract (do not change without updating every caller)

- `vedic/types.py` — `BirthInput` → `ChartMoment` → `Chart`.
- `vedic/config.py` — `ChartConfig`, one field per documented open question, with
  `validate()` so typos fail loudly. Rule of thumb, inherited from a predecessor project: if a
  divergence is documented in a source, it belongs here as a flag. If it is not documented,
  hard-code it.

- **`vedic/ephemeris.py` is the only module that may import `swisseph`.** Everything
  downstream sees sidereal longitudes and speeds and nothing else — no Julian days, no
  timezones, no latitude/longitude, no swisseph flags. This boundary is what lets the rule
  layer be tested against fixed longitudes with no ephemeris at all, and what lets
  `parity_check.py` tell a rule bug from an astronomy bug. Do not leak a `swe.*` constant
  past it.
- `vedic/timeutil.py` — step ①, local → UT → Julian Day, via `zoneinfo` + `tzdata`. The
  single most common cause of a wholly wrong chart is a modern UTC offset applied to a
  historical birth; this module exists to make that impossible.
- `vedic/tzlookup.py` — coordinate → IANA zone name.
- `vedic/rasi.py`, `bhava.py`, `naksatra.py`, `dasa.py` — steps ⑤–⑧. Pure functions over
  longitudes. No I/O, no printing.
- `vedic/chart.py` — composes the rule modules into a `Chart`. Holds no rules; if you are
  writing a rule here, it belongs in a sibling module.
- `vedic/render.py` — `Chart` → standalone SVG.
- `vedic/markdown.py` — `Chart` → Markdown report. Always emits the `ChartConfig` section; a
  chart is not reproducible without knowing which settings were in force.
- `vedic/fragility.py` — birth-time fragility. Recasts at ±15/±30 minutes and diffs the
  result, and separately *measures* three intervals from the rate of motion at the birth
  moment: how wrong the clock must be for the lagna's rāśi to turn over (~2 h), for the
  navāṃśa lagna to change (~minutes), and for the Moon's pāda to change. Needs the civil
  `BirthInput` and the `ephe_path`, neither of which a cast `Chart` carries, so callers
  compute it and pass the result into `markdown.to_markdown` / `prompt.build_prompt`.

  Three decisions in it are load-bearing:
  - **Varga lagnas are not diffed.** A navāṃśa division is under four minutes wide, so D9
    changes at every offset on every chart; listing it would make the verdict read
    "material" universally and train the reader to ignore the block. The measured interval
    says the same thing without crying wolf.
  - **Daśā drift is a magnitude, not a flag.** The Vimśottarī balance is a fraction of the
    Moon's position inside its nakṣatra, so ±30 minutes moves every period boundary by
    months — on charts whose placements do not move at all. Reported in days/months.
  - **Daśā boundaries are compared position by position, guarded on the lord matching.**
    The listing spans a full 120-year cycle, so the starting lord appears at both ends and
    a lord-keyed comparison silently pairs the first occurrence with the last — reporting a
    century-long "shift" for a chart whose dates moved by an afternoon.
- `vedic/prompt.py` — builds one copyable LLM prompt. Rests on the project's core split: the
  engine supplies verified mechanical facts, the model does the interpreting. The prompt must
  always carry the active ayanāṃśa, the node mode, the house system, the provenance grade of
  each rule, and the list of what we deliberately do not compute — a model handed a chart
  will otherwise fill gaps confidently. It also carries three requirements that are not
  jyotiṣa but are what makes a reading checkable, worded as requirements because a model
  reads a suggestion as optional: cite the placement (and verse) behind every claim, prefix
  anything else `Inference:`; give the strongest counter-indication on the same chart or
  write "no counter-indication found"; and close with checkable statements about *elapsed*
  daśā windows, so the reading can be graded against the life actually lived. `focus`
  narrows the reading to named `FOCUS_AREAS` keys — whole-life readings are where a model
  waffles most.

## Rules that are not negotiable

1. **Assert `rflags` on every ephemeris call.** With no `.se1` data files present,
   `swe.calc_ut(..., FLG_SWIEPH)` **silently falls back to Moshier** — no exception, and
   pyswisseph does not surface `serr` on that path. The only signal is a cleared SWIEPH bit
   in the returned `rflags`. Measured cost of not noticing: up to 2″ on the Moon and **41″ on
   the true node**. An engine that ignores `rflags` serves degraded numbers forever.
2. **Every output states its ayanāṃśa, by name and numeric value.** SVG, Markdown, prompt,
   CLI. A chart that does not state it is not reproducible.
3. **One ayanāṃśa for everything** — planets, lagna, cusps, nakṣatra boundaries, daśā.
4. **Graha abbreviations come from one naming layer only.** Use the three-letter set
   (`Sun Moo Mar Mer Jup Ven Sat Rah Ket Asc`). Mixing an English-name table with a
   Sanskrit-epithet one produces a real collision: the Sun's common name *Ravi* abbreviates
   to "Ra", identical to Rāhu's standard code.
5. **A rendering bug looks exactly like an astrology error.** The same chart data drives all
   diagram styles. Test the data layer and the rendering layer separately.
6. **Sanskrit technical terms stay in IAST**, per the wiki's naming convention — `graha`,
   `rāśi`, `bhāva`, `nakṣatra`, `daśā`, `lagna`, `ayanāṃśa`. These strings are identifiers;
   they must be stable. Give the English gloss once, in parentheses, on first use.
7. **No real birth data anywhere** — tests, docs, examples. The wiki's privacy rule applies
   here too. Use synthetic dates or charts published in the literature.

## Testing

`tests/` mirrors the verification checklists at the end of the wiki pages: 8 items in
`chart-calculation-pipeline.md`, 7 in `chart-layout.md`, 4 each in `ayanamsa.md` and
`dasa.md`. A rule is not done until its checklist item has a test.

Run with `PYTHONPATH=. python3 -m pytest -q`. The bare `python3 -m pytest` is rewritten by a
global shell hook in this environment in a way that drops the repo root from `sys.path`, so
it reports `ModuleNotFoundError` even when every test passes. That is an environment
artifact, never a real failure — do not "fix" it in the code. `rtk proxy python3 -m pytest -q`
also bypasses it.

## Parity

`tests/` cannot catch a systematic misreading of a rule, because the tests and the engine
were both written from the same wiki pages. `parity_check.py` is the only guard against that
class of error: it diffs our output against **`pyjhora`**, a Python port of JHora written by
other people from other sources (P.V.R. Narasimha Rao's book, not our wiki).

    .venv/bin/python parity_check.py --count 2500

**Two of pyjhora's defaults will silently poison a diff if not overridden.** From its
`jhora/const.py`: `_DEFAULT_AYANAMSA_MODE = 'TRUE_PUSHYA'` (not Lahiri, even though its own
tests assume Lahiri), and `_use_true_nodes_for_rahu_ketu = True` (not mean, which is what
Indian practice predominantly uses). Set both explicitly or every chart will diff.

Also inherited from a predecessor project's hard-won experience: **the battery must stride
across the full date range.** A truncated range once covered about five birth years and never
reached the case that mattered.

Two wiki blockers are settled by parity rather than by more reading:
- **BPHS 46.15 Mercury = 17.** The transmitted text prints *nava-candrā* (19) twice; the wiki
  emends to 17 on internal evidence but says to verify against a second edition first.
  An independent implementation either agrees or it does not.
- **The ÷ 9 remainder convention** for the Vimśottarī starting lord (BPHS 46.13) — which
  remainder maps to which lord. The daśā page explicitly defers this to an independent check.

## Website

`docs/` runs the same engine under Pyodide — no JS port, deliberately, for the same reason as
a predecessor project: a port would be a second implementation to verify, and this project's
correctness story rests on there being one. Birth data never leaves the device.

Unlike that predecessor project, **not every dependency is a pure-Python wheel.** `pyswisseph`
is a C extension
with no emscripten wheel on PyPI and no entry in Pyodide's package index, so we build it
ourselves. `build_wheels.py` does this. The pins are load-bearing:

| Pin | Why |
|---|---|
| `pyodide-build==0.39.0`, xbuildenv `0.27.7`, emsdk `3.1.58` | The wheel's platform ABI tag is fixed by the Pyodide/Emscripten pair it was built against. A Pyodide bump on the site requires a full rebuild — the old wheel is rejected by micropip with a version-mismatch `ValueError`. |
| **`USE_LEGACY_PLATFORM=1`** | Without it, `pyodide-build` 0.39 emits a `pyemscripten_*_wasm32` tag that Pyodide 0.27.7's micropip does not recognise. The wheel **builds successfully and then fails to install**, with an error that does not point at the fix. |
| `pyswisseph` git tag `v2.10.03.2`, submodules initialised | PyPI ships no sdist for this version. `libswe` and `swephelp` are submodules; without them the build has no C sources. |

The `.se1` ephemeris data files (`sepl_18.se1` + `semo_18.se1`, 1.71 MiB, covering
1801–2400 CE) are shipped deliberately. Running without them costs up to 2″ on the Moon and
41″ on the true node, and 1.71 MiB is small beside Pyodide's own runtime.

After changing anything in `vedic/` **or `docs/`**, re-run `python build_site.py` — the site
serves a *built wheel*, so engine edits do not reach it until you do.

## Licence

**AGPL-3.0-or-later**, because Swiss Ephemeris is dual-licensed AGPL / commercial and we take
the free option. Consequences that constrain contributions:

- The public site means the corresponding source must be offered to its users. That is
  satisfied by the public repository.
- **Do not add a dependency whose licence is incompatible with AGPL-3.0.** `pyjhora` is
  itself AGPL (its PyPI trove classifier says MIT, but the embedded licence text and the
  GitHub repo are AGPL-3.0 — treat it as AGPL); it is a **dev-only** dependency for
  `parity_check.py` and must never be imported by the shipped engine.
- GRETIL source texts quoted in the wiki are CC BY-NC-SA 4.0. Facts and rules are not
  copyrightable; a particular transcription is. Do not paste source transcriptions into code.
