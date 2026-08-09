"""Dignity: *ucca* (exaltation), *nīca* (debilitation), *mūlatrikoṇa*,
*svakṣetra* (own sign) -- pure functions over a sidereal longitude and a
`Graha`.

Per [[dignity]]: this is one of the rare cases in this domain where BJ and
BPHS *converge* rather than diverge on the headline fact -- both texts give
**exact degrees**, not just signs, for the seven classical grahas' ucca/nīca
(BJ 1.13's word-numerals, independently corroborated digit-for-digit by
Iyer's 1885 translation, and independently restated in BPHS's own
word-numerals at BPHS 3.49-50). Where they genuinely disagree is
**mūlatrikoṇa**: BJ 1.14 names the seven signs and stops; BPHS 3.51-54 alone
gives degree-arcs BJ never states. That disagreement is exposed here, not
smoothed over -- see `dignity_state`'s `mulatrikona_source` parameter and
`mulatrikona_sign`/`mulatrikona_arc`'s separate accessors.

**Svakṣetra is not restated here.** The lordship table itself belongs to
`rasi.py` (`RASI_LORDS`, BJ 1.06) -- this module only looks it up
(`own_signs`) and adds the mūlatrikoṇa/own split *within* a lorded sign that
[[dignity]] documents as this page's own addition to [[rasi]].

**Rāhu/Ketu get a narrower, separately-sourced treatment, not the classical
seven's.** Checked systematically on [[dignity]]: BJ has **0 occurrences** of
Rāhu/Ketu near ucca/tuṅga/nīca in any form. BPHS addresses them only at
46.35-36 -- in the daśā chapter (46.34: "so that their daśā results can be
known"), not the main dignity treatment (ch. 3) -- giving exaltation and
mūlatrikoṇa **signs only, no degrees, and no debilitation at all**. BPHS
even records its own alternate ("kenacit", "according to some") view for
their own-house assignment. Every function below that a classical graha
answers with a number the nodes simply do not have (`exaltation_degree`,
`debilitation_sign`/`degree`, `mulatrikona_arc`) raises `ValueError` for
Rāhu/Ketu rather than fabricating one -- and `dignity_state` (the combined
accessor) never promotes a node to SVAKSETRA, because the nodes' BPHS
own-house fact is weaker and differently sourced than the seven classical
grahas' BJ 1.06 lordship; see `node_own_signs` for that fact on its own
terms.

**One unresolved item, carried forward rather than papered over.** BPHS
3.50's word `akṣāḥ` (expected value 5, for Jupiter) is flagged on
[[dignity]] as **not confirmed** -- *akṣa* ("eye") is more commonly a
bhūta-saṃkhya word for 2 in the conventions the wiki author knows, not 5.
Jupiter's exaltation degree (5 deg, Karkaṭa) is encoded here from BJ 1.13 +
Iyer 1885 only, which the wiki grades `confidence: high` on its own; the
BPHS-side gap is recorded on `EXALTATION[Graha.GURU].bphs_confidence`
(`"unconfirmed"`) rather than silently assumed solid.

No I/O, no printing, no `swisseph` import (enforced project-wide by
`tests/test_ephemeris_boundary.py`).
"""

import dataclasses
import enum

from .rasi import RASI_LORDS, rasi_of
from .types import Graha

__all__ = [
    "DignityGrade",
    "ExaltationEntry",
    "MulatrikonaArc",
    "NodeDignity",
    "DignityState",
    "EXALTATION",
    "MULATRIKONA_SIGN",
    "MULATRIKONA_ARC",
    "NODE_DIGNITY",
    "DEGREE_TOLERANCE",
    "exaltation_sign",
    "exaltation_degree",
    "debilitation_sign",
    "debilitation_degree",
    "is_exalted",
    "is_debilitated",
    "is_at_exaltation_degree",
    "is_at_debilitation_degree",
    "own_signs",
    "is_own_sign",
    "mulatrikona_sign",
    "is_mulatrikona_sign",
    "mulatrikona_arc",
    "is_mulatrikona_arc",
    "node_own_signs",
    "dignity_state",
]


