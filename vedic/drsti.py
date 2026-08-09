"""Dṛṣṭi (aspect) -- two genuinely different systems, kept apart on purpose.

Per [[drsti]], jyotiṣa's aspect doctrine is not one rule but (at least)
three, spread across two texts. This module implements exactly two of them,
each behind its own function family, with **no shared "is aspected" boolean**
that would blend them -- that blending is exactly what [[drsti]] and
`_domain.md` warn against, and what BPHS itself refuses to do (BPHS 26.02
opens ch. 26 by naming the rāśi-based dṛṣṭi already given in ch. 8 and
explicitly contrasting it with the planet-based one it is about to give).

1. **graha-dṛṣṭi** (planet-centred, BJ 2.13; not BJ ch. 19 -- that chapter is
   *titled* *dṛṣṭi-phala* ("results of aspect") but is a results catalogue
   that presupposes 2.13's rule already known, and never restates it). BPHS
   26.03-04 gives a near-identical rule and explicitly attributes it to
   *pūrvācāryaiḥ* ("earlier teachers") rather than claiming it as new --
   [[drsti]] flags this as a **rare point of agreement** between BJ and
   BPHS; most comparisons across the two texts in this domain (daśā, bhāva)
   land on disagreement instead, which is why this one is worth noting here
   too. Distance-graded, counted forward from the aspecting graha's own rāśi
   (1st = own sign): 3rd & 10th = quarter, 5th & 9th (trikoṇa) = half, 4th &
   8th (caturasra) = three-quarter, 7th = full for every graha. Saturn
   (Śani/*ravija*), Jupiter (Guru/*amarejya*) and Mars (Maṅgala/*rudhira*)
   are each upgraded to a **full** aspect at one specific non-7th group --
   3rd&10th, 5th&9th, 4th&8th respectively -- per BJ 2.13's own word order
   (the three planet-names are stated in exactly the order that pairs them
   with the three groups just listed). `confidence: high`.
   **Asymmetric**: a graha in Meṣa aspects Makara (its 10th house from Meṣa
   -> quarter) but a graha in Makara aspects Meṣa with a *different*
   strength (Meṣa is Makara's 4th -> three-quarter, full if that graha is
   Mars). See `graha_drsti_strength`'s docstring and the worked test.

2. **rāśi-dṛṣṭi** (sign-centred, BPHS ch. 8 only). BJ has **zero**
   occurrences of any rāśi-dṛṣṭi vocabulary (*rāśi-dṛṣṭi*, *rāśi-vīkṣ-*,
   *rāśi-paśya-*, *abhimukha*, independently searched on [[drsti]]) -- this
   system has **no Bṛhajjātaka counterpart**. Keyed on sign modality
   (*cara*/*sthira*/*dvisvabhāva*, BJ's own terms per `rasi.py`), and
   **explicitly mutual** (BPHS 8.02b states both directions: "as a *cara*
   [sign sees] *sthira* ones, so a *sthira* one sees the *cara* ones").
   Derived here from BPHS 8.02-8.05 (the modality-pairing rule and its
   "excluding the one nearby" exclusion clause) plus the 8.06-8.09
   *dṛṣṭi-cakra* diagram, per [[drsti]]'s own reconstruction --
   `confidence: medium`. The wiki is explicit that this is *its own*
   derivation from the general principle and the diagram, not a
   verse-by-verse enumeration in BPHS's nine ch.-8 verses, and asks that it
   be checked against a commentary or second edition before being relied on
   for anything load-bearing.
   **Jaimini affinity** -- an editorial characterisation on [[drsti]] and
   [[bphs]] ("a Jaimini-flavoured doctrine absent from BJ's planetary
   dṛṣṭi"), *not* a label BPHS ch. 8 applies to itself (BPHS never uses the
   word "Jaimini" in this chapter -- `confidence: high` on that specific
   negative; `confidence: medium` on the affinity claim itself). Recorded in
   `RASI_DRSTI_SCHOOL_AFFINITY` below. Per `_domain.md`, Parāśarī and
   Jaimini technique must never be blended -- structurally enforced here by
   this system's functions never taking a `Graha` argument at all, so there
   is no planet-specific variant of rāśi-dṛṣṭi to confuse it with, and
   `graha_drsti*` and `rasi_drsti*` cannot be swapped by accident without a
   type/signature mismatch.

**The two systems can disagree outright, not just differ in mechanism.** A
graha (other than Saturn) sitting in Meṣa (Aries) aspects Makara
(Capricorn) with a quarter aspect under graha-dṛṣṭi (BJ 2.13 / BPHS
26.03-04: Makara is Meṣa's 10th). Under rāśi-dṛṣṭi, Meṣa and Makara are
*both* *cara* (movable) signs, and the rule pairs *cara* only with *sthira*
-- **no aspect exists between them at all**, regardless of what occupies
either sign. Both answers are correct for their own system; a caller must
pick one deliberately and never merge the two into a single
"aspected/not-aspected" boolean (see [[drsti]]'s "Engine notes").

**Not implemented -- BPHS's degree-precise *ati-sphuṭā* aspect (BPHS
26.05b-26.12).** [[drsti]] explicitly declined to reconstruct this dense,
multi-case numeric formula (a general procedure plus separate correction
terms for Saturn, Mars and Jupiter) rather than risk a wrong digit, and
grades it `confidence: low`. That is a recorded decision, not an oversight:
if BPHS's exact-degree aspect strength is ever wanted, it must be worked out
from a second edition or commentary, not invented here.

**What the sources do not give, and this module therefore does not
compute:**
- **No orb concept beyond the four-grade whole-sign scheme.** Neither BJ
  2.13 nor BPHS 26.03-04 describes anything like a Western-style "orb" (a
  tolerance window around an exact angle); the quarter/half/three-quarter/
  full scheme *is* the entire strength model at this level. Iyer's
  degree-interpolation gloss for BJ (`confidence: medium`, the translator's
  own expository addition, not BJ 2.13's wording) and BPHS's *ati-sphuṭā*
  (`confidence: low`, not implemented, see above) are the only continuous
  refinements [[drsti]] found, and neither is implemented here.
- **Rāhu and Ketu are never named in any dṛṣṭi verse in either text** (BJ
  2.13; BPHS 8.01-09; BPHS 26.01-13, per [[drsti]]'s direct search of all
  three passages). This module does not invent a rule for them:
  `graha_drsti` / `graha_drsti_strength` return no aspect for the nodes by
  an explicit check, not by silently falling through an unrelated branch --
  see `_NODES` below.

No I/O, no `swisseph` import -- this module works entirely in rāśi-index
space (0 = Meṣa .. 11 = Mīna, `rasi.py`'s own convention), never touching a
raw longitude or an ephemeris call. Enforced by
`tests/test_ephemeris_boundary.py`.
"""

