#!/usr/bin/env python3
"""Cross-check this engine against an independent implementation (`pyjhora`).

Why this exists: every test in `tests/` reads the same pages of the
project's private research wiki that the engine was written from, so a
systematic misreading of a rule passes all of them.
`pyjhora` is a Python port of JHora written by other people, from a different
source lineage (P.V.R. Narasimha Rao's book, not our wiki) -- it is the only
guard against that class of error. See CLAUDE.md's "Parity" section.

    .venv/bin/python parity_check.py --count 2500

pyjhora is a **dev-only** dependency (see requirements-dev.txt's own
docstring): AGPL-3.0, and more importantly the thing being tested against.
The shipped engine (`vedic/`) must never import it.

Undeclared dependencies (pyjhora's wheel ships no `Requires-Dist` at all, but
`jhora/utils.py` imports these at module top level -- install them into the
dev venv, they are not in requirements-dev.txt):

    geocoder requests pytz timezonefinder geopy certifi python-dateutil

================================================================================
SEVEN pyjhora landmines. A naive adapter reports phantom failures without all
seven -- the first six were found by direct execution against pyjhora 4.8.7
before this script was written (see the probe scripts this session left in
its scratch dir); the seventh was found *while building this script*, driving
pyjhora 4.8.7 side by side with our own engine on an identical chart.
================================================================================

1. Undeclared dependencies -- see above.

2. The ayanamsa setter that silently does nothing. Use
   `jhora.panchanga.drik.set_ayanamsa_mode("LAHIRI")` and nothing else.
   `jhora.config.set_value('default_ayanamsa_mode', 'LAHIRI')` sets a
   Python-side flag via bare `setattr` and never calls `swe.set_sid_mode()` --
   verified: the read-back ayanamsa stays 25.0959 (TRUE_PUSHYA) instead of
   24.2127 (LAHIRI). `jhora.config` is also dead code in this release (a
   missing `()` in `jhora/__init__.py` means `initialize_runtime` never
   runs) -- `config.set_value` raises `KeyError` regardless. We assert the
   ayanamsa read-back at startup (`_assert_lahiri`) and abort if it is wrong.

3. Node mode lives in two globals that do not sync each other. Both, in this
   order, every time the mode changes:
       const.set_node_mode(use_true)
       drik.set_planet_list(set_rahu_ketu_as_true_nodes=use_true)
   Calling only the first leaves `drik.planet_list` stale. pyjhora defaults
   to true nodes; our engine defaults to mean. This script alternates both
   engines through both modes across the whole battery (see `NODE_MODES`)
   rather than picking one -- a mismatch here is worth ~1.15 degrees on
   Rahu/Ketu, which would swamp every other signal if only tested once.

4. `BHAVA_METHODS.WHOLE_SIGN` (`charts.bhava_chart(..., bhava_madhya_method
   =const.BHAVA_METHODS.WHOLE_SIGN.value)`) is broken upstream: its value is
   the string `'W'`, which falls through `_bhaava_madhya_new()` to the
   generic Western variable-cusp branch. We skip `bhava_chart` entirely and
   derive whole-sign bhava arithmetically -- `(planet_sign - lagna_sign) % 12
   + 1` -- off `charts.rasi_chart()`, matching our own engine's own
   `bhava.bhava_index` under `house_system="W"` (which goes through Swiss
   Ephemeris's own, unrelated and correctly-implemented, 'W' house system).

5. pyjhora points swisseph at its own data-file-less directory at *import*
   time, silently falling back to Moshier -- the exact failure our own
   `ephemeris.py`'s rflags guard exists to catch, live in the reference tool.
   Fixed after import: `swe.set_ephe_path(EPHE_PATH)` +
   `const._ephe_path = EPHE_PATH`, verified via `_assert_sweph` (checks the
   SWIEPH bit in `calc_ut`'s returned rflags, same check `ephemeris.py` does).

6. A module-global leak (`vimsottari.year_duration`, reassigned on every call
   to `get_vimsottari_dhasa_bhukthi()`, not restored in `finally:`) plus a
   ~1500x performance trap (its default year length is a *true* sidereal
   year via iterative ingress search: ~0.31 ms/chart measured here without
   the override below vs. ~0.001 ms/chart with it -- 2500 charts is the
   difference between under a second and several minutes). Mitigation: call
   only the public `get_vimsottari_dhasa_bhukthi()` entry point (never
   `vimsottari_mahadasa`, `_vimsottari_bhukti`, `_vimsottari_antara`
   directly), and always pass
   `dhasa_duration_type=const.DHASA_YEAR_DURATION.MEAN_SIDEREAL_YEAR`
   explicitly, which also renders the leak harmless (nothing left to leak
   once every call requests the same fixed constant).

7. NOT in the original brief -- found empirically while diffing a single
   chart side by side, before trusting any bulk numbers. pyjhora 4.8.7
   defaults `const.PLANET_POSITIONS_TRUE = True`, i.e. `jhora.utils.
   set_flags_for_planet_positions()` builds `drik.PLANET_FLAGS` with
   `SEFLG_TRUEPOS` set -- every graha longitude is a *true* (geometric,
   light-time/aberration-uncorrected) position, not the standard *apparent*
   position our engine (plain `swe.calc_ut` with `FLG_SIDEREAL|FLG_SPEED`,
   no `FLG_TRUEPOS`) computes, which is what essentially every other
   astrology program computes. Verified: at a fixed test jd this shifts the
   Sun by 20.6 arcsec (the annual aberration constant almost exactly) and
   different, non-trivial amounts for the other bodies -- left alone, this
   script would report a false multi-arcsecond-to-tens-of-arcsecond diff on
   every graha in every chart, with nothing to do with a jyotisha rule.
   Fixed after import: `const.set_planet_positions_true(False)` then
   `drik.refresh_planet_flags()` (the setter alone does not rebuild the
   already-cached `drik.PLANET_FLAGS` module global -- `refresh_planet_flags
   ()` is what does that). Verified after the fix: Sun position agrees with
   our engine to nine significant figures (sub-milliarcsecond) at the same
   jd, same flags.

================================================================================
Input conventions (see CLAUDE.md's "Parity" section and the module-level
assertions below for where each of these is exercised):
================================================================================

- `drik.Date(y, m, d)` + `(h, m, s)` local civil time, 24h.
- `drik.Place(name, lat, lon, timezone)` -- `timezone` is a **required plain
  float, hours east-positive. There is no IANA support** (`Place(...,
  "Asia/Kolkata")` raises `ValueError` immediately -- ask for the exception,
  don't take it on faith). We resolve the IANA zone to the numeric offset in
  force *on that birth date* via the stdlib `zoneinfo` module (the same
  mechanism `vedic/timeutil.py` uses), so DST and historical offset changes
  (LMT-era offsets included -- verified: Kolkata reads +5:21:10, not
  +5:30:00, for a date in 1905) are handled identically on both sides.
- `jd = utils.julian_day_number(dob, tob)` encodes **local clock time as if
  it were UTC**; pyjhora functions subtract `place.timezone/24` internally.
  We pass that local-clock jd to the public API, unmodified -- pre-
  subtracting would double-apply the offset. Verified against our own
  `ChartMoment.jd_ut` (already true UT) at a fixed test chart: identical to
  11 decimal places.
- Sign index: Mesha/Aries = 0. Planet ids: 0=Sun .. 6=Saturn, 7=Rahu, 8=Ketu
  (Mercury/Jupiter/Venus are *not* in our `Graha` declaration order -- see
  `PYJHORA_ID_TO_GRAHA` below, built explicitly, never a positional zip).
- `drik.nakshatra_pada(longitude)` is **1-based** (Asvini=1, pada 1-4); our
  `NaksatraPlacement.index` is 0-based. Converted at every comparison site
  below (`- 1`), never assumed equal.
- **Mahadasha boundary dates returned by `get_vimsottari_dhasa_bhukthi` are
  in the local-clock jd domain** (not UT) -- `vimsottari_dasha_start_date`
  computes `start_date = jd - period_elapsed` where `jd` is the *local-clock*
  jd passed in by the caller, and never subtracts the timezone. Verified
  directly: the 2nd mahadasha boundary of a test chart, converted to UT by
  subtracting `place.timezone/24`, matches our own engine's UT jd for the
  same boundary to within ~1.5 seconds (the two engines' mean-sidereal-year
  day-counts differ in the 6th decimal place -- see `KNOWN_DIVERGENCES`).
  Also verified: the *first* displayed mahadasha's start date is not
  comparable at all between the two engines -- ours is birth-truncated
  (`DasaPeriod.start_jd == birth jd_ut`, per BPHS 46.16's balance rule),
  pyjhora's is the untruncated nominal start (which precedes birth). Only
  boundaries 1..8 (the 2nd through 9th mahadasha starts) are compared.

================================================================================
Three more landmines, found the same way as the seven above -- by direct
execution, side by side with our own engine, while extending this script to
cover `dignity.py`/`drsti.py`/`sodasavarga.py` (v2 rules). Not a rename of the
"SEVEN" above (that count stays a historical fact about the v1 build); these
are numbered onward from it.
================================================================================

8. Divisional-chart (varga) functions take a `chart_method` argument, and the
   *Python default* does not reliably match the method whose docstring says
   "Traditional Parasara" -- verified by sweeping every sign x every 0.3 deg
   against `sodasavarga.varga_of` for every chart_method 1-6 on every
   implemented divisor (see this session's scratch probe scripts):
   chart_method=1 is the only value that reaches **0 mismatches** against our
   BPHS-derived sign-returning vargas (D4,7,9,10,12,16,20,24,40,45) -- but
   `chaturvimsamsa_chart` (D24)'s own Python default is chart_method=**3**,
   even though its docstring labels method 1 "Default". We pass
   `chart_method=1` explicitly for every sign-varga, never relying on the
   function default. See `VARGA_SIGN_FUNCS` below.

9. D2 (hora) and D30 (trimsamsa) are the two vargas BPHS states as a graha
   *lord*, not a sign (see `sodasavarga.py`'s module docstring) -- pyjhora,
   like most modern software, returns a **sign** for both, using the
   "assign the whole division to a fixed representative sign" convention (a
   real, modern divergence from BPHS's own words, not a bug on either side --
   see the module docstring's Scope note and CLAUDE.md's Parity section).
   Two more chart_method landmines specific to these two, both verified the
   same brute-force way: for D2, chart_method=**2** ("Traditional Parasara
   (Only Le & Cn)") is the one that reaches 0/1200 mismatches against our
   `_d2_hora` once its resulting sign is mapped back to a lord via
   `RASI_LORDS` -- not chart_method=1 ("Uma Shambu"/PVR method), even though
   `hora_chart`'s own Python default (2) happens to already be right here.
   For D30, chart_method=1 ("Traditional Parasara") reaches 12/1200
   mismatches on the same sweep -- all 12 are exact-degree artifacts at a
   D30 span boundary (e.g. sign=Aries, degree=18.0 exactly, the Jupiter/
   Mercury edge in `_D30_ODD_SPANS`), not a real rule disagreement; see
   `_varga_boundary_reason` below, which generalises this project's existing
   rasi/nakshatra cusp-coin-flip logic to varga division edges.

Two more directly comparable facts, confirmed by reading pyjhora's *data*
(`jhora/const.py`), not its code, and cross-checked by execution above:

- `const.moola_trikona_range_of_planets` (a degree-arc dict, classical seven
  only) is **identical** to `dignity.MULATRIKONA_ARC` on all 7/7 grahas, and
  `const.planet_deep_exaltation_longitudes` is identical to
  `dignity.EXALTATION`'s degrees to the decimal on all 7/7 -- pyjhora reads
  BPHS 3.51-54's degree-arc, confirming our `mulatrikona_source="bphs_arc"`
  default is the convention an independent implementation also chose (not
  BJ 1.14's coarser whole-sign-only reading). See `report_mulatrikona_convention`.
- pyjhora's Rahu/Ketu dignity (`const.house_strengths_of_planets` rows 7/8)
  is genuinely differently modelled, not merely differently sourced: it
  marks the node's BPHS 46.35 *mulatrikona* sign as a second "exalted" (not
  a separate grade), and adds a debilitation neither BJ nor BPHS states for
  the nodes (see `dignity.py`'s module docstring) by extending the classical
  seven's 7th-from-exaltation rule to them. Not folded into the per-chart
  battery below -- see `report_node_dignity_convention`, a dedicated static
  report in the same spirit as this file's other exhaustive Q&A checks.
"""