class DignityGrade(str, enum.Enum):
    """Strongest-applicable dignity grade at a longitude.

    Ranked per BJ 20.11's six-grade house-result fraction table (on
    [[bhava]], cross-linked not re-derived here) -- this page's four-item
    subset of it: *ucca* = full, *mūlatrikoṇa* = 3/4, *sva* (own) = 1/2,
    ... *nīca* = none. Friend's/enemy's-sign grades are out of scope (see
    module docstring's [[dignity]] "what the sources do not give" list) so
    are not modelled here. `NEUTRAL` is this module's own bookkeeping value
    for "none of the above applied" -- it is not itself a BJ 20.11 grade.

    ASCII values, not full IAST, per CLAUDE.md rule 6 / `rasi.py`'s
    `RASI_QUALITY` convention: these are stable identifiers, not display
    strings. A display layer wanting the diacritics (ucca, mūlatrikoṇa,
    svakṣetra, nīca) should map them the way `markdown.py` maps
    `RASI_QUALITY`'s `"dvisvabhava"` -- ASCII in code, IAST when shown.
    """

    UCCA = "ucca"
    MULATRIKONA = "mulatrikona"
    SVAKSETRA = "svaksetra"
    NICA = "nica"
    NEUTRAL = "neutral"


@dataclasses.dataclass(frozen=True)
class ExaltationEntry:
    """One classical graha's ucca/nīca row from [[dignity]] §A's full table."""

    rasi_index: int
    """Ucca rāśi, 0=Meṣa..11=Mīna. Nīca is always `(rasi_index + 6) % 12` --
    both texts state this as a general rule (BJ 1.13's *asta-nīcāḥ*; BPHS
    3.50's explicit *saptama-bhaṃ*), not worked out sign-by-sign."""
    degree: float
    """Degree (0-30) of deepest exaltation within `rasi_index`; nīca is at
    the identical degree in the opposite sign (BPHS 3.50: *taiḥ eva
    aṃśaiḥ*, "by those very same degrees")."""
    bj_word: str
    """The BJ 1.13 bhūta-saṃkhya (word-numeral) this degree is read from."""
    bj_confidence: str
    """`"high"` (direct/standard numeral value) or `"medium"` (a
    multiplicative reading the wiki author could not independently verify
    beyond Iyer's convergent digit-translation) -- [[dignity]] §A's own
    per-word grading."""
    bphs_word: str
    """The BPHS 3.49-50 word independently giving the same figure."""
    bphs_confidence: str
    """`"high"`, `"medium"`, or `"unconfirmed"` (Jupiter only -- see module
    docstring)."""
    citation: str


@dataclasses.dataclass(frozen=True)
class MulatrikonaArc:
    """One classical graha's BPHS 3.51-54 mūlatrikoṇa degree-arc.

    **BPHS-only.** BJ 1.14 gives the sign (see `MULATRIKONA_SIGN`) but no
    accompanying degree anywhere in BJ ch. 1 -- [[dignity]] §B is explicit
    this is "a genuine BJ/BPHS difference, not a mere elaboration."
    """

    rasi_index: int
    start_degree: float
    """Arc start, inclusive."""
    end_degree: float
    """Arc end, exclusive -- boundary convention matches `rasi_of`'s own
    lower-inclusive/upper-exclusive reading elsewhere in this package.
    BPHS's verses do not themselves state which side of 20 deg (etc.) is
    inclusive; this is this module's own arithmetic choice, analogous to
    `naksatra.py`'s documented 13 deg 20' derivation, not a verse-stated fact."""
    citation: str


@dataclasses.dataclass(frozen=True)
class NodeDignity:
    """Rāhu/Ketu's narrower BPHS 46.35-36 dignity facts -- sign only, no
    degrees, no debilitation. See module docstring."""

    ucca_rasi: int
    mulatrikona_rasi: int
    own_rasi: int
    """BPHS 46.35-36's primary own-house reading."""
    own_rasi_kenacit: int
    """BPHS's own named alternate ("kenacit", *according to some*) for the
    own-house assignment -- a disagreement the source itself records, per
    [[dignity]] §A's note that BPHS "records its own alternate view
    explicitly, exactly the kind of disagreement this domain records
    rather than flattens." Not attributed to a named school (unlike BJ's
    usual practice of naming dissenters)."""
    citation: str


