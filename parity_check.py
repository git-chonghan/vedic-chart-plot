#!/usr/bin/env python3
"""Cross-check this engine against an independent implementation (`pyjhora`).

Why this exists: every test in `tests/` reads the same wiki pages
(`/home/ubuntu/git-repo/my-llm-wiki/domains/vedic-astrology/`) the engine was
written from, so a systematic misreading of a rule passes all of them.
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
from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.naksatra import NAKSATRA_NAMES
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
    from jhora.horoscope.dhasa.graha import vimsottari
    from jhora.panchanga import drik
except ModuleNotFoundError as exc:  # pragma: no cover -- environment issue, not logic
    sys.exit(_missing_dependency_hint(exc))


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
        swe=swe, const=const, utils=utils, drik=drik, charts=charts, vimsottari=vimsottari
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
    config = ChartConfig(node_mode="true" if use_true_node else "mean").validate()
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

    return {
        "lagna_sign": lagna_sign,
        "lagna_deg": lagna[1],
        "positions": positions,  # pid -> (sign, deg_in_sign)
        "retro": retro,  # set of pid
        "moon_naksatra": nak_1based - 1,  # -> 0-based, matches our convention
        "moon_pada": pada,
        "dasa_lords": dasa_lords,
        "dasa_start_ut_jd": dasa_start_ut_jd,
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

    Returns an explanation string if this is a boundary case, else None.
    """
    lon_field = {
        "lagna:sign": "lagna:lon",
        "moon:naksatra": "lon:Moo",
        "moon:pada": "lon:Moo",
    }.get(field)
    if lon_field is None and field.startswith("sign:"):
        lon_field = "lon:" + field[len("sign:"):]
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
_HARD_PREFIXES = ("lagna:sign", "sign:", "moon:naksatra", "moon:pada", "dasa:lord:")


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

    return 1 if (bug_count or not q1_ok or not q2_ok) else 0


if __name__ == "__main__":
    sys.exit(main())