import argparse
import collections
import datetime
import itertools
import pathlib
import sys
import zoneinfo
from types import SimpleNamespace

from vedic import dasa as dasa_mod
from vedic import dignity, sodasavarga
from vedic import drsti as drsti_mod
from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.naksatra import NAKSATRA_NAMES
from vedic.rasi import RASI_LORDS
from vedic.types import BirthInput, Graha

REPO_ROOT = pathlib.Path(__file__).resolve().parent
EPHE_PATH = str(REPO_ROOT / "docs" / "vendor" / "ephe")

# Tolerances -- see the module docstring for the measurements that justify
# these. Both are deliberately generous relative to what was actually
# observed (sub-milliarcsecond / ~1.5s), so a real rule bug still stands out
# clearly while the two known, harmless sources of numerical noise (float
# rounding in the jd<->calendar round trip; the 6th-decimal-place
# mean-sidereal-year mismatch -- see KNOWN_DIVERGENCES) are absorbed rather
# than reported as diffs.
DEG_TOLERANCE_ARCSEC = 2.0
DASA_TOLERANCE_DAYS = 120.0 / 86400.0  # 2 minutes

PYJHORA_ID_TO_GRAHA = {
    0: Graha.SURYA,
    1: Graha.CANDRA,
    2: Graha.MANGALA,
    3: Graha.BUDHA,
    4: Graha.GURU,
    5: Graha.SUKRA,
    6: Graha.SHANI,
    7: Graha.RAHU,
    8: Graha.KETU,
}
GRAHA_TO_PYJHORA_ID = {v: k for k, v in PYJHORA_ID_TO_GRAHA.items()}

# The seven classical grahas -- BJ 2.01's own sequence, Sun..Saturn. Used to
# scope the dignity battery below: `dignity.py` gives Rahu/Ketu a narrower,
# separately-sourced treatment (no debilitation, no svaksetra at all -- see
# that module's docstring), and pyjhora's own node dignity model diverges
# structurally from what we read in BPHS 46.35-36 (see landmine 9's node
# note above) -- compared separately, statically, in
# `report_node_dignity_convention`, not folded into this per-chart battery.
CLASSICAL_SEVEN = (
    Graha.SURYA, Graha.CANDRA, Graha.MANGALA, Graha.BUDHA,
    Graha.GURU, Graha.SUKRA, Graha.SHANI,
)

# Divisional-chart (varga) dispatch: divisor -> (pyjhora function, chart_method).
# chart_method=1 ("Traditional Parasara") is what a full sign/degree sweep
# (see landmine 8) verified as the 0-mismatch match to our BPHS-derived
# sign-returning vargas -- passed explicitly on every call, never the bare
# function default (which is wrong for D24 specifically, and would be
# fragile to rely on for the rest even where it happens to already be 1).
VARGA_SIGN_FUNCS = {}  # filled in setup_pyjhora() once `charts` is imported
# D2/D30: BPHS states a graha *lord*, pyjhora (like most modern software)
# returns a **sign** -- see landmine 9. chart_method verified the same way:
# 2 for hora (D2), 1 for trimsamsa (D30).
VARGA_LORD_FUNCS = {}  # filled in setup_pyjhora() too

# Diffs whose root cause is understood and is not a rule disagreement.
# Adjudicated individually (per CLAUDE.md's Parity section / the sibling
# project's own hard-won rule) -- never a blanket "category is expected".
KNOWN_DIVERGENCES = {
    "dasa:start:": (
        "pyjhora's const.sidereal_year = 365.256364 days; our "
        "ChartConfig.dasa_year_length='sidereal_mean' = 365.256363 days -- "
        "they differ in the 6th decimal place (0.0864 seconds/year). Over "
        "the longest single mahadasha (Venus, 20 years) that is ~1.7 "
        "seconds of drift; over the full 120-year cycle, ~10.4 seconds. "
        "DASA_TOLERANCE_DAYS (2 minutes) absorbs this by construction, so "
        "it should never actually appear in the diff below -- if it does, "
        "something other than this rounding is going on and it is a real "
        "finding, not this one."
    ),
}


def _missing_dependency_hint(exc: ModuleNotFoundError) -> str:
    return (
        f"{exc}\n\n"
        "pyjhora's wheel declares no dependencies at all, but imports several "
        "at module load time. Install them into .venv:\n\n"
        "    .venv/bin/pip install geocoder requests pytz timezonefinder "
        "geopy certifi python-dateutil\n"
    )


try:
    import swisseph as swe

    import jhora  # noqa: F401  (import side effects matter, see landmine 5)
    from jhora import const, utils
    from jhora.horoscope.chart import charts
    from jhora.horoscope.chart import house as jhora_house
    from jhora.horoscope.dhasa.graha import vimsottari
    from jhora.panchanga import drik
except ModuleNotFoundError as exc:  # pragma: no cover -- environment issue, not logic
    sys.exit(_missing_dependency_hint(exc))

# Populated here (not where declared above) because they need `charts`,
# which only exists after the try/except above succeeds. chart_method=1/2
# per landmine 8/9 -- verified empirically, see this file's module docstring.
VARGA_SIGN_FUNCS.update({
    4: (charts.chaturthamsa_chart, 1),
    7: (charts.saptamsa_chart, 1),
    9: (charts.navamsa_chart, 1),
    10: (charts.dasamsa_chart, 1),
    12: (charts.dwadasamsa_chart, 1),
    16: (charts.shodasamsa_chart, 1),
    20: (charts.vimsamsa_chart, 1),
    24: (charts.chaturvimsamsa_chart, 1),
    40: (charts.khavedamsa_chart, 1),
    45: (charts.akshavedamsa_chart, 1),
})
VARGA_LORD_FUNCS.update({
    2: (charts.hora_chart, 2),
    30: (charts.trimsamsa_chart, 1),
})