@dataclasses.dataclass(frozen=True)
class DignityState:
    """The single strongest applicable dignity grade for one graha at one
    longitude -- `dignity_state`'s return value."""

    graha: Graha
    grade: DignityGrade
    rasi_index: int
    degrees_in_sign: float
    is_deepest: bool
    """True only when `grade` is UCCA or NICA *and* the longitude sits at
    the exact degree [[dignity]] §A's table gives, within the caller's
    tolerance. Always False for MULATRIKONA/SVAKSETRA/NEUTRAL and for
    Rāhu/Ketu (who have no stated degree in either source, classical or
    node)."""
    mulatrikona_basis: str | None
    """Which source decided a MULATRIKONA verdict:
    `"bphs_arc"` -- BPHS 3.51-54's degree-arc (classical seven, default).
    `"bj_sign"`  -- BJ 1.14's whole-sign reading (classical seven).
    `"bphs_sign_node"` -- BPHS 46.35's sign-only reading (Rāhu/Ketu; there
        is no second, finer source to choose between for the nodes).
    `None` when `grade` is not MULATRIKONA."""


# -- Exaltation / debilitation: classical seven, BJ 1.13 + BPHS 3.49-50 --
# Rasi indices per rasi.py's own order (0=Mesa..11=Mina). Nica sign/degree
# is *not* stored separately -- both texts give it as "the opposite sign,
# same degree" (see ExaltationEntry.rasi_index's docstring), computed by
# debilitation_sign()/debilitation_degree() below rather than duplicated.
EXALTATION: dict[Graha, ExaltationEntry] = {
    Graha.SURYA: ExaltationEntry(
        rasi_index=0,  # Mesa (Aries)
        degree=10.0,
        bj_word="dasa",
        bj_confidence="high",
        bphs_word="dasa",
        bphs_confidence="high",
        citation="BJ 1.13; BPHS 3.49-50",
    ),
    Graha.CANDRA: ExaltationEntry(
        rasi_index=1,  # Vrsabha (Taurus)
        degree=3.0,
        bj_word="sikhi",
        bj_confidence="high",
        bphs_word="trayah",
        bphs_confidence="high",  # cross-checked again at BPHS 3.51's try-amsah
        citation="BJ 1.13; BPHS 3.49-51",
    ),
    Graha.MANGALA: ExaltationEntry(
        rasi_index=9,  # Makara (Capricorn)
        degree=28.0,
        bj_word="manu-yuk",
        bj_confidence="medium",  # plausible multiplicative reading (manu=14 doubled), not
        # independently attested elsewhere in the wiki author's own pass
        bphs_word="astasvyah",
        bphs_confidence="medium",  # plausibly asta(8) + asvin(2) by place-value = 28
        citation="BJ 1.13; BPHS 3.49-50",
    ),
    Graha.BUDHA: ExaltationEntry(
        rasi_index=5,  # Kanya (Virgo)
        degree=15.0,
        bj_word="tithi",
        bj_confidence="high",
        bphs_word="tithyah",
        bphs_confidence="high",  # cross-checked again at BPHS 3.52's pancadasa-amsakah
        citation="BJ 1.13; BPHS 3.49-50, 52",
    ),
    Graha.GURU: ExaltationEntry(
        rasi_index=3,  # Karkata (Cancer)
        degree=5.0,
        bj_word="indriya",
        bj_confidence="high",
        bphs_word="aksah",
        # UNRESOLVED, per module docstring and [[dignity]]'s open questions:
        # aksa ("eye") more commonly encodes 2 in the wiki author's known
        # bhuta-samkhya conventions, not 5. The degree above rests on BJ
        # 1.13 + Iyer 1885 only -- not on this BPHS word. Do not "fix" this
        # confidence upward without a second edition or independent check.
        bphs_confidence="unconfirmed",
        citation="BJ 1.13 + Iyer 1885 (BPHS word aksah unconfirmed)",
    ),
    Graha.SUKRA: ExaltationEntry(
        rasi_index=11,  # Mina (Pisces)
        degree=27.0,
        bj_word="tri-navaka",
        bj_confidence="medium",  # 3x9=27, same multiplicative pattern as manu-yuk
        bphs_word="bhamitah",
        bphs_confidence="medium",  # plausibly bha ("asterism", conventionally 27) = 27
        citation="BJ 1.13; BPHS 3.49-50 (medium on bhamitah)",
    ),
    Graha.SHANI: ExaltationEntry(
        rasi_index=6,  # Tula (Libra)
        degree=20.0,
        bj_word="vimsati",
        bj_confidence="high",
        bphs_word="nakhah",
        bphs_confidence="high",
        citation="BJ 1.13; BPHS 3.49-50",
    ),
}

