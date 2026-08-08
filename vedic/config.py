"""Configurable points where the classical texts do not decide the answer.

Per CLAUDE.md's "What the texts do not decide": ayanāṃśa, house division and
diagram layout are the three things a chart plotter must choose that no source
in this domain settles. This module covers the first two (the third,
`ChartConfig`-adjacent but belonging to `render.py`, is a later phase).
Phase 2 adds a fourth and fifth: `dasa_system` (BPHS 46.03 names Vimśottarī
"principal" only among twenty-odd alternatives, and it is absent from the
Bṛhajjātaka altogether) and `dasa_year_length` (BPHS 46.15-16 never states how
many days make up a daśā "year"). A sixth field, `ephemeris_mode`, is not a
jyotiṣa question at all but an engineering one -- see its own docstring.

Rule of thumb, inherited from a sibling chart-casting project: if a divergence
is documented in a source, it belongs here as a flag. If it is not documented,
it does not belong here at all -- hard-code it.

This module must **not** import `swisseph` -- see the ephemeris boundary in
CLAUDE.md. The string values below are translated into `SE_SIDM_*` /
`SE_MEAN_NODE` / `SEFLG_*` constants only inside `ephemeris.py`.
"""

import dataclasses

__all__ = ["ChartConfig", "DEFAULT_CONFIG"]