def _assert_lahiri() -> None:
    """Landmine 2: the ayanamsa setter that silently does nothing. Abort
    rather than run a parity check against the wrong ayanamsa."""
    jd = swe.julday(2025, 6, 15, 12.0)
    got = drik.get_ayanamsa_value(jd)
    expected = 24.21267326719925  # verified directly against pyjhora 4.8.7
    if abs(got - expected) > 0.01:
        sys.exit(
            f"pyjhora ayanamsa read-back at jd={jd} is {got}, expected "
            f"Lahiri ({expected}). drik.set_ayanamsa_mode('LAHIRI') did not "
            "take effect -- aborting rather than running a parity check "
            "against the wrong ayanamsa (see landmine 2 in this file's "
            "module docstring)."
        )


def _assert_sweph() -> None:
    """Landmine 5: pyjhora points swisseph at a data-file-less directory at
    import time. Abort rather than diff our SWIEPH numbers against pyjhora's
    silently-degraded Moshier ones."""
    jd = swe.julday(2024, 1, 1, 12.0)
    _, rflags = swe.calc_ut(jd, swe.SUN, swe.FLG_SWIEPH)
    if not (rflags & swe.FLG_SWIEPH):
        sys.exit(
            f"pyjhora fell back to Moshier (rflags={rflags:#x}) even after "
            f"swe.set_ephe_path({EPHE_PATH!r}) -- check that the .se1 files "
            "are actually there (see landmine 5 in this file's module "
            "docstring)."
        )


def setup_pyjhora() -> SimpleNamespace:
    """Apply all seven landmine fixes, in the order they must happen, once
    per process. Returns the imported submodules bundled for convenience."""
    swe.set_ephe_path(EPHE_PATH)
    const._ephe_path = EPHE_PATH

    drik.set_ayanamsa_mode("LAHIRI")  # landmine 2

    const.set_node_mode(True)  # landmine 3 -- default; toggled per-sample below
    drik.set_planet_list(set_rahu_ketu_as_true_nodes=True)

    const.set_planet_positions_true(False)  # landmine 7
    drik.refresh_planet_flags()

    _assert_lahiri()
    _assert_sweph()

    return SimpleNamespace(
        swe=swe,
        const=const,
        utils=utils,
        drik=drik,
        charts=charts,
        house=jhora_house,
        vimsottari=vimsottari,
    )


def set_node_mode(J: SimpleNamespace, use_true: bool) -> None:
    """Landmine 3: both globals, every time, in this order."""
    J.const.set_node_mode(use_true)
    J.drik.set_planet_list(set_rahu_ketu_as_true_nodes=use_true)


# ------------------------------------------------------------------
# The two questions this script must answer (CLAUDE.md's Parity section)
# ------------------------------------------------------------------


def report_mercury_seventeen(J: SimpleNamespace) -> bool:
    """Question 1: does pyjhora also give Mercury 17 years in Vimsottari?"""
    print("=" * 78)
    print("QUESTION 1: Is Vimsottari Mercury = 17 years?")
    print("=" * 78)
    print(
        "Our engine's VIMSOTTARI_YEARS[BUDHA] = 17.0 is an emendation (BPHS "
        "46.15's transmitted text prints nava-candra=19 twice; the wiki "
        "emends the second to sapta-candra=17 on internal evidence -- see "
        "vedic/dasa.py's module docstring). pyjhora's const.vimsottari_dict, "
        "read directly (not transcribed by hand):\n"
    )
    all_match = True
    for pid in sorted(J.const.vimsottari_dict):
        graha = PYJHORA_ID_TO_GRAHA[pid]
        theirs = float(J.const.vimsottari_dict[pid])
        ours = dasa_mod.VIMSOTTARI_YEARS[graha]
        match = theirs == ours
        all_match &= match
        flag = "" if match else "  <-- DIFFERS FROM OURS"
        print(f"  {graha.value:4s} (id={pid}): pyjhora={theirs:5.1f}y  ours={ours:5.1f}y{flag}")
    total = sum(J.const.vimsottari_dict.values())
    print(f"\n  sum = {total} (BPHS 46.14 derives 120)")
    mercury_id = GRAHA_TO_PYJHORA_ID[Graha.BUDHA]
    mercury_years = J.const.vimsottari_dict[mercury_id]
    print(f"\n  ANSWER: pyjhora's Mercury = {mercury_years} years.")
    print(f"  {'AGREES' if mercury_years == 17 else 'DISAGREES'} with our engine's emendation to 17.")
    print()
    return all_match


def report_starting_lord_convention(J: SimpleNamespace) -> bool:
    """Question 2: exhaustive, driven comparison of the count-from-Krttika
    -:9 remainder -> starting-lord mapping, across all 27 nakshatras.

    Calls pyjhora's own `vimsottari.vimsottari_adhipati(nak)` -- a pure,
    stateless, side-effect-free lambda (no interaction with the leaky
    `year_duration` global from landmine 6) -- for every nak in 0..26, and
    compares against our own `dasa.starting_lord(nak)`. This *runs* both
    implementations rather than reading pyjhora's source and eyeballing the
    formula, per CLAUDE.md's explicit instruction for this check.
    """
    print("=" * 78)
    print("QUESTION 2: which remainder of count-from-Krttika / 9 maps to")
    print("which starting lord? (exhaustive, all 27 nakshatras)")
    print("=" * 78)
    print(
        "Our engine: offset = (naksatra_index - KRTTIKA_INDEX) % 9, indexing "
        "into (Sun, Moon, Mars, Rahu, Jupiter, Saturn, Mercury, Ketu, Venus). "
        "pyjhora: vimsottari.vimsottari_adhipati(nak), called directly for "
        "every nak, not read from source.\n"
    )
    mismatches = []
    for nak in range(27):
        ours = dasa_mod.starting_lord(nak)
        theirs_id = J.vimsottari.vimsottari_adhipati(nak)
        theirs = PYJHORA_ID_TO_GRAHA[theirs_id]
        match = ours is theirs
        if not match:
            mismatches.append((nak, ours, theirs))
        flag = "" if match else "  <-- MISMATCH"
        print(f"  nak={nak:2d} {NAKSATRA_NAMES[nak]:18s} ours={ours.value:4s} pyjhora={theirs.value:4s}{flag}")
    print()
    if mismatches:
        print(f"  ANSWER: DISAGREE on {len(mismatches)}/27 nakshatras -- see MISMATCH rows above.")
    else:
        print("  ANSWER: our +9-remainder convention AGREES with pyjhora on all 27/27 nakshatras.")
    print()
    return not mismatches


def report_d9_third_source(J: SimpleNamespace) -> bool:
    """Question 3: does a *third*, independently-written implementation
    agree with our D9 (navamsa) starting-sign rule?

    Our D9 (`sodasavarga._d9_navamsa`, BPHS 6.12) already rests on two
    independent derivations agreeing: BJ 1.06+1.14 solved as a constraint on
    the trine table (`rasi.md`), and BPHS 6.12 stated outright
    (`sodasavarga.md`). This is the question CLAUDE.md's Parity section for
    this extension asks to be answered "explicitly and prominently" -- a
    third, independently-written implementation would make D9 the
    best-attested rule in the project.

    Exhaustive over sign x degree (every 0.1 deg, 0-29.9, all 12 signs --
    3600 points), run through `charts.navamsa_chart` with `chart_method=1`
    (landmine 8) on a synthetic single-planet chart, not read from source or
    sampled from a battery of real charts.
    """
    print("=" * 78)
    print("QUESTION 3: does pyjhora (a third, independent implementation)")
    print("agree with our D9 (navamsa) starting-sign rule (BPHS 6.12)?")
    print("=" * 78)
    print(
        "Exhaustive sweep: all 12 signs x every 0.1 deg (3600 points), through "
        "charts.navamsa_chart(pp, chart_method=1) -- 'Traditional Parasara', "
        "verified as the 0-mismatch chart_method for every sign-returning "
        "varga (see landmine 8) -- against sodasavarga.varga_of(lon, 9).\n"
    )
    mismatches = []
    tested = 0
    for sign in range(12):
        for deci in range(300):
            deg = deci / 10.0
            lon = sign * 30.0 + deg
            ours = sodasavarga.varga_of(lon, 9).sign_index
            pp = [("L", (0, 0.0)), (0, (sign, deg))]
            result = J.charts.navamsa_chart(pp, chart_method=1)
            theirs = dict(result)[0][0]
            tested += 1
            if theirs != ours:
                mismatches.append((sign, deg, ours, theirs))
    if mismatches:
        print(f"  {len(mismatches)}/{tested} points disagree, e.g.:")
        for sign, deg, ours, theirs in mismatches[:10]:
            print(f"    sign={sign:2d} deg={deg:5.1f}: ours={ours} pyjhora={theirs}")
        print(f"\n  ANSWER: DISAGREE on {len(mismatches)}/{tested} points tested.")
    else:
        print(
            f"  ANSWER: AGREES with our D9 rule on all {tested}/{tested} points "
            "tested -- a third, independently-written implementation "
            "(pyjhora, from P.V.R. Narasimha Rao's book) confirms the same "
            "navamsa starting-sign table BJ 1.06+1.14 (rasi.md) and BPHS 6.12 "
            "(sodasavarga.md) already independently agreed on. D9 now rests "
            "on three independent derivations, not two."
        )
    print()
    return not mismatches