# -- Mulatrikona signs: all nine grahas. Classical seven from BJ 1.14 /
# BPHS 3.51-54's own sign column (identical signs, both texts); Rahu/Ketu
# from BPHS 46.35 (sign only -- BJ has 0 occurrences here too, per module
# docstring). `confidence: high` throughout for the *sign* -- see
# [[dignity]] §B; the *degree* is a wholly separate question, MULATRIKONA_ARC
# below, BPHS-only for the classical seven and simply absent for the nodes.
MULATRIKONA_SIGN: dict[Graha, int] = {
    Graha.SURYA: 4,     # Simha (Leo)      -- BJ 1.14
    Graha.CANDRA: 1,    # Vrsabha (Taurus) -- BJ 1.14
    Graha.MANGALA: 0,   # Mesa (Aries)     -- BJ 1.14
    Graha.BUDHA: 5,     # Kanya (Virgo)    -- BJ 1.14
    Graha.GURU: 8,      # Dhanus (Sagittarius) -- BJ 1.14
    Graha.SUKRA: 6,     # Tula (Libra)     -- BJ 1.14
    Graha.SHANI: 10,    # Kumbha (Aquarius) -- BJ 1.14
    Graha.RAHU: 2,      # Mithuna (Gemini) -- BPHS 46.35 only ("Yugma")
    Graha.KETU: 8,      # Dhanus (Sagittarius) -- BPHS 46.35 only ("Capa")
}

# -- Mulatrikona degree-arcs: classical seven ONLY, BPHS 3.51-54. No BJ
# counterpart (BJ 1.14 gives signs, no numerals -- checked the whole of BJ
# ch. 1) and no node counterpart (BPHS 46.35 gives Rahu/Ketu's mulatrikona
# sign only). Rasi indices match MULATRIKONA_SIGN above exactly for each
# graha -- BPHS gives no *different* sign, only an additional degree-arc
# carved out of the same one.
MULATRIKONA_ARC: dict[Graha, MulatrikonaArc] = {
    Graha.SURYA: MulatrikonaArc(4, 0.0, 20.0, "BPHS 3.51a"),
    # Moon: uniquely, the arc runs the *rest* of the exaltation sign itself
    # (Vrsabha), starting right where the exaltation degree (3 deg) ends --
    # not a separate own-sign remainder, since Vrsabha is not Moon's own
    # sign (Karkata is, per rasi.py's BJ 1.06 table). See [[dignity]] §B's
    # "The Moon and Mercury: two special cases" note.
    Graha.CANDRA: MulatrikonaArc(1, 3.0, 30.0, "BPHS 3.51b"),
    Graha.MANGALA: MulatrikonaArc(0, 0.0, 12.0, "BPHS 3.52a"),
    # Mercury: the unique triple-coincidence graha -- exaltation (0-15),
    # mulatrikona (15-20) and own (20-30) all fall in the same sign, Kanya.
    Graha.BUDHA: MulatrikonaArc(5, 15.0, 20.0, "BPHS 3.52b-53a"),
    Graha.GURU: MulatrikonaArc(8, 0.0, 10.0, "BPHS 3.53b"),
    Graha.SUKRA: MulatrikonaArc(6, 0.0, 15.0, "BPHS 3.54a"),
    Graha.SHANI: MulatrikonaArc(10, 0.0, 20.0, "BPHS 3.54b"),
}

# -- Rahu/Ketu: BPHS 46.35-36 only. Sign-only, no degrees, no debilitation
# at all (both left unstated in the source -- see module docstring). The
# own-house assignment carries BPHS's own recorded alternate ("kenacit").
# Note the apparent overlap this transcribes faithfully, not a bug: Ketu's
# own house (Vrscika/Scorpio, "ali") is the *same* sign as Ketu's own
# exaltation (also Vrscika) per the wiki's reading of BPHS 46.35-36 --
# surprising, but that is what the source as read says; not resolved
# further here (see [[dignity]]'s open questions).
NODE_DIGNITY: dict[Graha, NodeDignity] = {
    Graha.RAHU: NodeDignity(
        ucca_rasi=1,           # Vrsabha (Taurus)  -- BPHS 46.35
        mulatrikona_rasi=2,    # Mithuna (Gemini), "Yugma" -- BPHS 46.35
        own_rasi=10,           # Kumbha (Aquarius) -- BPHS 46.36
        own_rasi_kenacit=5,    # Kanya (Virgo), per "kenacit" -- BPHS 46.36
        citation="BPHS 46.35-36",
    ),
    Graha.KETU: NodeDignity(
        ucca_rasi=7,            # Vrscika (Scorpio) -- BPHS 46.35
        mulatrikona_rasi=8,     # Dhanus (Sagittarius), "Capa" -- BPHS 46.35
        own_rasi=7,             # Vrscika (Scorpio), "ali" -- BPHS 46.36
        own_rasi_kenacit=11,    # Mina (Pisces), per "kenacit" -- BPHS 46.36
        citation="BPHS 46.35-36",
    ),
}

