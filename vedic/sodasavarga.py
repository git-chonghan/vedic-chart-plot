"""Divisional charts (*ṣoḍaśavarga*, "the sixteen vargas") -- BPHS ch. 6-7.

Per [[sodasavarga]]: BPHS 6.03-04 names sixteen *varga* (divisional-chart)
schemes and ch. 6 gives each one's starting-sign rule -- **except three**,
which the wiki flags as genuine, unresolved gaps in the recension it read:

* **D3 (dreṣkāṇa)** -- BPHS 6.08's own/5th/9th sign-mapping is stated with the
  qualifier *carādiṣu* ("in movable [signs]..."); whether it extends to
  fixed/dual signs is not confirmed by the verses the wiki had.
* **D27 (bhāṃśa)** -- BPHS 6.26's closing phrase (*meṣādi cara-bha-kramāt*)
  could not be confidently parsed into a definite starting-sign formula.
  Only the lord-list (the 27 nakṣatra-deities) is confirmed.
* **D60 (ṣaṣṭyaṃśa)** -- BPHS 6.33 gives an arithmetic formula whose divisor
  word (*yama-arka*) is not independently decoded.

This module implements the other **thirteen** -- D1, D2, D4, D7, D9, D10,
D12, D16, D20, D24, D30, D40, D45 -- and refuses the three gaps loudly
(`UnattestedVargaError`) rather than filling them from modern software, which
the wiki explicitly warns against: varga tables are freely available and
trivially easy to "confirm" against a wrong source.

**D2 (horā) and D30 (triṃśāṃśa) do not return a rāśi.** BPHS 6.06 and 6.27
state, in both cases, which *graha* (planet) is the division's lord --
Sun/Moon for horā, Mars/Saturn/Jupiter/Mercury/Venus for triṃśāṃśa -- and the
wiki is explicit that BPHS's own deity-class remark for horā is "a
deity-class label, not a further sign-mapping detail." Inventing a
Leo/Cancer-style sign assignment for these two would be exactly the kind of
uncited rule CLAUDE.md forbids ("never invent a rule from memory"), so
`varga_of` reports a `lord` (a `Graha`) for D2/D30 and leaves `sign_index`/
`sign_name` `None`, instead of guessing a sign. Every other implemented varga
*is* stated by BPHS as a starting **sign**, and returns one.

**Dreṣkāṇa lordship note (D3 is not implemented, but the disagreement is
worth recording near the rest of this material).** BPHS 6.08 names the
dreṣkāṇa-lords of a movable sign as three sages -- Nārada, Agastya, Durvāsā
-- not planets. BJ 1.11 (via [[rasi]]) instead gives the dreṣkāṇa-lords as
*planetary* lords: of the sign, its 5th, and its 9th. The sign-mapping
pattern (own/5th/9th) agrees between the two texts; who the "lords" are does
not. Per this domain's convention, that disagreement is recorded rather than
flattened into one answer -- see [[sodasavarga]]'s D3 section.

Provenance / confidence is carried per-varga in `VARGA_CONFIDENCE`, copied
from [[sodasavarga]]'s summary table -- not every implemented rule is
equally attested (D16's dual-sign start rests on reading the epithet
*aśvin* as Dhanus; D30's even-sign reversal mechanic rests on a reading of
*vyatyayāt* rather than a second explicit table).

Per CLAUDE.md: pure functions over longitudes, no I/O, no `swisseph` import.
`cara`/`sthira`/`dvisvabhāva` sign-quality comes from `vedic.rasi.RASI_QUALITY`
-- not restated here.
"""

import dataclasses

from .rasi import RASI_NAMES, RASI_QUALITY, rasi_of
from .types import Graha

__all__ = [
    "VargaPlacement",
    "UnattestedVargaError",
    "VARGA_NAMES",
    "VARGA_CONFIDENCE",
    "IMPLEMENTED_VARGAS",
    "UNATTESTED_VARGAS",
    "varga_of",
]


# -- Sign-index shorthands, Mesa=0 .. Mina=11, matching vedic.rasi.RASI_NAMES's
# own order (BJ 1.04). Named here purely for readability of the per-varga
# rules below -- not a second copy of RASI_NAMES's data, just index aliases.
_MESA, _VRSABHA, _MITHUNA, _KARKATA, _SIMHA, _KANYA = 0, 1, 2, 3, 4, 5
_TULA, _VRSCIKA, _DHANUS, _MAKARA, _KUMBHA, _MINA = 6, 7, 8, 9, 10, 11