def report_mulatrikona_convention(J: SimpleNamespace) -> bool:
    """Which text's mulatrikona reading -- BPHS 3.51-54's degree-arc, or BJ
    1.14's whole-sign-only reading -- does pyjhora actually use?

    CLAUDE.md's brief for this extension is explicit that this must be
    established, not assumed, before any dignity diff is trusted:
    `ChartConfig.mulatrikona_source` defaults to `"bphs_arc"`; pyjhora might
    use the coarser BJ reading, or a third convention entirely. Answered
    here by reading pyjhora's *data* (`jhora/const.py`), not its code path,
    and cross-checked against both of our own tables directly -- no
    battery, no synthetic sweep, because this a plain data comparison.
    """
    print("=" * 78)
    print("Which mulatrikona convention does pyjhora use -- BPHS's degree-arc")
    print("(our default, mulatrikona_source='bphs_arc') or BJ's sign-only?")
    print("=" * 78)
    arc_matches = 0
    sign_matches = 0
    for graha in CLASSICAL_SEVEN:
        pid = GRAHA_TO_PYJHORA_ID[graha]
        ours_arc = dignity.MULATRIKONA_ARC[graha]
        theirs_sign, theirs_start, theirs_end = J.const.moola_trikona_range_of_planets[pid]
        arc_ok = (
            theirs_sign == ours_arc.rasi_index
            and theirs_start == ours_arc.start_degree
            and theirs_end == ours_arc.end_degree
        )
        arc_matches += arc_ok
        theirs_bj_sign = J.const.moola_trikona_of_planets[pid]
        sign_ok = theirs_bj_sign == dignity.MULATRIKONA_SIGN[graha]
        sign_matches += sign_ok
        print(
            f"  {graha.value:4s}: ours arc=({ours_arc.rasi_index},"
            f"{ours_arc.start_degree}-{ours_arc.end_degree})  "
            f"pyjhora moola_trikona_range=({theirs_sign},{theirs_start}-{theirs_end}) "
            f"{'OK' if arc_ok else '<-- DIFFERS'}"
        )
    print(
        f"\n  Degree-arc table (moola_trikona_range_of_planets): "
        f"{arc_matches}/7 match dignity.MULATRIKONA_ARC exactly.\n"
        f"  Whole-sign table (moola_trikona_of_planets): "
        f"{sign_matches}/7 match dignity.MULATRIKONA_SIGN.\n"
    )
    # A second, independent data table cross-check: pyjhora's degree-precise
    # exaltation table (used elsewhere for ucca, not mulatrikona) -- included
    # here because it is read from the same section of jhora/const.py and
    # strengthens the same "pyjhora reads degree-precise BPHS arcs, not just
    # BJ's whole-sign statements" conclusion.
    exalt_matches = sum(
        J.const.planet_deep_exaltation_longitudes[GRAHA_TO_PYJHORA_ID[g]]
        == dignity.EXALTATION[g].rasi_index * 30.0 + dignity.EXALTATION[g].degree
        for g in CLASSICAL_SEVEN
    )
    print(
        f"  (Cross-check: pyjhora's planet_deep_exaltation_longitudes matches "
        f"dignity.EXALTATION's rasi_index*30+degree exactly on {exalt_matches}/7 "
        "grahas too.)\n"
    )
    if arc_matches == 7:
        print(
            "  ANSWER: pyjhora uses BPHS 3.51-54's degree-arc convention -- "
            "identical to dignity.MULATRIKONA_ARC on all 7/7 classical grahas. "
            "This confirms ChartConfig.mulatrikona_source='bphs_arc' (our "
            "default) is the convention an independent implementation also "
            "chose, not BJ 1.14's coarser sign-only reading."
        )
    else:
        print(
            f"  ANSWER: pyjhora's degree-arc table matches ours on only "
            f"{arc_matches}/7 grahas -- see the DIFFERS rows above; do not "
            "assume 'bphs_arc' is confirmed without checking those."
        )
    print()
    return arc_matches == 7


def report_node_dignity_convention(J: SimpleNamespace) -> bool:
    """Rahu/Ketu dignity: a documented, structural divergence, reported
    plainly rather than forced into the per-chart battery (see
    `their_chart`'s dignity comment and `CLASSICAL_SEVEN`'s comment for why).

    `dignity.py` reads BPHS 46.35-36 as giving the nodes an exaltation sign
    and a mulatrikona sign (no degrees, no debilitation at all -- ch. 46 is
    the dasa chapter, not the main ch. 3 dignity treatment). pyjhora's
    `house_strengths_of_planets` rows 7 (Rahu) and 8 (Ketu) encode something
    different in shape, not just in value: read directly, not paraphrased,
    below. This is a discovery report, not a pass/fail -- it never returns
    False for "disagreement", because forcing one exit-worthy verdict out of
    a genuinely different model would misrepresent what was found. Always
    returns True (nothing here should block the exit code).
    """
    print("=" * 78)
    print("Rahu/Ketu dignity: how does pyjhora's model compare to BPHS 46.35-36?")
    print("=" * 78)
    for graha in (Graha.RAHU, Graha.KETU):
        pid = GRAHA_TO_PYJHORA_ID[graha]
        node = dignity.NODE_DIGNITY[graha]
        row = J.const.house_strengths_of_planets[pid]
        exalted_signs = [i for i, v in enumerate(row) if v == J.const._EXALTED_UCCHAM]
        debilitated_signs = [i for i, v in enumerate(row) if v == J.const._DEBILITATED_NEECHAM]
        owner_signs = [i for i, v in enumerate(row) if v == J.const._OWNER_RULER]
        bj_mulatrikona_sign = J.const.moola_trikona_of_planets[pid]
        print(f"  {graha.value}:")
        print(
            f"    ours (BPHS 46.35-36): ucca={node.ucca_rasi} "
            f"mulatrikona={node.mulatrikona_rasi} own={node.own_rasi} "
            f"own(kenacit)={node.own_rasi_kenacit}  -- no debilitation stated"
        )
        print(
            f"    pyjhora house_strengths_of_planets[{pid}]: "
            f"exalted={exalted_signs} debilitated={debilitated_signs} owner={owner_signs}"
        )
        print(f"    pyjhora moola_trikona_of_planets[{pid}] = {bj_mulatrikona_sign}")
        ucca_matches = node.ucca_rasi in exalted_signs
        mulatrikona_also_exalted = node.mulatrikona_rasi in exalted_signs
        invented_debilitation = bool(debilitated_signs)
        no_owner = not owner_signs
        kenacit_coincidence = bj_mulatrikona_sign == node.own_rasi_kenacit
        print(
            f"    -> ucca sign matches ours: {ucca_matches}; pyjhora also marks "
            f"our mulatrikona sign 'exalted' rather than a separate grade: "
            f"{mulatrikona_also_exalted}; pyjhora states a debilitation BPHS "
            f"does not: {invented_debilitation}; pyjhora gives no 'owner' sign "
            f"for the node (matches our refusal to reach SVAKSETRA for nodes): "
            f"{no_owner}; pyjhora's 'moolatrikona sign' data point coincides "
            f"with BPHS's own 'kenacit' alternate own-house reading rather "
            f"than the mulatrikona verse we read: {kenacit_coincidence}"
        )
    print(
        "\n  ANSWER: not a bug on either side -- pyjhora's node dignity is a "
        "differently-*shaped* model (it extends the classical seven's "
        "7th-from-exaltation debilitation rule to the nodes, and folds "
        "mulatrikona into a second 'exalted' sign rather than a separate "
        "grade), not merely a differently-sourced number. Our engine states "
        "only what BPHS 46.35-36 states (see dignity.py's module docstring) "
        "and does not extrapolate a debilitation the source never gives; "
        "this divergence is recorded here rather than reconciled."
    )
    print()
    return True


def report_graha_drsti_scheme(J: SimpleNamespace) -> bool:
    """Does pyjhora implement BJ 2.13's full four-grade graha-drsti scheme
    (quarter/half/three-quarter/full), or only a coarser subset?

    `const.graha_drishti` (read directly -- not `graha_drishti_from_chart`,
    which needs a full synthetic chart dict for no added information; the
    underlying table is the same either way, verified by cross-checking a
    handful of chart-driven calls against this table during development)
    lists, per graha id, which forward house-counts get a **full** aspect.
    Compared here against `drsti.GRAHA_DRSTI_HOUSE_COUNTS`/
    `GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS` restricted to the FULL grade --
    the only grade genuinely comparable, since pyjhora's table has no slot
    for quarter/half/three-quarter at all (confirmed empirically below, not
    assumed).
    """
    print("=" * 78)
    print("Does pyjhora implement BJ 2.13's full four-grade graha-drsti scheme,")
    print("or only the full-strength (7th + specialist) aspects?")
    print("=" * 78)
    mismatches = []
    for graha in CLASSICAL_SEVEN:
        pid = GRAHA_TO_PYJHORA_ID[graha]
        theirs_full = frozenset(J.const.graha_drishti[pid])
        ours_full = frozenset(
            count
            for count, strength in drsti_mod.GRAHA_DRSTI_HOUSE_COUNTS.items()
            if drsti_mod._strength_for_count(graha, count) == drsti_mod.DrstiStrength.FULL
        )
        match = theirs_full == ours_full
        if not match:
            mismatches.append((graha, ours_full, theirs_full))
        print(
            f"  {graha.value:4s}: ours full-aspect houses={sorted(ours_full)}  "
            f"pyjhora graha_drishti[{pid}]={sorted(theirs_full)}  "
            f"{'OK' if match else '<-- MISMATCH'}"
        )
    # Rahu/Ketu: neither BJ 2.13 nor BPHS 26.03-04 names them (drsti.py's own
    # module docstring); pyjhora's table has no entries for ids 7/8 at the
    # 7th-house-only default either -- confirmed here rather than assumed.
    node_rows = {pid: J.const.graha_drishti.get(pid) for pid in (7, 8)}
    print(f"\n  pyjhora graha_drishti for the nodes (ids 7,8): {node_rows}")
    print(
        "  (our engine casts no graha-drsti for Rahu/Ketu at all -- see "
        "drsti.py's module docstring; pyjhora's table entry of [7] for both "
        "is the same generic 7th-house default every other planet gets, "
        "not a stated node-specific rule either -- not treated as agreement "
        "or disagreement, since neither source names the nodes here.)\n"
    )
    print(
        "  ANSWER: pyjhora's const.graha_drishti has exactly one slot per "
        "graha -- the list of houses that receive a FULL aspect (the "
        "universal 7th, plus Saturn/Jupiter/Mars's BJ 2.13c specialist "
        "upgrade) -- and has **no representation at all** for the quarter/"
        "half/three-quarter grades our engine computes at the 3rd/10th, "
        "5th/9th and 4th/8th houses for every graha. This is a real, "
        "structural scope difference, not a value disagreement -- the part "
        "that is genuinely comparable (which houses get the FULL grade) "
        f"{'agrees on all 7/7 classical grahas' if not mismatches else f'disagrees on {len(mismatches)}/7 grahas -- see MISMATCH rows above'}."
    )
    print()
    return not mismatches


