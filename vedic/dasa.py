"""Step ⑧: Vimśottarī mahā-/antar-daśā (BPHS 46.12-16).

**One system among many, chosen by `ChartConfig.dasa_system`.** Per
[[dasa]], BPHS 46.03 calls Vimśottarī "principal" (*mukhyā*) only *among
many* -- Aṣṭottarī, Ṣoḍaśottarī and over twenty further schemes follow in
the same chapter, several gated on explicit chart conditions rather than
used universally -- and Vimśottarī has **0 occurrences in the Bṛhajjātaka**;
Varāhamihira's own principal daśā (BJ ch. 7-8) is a different,
longevity-derived scheme. This module implements Vimśottarī only, because
that is what `ChartConfig.dasa_system`'s only current option names.

**The starting lord is computed, never looked up in a hard-coded
nakṣatra table.** [[naksatra]]'s verification checklist forbids importing
"Vimśottarī-lord attributions from general/modern nakṣatra lore" into this
codebase -- none of that pairing is in BJ ch. 16 or the BPHS material this
domain checked. So `starting_lord()` below implements the arithmetic BPHS
46.12-13 actually gives (lords assigned from Kṛttikā, running three times
through the 27 nakṣatras; count from Kṛttikā to the birth nakṣatra, divide
by 9, the remainder identifies the lord) rather than a name-keyed lookup
table copied from tradition.

**÷9 remainder convention -- a choice this module documents and a later
parity run adjudicates.** BPHS 46.13 says only "divide by 9, the remainder
identifies the lord" -- it does not spell out which remainder maps to which
position in the 9-lord cycle. This module's convention: number the birth
nakṣatra's *offset from Kṛttikā* (0 for Kṛttikā itself, 1 for the next
nakṣatra, ... , wrapping mod 27), then take that offset mod 9 as an index
directly into `VIMSOTTARI_LORD_ORDER` (0 = the first lord, Sun). This is
forced by the one sanity check [[dasa]] gives explicitly: "Kṛttikā is
nakṣatra 3 (1-indexed), and counting from Kṛttikā itself gives count 1,
which must map to the *first* lord" -- offset 0 (Kṛttikā minus itself) mod 9
= 0 = `VIMSOTTARI_LORD_ORDER[0]` = Sun, satisfying that check. No other
convention was tried and rejected to force this result -- this is the
direct arithmetic reading of "count inclusively from Kṛttikā, remainder
identifies the lord," and the wiki explicitly defers final confirmation to
an independent implementation (`parity_check.py`, a later phase) rather
than to more reading here.

**Period-length table (BPHS 46.15) carries an emendation.** The source
transcription checked in [[dasa]] prints *nava-candrā* (19) twice, which
cannot be right (the row would not sum to 120, and Mercury's period would
be missing). [[dasa]] emends the second occurrence to *sapta-candrā* (17)
on internal evidence: BPHS 46.20 uses exactly *sapta-candrāś ca* for 17 in
the unrelated Aṣṭottarī list, and 17 is exactly what makes this row sum to
the 120 that BPHS 46.14 derives one verse earlier. **This is an emendation,
not the text as transmitted** -- see the comment at `VIMSOTTARI_YEARS`
below, where changing this one number is a one-line edit, and
`tests/test_dasa.py` asserts the table sums to 120 so a future edit cannot
silently break that invariant. A later parity run against an independent
implementation (`parity_check.py`) is what actually settles this, not this
module.

**Antardaśā arithmetic is standard practice, not a wiki-stated rule.**
[[dasa]] §B4 records that BPHS devotes chapters 51-65 to *antardaśā* but
summarises them only as "results-level detail, not summarised here" -- the
proportional formula this module uses (an antardaśā's length is
`mahā_lord_years * antar_lord_years / 120`, sequenced from the mahādaśā
lord itself in the same cyclic order) is standard modern practice, carried
here the same way `naksatra.py` marks its 13°20' arithmetic as
derived-not-stated, not something BPHS 46 itself spells out verse by verse.

**Daśā-year length is a builder's choice -- see `ChartConfig.dasa_year_length`.**
BPHS 46.15-16 never states how many days make up one daśā "year"; different
implementations use a fixed 360-day civil year, a mean sidereal year, or an
ordinary calendar year, and the choice shifts every date in the output by
weeks over a multi-decade span. `DASA_YEAR_DAYS` below is this module's
lookup from the config string to a day-count; nothing here silently commits
to one answer.
"""

import datetime

from .config import ChartConfig, DEFAULT_CONFIG
from .naksatra import NAKSATRA_NAMES, NAKSATRA_SPAN
from .types import DasaPeriod, Graha, VimsottariDasa

__all__ = [
    "VIMSOTTARI_LORD_ORDER",
    "VIMSOTTARI_YEARS",
    "VIMSOTTARI_CYCLE_YEARS",
    "DASA_YEAR_DAYS",
    "KRTTIKA_INDEX",
    "starting_lord",
    "compute",
    "jd_to_datetime",
]