class UnattestedVargaError(NotImplementedError):
    """Raised for a divisor (D3, D27, D60) whose starting-sign rule
    [[sodasavarga]] found it could not confidently read out of BPHS ch. 6.
    Deliberately refused rather than filled in from another (uncited)
    source -- see this module's docstring and [[sodasavarga]]'s Open
    Questions section for the specific textual reason, per divisor, in
    `UNATTESTED_VARGAS`.
    """


_UNATTESTED_MESSAGES: dict[int, str] = {
    3: (
        "D3 (dreskana): BPHS 6.07-08 states the own/5th/9th sign-mapping with "
        "the qualifier 'caradisu' (\"in movable [signs]\"); whether it extends "
        "to fixed/dual signs is not confirmed in the verses [[sodasavarga]] "
        "read. Not implemented -- see that page's D3 section and Open "
        "Questions rather than importing a modern software table."
    ),
    27: (
        "D27 (bhamsa/naksatramsa): BPHS 6.26's closing phrase ('mesadi "
        "cara-bha-kramat') could not be confidently parsed into a definite "
        "starting-sign formula by [[sodasavarga]]. Only the lord-list (the 27 "
        "nakshatra-deities, BPHS 6.24-26) is confirmed, not the sign-mapping "
        "arithmetic. Not implemented."
    ),
    60: (
        "D60 (sastyamsa/kalamsa): BPHS 6.33 gives an arithmetic formula whose "
        "divisor-word ('yama-arka') [[sodasavarga]] could not independently "
        "decode. Only the general 'counts forward from the planet's own sign' "
        "shape is confirmed, not the exact divisor. Not implemented."
    ),
}

UNATTESTED_VARGAS: dict[int, str] = dict(_UNATTESTED_MESSAGES)
"""Divisor -> reason, for the three BPHS-named vargas this module refuses to
compute. See `UnattestedVargaError`."""


# IAST varga names, per BPHS 6.03-04's own list (see [[sodasavarga]]'s "The
# sixteen -- names and divisors" table), keyed by divisor. Includes the three
# unattested ones too, so a caller can name what it's being refused.
VARGA_NAMES: dict[int, str] = {
    1: "Kṣetra",
    2: "Horā",
    3: "Dreṣkāṇa",
    4: "Turyāṃśa",
    7: "Saptāṃśa",
    9: "Navāṃśa",
    10: "Daśāṃśa",
    12: "Dvādaśāṃśa",
    16: "Ṣoḍaśāṃśa",
    20: "Viṃśāṃśa",
    24: "Catur-viṃśāṃśa",
    27: "Bhāṃśa",
    30: "Triṃśāṃśa",
    40: "Khavedāṃśa",
    45: "Akṣavedāṃśa",
    60: "Ṣaṣṭyaṃśa",
}

# Confidence grades, copied from [[sodasavarga]]'s "Summary table -- rule
# type at a glance" and per-varga sections -- not restated logic, just the
# provenance grade a caller needs to display alongside a computed placement.
VARGA_CONFIDENCE: dict[int, str] = {
    1: "n/a -- kṣetra is the sign itself, not a division",
    2: "high (BPHS 6.05-06)",
    3: "gap -- see UNATTESTED_VARGAS[3]",
    4: "high (BPHS 6.09)",
    7: "high (BPHS 6.10-11)",
    9: "high (BPHS 6.12) -- independently corroborated by rasi.md's "
    "BJ 1.06+1.14 derivation on all 12 signs",
    10: "high (BPHS 6.13-14)",
    12: "high (BPHS 6.15)",
    16: "high for cara/sthira starts, medium-high for the dvisvabhāva start "
    "(BPHS 6.16's 'aśvin' epithet read as Dhanus, cross-checked against D45)",
    20: "high (BPHS 6.17) -- all three starting signs are unambiguous plain "
    "names/epithets",
    24: "high (BPHS 6.22-23)",
    27: "gap -- see UNATTESTED_VARGAS[27]",
    30: "high on the lords and the odd-sign spans (BPHS 6.27, plain numeral "
    "words); medium specifically on the even-sign reversal mechanic "
    "(BPHS 6.27's 'vyatyayāt' is not spelled out digit-by-digit) -- "
    "independently corroborates rasi.md's BJ 1.07 figure either way",
    40: "high (BPHS 6.29)",
    45: "high (BPHS 6.31-32)",
    60: "gap -- see UNATTESTED_VARGAS[60]",
}