def report_rasi_drsti_scheme(J: SimpleNamespace) -> bool:
    """Does pyjhora have a rasi-drsti (BPHS ch. 8, sign-based aspect)
    counterpart at all? CLAUDE.md's brief for this extension flagged this as
    possibly absent (a Jaimini-flavoured doctrine with no BJ counterpart).
    It turns out pyjhora *does* implement it -- `house._get_raasi_drishti()`,
    a static, chart-independent table (verified: rebuilding it from an empty
    synthetic chart gives the identical table) -- compared here exhaustively
    against `drsti.rasi_drsti_targets` for all 12 rasis.
    """
    print("=" * 78)
    print("Does pyjhora implement rasi-drsti (BPHS ch. 8) at all -- and if so,")
    print("does it match our reconstruction (confidence: medium, see drsti.py)?")
    print("=" * 78)
    theirs_table = J.house._get_raasi_drishti()
    mismatches = []
    for rasi_index in range(12):
        ours = drsti_mod.rasi_drsti_targets(rasi_index)
        theirs = frozenset(theirs_table[rasi_index])
        match = ours == theirs
        if not match:
            mismatches.append((rasi_index, ours, theirs))
        flag = "" if match else "  <-- MISMATCH"
        print(f"  rasi={rasi_index:2d}: ours={sorted(ours)}  pyjhora={sorted(theirs)}{flag}")
    print()
    if mismatches:
        print(f"  ANSWER: pyjhora DOES implement rasi-drsti, but DISAGREES on "
              f"{len(mismatches)}/12 rasis -- see MISMATCH rows above.")
    else:
        print(
            "  ANSWER: pyjhora DOES implement rasi-drsti (contrary to this "
            "being merely possible per the brief) and AGREES with our BPHS "
            "ch. 8 reconstruction on all 12/12 rasis -- this is independent "
            "corroboration of a rule this project graded confidence: medium "
            "(a reconstruction from the general principle plus the "
            "drsti-cakra diagram, not a verse-by-verse enumeration)."
        )
    print()
    return not mismatches


# ------------------------------------------------------------------
# Battery: full-range strided sample, both node modes, varied geography
# ------------------------------------------------------------------

# name, latitude (N+), longitude (E+), IANA zone -- deliberately spans both
# hemispheres, both signs of longitude, and one high-latitude site where
# house-cusp arithmetic gets touchy (per the sibling project's own hard-won
# "the battery must stride across the full date range" lesson: a narrow
# battery once covered ~5 birth years and never reached the case that
# mattered -- the same discipline applies to geography here, not just dates).
PLACES = (
    ("Chennai, IN", 13.0878, 80.2785, "Asia/Kolkata"),
    ("New York, US", 40.7128, -74.0060, "America/New_York"),
    ("Sydney, AU", -33.8688, 151.2093, "Australia/Sydney"),
    ("Reykjavik, IS", 64.1466, -21.9426, "Atlantic/Reykjavik"),
    ("Cape Town, ZA", -33.9249, 18.4241, "Africa/Johannesburg"),
    ("Ushuaia, AR", -54.8019, -68.3030, "America/Argentina/Ushuaia"),
    ("Tromso, NO", 69.6492, 18.9553, "Europe/Oslo"),
    ("Singapore, SG", 1.3521, 103.8198, "Asia/Singapore"),
    ("Los Angeles, US", 34.0522, -118.2437, "America/Los_Angeles"),
    ("Auckland, NZ", -36.8485, 174.7633, "Pacific/Auckland"),
)

# Strided, not truncated: every year in range gets some coverage regardless
# of --count, because `battery()` strides evenly over the full product below
# rather than walking it in order from the start.
_YEARS = range(1900, 2101, 5)
_MONTHS = (1, 4, 7, 10)
_DAYS = (3, 17)
_TIMES = (
    (0, 15, 0), (3, 37, 0), (6, 52, 0), (9, 5, 0),
    (12, 22, 0), (15, 48, 0), (18, 3, 0), (21, 59, 0),
)
NODE_MODES = (True, False)  # landmine 3: exercise both, never just one


def battery(count: int):
    """`count` synthetic births, strided evenly across the full product of
    dates x times x places x node-modes -- see PLACES / _YEARS above."""
    dates = [datetime.date(y, m, d) for y in _YEARS for m in _MONTHS for d in _DAYS]
    combos = list(itertools.product(dates, _TIMES, PLACES, NODE_MODES))
    if count >= len(combos):
        return combos
    step = len(combos) / count
    return [combos[int(i * step)] for i in range(count)]


def _tz_offset_hours(tz_name: str, naive_dt: datetime.datetime) -> float:
    """The numeric UTC offset in force for `naive_dt` in `tz_name`, via the
    same stdlib `zoneinfo` mechanism `vedic/timeutil.py` uses -- so DST and
    historical offset changes are resolved identically on both sides (see
    the module docstring's Input Conventions section)."""
    zone = zoneinfo.ZoneInfo(tz_name)
    aware = naive_dt.replace(tzinfo=zone)
    return aware.utcoffset().total_seconds() / 3600.0


def our_chart(date, time_, place, use_true_node):
    _name, lat, lon, tz_name = place
    hh, mm, ss = time_
    # vargas=IMPLEMENTED_VARGAS (not the ChartConfig default of just D1/D9):
    # this battery diffs every varga we implement, per CLAUDE.md's Parity
    # section extension for this task, not only the default pair.
    # mulatrikona_source left at its default ("bphs_arc") -- pyjhora's own
    # data confirms that is the convention it also reads, see
    # `report_mulatrikona_convention`.
    config = ChartConfig(
        node_mode="true" if use_true_node else "mean",
        vargas=sodasavarga.IMPLEMENTED_VARGAS,
    ).validate()
    birth = BirthInput(
        moment=datetime.datetime(date.year, date.month, date.day, hh, mm, ss),
        tz_name=tz_name,
        latitude=lat,
        longitude=lon,
    )
    return cast(birth, config, ephe_path=EPHE_PATH)