DEGREE_TOLERANCE = 1e-6
"""Default float-comparison tolerance for `is_at_exaltation_degree`/
`is_at_debilitation_degree` -- an engineering constant, not a textual one."""


def exaltation_sign(graha: Graha) -> int:
    """Ucca rāśi index (0=Meṣa..11=Mīna) for `graha`.

    Classical seven: BJ 1.13 / BPHS 3.49-50. Rāhu/Ketu: BPHS 46.35 only.
    """
    entry = EXALTATION.get(graha)
    if entry is not None:
        return entry.rasi_index
    node = NODE_DIGNITY.get(graha)
    if node is not None:
        return node.ucca_rasi
    raise ValueError(f"no exaltation sign known for {graha!r}")


def exaltation_degree(graha: Graha) -> float:
    """Exact degree (0-30) of deepest exaltation within `exaltation_sign`.

    **Classical seven only.** BPHS 46.35 gives Rāhu/Ketu's exaltation
    *sign* only, never a degree -- raises rather than inventing one.
    """
    entry = EXALTATION.get(graha)
    if entry is None:
        raise ValueError(
            f"{graha!r} has no exaltation degree in the sources -- BPHS 46.35 "
            "gives sign only for Rahu/Ketu, and BJ has 0 occurrences of either "
            "node near ucca/tunga/nica"
        )
    return entry.degree


def debilitation_sign(graha: Graha) -> int:
    """Nīca rāśi index -- the 7th sign from ucca (BJ 1.13's *asta-nīcāḥ*;
    BPHS 3.50's explicit *saptama-bhaṃ*). **Classical seven only** -- BPHS
    46.35-36 states no debilitation sign or degree for Rāhu/Ketu at all;
    this does not extrapolate the "7th from exaltation" rule to them,
    since neither source states that extension.
    """
    entry = EXALTATION.get(graha)
    if entry is None:
        raise ValueError(
            f"{graha!r} has no debilitation sign stated -- BPHS 46.35-36 gives "
            "Rahu/Ketu's ucca/mulatrikona/own house only, no nica"
        )
    return (entry.rasi_index + 6) % 12


def debilitation_degree(graha: Graha) -> float:
    """Nīca degree -- identical to `exaltation_degree` (BPHS 3.50: *taiḥ
    eva aṃśaiḥ*, "by those very same degrees"). Classical seven only."""
    entry = EXALTATION.get(graha)
    if entry is None:
        raise ValueError(
            f"{graha!r} has no debilitation degree stated -- see debilitation_sign"
        )
    return entry.degree


def is_exalted(longitude: float, graha: Graha) -> bool:
    """Whole-sign exaltation membership.

    BJ 1.13 states *ucca* as a sign-level dignity (*tuṅgāḥ*, "these
    [signs] are exalted") with the accompanying degree marking the point
    of *deepest* exaltation within it, not a narrower qualifying band --
    the classical modern reading these sources support. See
    `is_at_exaltation_degree` for the peak point specifically.
    """
    return rasi_of(longitude).index == exaltation_sign(graha)


def is_debilitated(longitude: float, graha: Graha) -> bool:
    """Whole-sign debilitation membership -- classical seven only, see
    `debilitation_sign`."""
    return rasi_of(longitude).index == debilitation_sign(graha)


def is_at_exaltation_degree(
    longitude: float, graha: Graha, tolerance: float = DEGREE_TOLERANCE
) -> bool:
    """True only at the exact degree of deepest exaltation (§A's table).
    Classical seven only -- raises via `exaltation_degree` for Rāhu/Ketu."""
    placement = rasi_of(longitude)
    if placement.index != exaltation_sign(graha):
        return False
    return abs(placement.degrees_in_sign - exaltation_degree(graha)) <= tolerance