@dataclasses.dataclass(frozen=True)
class VargaPlacement:
    """One computed varga division for a longitude.

    Local to this module, per CLAUDE.md scope for this task -- not added to
    `vedic/types.py`.

    Exactly one of `sign_index`/`sign_name` or `lord` is populated:
    * Most vargas (D1, D4, D7, D9, D10, D12, D16, D20, D24, D40, D45) are
      stated by BPHS as landing on a **sign** -- `sign_index`/`sign_name` are
      set, `lord` is `None`.
    * D2 (horā) and D30 (triṃśāṃśa) are stated by BPHS as naming a **graha**
      lord for each division, not a sign -- `lord` is set, `sign_index`/
      `sign_name` are `None`. See this module's docstring.
    """

    divisor: int
    """Which varga -- e.g. `9` for navāṃśa (D9)."""
    division_index: int
    """0-based index of the division within the source sign (0 = the first
    division counting from 0 degrees)."""
    sign_index: int | None
    """0 (Meṣa) .. 11 (Mīna), the resulting rāśi -- `None` for D2/D30."""
    sign_name: str | None
    """IAST name of `sign_index`, or `None` to match it."""
    lord: Graha | None
    """The graha BPHS names for this division -- set only for D2/D30."""


def _is_odd_sign(sign_index: int) -> bool:
    """`True` for an *ayuji* (odd-numbered, 1-based) sign: Meṣa=1 is odd, so
    `sign_index` 0, 2, 4, ... (even 0-based index) are the odd signs."""
    return sign_index % 2 == 0


def _division_index(degrees_in_sign: float, division_count: int) -> int:
    """0-based index of the `division_count`-fold equal division
    `degrees_in_sign` (0-30) falls in. Used by every varga below except D30,
    whose spans are unequal (see `_d30_trimsamsa`)."""
    span = 30.0 / division_count
    index = int(degrees_in_sign // span)
    if index >= division_count:  # pragma: no cover -- float rounding guard at 30.0
        index = division_count - 1
    return index


# -- D1 . Ksetra (rasi) -- not a division; kept only so the dispatch table is
# complete and D1 can be requested through the same varga_of() entry point as
# everything else. See [[sodasavarga]]'s "D1 . Ksetra (rasi)" section.
def _d1_ksetra(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    del degrees_in_sign
    return 0, sign_index


# -- D2 . Hora -- BPHS 6.05-06 -- confidence: high
# "raser ardham bhaved dhora ... mesadi tasam horanam parivrttidvayam
# bhavet" (BPHS 6.06): a hora is half a sign (15deg), 24 in total. Rule: in
# an odd sign, the Sun rules the first half (0-15deg) and the Moon the
# second (15-30deg); reversed in an even sign. Returns a graha lord, not a
# sign -- see module docstring.
def _d2_hora(sign_index: int, degrees_in_sign: float) -> tuple[int, Graha]:
    part = _division_index(degrees_in_sign, 2)
    odd = _is_odd_sign(sign_index)
    if odd:
        lord = Graha.SURYA if part == 0 else Graha.CANDRA
    else:
        lord = Graha.CANDRA if part == 0 else Graha.SURYA
    return part, lord


# -- D4 . Turyamsa (caturthamsa) -- BPHS 6.09 -- confidence: high
# "sva-rksadi-kendra-patayas turyamsesah kriyadisu" (BPHS 6.09): the lords of
# the own sign and the succeeding kendras (quadrants) are the turyamsa
# lords. Rule: 1st = own sign, 2nd = 4th from it, 3rd = 7th (opposite sign),
# 4th = 10th from it -- a step of 3 signs per division, not 1 (the kendra
# spacing), unlike the "count forward one sign per division" vargas below.
# "kriyadisu" ("in Kriya/Mesa etc.") read as the worked example, per
# [[sodasavarga]], not a movable-sign restriction -- kendra-counting from a
# sign does not depend on that sign's own quality.
def _d4_turyamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 4)
    return part, (sign_index + 3 * part) % 12


# -- D7 . Saptamsa -- BPHS 6.10-11 -- confidence: high
# "saptamsapas tv oja-grhe ganamiya nija-isatah, yugma-rasau tu vijneyah
# saptamarksadi-nayakat" (BPHS 6.10): in an odd sign, saptamsa is counted
# from the sign's own lord (i.e. starts at the sign itself); in an even
# sign, from the lord of the 7th sign from it (i.e. starts at the 7th sign).
def _d7_saptamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 7)
    start = sign_index if _is_odd_sign(sign_index) else (sign_index + 6) % 12
    return part, (start + part) % 12