import dataclasses
import enum

from .rasi import rasi_quality
from .types import Graha

__all__ = [
    "DrstiStrength",
    "GrahaDrstiAspect",
    "GRAHA_DRSTI_HOUSE_COUNTS",
    "GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS",
    "RASI_DRSTI_SCHOOL_AFFINITY",
    "graha_drsti",
    "graha_drsti_strength",
    "rasi_drsti_targets",
    "rasi_drsti_mutual",
]


class DrstiStrength(enum.Enum):
    """The four graha-dṛṣṭi grades, BJ 2.13 / BPHS 26.03-04. `confidence:
    high`. The enum value is the aspect's strength as a fraction of a full
    result (BJ 2.13's own *caraṇa-abhivṛddhitaḥ*, "by increasing quarter") --
    **not** the same fraction as BJ 19.09 / BPHS 3.59-60's separate
    dignity-based result-grading (see [[drsti]]'s "Engine notes"); do not
    conflate the two.
    """

    QUARTER = 0.25
    HALF = 0.5
    THREE_QUARTER = 0.75
    FULL = 1.0


@dataclasses.dataclass(frozen=True)
class GrahaDrstiAspect:
    """One graha-dṛṣṭi (BJ 2.13 / BPHS 26.03-04) aspect, from a graha sitting
    in `source_rasi` onto `target_rasi`. Produced only by `graha_drsti`,
    always in this source->target direction -- **asymmetric** by
    construction: the aspect this dataclass records does not imply, and is
    never used to compute, the reverse aspect (target's graha, if any,
    aspecting back onto source). See the module docstring's Meṣa/Makara
    example.
    """

    source_rasi: int
    """0-11 (Meṣa..Mīna) -- the aspecting graha's own rāśi."""
    target_rasi: int
    """0-11 (Meṣa..Mīna) -- the rāśi being aspected."""
    count_from_source: int
    """3, 4, 5, 7, 8, 9, or 10 -- BJ 2.13's own forward count from the
    graha's own sign (1st = own sign, per the module docstring's reading
    note)."""
    strength: DrstiStrength