@dataclasses.dataclass(frozen=True)
class ChartConfig:
    ayanamsa: str = "lahiri"
    """Sidereal offset (ayanāṃśa) applied to every longitude in the chart.

    `ayanāṃśa` occurs 0 times in the BPHS and the Bṛhajjātaka (a *horā* text)
    does not address it either -- see [[ayanamsa]]. It belongs to the
    siddhānta tradition and, in practice, to modern computational standards,
    so this page (and this field) rest on Swiss Ephemeris documentation, not
    on a verse citation.

    "lahiri"       -- `SE_SIDM_LAHIRI` (1). **Default.** Fixes Citrā/Spica;
        adopted by the Indian Calendar Reform Committee; the de-facto standard
        for Indian government calendars and most Vedic software.
    "raman"        -- `SE_SIDM_RAMAN` (3). B. V. Raman's value; differs from
        Lahiri by roughly 1 degree -- large enough to move sign placements.
    "krishnamurti" -- `SE_SIDM_KRISHNAMURTI` (5). Also Citrā-based, the basis
        of KP practice; very close to Lahiri, differing by a few arc-minutes.
    "true_citra"   -- `SE_SIDM_TRUE_CITRA` (27). Citrā held *exactly* at 180
        degrees -- a "purist" variant, differing slightly from Lahiri's fixed
        definition.
    "lahiri_icrc"  -- `SE_SIDM_LAHIRI_ICRC` (46). A distinct Lahiri variant.
        [[ayanamsa]] is explicit that this must never be a silent substitute
        for plain "lahiri": treat it as its own option.

    These are competing standards, not degrees of correctness -- pick one,
    name it in every output (CLAUDE.md rule 2), and never mix it with another
    for planets, lagna, cusps, nakṣatra boundaries or daśā (rule 3).
    """

    node_mode: str = "mean"
    """Rāhu/Ketu definition. They are computed points, not bodies (BJ ch. 2
    names them but gives no signification, colour or gender for either --
    the classical text does not settle this), and the two definitions differ
    by up to ~1.5 degrees.

    "mean" -- `SE_MEAN_NODE` (10). **Default.** [[ayanamsa]] /
        chart-calculation-pipeline.md record that Indian practice
        predominantly uses the mean node.
    "true" -- `SE_TRUE_NODE` (11). Some software defaults to this instead.

    Ketu is always Rāhu + 180 degrees exactly -- there is no separate
    ephemeris body for it, mean or true.
    """

    house_system: str = "W"
    """Rāśi -> bhāva (house) scheme -- a decision neither BJ ch. 20 nor BPHS
    ch. 11 (titled *bhāva-viveka*, "discrimination of the bhāvas", but in
    fact silent on house division) makes. Verified across 11 Devanagari
    spelling variants of "house cusp" terminology -- 0 occurrences. See
    [[bhava]].

    "W" -- Whole sign. **Default and recommended.** Each rāśi *is* a bhāva;
        the lagna's own sign is house 1. Matches classical usage and the
        North/South Indian diagram styles, which assume it.
    "N" -- Whole signs *from 0 degrees Aries*. **A different scheme from
        "W"** -- house 1 always starts at sidereal 0 Aries regardless of
        where the lagna falls within its sign, rather than at the lagna's own
        sign boundary. Do not confuse the two.
    "S" -- Sripati, the indigenous Indian unequal system. Accepted but not
        exercised by this phase's tests.
    "P" -- Placidus, what KP practice uses. Accepted but not exercised by
        this phase's tests.
    "O" -- Porphyry. Present for completeness (`swehouse.c`).
    "B" -- Alcabitius. Present for completeness (`swehouse.c`).
    """

    dasa_system: str = "vimsottari"
    """Which daśā (life-period) scheme `dasa.py` computes -- step ⑧.

    BPHS 46.03 calls Vimśottarī "the principal one" (*mukhyā*) only *among
    many*: the same chapter goes on to name Aṣṭottarī, Ṣoḍaśottarī and over
    twenty further schemes, several gated on explicit chart conditions
    (BPHS 46.17, 46.23...) rather than used universally. And Vimśottarī is
    **absent from the Bṛhajjātaka entirely** -- 0 occurrences; Varāhamihira's
    own principal daśā (BJ ch. 7-8) is a wholly different, longevity-derived
    scheme. See [[dasa]]. So "Vimśottarī always" is not even BPHS's own
    position, let alone Varāhamihira's -- this field exists so the choice is
    named, not assumed.

    "vimsottari" -- **Default, and the only scheme this phase implements.**
        The 120-year cycle keyed off the Moon's birth nakṣatra (BPHS
        46.12-16).

    Per CLAUDE.md rule 2, the active daśā system must be reportable
    alongside the ayanāṃśa in every output.
    """

    dasa_year_length: str = "sidereal_mean"
    """How many mean solar days make up one daśā "year", for date arithmetic.

    Genuinely undecided by the sources: BPHS 46.15-16 gives period lengths
    in bare *years* and 46.16's balance rule in bare fractions -- neither
    verse states a day-count for one "year". Implementations disagree in
    practice (a fixed 360-day civil/*savana* year vs. a calendar-length
    year), and the choice shifts *every* daśā date in the output by weeks
    over a multi-decade span -- per CLAUDE.md's "what the texts do not
    decide", this is a flag, never a silent default.

    "sidereal_mean"    -- **Default.** 365.256363 days, the mean sidereal
        year -- chosen for internal consistency: every longitude in this
        engine is sidereal, not tropical, so a sidereal year keeps the
        whole chart on one astronomical basis.
    "civil_360"        -- 360.0 days exactly, a "savana"/civil year -- an
        even divisor of the 120-year total (43200 days exactly), used by
        some daśā software and pañcāṅga-adjacent reckoning for round
        arithmetic.
    "tropical_365_25"  -- 365.25 days, the Julian calendar year -- used by
        software that simply treats a daśā year as an ordinary calendar
        year.

    Independent implementations differ here; this is exactly the kind of
    divergence `parity_check.py` (a later phase) exists to surface, not
    something this phase can settle by reading further.
    """

    ephemeris_mode: str = "swieph"
    """Which Swiss Ephemeris calculation engine computes graha positions.

    Not a jyotiṣa open question -- a purely engineering one, included so the
    Moshier deviation is a measured, deliberate choice rather than an
    unnoticed accident. See CLAUDE.md rule 1: with no `.se1` data files
    present, `SEFLG_SWIEPH` **silently** falls back to Moshier, and the cost
    of not noticing is up to 2 arcsec on the Moon and 41 arcsec on the true
    node, over 1900-2100.

    "swieph" -- `SEFLG_SWIEPH` (2). **Default.** The full file-based Swiss
        Ephemeris, when `.se1` data files are available.
    "moseph" -- `SEFLG_MOSEPH` (4). The Moshier analytic ephemeris, valid
        without any data files, at reduced precision. Selecting this
        explicitly (rather than falling into it silently) is what
        `ephemeris.py`'s `rflags` guard exists to guarantee.
    """

    def validate(self) -> "ChartConfig":
        """Raise ValueError on an unknown option, so typos fail loudly."""
        allowed = {
            "ayanamsa": {"lahiri", "raman", "krishnamurti", "true_citra", "lahiri_icrc"},
            "node_mode": {"mean", "true"},
            "house_system": {"W", "N", "S", "P", "O", "B"},
            "dasa_system": {"vimsottari"},
            "dasa_year_length": {"sidereal_mean", "civil_360", "tropical_365_25"},
            "ephemeris_mode": {"swieph", "moseph"},
        }
        for field, options in allowed.items():
            value = getattr(self, field)
            if value not in options:
                raise ValueError(
                    f"ChartConfig.{field}={value!r} is not one of {sorted(options)}"
                )
        return self


DEFAULT_CONFIG = ChartConfig().validate()