# -- D9 . Navamsa -- BPHS 6.12 -- confidence: high
# "navamsesas care tasmat sthire tan-navamadita, ubhaye tat-pancamader iti
# cintyam vicaksanaih" (BPHS 6.12): movable (cara) sign -> navamsa starts
# from that sign itself; fixed (sthira) sign -> from the 9th sign from it;
# dual (dvisvabhava) sign -> from the 5th sign from it.
#
# This is the single most load-bearing rule on this page: [[rasi]] derives
# the identical starting-sign table (fire trine -> Mesa, earth trine ->
# Makara, air trine -> Tula, water trine -> Karkata) by solving BJ 1.06
# against BJ 1.14's vargottama constraint, with no access to this verse.
# Two independent derivations agreeing is the strongest cross-check this
# project has for any varga rule -- see test_d9_matches_rasi_md_trine_table.
def _d9_navamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 9)
    quality = RASI_QUALITY[sign_index]
    if quality == "cara":
        start = sign_index
    elif quality == "sthira":
        start = (sign_index + 8) % 12  # 9th from it
    else:  # dvisvabhava
        start = (sign_index + 4) % 12  # 5th from it
    return part, (start + part) % 12


# -- D10 . Dasamsa -- BPHS 6.13-14 -- confidence: high
# "dasamamsah svatas ca oje yugme tan-navamat smrtah" (BPHS 6.13): odd sign
# -> dasamsa starts from the sign itself; even sign -> starts from the 9th
# sign from it.
def _d10_dasamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 10)
    start = sign_index if _is_odd_sign(sign_index) else (sign_index + 8) % 12
    return part, (start + part) % 12


# -- D12 . Dvadasamsa ("suryamsa") -- BPHS 6.15 -- confidence: high
# "dvadasamsasya gagana tat-tat-ksetrad vinirdiset" (BPHS 6.15): "from that
# very [own] sign" -- for every sign, uniformly, no odd/even or
# cara/sthira/dvisvabhava branching. Simplest rule of the sixteen.
def _d12_dvadasamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 12)
    return part, (sign_index + part) % 12


# -- D16 . Sodasamsa -- BPHS 6.16 -- confidence: high for cara/sthira,
# medium-high for dvisvabhava
# "aja-simha-asvito jneya sodasamsas caradisu" (BPHS 6.16): movable sign ->
# starts from Aja (Mesa); fixed sign -> starts from Simha (Leo); dual sign
# -> starts from "Asvin".
#
# CAVEAT (carry this forward, per [[sodasavarga]]): "Asvin" is not a plain
# sign-name in this domain's material. [[sodasavarga]] reads it as Dhanus
# (Sagittarius) on two grounds: (a) the three starts must be the fire
# trikona (Mesa/Simha/Dhanus) by the same pattern documented for navamsa's
# fire-trine, and (b) BPHS 6.31 (D45) states the *identical*
# movable/fixed/dual triad explicitly as Kriya/Simha/Capa, where Capa is the
# unambiguous word for Dhanus -- confidence upgraded from a first-pass
# medium to medium-high once that parallel was checked, but it remains an
# inference from a compressed epithet, not a plain name.
#
# FALSE-FRIEND TRAP: do not confuse this "asvin" with "mrga" (BJ 1.05's
# epithet for Makara/Capricorn, via its deer-face -- see [[rasi]]) or with
# "mrgendra" (D20's epithet for Simha/Leo, below). Three distinct signs,
# superficially similar transliterations, no direct lexical relationship.
def _d16_sodasamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 16)
    quality = RASI_QUALITY[sign_index]
    if quality == "cara":
        start = _MESA
    elif quality == "sthira":
        start = _SIMHA
    else:  # dvisvabhava -- "asvin", read as Dhanus; confidence: medium-high
        start = _DHANUS
    return part, (start + part) % 12