def their_chart(J: SimpleNamespace, date, time_, place, use_true_node):
    name, lat, lon, tz_name = place
    hh, mm, ss = time_
    naive_dt = datetime.datetime(date.year, date.month, date.day, hh, mm, ss)
    offset = _tz_offset_hours(tz_name, naive_dt)

    set_node_mode(J, use_true_node)  # landmine 3, every sample

    dob = J.drik.Date(date.year, date.month, date.day)
    tob = (hh, mm, ss)
    place_obj = J.drik.Place(name, lat, lon, offset)
    jd = J.utils.julian_day_number(dob, tob)  # local-clock jd, NOT pre-subtracted

    lagna = J.drik.ascendant(jd, place_obj)  # [sign, deg_in_sign, nakshatra(1..27), pada]
    rc = J.charts.rasi_chart(jd, place_obj)  # [('L',(sign,deg)), (0,(sign,deg)), ...]
    retro = set(J.drik.planets_in_retrograde(jd, place_obj))  # excludes Sun/Moon

    positions = {pid: (sign, deg) for pid, (sign, deg) in rc if pid != "L"}
    lagna_sign = lagna[0]

    moon_sign, moon_deg = positions[1]
    moon_full_long = moon_sign * 30.0 + moon_deg
    nak_1based, pada, _rem = J.drik.nakshatra_pada(moon_full_long)

    _vim_bal, maha_rows = J.vimsottari.get_vimsottari_dhasa_bhukthi(
        jd,
        place_obj,
        dhasa_level_index=J.const.MAHA_DHASA_DEPTH.MAHA_DHASA_ONLY,
        dhasa_duration_type=J.const.DHASA_YEAR_DURATION.MEAN_SIDEREAL_YEAR,
    )

    dasa_lords = []
    dasa_start_ut_jd = []
    for lords, (y, m, d, fh), _dur in maha_rows:
        dasa_lords.append(PYJHORA_ID_TO_GRAHA[lords[0]])
        jd_local = J.swe.julday(y, m, d, fh)
        dasa_start_ut_jd.append(jd_local - offset / 24.0)

    # -- Vargas (divisional charts), landmines 8/9. Fed the *same* `rc` list
    # our own engine's D1 longitudes are drawn from -- the varga functions
    # below re-divide it, no re-derivation of the rasi chart itself. D1
    # included (trivially) for completeness against IMPLEMENTED_VARGAS.
    vargas: dict[int, dict] = {}
    for divisor in sodasavarga.IMPLEMENTED_VARGAS:
        if divisor == 1:
            vargas[divisor] = {pid_or_l: sign for pid_or_l, (sign, _deg) in rc}
            continue
        fn, method = VARGA_SIGN_FUNCS.get(divisor) or VARGA_LORD_FUNCS[divisor]
        result = fn(rc, chart_method=method)
        vargas[divisor] = {pid_or_l: sign for pid_or_l, (sign, _deg) in result}

    # -- Dignity, classical seven only (pyjhora ids 0-6, Sun..Saturn) -- see
    # CLASSICAL_SEVEN's comment for why the nodes are handled separately, by
    # a dedicated static report, not here.
    #
    # `house_strengths_of_planets` is a *single label per sign* table
    # (5=own, 4=exalted, ... 0=debilitated) -- it cannot represent a sign
    # that is simultaneously exalted-in-one-arc and owned-in-another, which
    # BPHS's degree-arcs allow and which actually happens for Mercury
    # (Kanya/Virgo: 0-15 exaltation, 15-20 mulatrikona, 20-30 own -- the
    # "triple-coincidence" case `dignity.py` names). Verified directly:
    # `house_strengths_of_planets[3][5]` (Mercury, Virgo) reads 5 (owner),
    # *not* 4 (exalted), even though degrees 0-15 of that same sign are
    # Mercury's genuine exaltation arc per pyjhora's own degree-precise
    # `planet_deep_exaltation_longitudes[3]=165.0` -- this table's own
    # single-label construction silently drops the exaltation fact there in
    # favour of ownership. So `ucca_sign`/`nica_sign` below are read from
    # the degree-precise longitude tables instead (reduced to sign
    # granularity), never from this collapsed table -- the fair comparison
    # is against our own `dignity.is_exalted`/`is_debilitated`, which are
    # equally raw, unranked, whole-sign facts (see that module's docstring:
    # "is_exalted" and friends are deliberately *not* priority-ranked the
    # way `dignity_state`'s single combined grade is; `is_own_sign` and
    # `is_mulatrikona_arc` are the same kind of raw fact). `own_sign` is
    # still read from `house_strengths_of_planets` because that field is
    # genuinely clean here -- ownership itself is never conflated away by
    # this table (Mercury's row does read 5 at *both* Gemini and Virgo, its
    # two own signs, matching `RASI_LORDS`).
    dignity_facts: dict[int, dict] = {}
    for pid in range(7):
        sign, deg = positions[pid]
        ucca_sign = sign == int(J.const.planet_deep_exaltation_longitudes[pid] // 30)
        nica_sign = sign == int(J.const.planet_deep_debilitation_longitudes[pid] // 30)
        dignity_facts[pid] = {
            "ucca_sign": ucca_sign,
            "nica_sign": nica_sign,
            "own_sign": J.const.house_strengths_of_planets[pid][sign]
            == J.const._OWNER_RULER,
            "mulatrikona_arc": J.utils.is_planet_in_moolatrikona(
                pid, (sign, deg), enforce_trikona_degrees=True
            ),
        }

    return {
        "lagna_sign": lagna_sign,
        "lagna_deg": lagna[1],
        "positions": positions,  # pid -> (sign, deg_in_sign)
        "retro": retro,  # set of pid
        "moon_naksatra": nak_1based - 1,  # -> 0-based, matches our convention
        "moon_pada": pada,
        "dasa_lords": dasa_lords,
        "dasa_start_ut_jd": dasa_start_ut_jd,
        "vargas": vargas,  # divisor -> {pid_or_'L': sign}
        "dignity": dignity_facts,  # pid (0-6) -> {ucca_sign, nica_sign, own_sign, mulatrikona_arc}
    }


def facts_ours(chart):
    out = {
        "lagna:sign": chart.lagna.index,
        "lagna:deg": chart.lagna.degrees_in_sign,
        "lagna:lon": chart.lagna.index * 30.0 + chart.lagna.degrees_in_sign,
        "moon:naksatra": chart.moon.naksatra.index,
        "moon:pada": chart.moon.naksatra.pada,
    }
    for gp in chart.grahas:
        code = gp.graha.value
        out[f"sign:{code}"] = gp.rasi.index
        out[f"deg:{code}"] = gp.rasi.degrees_in_sign
        out[f"lon:{code}"] = gp.rasi.index * 30.0 + gp.rasi.degrees_in_sign
        out[f"bhava:{code}"] = gp.bhava
        if gp.graha not in (Graha.SURYA, Graha.CANDRA):
            out[f"retro:{code}"] = gp.is_retrograde
    for i, graha in enumerate(gp.graha for gp in chart.dasa.mahadasas):
        out[f"dasa:lord:{i}"] = graha
    for i, md in enumerate(chart.dasa.mahadasas):
        if i == 0:
            continue  # birth-truncated on our side, not comparable -- see docstring
        out[f"dasa:start:{i}"] = md.start_jd

    # Vargas -- one sign (or lord, D2/D30) per divisor per graha plus lagna.
    # `chart.vargas` was populated for every `sodasavarga.IMPLEMENTED_VARGAS`
    # divisor because `our_chart()` passes `vargas=IMPLEMENTED_VARGAS`
    # explicitly (not the ChartConfig default of just D1/D9).
    for vc in chart.vargas:
        d = vc.divisor
        if vc.lagna.sign_index is not None:
            out[f"varga:D{d}:sign:Lagna"] = vc.lagna.sign_index
        else:
            out[f"varga:D{d}:lord:Lagna"] = vc.lagna.lord
        for gvp in vc.grahas:
            code = gvp.graha.value
            if gvp.placement.sign_index is not None:
                out[f"varga:D{d}:sign:{code}"] = gvp.placement.sign_index
            else:
                out[f"varga:D{d}:lord:{code}"] = gvp.placement.lord

    # Dignity -- classical seven only (see CLASSICAL_SEVEN). Deliberately the
    # *raw*, unranked accessors (`is_exalted`/`is_debilitated`/`is_own_sign`/
    # `is_mulatrikona_arc`), not `chart.dignity_of(...).grade` -- the ranked
    # grade collapses e.g. Mercury's Kanya (exaltation+mulatrikona+own all in
    # one sign) down to a single UCCA/MULATRIKONA/SVAKSETRA label the same
    # way pyjhora's own whole-sign strength table does (see `their_chart`'s
    # dignity comment) -- comparing two *different* collapsing rules against
    # each other would manufacture diffs neither side would call a bug. The
    # four raw facts below are independent and don't collapse.
    for gp in chart.grahas:
        if gp.graha not in CLASSICAL_SEVEN:
            continue
        code = gp.graha.value
        out[f"dignity:ucca_sign:{code}"] = dignity.is_exalted(gp.longitude, gp.graha)
        out[f"dignity:nica_sign:{code}"] = dignity.is_debilitated(gp.longitude, gp.graha)
        out[f"dignity:own_sign:{code}"] = dignity.is_own_sign(gp.longitude, gp.graha)
        out[f"dignity:mulatrikona_arc:{code}"] = dignity.is_mulatrikona_arc(
            gp.longitude, gp.graha
        )
    return out


def facts_theirs(theirs, lagna_sign):
    out = {
        "lagna:sign": theirs["lagna_sign"],
        "lagna:deg": theirs["lagna_deg"],
        "lagna:lon": lagna_sign * 30.0 + theirs["lagna_deg"],
        "moon:naksatra": theirs["moon_naksatra"],
        "moon:pada": theirs["moon_pada"],
    }
    for pid, (sign, deg) in theirs["positions"].items():
        graha = PYJHORA_ID_TO_GRAHA[pid]
        code = graha.value
        out[f"sign:{code}"] = sign
        out[f"deg:{code}"] = deg
        out[f"lon:{code}"] = sign * 30.0 + deg
        out[f"bhava:{code}"] = (sign - lagna_sign) % 12 + 1  # landmine 4: manual whole-sign
        if graha not in (Graha.SURYA, Graha.CANDRA):
            out[f"retro:{code}"] = pid in theirs["retro"]
    for i, lord in enumerate(theirs["dasa_lords"]):
        out[f"dasa:lord:{i}"] = lord
    for i, start_jd in enumerate(theirs["dasa_start_ut_jd"]):
        if i == 0:
            continue
        out[f"dasa:start:{i}"] = start_jd

    # Vargas -- pyjhora returns a sign for every divisor, including D2/D30
    # (see landmine 9); D2/D30 signs are converted to their `RASI_LORDS`
    # lord for comparison, since that -- not the specific sign pyjhora
    # picked -- is what BPHS actually states and what our own engine
    # reports for those two. Never the reverse: we do not invent a sign for
    # our own D2/D30 placements to match pyjhora's presentation.
    for d, mapping in theirs["vargas"].items():
        lord_varga = d in VARGA_LORD_FUNCS
        lagna_sign_d = mapping["L"]
        if lord_varga:
            out[f"varga:D{d}:lord:Lagna"] = RASI_LORDS[lagna_sign_d]
        else:
            out[f"varga:D{d}:sign:Lagna"] = lagna_sign_d
        for pid in range(9):
            code = PYJHORA_ID_TO_GRAHA[pid].value
            sign = mapping[pid]
            if lord_varga:
                out[f"varga:D{d}:lord:{code}"] = RASI_LORDS[sign]
            else:
                out[f"varga:D{d}:sign:{code}"] = sign

    # Dignity -- classical seven only, see `their_chart`'s dignity comment
    # for why `ucca_sign`/`nica_sign` are read from pyjhora's degree-precise
    # longitude tables rather than its collapsed whole-sign strength table.
    for pid, facts in theirs["dignity"].items():
        code = PYJHORA_ID_TO_GRAHA[pid].value
        out[f"dignity:ucca_sign:{code}"] = facts["ucca_sign"]
        out[f"dignity:nica_sign:{code}"] = facts["nica_sign"]
        out[f"dignity:own_sign:{code}"] = facts["own_sign"]
        out[f"dignity:mulatrikona_arc:{code}"] = facts["mulatrikona_arc"]
    return out


def _angle_diff_arcsec(a: float, b: float) -> float:
    diff = abs(a - b) % 360.0
    diff = min(diff, 360.0 - diff)
    return diff * 3600.0


def _values_agree(field, a, b):
    if field.startswith(("deg:", "lagna:deg", "lon:", "lagna:lon")):
        return _angle_diff_arcsec(a, b) <= DEG_TOLERANCE_ARCSEC
    if field.startswith("dasa:start:"):
        return abs(a - b) <= DASA_TOLERANCE_DAYS
    return a == b


def compare(ours, theirs):
    for field in sorted(set(ours) & set(theirs)):
        # "lon:*" / "lagna:lon" are internal-only -- full longitudes kept
        # solely so `_boundary_reason` can explain *other* diffs; never
        # reported as diffs in their own right (that's what "deg:"/
        # "lagna:deg" -- the degrees-in-sign CLAUDE.md actually asks for --
        # are for).
        if field == "lagna:lon" or field.startswith("lon:"):
            continue
        a, b = ours[field], theirs[field]
        if not _values_agree(field, a, b):
            yield field, a, b


def _varga_division_boundaries(divisor: int, sign_index: int) -> tuple[float, ...]:
    """Degrees-in-sign (0-30) where varga `divisor`'s internal divisions
    fall, for a longitude in `sign_index` -- equal-width (`30/divisor`) for
    every implemented varga except D30, whose BPHS 6.27 spans are unequal
    and depend on the sign's odd/even parity (mirrors
    `sodasavarga._D30_ODD_SPANS`/`_D30_EVEN_SPANS`, not re-imported since
    only the boundary *edges* are needed here, not the lords)."""
    if divisor == 30:
        odd = sign_index % 2 == 0  # sodasavarga._is_odd_sign's own convention
        return (0.0, 5.0, 10.0, 18.0, 25.0, 30.0) if odd else (0.0, 5.0, 12.0, 20.0, 25.0, 30.0)
    step = 30.0 / divisor
    return tuple(i * step for i in range(divisor + 1))


def _nearest_varga_boundary_arcsec(divisor: int, longitude: float) -> float:
    """Distance, in arcsec, from `longitude` to the nearest varga-`divisor`
    division edge (the rasi edge at degree 0/30 is always one of them) --
    the varga-chart analogue of a rasi/nakshatra cusp, below."""
    sign_index = int(longitude // 30.0) % 12
    degrees_in_sign = longitude - sign_index * 30.0
    boundaries = _varga_division_boundaries(divisor, sign_index)
    return min(abs(degrees_in_sign - b) for b in boundaries) * 3600.0


def _varga_boundary_reason(field, ours, theirs):
    """`_boundary_reason` specialised for `varga:D{d}:{sign,lord}:{code}`
    fields (see landmine 8/9's module-docstring note): a D30 division is 1
    degree wide and a D45 division 0.667 degrees -- a coin-flip invisible at
    the (30-degree-wide) rasi level is routine here, so this checks distance
    to the nearest *varga* division edge, not the rasi edge. Same source
    longitude on both sides (`lon:{code}`/`lagna:lon`) as every other
    boundary check in this file -- this is not a separate precision claim,
    just a finer ruler applied to the same two numbers.
    """
    _, d_part, _kind, code = field.split(":", 3)
    divisor = int(d_part[1:])
    lon_field = "lagna:lon" if code == "Lagna" else f"lon:{code}"
    if lon_field not in ours or lon_field not in theirs:
        return None
    nearest = min(
        _nearest_varga_boundary_arcsec(divisor, ours[lon_field]),
        _nearest_varga_boundary_arcsec(divisor, theirs[lon_field]),
    )
    if nearest <= DEG_TOLERANCE_ARCSEC:
        width = 30.0 / divisor
        return (
            f"D{divisor} division-boundary coin-flip: source longitude "
            f"{ours[lon_field]:.6f} (ours) / {theirs[lon_field]:.6f} (pyjhora) "
            f"sits {nearest:.3f} arcsec from a D{divisor} division edge "
            f"(each division ~{width:.4f} deg wide)"
        )
    return None


def _mulatrikona_boundary_reason(field, ours, theirs):
    """`_boundary_reason` specialised for `dignity:mulatrikona_arc:{code}`:
    BPHS 3.51-54's arcs (e.g. Mercury's Kanya 15-20) have internal edges of
    their own, on top of the ordinary 30-degree rasi edge -- both are
    checked, whichever is nearer."""
    code = field.rsplit(":", 1)[-1]
    lon_field = f"lon:{code}"
    if lon_field not in ours or lon_field not in theirs:
        return None
    graha = next(g for g in CLASSICAL_SEVEN if g.value == code)
    arc = dignity.MULATRIKONA_ARC[graha]
    boundaries_arcsec = []
    for lon in (ours[lon_field], theirs[lon_field]):
        sign_index = int(lon // 30.0) % 12
        edges = [sign_index * 30.0, sign_index * 30.0 + 30.0]
        if sign_index == arc.rasi_index:
            edges += [
                sign_index * 30.0 + arc.start_degree,
                sign_index * 30.0 + arc.end_degree,
            ]
        boundaries_arcsec.append(min(abs(lon - e) for e in edges) * 3600.0)
    nearest = min(boundaries_arcsec)
    if nearest <= DEG_TOLERANCE_ARCSEC:
        return (
            f"mulatrikona-arc boundary coin-flip: source longitude "
            f"{ours[lon_field]:.6f} (ours) / {theirs[lon_field]:.6f} (pyjhora) "
            f"sits {nearest:.3f} arcsec from a BPHS 3.51-54 arc edge or rasi "
            f"cusp for {code} ({arc.citation})"
        )
    return None


def _boundary_reason(field, ours, theirs):
    """Is this categorical diff actually just two engines agreeing on the
    underlying continuous longitude but landing on opposite sides of a rasi
    or nakshatra cusp?

    This is a real, expected phenomenon, not a bug: two independently
    computed longitudes that agree to sub-arcsecond precision will, for a
    small fraction of charts, sit close enough to a 30-degree (rasi) or
    13d20' (nakshatra) boundary that a fraction-of-an-arcsecond difference
    puts them in different signs/nakshatras. Verified in this project's own
    2500-chart run: 2085-07-17 09:05 Auckland, node=mean -- ours=89.99978
    degrees, pyjhora=90.00000 degrees (0.78 arcsec apart, our own
    DEG_TOLERANCE_ARCSEC=2.0 comfortably covers it), landing the Sun in
    Mithuna (ours) vs Karkata (theirs). A real rule bug would not vanish
    when checked against the raw longitude, so this check is a legitimate
    way to separate the two rather than a way to hide a real one -- if the
    longitudes themselves disagree by more than tolerance, this returns
    None and the diff is reported as a normal (probably real) bug.

    Divisional-chart (`varga:`) and mulatrikona-arc (`dignity:mulatrikona_arc:`)
    fields delegate to their own, finer-grained boundary helpers above --
    everything else uses the rasi/nakshatra-cusp logic below, unchanged from
    the v1 script this extends (per CLAUDE.md's instruction to keep this
    classifier working and apply it to the new fields too).

    Returns an explanation string if this is a boundary case, else None.
    """
    if field.startswith("varga:D"):
        return _varga_boundary_reason(field, ours, theirs)
    if field.startswith("dignity:mulatrikona_arc:"):
        return _mulatrikona_boundary_reason(field, ours, theirs)

    lon_field = {
        "lagna:sign": "lagna:lon",
        "moon:naksatra": "lon:Moo",
        "moon:pada": "lon:Moo",
    }.get(field)
    if lon_field is None and field.startswith("sign:"):
        lon_field = "lon:" + field[len("sign:"):]
    if lon_field is None and field.startswith(
        ("dignity:ucca_sign:", "dignity:nica_sign:", "dignity:own_sign:")
    ):
        # Whole-sign dignity facts are exactly as rasi-cusp-sensitive as a
        # plain sign: field -- same source longitude, same 30-degree edge.
        lon_field = "lon:" + field.rsplit(":", 1)[-1]
    if lon_field is None and field.startswith("bhava:"):
        # bhava depends on both the graha's own sign and the lagna's --
        # either boundary explains a bhava diff.
        graha_lon_field = "lon:" + field[len("bhava:"):]
        for candidate in (graha_lon_field, "lagna:lon"):
            if candidate in ours and candidate in theirs:
                d = _angle_diff_arcsec(ours[candidate], theirs[candidate])
                if d <= DEG_TOLERANCE_ARCSEC:
                    return (
                        f"cascades from a rasi-cusp boundary case on {candidate} "
                        f"({ours[candidate]:.6f} vs {theirs[candidate]:.6f}, "
                        f"{d:.3f} arcsec apart)"
                    )
        return None
    if lon_field is None or lon_field not in ours or lon_field not in theirs:
        return None
    d = _angle_diff_arcsec(ours[lon_field], theirs[lon_field])
    if d <= DEG_TOLERANCE_ARCSEC:
        cusp = "nakshatra" if field.startswith("moon:") else "rasi"
        return (
            f"boundary case: underlying longitudes agree to {d:.3f} arcsec "
            f"({ours[lon_field]:.6f} vs {theirs[lon_field]:.6f}), straddling "
            f"a {cusp} cusp"
        )
    return None


# The literal, mandatory exit-nonzero list from CLAUDE.md's Parity section:
# lagna, the nine sign placements, nakshatra, pada, the mahadasha lord order.
# These are things every edition agrees about -- a diff here is our bug.
# Everything else `compare()` yields (degrees-in-sign, retrograde, bhava,
# dasa boundary dates) is reported as "flagged": genuinely worth looking at
# (e.g. a bulk flood of deg: diffs is exactly what a forgotten landmine-7
# fix would look like), but not proof of a rule bug on its own the way a
# sign/nakshatra/lord-order diff is.
#
# `varga:` and `dignity:` join this list for this extension: both were built
# to be directly, fairly comparable (chart_method pinned empirically for
# vargas; raw unranked accessors, not the priority-collapsed grade, for
# dignity -- see the comments at their construction sites), so a residual
# mismatch here is exactly as informative as a `sign:` mismatch, not a
# softer "informational" fact.
_HARD_PREFIXES = (
    "lagna:sign", "sign:", "moon:naksatra", "moon:pada", "dasa:lord:",
    "varga:", "dignity:",
)


def severity(field):
    if field.startswith(tuple(KNOWN_DIVERGENCES)):
        return "known"
    if field.startswith(_HARD_PREFIXES):
        return "bug"
    return "flagged"


def classify_chart_diffs(ours, theirs):
    """All (field, a, b, severity) for one chart, with boundary cases (see
    `_boundary_reason`) reclassified out of "bug"/"flagged" into "boundary"
    -- including the cascade where a Moon-nakshatra boundary case drags the
    entire mahadasha lord sequence and every boundary date with it (the
    starting lord depends on which nakshatra the Moon is in; if that itself
    is a coin flip between the two engines, every dasa: field downstream of
    it is not an independent bug)."""
    raw = list(compare(ours, theirs))
    fields = {f for f, _, _ in raw}
    moon_reason = None
    if "moon:naksatra" in fields:
        moon_reason = _boundary_reason("moon:naksatra", ours, theirs)

    out = []
    for field, a, b in raw:
        if field.startswith("dasa:") and moon_reason is not None:
            out.append((field, a, b, "boundary", f"cascades from Moon nakshatra {moon_reason}"))
            continue
        reason = _boundary_reason(field, ours, theirs)
        if reason is not None:
            out.append((field, a, b, "boundary", reason))
        else:
            out.append((field, a, b, severity(field), None))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=600, help="number of sampled charts")
    parser.add_argument("--show", type=int, default=12, help="examples per field")
    args = parser.parse_args()

    J = setup_pyjhora()

    q1_ok = report_mercury_seventeen(J)
    q2_ok = report_starting_lord_convention(J)
    q3_ok = report_d9_third_source(J)
    q4_ok = report_mulatrikona_convention(J)
    report_node_dignity_convention(J)  # discovery report, never exit-forcing
    q6_ok = report_graha_drsti_scheme(J)
    q7_ok = report_rasi_drsti_scheme(J)

    # Tallied by (field, severity), not by field alone: the same field can
    # be a real bug in one chart and a boundary artifact (see
    # `classify_chart_diffs`) in another, and conflating the two would
    # either hide a real bug behind a boundary explanation or vice versa.
    tally = collections.Counter()
    examples = collections.defaultdict(list)
    checked = 0
    skipped = []

    for date, time_, place, use_true_node in battery(args.count):
        try:
            theirs_raw = their_chart(J, date, time_, place, use_true_node)
        except swe.Error as exc:
            # Genuine finding, not a script bug: pyjhora's drik.ascendant()
            # hardcodes Placidus (hsys=b'P', not configurable through that
            # call) to locate the ascendant point itself, and Placidus cusps
            # are undefined under a circumpolar sun (verified: Tromso,
            # 69.65N, mid-January -- polar night). Our own engine's
            # houses_ex call requests hsys=b'W' (whole sign) for the same
            # jd/place and succeeds, because whole-sign houses need no cusp
            # trigonometry at all. This is exactly the "house calculations
            # get touchy at high latitude" case CLAUDE.md's Parity section
            # asked this battery to reach -- and reaching it, here, breaks
            # pyjhora, not us. Skip and count it rather than crash or hide it.
            skipped.append((date, time_, place, use_true_node, str(exc)))
            continue
        ours = facts_ours(our_chart(date, time_, place, use_true_node))
        theirs = facts_theirs(theirs_raw, theirs_raw["lagna_sign"])
        checked += 1
        node_label = "true" if use_true_node else "mean"
        for field, a, b, sev, reason in classify_chart_diffs(ours, theirs):
            key = (field, sev)
            tally[key] += 1
            if len(examples[key]) < args.show:
                line = (
                    f"{date} {time_[0]:02d}:{time_[1]:02d} {place[0]} "
                    f"(node={node_label}): ours={a} theirs={b}"
                )
                if reason:
                    line += f"\n          [{reason}]"
                examples[key].append(line)

    print("=" * 78)
    print(f"compared {checked} charts against pyjhora 4.8.7 "
          f"({sum(1 for _ in NODE_MODES)} node modes, {len(PLACES)} places)")
    if skipped:
        print(f"skipped {len(skipped)} charts: pyjhora's drik.ascendant() raised "
              f"swisseph.Error (hardcoded Placidus undefined under a circumpolar "
              f"sun -- see comment at the skip site). Examples:")
        for date, time_, place, use_true_node, msg in skipped[:5]:
            print(f"    {date} {time_} {place[0]} node={'true' if use_true_node else 'mean'}: {msg}")
    print("=" * 78)

    if not tally:
        print("no differences at all outside stated tolerances")
    else:
        buckets = collections.defaultdict(list)
        for (field, sev), n in tally.most_common():
            buckets[sev].append((field, n))

        for label in ("bug", "flagged", "boundary", "known"):
            rows = buckets.get(label, [])
            if not rows:
                continue
            print(f"\n=== {label.upper()} ({len(rows)} field/severity rows) ===")
            for field, n in rows:
                print(f"  {field:<20} {n:>6}/{checked}")
                for line in examples[(field, label)][:3]:
                    print(f"      {line}")

    bug_count = sum(n for (f, sev), n in tally.items() if sev == "bug")
    flagged_count = sum(n for (f, sev), n in tally.items() if sev == "flagged")
    boundary_count = sum(n for (f, sev), n in tally.items() if sev == "boundary")
    known_count = sum(n for (f, sev), n in tally.items() if sev == "known")

    print()
    print("=" * 78)
    print("SUMMARY")
    print("=" * 78)
    print(f"  charts compared:        {checked}")
    print(f"  charts skipped (pyjhora Placidus failure at high latitude): {len(skipped)}")
    print(f"  BUG diffs (exit-forcing): {bug_count}")
    print(f"  FLAGGED diffs (informational): {flagged_count}")
    print(f"  BOUNDARY diffs (both engines agree on the longitude to within "
          f"{DEG_TOLERANCE_ARCSEC}\", disagree only on which side of a cusp "
          f"it falls): {boundary_count}")
    print(f"  KNOWN diffs (documented, tolerance-absorbed): {known_count}")
    print(f"  Question 1 (Mercury=17): {'AGREES' if q1_ok else 'DISAGREES'}")
    print(f"  Question 2 (starting-lord convention, 27/27): {'AGREES' if q2_ok else 'DISAGREES'}")
    print(f"  Question 3 (D9 third-source confirmation): {'AGREES' if q3_ok else 'DISAGREES'}")
    print(f"  Question 4 (mulatrikona convention = bphs_arc): {'AGREES' if q4_ok else 'DISAGREES'}")
    print(f"  Question 6 (graha-drsti FULL-grade houses, 7/7 grahas): "
          f"{'AGREES' if q6_ok else 'DISAGREES'}")
    print(f"  Question 7 (rasi-drsti, 12/12 rasis): {'AGREES' if q7_ok else 'DISAGREES'}")

    return 1 if (bug_count or not (q1_ok and q2_ok and q3_ok and q4_ok and q6_ok and q7_ok)) else 0


if __name__ == "__main__":
    sys.exit(main())