# BPHS 46.15's own row order, Sun first -- the daśā sequence order (BPHS
# 46.12's "running three times through the 27 nakshatras" cycles through
# exactly this 9-lord sequence). Derived from the period table, not a
# separately-remembered order.
VIMSOTTARI_LORD_ORDER: tuple[Graha, ...] = (
    Graha.SURYA,    # Sun
    Graha.CANDRA,   # Moon
    Graha.MANGALA,  # Mars
    Graha.RAHU,     # Rahu
    Graha.GURU,     # Jupiter
    Graha.SHANI,    # Saturn
    Graha.BUDHA,    # Mercury
    Graha.KETU,     # Ketu
    Graha.SUKRA,    # Venus
)

# BPHS 46.15, years per graha. Mercury = 17 is an EMENDATION, not the text
# as transmitted (see module docstring) -- the source prints "nava-candra"
# (19) twice, which cannot be right (duplicate value, row would not total
# 120, Mercury absent). [[dasa]] emends the second occurrence to
# "sapta-candra" (17) on internal evidence from BPHS 46.20's Ashtottari list
# and from BPHS 46.14's own derivation of 120. Change this one line if a
# second edition or parity run against an independent implementation
# disagrees; `test_dasa.py` asserts the row sums to 120 so an edit here
# cannot silently break that invariant.
VIMSOTTARI_YEARS: dict[Graha, float] = {
    Graha.SURYA: 6.0,
    Graha.CANDRA: 10.0,
    Graha.MANGALA: 7.0,
    Graha.RAHU: 18.0,
    Graha.GURU: 16.0,
    Graha.SHANI: 19.0,
    Graha.BUDHA: 17.0,  # EMENDED from a duplicated "nava-candra" (19) -- see above
    Graha.KETU: 7.0,
    Graha.SUKRA: 20.0,
}

VIMSOTTARI_CYCLE_YEARS = sum(VIMSOTTARI_YEARS.values())  # BPHS 46.14: 120

# BPHS 46.15-16 never states a day-count for one daśā "year" -- see
# `ChartConfig.dasa_year_length`'s docstring for why each of these exists.
DASA_YEAR_DAYS: dict[str, float] = {
    "sidereal_mean": 365.256363,
    "civil_360": 360.0,
    "tropical_365_25": 365.25,
}

# BJ ch. 16's walking order, per naksatra.py: Asvini=0, Bharani=1, Krttika=2.
KRTTIKA_INDEX = NAKSATRA_NAMES.index("Kṛttikā")


def starting_lord(naksatra_index: int) -> Graha:
    """BPHS 46.12-13's Kṛttikā-origin ÷9 rule -- the birth daśā lord.

    `naksatra_index` is the Moon's birth nakṣatra, 0-indexed from Aśvinī
    (`naksatra.naksatra_of(...).index`). See the module docstring for the
    ÷9 remainder convention this function commits to, and why it is a
    documented choice rather than a settled one.
    """
    offset = (naksatra_index - KRTTIKA_INDEX) % 9
    return VIMSOTTARI_LORD_ORDER[offset]


def _tile_mahadasas(
    start_lord: Graha, balance_years: float, span_years: float
) -> list[tuple[Graha, float]]:
    """The mahādaśā sequence from birth, in `VIMSOTTARI_LORD_ORDER`, until
    `span_years` of daśā-time is covered. The first entry uses
    `balance_years` (BPHS 46.16); later entries use each lord's full
    nominal years (`VIMSOTTARI_YEARS`); the final entry is clipped so the
    total is exactly `span_years` -- "a full 120-year cycle from birth ...
    the periods tile it exactly" ([[dasa]]'s guidance for a chart
    generator)."""
    order = VIMSOTTARI_LORD_ORDER
    idx = order.index(start_lord)
    remaining = span_years
    out: list[tuple[Graha, float]] = []

    length = min(balance_years, remaining)
    out.append((start_lord, length))
    remaining -= length
    idx += 1

    while remaining > 1e-9:
        lord = order[idx % len(order)]
        length = min(VIMSOTTARI_YEARS[lord], remaining)
        out.append((lord, length))
        remaining -= length
        idx += 1

    return out


def _antardasas(
    maha_lord: Graha,
    true_start_jd: float,
    display_start_jd: float,
    display_end_jd: float,
    days_per_year: float,
) -> tuple[DasaPeriod, ...]:
    """The antardaśās visible within one displayed mahādaśā window.

    Antardaśās are computed for the mahādaśā lord's *nominal* full period
    (`VIMSOTTARI_YEARS[maha_lord]`), tiled from `true_start_jd` -- which is
    earlier than `display_start_jd` exactly when the displayed mahādaśā is
    the birth-balance one (BPHS 46.16: part of it already elapsed before
    birth) and equal to it otherwise. Antardaśās are then clipped to
    `[display_start_jd, display_end_jd]`, which naturally drops the
    already-elapsed head of the birth mahādaśā and the not-yet-reached tail
    of a mahādaśā clipped for span reasons at the end of the listing --
    without treating either case specially.
    """
    order = VIMSOTTARI_LORD_ORDER
    start_idx = order.index(maha_lord)
    maha_years = VIMSOTTARI_YEARS[maha_lord]

    periods = []
    cursor = true_start_jd
    for i in range(len(order)):
        antar_lord = order[(start_idx + i) % len(order)]
        antar_years = (maha_years * VIMSOTTARI_YEARS[antar_lord]) / VIMSOTTARI_CYCLE_YEARS
        antar_start = cursor
        antar_end = antar_start + antar_years * days_per_year
        cursor = antar_end

        overlap_start = max(antar_start, display_start_jd)
        overlap_end = min(antar_end, display_end_jd)
        if overlap_end > overlap_start + 1e-6:  # drop sub-second slivers from float noise
            periods.append(
                DasaPeriod(
                    graha=antar_lord,
                    start_jd=overlap_start,
                    end_jd=overlap_end,
                    years=(overlap_end - overlap_start) / days_per_year,
                )
            )
    return tuple(periods)