def is_at_debilitation_degree(
    longitude: float, graha: Graha, tolerance: float = DEGREE_TOLERANCE
) -> bool:
    """True only at the exact degree of deepest debilitation (§A's table).
    Classical seven only -- raises via `debilitation_degree` for Rāhu/Ketu."""
    placement = rasi_of(longitude)
    if placement.index != debilitation_sign(graha):
        return False
    return abs(placement.degrees_in_sign - debilitation_degree(graha)) <= tolerance


def own_signs(graha: Graha) -> tuple[int, ...]:
    """Svakṣetra: rāśi indices `graha` lords, looked up from
    `rasi.RASI_LORDS` (BJ 1.06) -- **not restated here**, per [[dignity]]'s
    own instruction that the lordship table belongs to [[rasi]].

    Rāhu/Ketu are never a `RASI_LORDS` entry (`rasi.py`'s own
    `test_no_rasi_lord_is_a_node` asserts this), so this is always `()` for
    the nodes -- their BPHS 46.36 "own house" is a distinct, weaker-sourced
    fact with a recorded alternate view; see `node_own_signs`.
    """
    return tuple(index for index, lord in enumerate(RASI_LORDS) if lord is graha)


def is_own_sign(longitude: float, graha: Graha) -> bool:
    """Svakṣetra membership -- see `own_signs`."""
    return rasi_of(longitude).index in own_signs(graha)


def mulatrikona_sign(graha: Graha) -> int:
    """BJ 1.14's mūlatrikoṇa sign (whole sign, no degree). Covers all nine
    grahas -- classical seven from BJ 1.14 / BPHS 3.51-54's sign column
    (identical); Rāhu/Ketu from BPHS 46.35 only."""
    return MULATRIKONA_SIGN[graha]


def is_mulatrikona_sign(longitude: float, graha: Graha) -> bool:
    """Whole-sign mūlatrikoṇa membership, BJ's own granularity (no
    degree-arc). See `is_mulatrikona_arc` for BPHS's finer degree-arc
    reading and the module docstring for why the two can disagree."""
    return rasi_of(longitude).index == mulatrikona_sign(graha)


def mulatrikona_arc(graha: Graha) -> MulatrikonaArc:
    """BPHS 3.51-54's mūlatrikoṇa degree-arc. **Classical seven only** --
    Rāhu/Ketu have a mūlatrikoṇa *sign* (BPHS 46.35) but no source states
    an arc for them; raises rather than fabricating one."""
    entry = MULATRIKONA_ARC.get(graha)
    if entry is None:
        raise ValueError(
            f"{graha!r} has no mulatrikona degree-arc -- BPHS 46.35 gives "
            "Rahu/Ketu's mulatrikona sign only, no degree-arc in this recension"
        )
    return entry


def is_mulatrikona_arc(longitude: float, graha: Graha) -> bool:
    """BPHS 3.51-54's degree-precise mūlatrikoṇa membership -- a real,
    citable disagreement with BJ 1.14 (sign only, see
    `is_mulatrikona_sign`). Boundary convention: `[start_degree,
    end_degree)`, matching `rasi_of`/`naksatra_of`'s own
    lower-inclusive/upper-exclusive convention -- BPHS's verses do not
    themselves state which side of the boundary is inclusive (see
    `MulatrikonaArc.end_degree`'s docstring).
    """
    arc = mulatrikona_arc(graha)
    placement = rasi_of(longitude)
    if placement.index != arc.rasi_index:
        return False
    return arc.start_degree <= placement.degrees_in_sign < arc.end_degree


def node_own_signs(graha: Graha) -> tuple[int, int]:
    """BPHS 46.35-36's own-house assignment for Rāhu/Ketu:
    `(own_rasi, own_rasi_kenacit)` -- the primary reading and BPHS's own
    named alternate ("kenacit", *according to some*).

    Deliberately **not** folded into `own_signs`/`RASI_LORDS`: this fact is
    BPHS-only, sits in the daśā chapter (46.34's own framing is for daśā
    results, not stated to extend to general chart dignity -- see module
    docstring), and BPHS itself records a disputed alternate for it --
    none of which is true of the seven classical grahas' svakṣetra
    lordship (BJ 1.06, corroborated with no disagreement by BPHS ch. 4).
    Raises for a non-node graha.
    """
    entry = NODE_DIGNITY.get(graha)
    if entry is None:
        raise ValueError(f"{graha!r} is not a node; own-house alternates apply only to Rahu/Ketu")
    return (entry.own_rasi, entry.own_rasi_kenacit)