# -- D20 . Vimsamsa -- BPHS 6.17 -- confidence: high
# "kriyac care sthire capan mrgendrad dvisvabhavake" (BPHS 6.17): movable
# sign -> starts from Kriya (Mesa, the Greek-derived name, BJ 1.08); fixed
# sign -> starts from Capa (Dhanus, "the bow"); dual sign -> starts from
# Mrgendra ("lord of beasts" = lion = Simha). All three names/epithets are
# unambiguous, unlike D16's "asvin". Note the same fire-trine triad as D16
# is used but assigned to the *opposite* quality-pair (D16: fixed->Simha,
# dual->Dhanus; D20: fixed->Dhanus, dual->Simha) -- a genuine textual
# distinction between the two vargas, not an error to reconcile away.
#
# FALSE-FRIEND TRAP: "mrgendra" here (dual -> Simha) is unrelated to "mrga"
# (Makara's epithet, BJ 1.05) despite the shared root -- see D16's comment.
def _d20_vimsamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 20)
    quality = RASI_QUALITY[sign_index]
    if quality == "cara":
        start = _MESA
    elif quality == "sthira":
        start = _DHANUS
    else:  # dvisvabhava -- "mrgendra" = Simha
        start = _SIMHA
    return part, (start + part) % 12


# -- D24 . Catur-vimsamsa (Siddhamsa / Veda-bahv-amsa) -- BPHS 6.22-23 --
# confidence: high
# "siddhamsakanam adhipah simhad oja-bhage grahe, karka-dyugma-bhage khete"
# (BPHS 6.22): for a planet/point in an odd sign, count from Simha (Leo); in
# an even sign, from Karka (Cancer).
def _d24_caturvimsamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 24)
    start = _SIMHA if _is_odd_sign(sign_index) else _KARKATA
    return part, (start + part) % 12


# -- D30 . Trimsamsa -- BPHS 6.27-28 -- confidence: high on lords/odd-sign
# spans, medium on the even-sign reversal mechanic -- THE NAMED TRAP.
# "trimsamsesas ca visame kujarkijyajnabhargavah, panca-panca-asta-sapta-
# aksa-bhaganam vyatyayat same" (BPHS 6.27): triamsamsa is NOT an equal
# division. Plain numeral words -- pancha pancha asta sapta aksa = 5, 5, 8,
# 7, 5 (aksa = 5, bhuta-samkhya "the five senses") -- for the five lords
# Kuja (Mars), Arki (Saturn), Jiva (Jupiter), Jna (Mercury), Bhargava
# (Venus), in that order, for an ODD sign: Mars 0-5, Saturn 5-10, Jupiter
# 10-18, Mercury 18-25, Venus 25-30 (sums to 30). For an EVEN sign,
# "vyatyayat" ("by reversal") -- read (per [[sodasavarga]], since the verse
# only says "reversed" without spelling out the mechanics) as the whole
# lord-and-span sequence run backward, each planet keeping its own
# intrinsic span: Venus 0-5, Mercury 5-12, Jupiter 12-20, Saturn 20-25, Mars
# 25-30. `confidence: medium` specifically on that reversal mechanic (a
# reading of "vyatyayat", not a second explicit table); `confidence: high`
# on everything else here, since the lords and spans are literal Sanskrit
# number-words. Returns a graha lord, not a sign -- see module docstring.
_D30_ODD_SPANS: tuple[tuple[float, Graha], ...] = (
    (5.0, Graha.MANGALA),  # Kuja, 0-5
    (5.0, Graha.SHANI),  # Arki, 5-10
    (8.0, Graha.GURU),  # Jiva, 10-18
    (7.0, Graha.BUDHA),  # Jna, 18-25
    (5.0, Graha.SUKRA),  # Bhargava, 25-30
)
_D30_EVEN_SPANS: tuple[tuple[float, Graha], ...] = (
    (5.0, Graha.SUKRA),  # Venus, 0-5
    (7.0, Graha.BUDHA),  # Mercury, 5-12
    (8.0, Graha.GURU),  # Jupiter, 12-20
    (5.0, Graha.SHANI),  # Saturn, 20-25
    (5.0, Graha.MANGALA),  # Mars, 25-30
)


def _d30_trimsamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, Graha]:
    spans = _D30_ODD_SPANS if _is_odd_sign(sign_index) else _D30_EVEN_SPANS
    cumulative = 0.0
    for division_index, (span, lord) in enumerate(spans):
        cumulative += span
        if degrees_in_sign < cumulative or division_index == len(spans) - 1:
            return division_index, lord
    raise AssertionError(  # pragma: no cover -- the 5 spans always sum to 30
        f"degrees_in_sign {degrees_in_sign} did not fall in any D30 span"
    )