def compute(
    moon_longitude: float,
    birth_jd_ut: float,
    config: ChartConfig = DEFAULT_CONFIG,
    span_years: float = VIMSOTTARI_CYCLE_YEARS,
) -> VimsottariDasa:
    """Step ⑧: cast the Vimśottarī daśā for a Moon longitude and birth epoch.

    `moon_longitude` is the sidereal Moon longitude (degrees, 0-360) --
    same convention as `naksatra.naksatra_of`. `birth_jd_ut` is the birth's
    UT Julian Day (`ChartMoment.jd_ut`'s convention). `span_years` is how
    much daśā-time to generate from birth; the default is one full 120-year
    cycle (BPHS 46.14), which [[dasa]] recommends since the periods tile it
    exactly.

    Only `config.dasa_system == "vimsottari"` is implemented; other values
    raise, rather than silently computing the wrong system.
    """
    config.validate()
    if config.dasa_system != "vimsottari":
        raise ValueError(
            f"dasa.compute only implements config.dasa_system='vimsottari', "
            f"got {config.dasa_system!r}"
        )
    days_per_year = DASA_YEAR_DAYS[config.dasa_year_length]

    lon = moon_longitude % 360.0
    naksatra_index = int(lon // NAKSATRA_SPAN)
    if naksatra_index == 27:  # pragma: no cover -- guards float rounding at 360.0
        naksatra_index = 0
    bhayata = lon - naksatra_index * NAKSATRA_SPAN  # arc of the nakshatra already traversed
    bhabhoga = NAKSATRA_SPAN  # the nakshatra's full arc (BPHS 46.16)

    lord = starting_lord(naksatra_index)
    nominal_years = VIMSOTTARI_YEARS[lord]
    elapsed_years = nominal_years * bhayata / bhabhoga  # BPHS 46.16
    balance_years = nominal_years - elapsed_years

    mahadasa_spec = _tile_mahadasas(lord, balance_years, span_years)

    mahadasas = []
    cursor_jd = birth_jd_ut
    for i, (maha_lord, years) in enumerate(mahadasa_spec):
        start_jd = cursor_jd
        end_jd = start_jd + years * days_per_year
        true_start_jd = start_jd - elapsed_years * days_per_year if i == 0 else start_jd
        antardasas = _antardasas(maha_lord, true_start_jd, start_jd, end_jd, days_per_year)
        mahadasas.append(
            DasaPeriod(
                graha=maha_lord,
                start_jd=start_jd,
                end_jd=end_jd,
                years=years,
                antardasas=antardasas,
            )
        )
        cursor_jd = end_jd

    return VimsottariDasa(
        starting_lord=lord,
        balance_years=balance_years,
        mahadasas=tuple(mahadasas),
    )


def jd_to_datetime(jd: float) -> datetime.datetime:
    """Julian Day Number (UT) -> UTC calendar date/time.

    Engineering, not a jyotiṣa rule: the inverse of the Meeus (*Astronomical
    Algorithms*, ch. 7) algorithm `timeutil.julian_day_ut` implements in the
    forward direction. Reimplemented here (not imported) because `dasa.py`
    is out of `timeutil.py`'s scope this phase and, like it, must not import
    `swisseph` -- only used to turn `DasaPeriod.start_jd`/`end_jd` into a
    human-readable date for reports/smoke tests.
    """
    jd = jd + 0.5
    z = int(jd)
    f = jd - z
    if z < 2299161:
        a = z
    else:
        alpha = int((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - alpha // 4
    b = a + 1524
    c = int((b - 122.1) / 365.25)
    d = int(365.25 * c)
    e = int((b - d) / 30.6001)
    day_frac = b - d - int(30.6001 * e) + f
    day = int(day_frac)
    frac = day_frac - day
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715

    hours_total = frac * 24.0
    hour = int(hours_total)
    minutes_total = (hours_total - hour) * 60.0
    minute = int(minutes_total)
    seconds_total = (minutes_total - minute) * 60.0
    second = int(seconds_total)
    microsecond = int(round((seconds_total - second) * 1e6))
    if microsecond >= 1_000_000:  # pragma: no cover -- guards float rounding at second boundary
        microsecond -= 1_000_000
        second += 1
    return datetime.datetime(
        year, month, day, hour, minute, second, microsecond, tzinfo=datetime.timezone.utc
    )