# BJ 2.13 / BPHS 26.03-04: baseline strength by forward house-count from the
# aspecting graha's own rāśi (1st = own sign). Houses 1, 2, 6, 11, 12 are
# "not stated" in either verse -- per [[drsti]] this is treated as *no
# aspect*, not a zero-strength aspect, and they are deliberately absent from
# this table (see `graha_drsti_strength`'s `None` return for exactly these
# counts).
GRAHA_DRSTI_HOUSE_COUNTS: dict[int, DrstiStrength] = {
    3: DrstiStrength.QUARTER,
    10: DrstiStrength.QUARTER,
    5: DrstiStrength.HALF,
    9: DrstiStrength.HALF,
    4: DrstiStrength.THREE_QUARTER,
    8: DrstiStrength.THREE_QUARTER,
    7: DrstiStrength.FULL,
}

# BJ 2.13's ravija/amarejya/rudhira clause (== BPHS 26.04's
# śāni/jīva/kuja clause, credited there to pūrvācāryaiḥ): each of these three
# grahas gets a FULL aspect at one specific non-7th group, in place of the
# baseline grade above. `confidence: high`.
GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS: dict[Graha, frozenset[int]] = {
    Graha.SHANI: frozenset({3, 10}),  # Saturn / ravija -- BJ 2.13c
    Graha.GURU: frozenset({5, 9}),  # Jupiter / amarejya -- BJ 2.13c
    Graha.MANGALA: frozenset({4, 8}),  # Mars / rudhira -- BJ 2.13c
}

# Rahu/Ketu are never named in BJ 2.13, BPHS 8.01-09, or BPHS 26.01-13 (see
# module docstring). Not an assumption either way in the source -- this
# module's choice is to compute no graha-dṛṣṭi for them at all, rather than
# silently apply the seven-classical-graha rule to a graha the rule never
# names.
_NODES = frozenset({Graha.RAHU, Graha.KETU})


def _strength_for_count(graha: Graha, count: int) -> DrstiStrength:
    """Internal: baseline strength for `count`, upgraded to FULL if `graha`
    is one of the three BJ 2.13 / BPHS 26.04 specialists for that count."""
    if count in GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS.get(graha, frozenset()):
        return DrstiStrength.FULL
    return GRAHA_DRSTI_HOUSE_COUNTS[count]


def graha_drsti(graha: Graha, source_rasi_index: int) -> tuple[GrahaDrstiAspect, ...]:
    """The graha-dṛṣṭi (BJ 2.13 / BPHS 26.03-04) aspects cast by `graha`
    sitting in rāśi `source_rasi_index` (0 = Meṣa .. 11 = Mīna).

    Returns up to 7 `GrahaDrstiAspect`s (the 3rd, 4th, 5th, 7th, 8th, 9th and
    10th houses counted forward from `source_rasi_index`) -- never the 1st
    (own sign), 2nd, 6th, 11th or 12th, which BJ 2.13 does not state an
    aspect for (see `GRAHA_DRSTI_HOUSE_COUNTS`'s comment).

    Returns `()` for Rāhu/Ketu -- see `_NODES` above and the module
    docstring's "what the sources do not give."

    **Asymmetric.** This function answers "what does the graha in
    `source_rasi_index` aspect," not "what aspects `source_rasi_index`" --
    computing the reverse requires a separate call with the other graha's
    own rāśi as `source_rasi_index`, and will not in general give the same
    strengths (see module docstring).
    """
    if graha in _NODES:
        return ()
    return tuple(
        GrahaDrstiAspect(
            source_rasi=source_rasi_index,
            target_rasi=(source_rasi_index + count - 1) % 12,
            count_from_source=count,
            strength=_strength_for_count(graha, count),
        )
        for count in sorted(GRAHA_DRSTI_HOUSE_COUNTS)
    )