def dignity_state(
    longitude: float,
    graha: Graha,
    *,
    mulatrikona_source: str = "bphs_arc",
    tolerance: float = DEGREE_TOLERANCE,
) -> DignityState:
    """The single strongest applicable dignity grade for `graha` at
    sidereal `longitude` -- combines every accessor above under one ranked
    priority (ucca > mūlatrikoṇa > svakṣetra > nīca > neutral, BJ 20.11).

    `mulatrikona_source` selects which text's mūlatrikoṇa reading decides
    the MULATRIKONA branch for the classical seven. **The BJ/BPHS
    divergence [[dignity]] §B records is a real disagreement, not a gap to
    silently paper over -- calling this function with each value on the
    same longitude is how a caller observes it directly through this API**
    (the wiki's own verification-checklist instruction):

    `"bphs_arc"` -- **default.** BPHS 3.51-54's explicit degree-arc. The
        only source with degrees.
    `"bj_sign"`  -- BJ 1.14's coarser whole-sign reading. For the five
        grahas whose mūlatrikoṇa sign is also (one of) their own sign(s)
        (Sun, Mars, Jupiter, Venus, Saturn), this reading assigns the
        *entire* sign to MULATRIKONA and never reaches SVAKSETRA there --
        BJ draws no finer line within the sign, unlike BPHS.

    Ignored for Rāhu/Ketu, who have exactly one mūlatrikoṇa source (BPHS
    46.35, sign only); `mulatrikona_basis` on the result is always
    `"bphs_sign_node"` for them regardless of the argument given.

    **A consequence worth stating plainly, not a bug**: because *ucca* is
    checked first and is itself whole-sign (see `is_exalted`'s docstring),
    a graha whose exaltation sign coincides with its mūlatrikoṇa/own sign
    (Mercury -- the unique triple-coincidence case, and the Moon, whose
    mūlatrikoṇa sign is its exaltation sign though not its own) reports
    UCCA for the *entire* sign here, not the finer BPHS 3-way split
    (exaltation/mūlatrikoṇa/own bands) that split still exists and remains
    reachable through `is_mulatrikona_arc`/`is_own_sign` individually.

    **Rāhu/Ketu never reach SVAKSETRA here** -- their BPHS 46.36 own-house
    fact is exposed only via `node_own_signs`, deliberately not folded into
    this combined accessor; see that function's docstring and the module
    docstring for why.
    """
    if mulatrikona_source not in ("bphs_arc", "bj_sign"):
        raise ValueError(
            f"mulatrikona_source={mulatrikona_source!r} must be 'bphs_arc' or 'bj_sign'"
        )

    placement = rasi_of(longitude)
    index = placement.index
    degrees = placement.degrees_in_sign
    is_node = graha in NODE_DIGNITY

    # 1. ucca -- BJ 1.13/BPHS 3.49-50 (classical seven); BPHS 46.35 (nodes)
    if index == exaltation_sign(graha):
        deepest = (not is_node) and is_at_exaltation_degree(longitude, graha, tolerance)
        return DignityState(graha, DignityGrade.UCCA, index, degrees, deepest, None)

    # 2. mulatrikona
    if is_node:
        if index == NODE_DIGNITY[graha].mulatrikona_rasi:
            return DignityState(
                graha, DignityGrade.MULATRIKONA, index, degrees, False, "bphs_sign_node"
            )
    elif mulatrikona_source == "bphs_arc":
        if is_mulatrikona_arc(longitude, graha):
            return DignityState(graha, DignityGrade.MULATRIKONA, index, degrees, False, "bphs_arc")
    else:  # "bj_sign"
        if is_mulatrikona_sign(longitude, graha):
            return DignityState(graha, DignityGrade.MULATRIKONA, index, degrees, False, "bj_sign")

    # 3. svaksetra -- classical seven only, via RASI_LORDS (BJ 1.06)
    if not is_node and index in own_signs(graha):
        return DignityState(graha, DignityGrade.SVAKSETRA, index, degrees, False, None)

    # 4. nica -- classical seven only; BPHS 46.35-36 states none for nodes
    if not is_node and index == debilitation_sign(graha):
        deepest = is_at_debilitation_degree(longitude, graha, tolerance)
        return DignityState(graha, DignityGrade.NICA, index, degrees, deepest, None)

    # 5. neutral -- none of the above; a bookkeeping value, not a BJ 20.11 grade
    return DignityState(graha, DignityGrade.NEUTRAL, index, degrees, False, None)
