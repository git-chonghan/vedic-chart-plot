"""Step ⑤: sidereal longitude -> rāśi (sign), plus rāśi's own attribute table.

Sidereal longitude / 30 degrees -> sign index 0-11, counted from **Meṣa**
(Aries). Per [[rasi]] (BJ 1.04, *rāśi-prabheda*): the twelve rāśis, "situated
in the circle" (*cakra-sthitāḥ*), begin with Meṣa and the asterism Aśvinī.
This definitional material is `confidence: high` on [[rasi]] -- directly and
unambiguously stated, unlike several of that page's *varga* (division) rules,
which had to be derived and are out of scope here (divisional charts are a
later phase; chart-calculation-pipeline.md's "what this domain still owes a
builder" lists dignity/varga as not needed for a D1 chart). **Divisional
(*varga*/navāṃśa) rules stay out of scope here too** -- v1 is the D1 chart
only.

`rasi_of()` (longitude -> sign) is pure arithmetic and uncontroversial, per
chart-calculation-pipeline.md ⑤ -- the only input that matters is which
ayanāṃśa produced the longitude (CLAUDE.md rule 3: one ayanāṃśa for
everything). The three per-rāśi attribute tables below (`RASI_LORDS`,
`RASI_QUALITY`, `RASI_TRIKONA`) are separate lookups a *report* needs, not
`rasi_of()`'s own arithmetic -- each carries its own provenance grade, per
[[rasi]], noted at its definition.
"""

from .types import Graha, RasiPlacement

__all__ = [
    "RASI_NAMES",
    "RASI_SPAN",
    "RASI_LORDS",
    "RASI_QUALITY",
    "RASI_TRIKONA",
    "TRIKONA_GROUPS",
    "rasi_of",
    "rasi_lord",
    "rasi_quality",
    "rasi_trikona",
]

RASI_SPAN = 30.0

# Mesa (Aries) first, per BJ 1.04. IAST, per [[rasi]]'s own table.
RASI_NAMES = (
    "Meṣa",       # Aries
    "Vṛṣabha",    # Taurus
    "Mithuna",    # Gemini
    "Karkaṭa",    # Cancer
    "Siṃha",      # Leo
    "Kanyā",      # Virgo
    "Tulā",       # Libra
    "Vṛścika",    # Scorpio
    "Dhanus",     # Sagittarius
    "Makara",     # Capricorn
    "Kumbha",     # Aquarius
    "Mīna",       # Pisces
)

# Sign lords (svamin), Mesa->Mina, per BJ 1.06's "gṛha-aṃśaka-pāḥ" verse,
# which gives the twelve sign-lords directly (and states they double as the
# navāṃśa-lord cycle, out of scope here). `confidence: high` on [[rasi]] --
# directly stated; each planet-name in the Sanskrit compound is unambiguous
# (e.g. two "earth-born" = Mars twice, "son of the Sun" = Saturn).
RASI_LORDS: tuple[Graha, ...] = (
    Graha.MANGALA,  # Mesa    -- Mars
    Graha.SUKRA,    # Vrsabha -- Venus
    Graha.BUDHA,    # Mithuna -- Mercury
    Graha.CANDRA,   # Karkata -- Moon
    Graha.SURYA,    # Simha   -- Sun
    Graha.BUDHA,    # Kanya   -- Mercury
    Graha.SUKRA,    # Tula    -- Venus
    Graha.MANGALA,  # Vrscika -- Mars
    Graha.GURU,     # Dhanus  -- Jupiter
    Graha.SHANI,    # Makara  -- Saturn
    Graha.SHANI,    # Kumbha  -- Saturn
    Graha.GURU,     # Mina    -- Jupiter
)

# cara (movable) / sthira (fixed) / dvisvabhava (dual) -- BJ 1.11 names the
# three qualities but, per [[rasi]], never lists them sign-by-sign; the
# standard repeating triad from Aries used here is `confidence: medium-high`
# -- assumed by the verse rather than spelled out in it, but independently
# cross-verified from two *other* verses in the same chapter (BJ 1.06 and
# BJ 1.14's vargottama rule, which only work under exactly this assignment).
RASI_QUALITY: tuple[str, ...] = (
    "cara",         # Mesa
    "sthira",       # Vrsabha
    "dvisvabhava",  # Mithuna
    "cara",         # Karkata
    "sthira",       # Simha
    "dvisvabhava",  # Kanya
    "cara",         # Tula
    "sthira",       # Vrscika
    "dvisvabhava",  # Dhanus
    "cara",         # Makara
    "sthira",       # Kumbha
    "dvisvabhava",  # Mina
)

# trikona (trine) groups with directional lordship -- BJ 1.11: "the lords
# beginning with East [are] Aries, Taurus, Gemini, Cancer, with their
# trikonas" (prag-adi isah kriya vrsa nryuk karkatah sa-tri-konah).
# `confidence: high` on [[rasi]] -- directly stated. Named by direction, as
# the verse does, not by classical element (Fire/Earth/Air/Water) -- that
# element gloss is not the wiki page's own vocabulary here.
RASI_TRIKONA: tuple[str, ...] = (
    "East",   # Mesa
    "South",  # Vrsabha
    "West",   # Mithuna
    "North",  # Karkata
    "East",   # Simha
    "South",  # Kanya
    "West",   # Tula
    "North",  # Vrscika
    "East",   # Dhanus
    "South",  # Makara
    "West",   # Kumbha
    "North",  # Mina
)

TRIKONA_GROUPS: dict[str, tuple[str, ...]] = {
    "East": ("Meṣa", "Siṃha", "Dhanus"),
    "South": ("Vṛṣabha", "Kanyā", "Makara"),
    "West": ("Mithuna", "Tulā", "Kumbha"),
    "North": ("Karkaṭa", "Vṛścika", "Mīna"),
}


def rasi_of(longitude: float) -> RasiPlacement:
    """The rāśi a sidereal `longitude` (degrees) falls in."""
    lon = longitude % 360.0
    index = int(lon // RASI_SPAN)
    if index == 12:  # pragma: no cover -- guards float rounding at 360.0
        index = 0
    degrees_in_sign = lon - index * RASI_SPAN
    return RasiPlacement(index=index, name=RASI_NAMES[index], degrees_in_sign=degrees_in_sign)


def rasi_lord(index: int) -> Graha:
    """The svāmin (lord) of rāśi `index` (0 = Meṣa .. 11 = Mīna). BJ 1.06."""
    return RASI_LORDS[index]


def rasi_quality(index: int) -> str:
    """`"cara"` / `"sthira"` / `"dvisvabhava"` for rāśi `index`. BJ 1.11,
    per-sign assignment derived -- see `RASI_QUALITY`'s comment."""
    return RASI_QUALITY[index]


def rasi_trikona(index: int) -> str:
    """`"East"` / `"South"` / `"West"` / `"North"` trikoṇa group for rāśi
    `index`. BJ 1.11."""
    return RASI_TRIKONA[index]