def graha_drsti_strength(
    graha: Graha, source_rasi_index: int, target_rasi_index: int
) -> DrstiStrength | None:
    """Does `graha`, sitting in `source_rasi_index`, aspect
    `target_rasi_index` under graha-dṛṣṭi (BJ 2.13 / BPHS 26.03-04) -- and if
    so, how strongly? `None` if there is no aspect (target is the 1st, 2nd,
    6th, 11th or 12th house from the graha, or `graha` is a node -- see
    `_NODES`).

    **Not symmetric.**
    `graha_drsti_strength(g, a, b) != graha_drsti_strength(g, b, a)` in
    general -- swap the arguments and you are asking a different question
    ("does a graha in `a` aspect `b`" vs "does a graha in `b` aspect `a`"),
    and BJ 2.13's rule answers them differently except at the mutual-7th
    (opposition) case. Contrast `rasi_drsti_mutual`, which is symmetric by
    construction.
    """
    if graha in _NODES:
        return None
    count = ((target_rasi_index - source_rasi_index) % 12) + 1
    if count not in GRAHA_DRSTI_HOUSE_COUNTS:
        return None
    return _strength_for_count(graha, count)


# BPHS ch. 8's own characterisation is not "Jaimini" (the word never occurs
# in the chapter, confidence: high on that negative); the affinity is this
# domain's editorial reading (confidence: medium), recorded here so callers
# label the technique rather than silently treat it as Parasari. Per
# `_domain.md`, Parasari and Jaimini technique must never be blended.
RASI_DRSTI_SCHOOL_AFFINITY = (
    "Jaimini (editorial characterisation on [[drsti]]/[[bphs]], confidence: "
    "medium -- BPHS ch. 8 never uses the word 'Jaimini' itself, confidence: "
    "high on that specific negative)"
)


def rasi_drsti_targets(rasi_index: int) -> frozenset[int]:
    """The rāśis (0-11, Meṣa..Mīna) that `rasi_index` sees under rāśi-dṛṣṭi
    (BPHS ch. 8) -- and, by the relation's mutuality (BPHS 8.02b), that see
    `rasi_index` back. `confidence: medium` -- see module docstring.

    Rule, per `rasi_quality` (BJ's own cara/sthira/dvisvabhāva modality, see
    `rasi.py`):
    - *cara* (movable) rāśis see every *sthira* (fixed) rāśi **except** the
      one immediately following them in zodiacal order (BPHS 8.03/8.05's
      "excluding the one nearby," read as zodiacal adjacency -- see
      [[drsti]] §B1 for why this reading was preferred over the alternative
      considered).
    - *sthira* rāśis see every *cara* rāśi **except** the one immediately
      preceding them.
    - *dvisvabhāva* (dual) rāśis see the other three *dvisvabhāva* rāśis,
      with **no exclusion** -- no two *dvisvabhāva* rāśis are ever zodiacally
      adjacent, so BPHS 8.03's exclusion clause has nothing to exclude here.

    A rāśi never aspects itself, and graha-dṛṣṭi's asymmetric "1st house"
    special-casing has no counterpart here -- rāśi-dṛṣṭi has no notion of a
    "1st house from" a rāśi at all, only pairwise modality relationships.
    """
    quality = rasi_quality(rasi_index)
    if quality == "cara":
        excluded = (rasi_index + 1) % 12
        return frozenset(
            i for i in range(12) if rasi_quality(i) == "sthira" and i != excluded
        )
    if quality == "sthira":
        excluded = (rasi_index - 1) % 12
        return frozenset(
            i for i in range(12) if rasi_quality(i) == "cara" and i != excluded
        )
    # dvisvabhava
    return frozenset(
        i for i in range(12) if rasi_quality(i) == "dvisvabhava" and i != rasi_index
    )


def rasi_drsti_mutual(rasi_a: int, rasi_b: int) -> bool:
    """Do `rasi_a` and `rasi_b` (0-11, Meṣa..Mīna) aspect each other under
    rāśi-dṛṣṭi (BPHS ch. 8)? **Symmetric by construction** -- unlike
    `graha_drsti_strength`, argument order does not matter here, because
    BPHS 8.02b states the relation runs both ways. This function never takes
    a `Graha` argument: rāśi-dṛṣṭi is a property of the two signs alone (see
    module docstring on why graha-dṛṣṭi and rāśi-dṛṣṭi cannot be swapped by
    accident through this API).
    """
    result = rasi_b in rasi_drsti_targets(rasi_a)
    # Mutuality invariant (BPHS 8.02b) -- both directions must agree by
    # construction of rasi_drsti_targets; this is a self-check, not a
    # separate rule.
    assert result == (rasi_a in rasi_drsti_targets(rasi_b))
    return result