# -- D40 . Khavedamsa -- BPHS 6.29 -- confidence: high
# "catvarimsad-vibhaganam adhipa visame kriyat, sama-bhe tulato jneyah
# sva-svadhipa-samanvitah" (BPHS 6.29): odd sign -> starts from Kriya
# (Mesa); even sign -> starts from Tula (Libra).
def _d40_khavedamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 40)
    start = _MESA if _is_odd_sign(sign_index) else _TULA
    return part, (start + part) % 12


# -- D45 . Aksavedamsa -- BPHS 6.31-32 -- confidence: high
# "tathaksaveda-bhaganam adhipas cara-bhe kriyat, sthire simhad dvibhe
# capat..." (BPHS 6.31): movable sign -> starts from Kriya (Mesa); fixed
# sign -> starts from Simha (Leo); dual sign -> starts from Capa (Dhanus).
# Same fire-trine triad and same quality-assignment as D16, stated here with
# unambiguous plain names instead of an epithet -- this is what upgrades
# D16's "asvin" reading to medium-high confidence (see D16's comment).
def _d45_aksavedamsa(sign_index: int, degrees_in_sign: float) -> tuple[int, int]:
    part = _division_index(degrees_in_sign, 45)
    quality = RASI_QUALITY[sign_index]
    if quality == "cara":
        start = _MESA
    elif quality == "sthira":
        start = _SIMHA
    else:  # dvisvabhava
        start = _DHANUS
    return part, (start + part) % 12


_SIGN_VARGA_FUNCS = {
    1: _d1_ksetra,
    4: _d4_turyamsa,
    7: _d7_saptamsa,
    9: _d9_navamsa,
    10: _d10_dasamsa,
    12: _d12_dvadasamsa,
    16: _d16_sodasamsa,
    20: _d20_vimsamsa,
    24: _d24_caturvimsamsa,
    40: _d40_khavedamsa,
    45: _d45_aksavedamsa,
}

_LORD_VARGA_FUNCS = {
    2: _d2_hora,
    30: _d30_trimsamsa,
}

IMPLEMENTED_VARGAS: tuple[int, ...] = tuple(
    sorted(set(_SIGN_VARGA_FUNCS) | set(_LORD_VARGA_FUNCS))
)
"""Every divisor `varga_of` will compute: D1, D2, D4, D7, D9, D10, D12, D16,
D20, D24, D30, D40, D45 -- the thirteen of the sixteen BPHS names with an
explicit starting-sign (or starting-lord) rule. See `UNATTESTED_VARGAS` for
the other three."""


def varga_of(longitude: float, divisor: int) -> VargaPlacement:
    """The varga-`divisor` division a sidereal `longitude` (degrees) falls in.

    `divisor` is one of the sixteen classical vargas named at BPHS 6.03-04
    (1, 2, 3, 4, 7, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60) -- see
    `VARGA_NAMES`. Thirteen are implemented (`IMPLEMENTED_VARGAS`); the
    other three (D3, D27, D60) raise `UnattestedVargaError` naming the
    specific textual gap ([[sodasavarga]]'s Open Questions) rather than
    guessing. Any divisor outside the sixteen raises `ValueError`.

    For D2 and D30, BPHS states a graha *lord* per division rather than a
    sign -- see this module's docstring -- so the result's `lord` is set
    and `sign_index`/`sign_name` are `None`; every other varga sets
    `sign_index`/`sign_name` and leaves `lord` `None`.
    """
    if divisor in _UNATTESTED_MESSAGES:
        raise UnattestedVargaError(_UNATTESTED_MESSAGES[divisor])

    placement = rasi_of(longitude)
    sign_index = placement.index
    degrees_in_sign = placement.degrees_in_sign

    if divisor in _LORD_VARGA_FUNCS:
        division_index, lord = _LORD_VARGA_FUNCS[divisor](sign_index, degrees_in_sign)
        return VargaPlacement(
            divisor=divisor,
            division_index=division_index,
            sign_index=None,
            sign_name=None,
            lord=lord,
        )

    fn = _SIGN_VARGA_FUNCS.get(divisor)
    if fn is None:
        raise ValueError(
            f"D{divisor} is not one of the sixteen classical vargas named at "
            "BPHS 6.03-04"
        )
    division_index, result_sign = fn(sign_index, degrees_in_sign)
    return VargaPlacement(
        divisor=divisor,
        division_index=division_index,
        sign_index=result_sign,
        sign_name=RASI_NAMES[result_sign],
        lord=None,
    )
