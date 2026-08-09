"""Tests for vedic/sodasavarga.py, built from [[sodasavarga]]'s 8-item
"Verification checklist (engine layer)". No real birth data (CLAUDE.md rule
7) -- every longitude here is synthetic, chosen only to land in a particular
sign/division.
"""

import inspect

import pytest

from vedic.rasi import RASI_NAMES, RASI_QUALITY, RASI_TRIKONA, rasi_of
from vedic.sodasavarga import (
    IMPLEMENTED_VARGAS,
    UNATTESTED_VARGAS,
    VARGA_CONFIDENCE,
    VARGA_NAMES,
    UnattestedVargaError,
    VargaPlacement,
    varga_of,
)
from vedic.types import Graha

# Divisor -> equal division count, for every implemented varga except D30
# (D30's spans are unequal -- see its own tests below). Mirrors
# [[sodasavarga]]'s summary table; kept local to the test file, not imported
# from the module's internals.
_EQUAL_DIVISION_COUNTS = {
    1: 1,
    2: 2,
    4: 4,
    7: 7,
    9: 9,
    10: 10,
    12: 12,
    16: 16,
    20: 20,
    24: 24,
    40: 40,
    45: 45,
}


# -- Checklist item 1: navamsa movable/fixed/dual rule (BPHS 6.12) reproduces
# rasi.md's derived trine table (fire -> Mesa, earth -> Makara, air -> Tula,
# water -> Karkata) on all twelve signs. --


def _trine_start_name(trikona_group: str) -> str:
    return {"East": "Meṣa", "South": "Makara", "West": "Tulā", "North": "Karkaṭa"}[
        trikona_group
    ]


@pytest.mark.parametrize("sign_index", range(12))
def test_d9_navamsa_start_matches_rasi_md_trine_table(sign_index):
    """BPHS 6.12: cara -> own sign, sthira -> 9th from it, dvisvabhava -> 5th
    from it. [[rasi]] derives the same starting-sign table independently
    from BJ 1.06 + BJ 1.14 (fire trine -> Mesa, earth -> Makara, air -> Tula,
    water -> Karkata); this asserts the two derivations agree on every sign,
    per [[sodasavarga]]'s cross-check table."""
    longitude = sign_index * 30.0  # 0 degrees in sign -> the 1st navamsa
    result = varga_of(longitude, 9)
    expected_start = _trine_start_name(RASI_TRIKONA[sign_index])
    assert result.sign_name == expected_start
    assert result.division_index == 0
    assert result.lord is None


def test_d9_agrees_with_rasi_md_on_all_12_signs_at_once():
    """Same check as above, batched -- the task's explicit "assert that
    equivalence" requirement in one place."""
    for sign_index in range(12):
        result = varga_of(sign_index * 30.0, 9)
        assert result.sign_name == _trine_start_name(RASI_TRIKONA[sign_index])


# -- Checklist item 2: trimsamsa's unequal 5/5/8/7/5 spans sum to 30 degrees
# and reverse correctly for even signs (BPHS 6.27-28). --


def test_d30_odd_sign_spans_and_lords():
    """Mesa (index 0) is an odd sign. BPHS 6.27, odd-sign order: Mars 0-5,
    Saturn 5-10, Jupiter 10-18, Mercury 18-25, Venus 25-30."""
    expected = [
        (2.5, Graha.MANGALA, 0),
        (7.5, Graha.SHANI, 1),
        (14.0, Graha.GURU, 2),
        (21.5, Graha.BUDHA, 3),
        (27.5, Graha.SUKRA, 4),
    ]
    for degrees_in_sign, expected_lord, expected_division in expected:
        result = varga_of(0.0 + degrees_in_sign, 30)  # Mesa = sign 0
        assert result.lord == expected_lord
        assert result.division_index == expected_division
        assert result.sign_index is None
        assert result.sign_name is None


def test_d30_even_sign_spans_reverse():
    """Vrsabha (index 1) is an even sign. BPHS 6.27's 'vyatyayat': Venus
    0-5, Mercury 5-12, Jupiter 12-20, Saturn 20-25, Mars 25-30 -- the whole
    lord-and-span sequence reversed, each planet keeping its own span."""
    expected = [
        (2.5, Graha.SUKRA, 0),
        (8.5, Graha.BUDHA, 1),
        (16.0, Graha.GURU, 2),
        (22.5, Graha.SHANI, 3),
        (27.5, Graha.MANGALA, 4),
    ]
    for degrees_in_sign, expected_lord, expected_division in expected:
        result = varga_of(30.0 + degrees_in_sign, 30)  # Vrsabha = sign 1
        assert result.lord == expected_lord
        assert result.division_index == expected_division


def test_d30_spans_sum_to_30_degrees_both_parities():
    from vedic.sodasavarga import _D30_EVEN_SPANS, _D30_ODD_SPANS

    assert sum(span for span, _ in _D30_ODD_SPANS) == pytest.approx(30.0)
    assert sum(span for span, _ in _D30_EVEN_SPANS) == pytest.approx(30.0)


def test_d30_jupiter_sits_in_the_middle_of_both_sequences():
    """The wiki's own verification hint: Jupiter's 8-degree span sits in the
    middle (index 2 of 5) of both the odd and the even sequence."""
    from vedic.sodasavarga import _D30_EVEN_SPANS, _D30_ODD_SPANS

    odd_span, odd_lord = _D30_ODD_SPANS[2]
    even_span, even_lord = _D30_EVEN_SPANS[2]
    assert odd_lord == Graha.GURU
    assert even_lord == Graha.GURU
    assert odd_span == 8.0
    assert even_span == 8.0


# -- Checklist item 3: every implemented varga's divisions tile its sign
# exactly -- no gap, no overlap. --


@pytest.mark.parametrize("divisor,count", sorted(_EQUAL_DIVISION_COUNTS.items()))
def test_equal_division_vargas_tile_the_sign_with_no_gap_or_overlap(divisor, count):
    span = 30.0 / count
    # Mesa (sign 0) -- an arbitrary but fixed sign for the tiling check.
    for i in range(count):
        midpoint = i * span + span / 2.0
        result = varga_of(midpoint, divisor)
        assert result.division_index == i, (divisor, i, midpoint)
    # boundaries: just below a cut lands in the earlier division, just above
    # lands in the next one -- half-open [lo, hi), the same convention
    # rasi_of/naksatra_of use. (Using a small epsilon rather than the exact
    # boundary float avoids asserting away from floating-point multiply/
    # divide rounding that rasi_of/naksatra_of don't correct for either --
    # this test is about no-gap/no-overlap, not sub-ULP boundary behaviour.)
    for i in range(1, count):
        boundary = i * span
        just_below = varga_of(boundary - 1e-6, divisor)
        just_above = varga_of(boundary + 1e-6, divisor)
        assert just_below.division_index == i - 1
        assert just_above.division_index == i


def test_d30_tiles_the_sign_with_no_gap_or_overlap():
    cumulative = [5.0, 10.0, 18.0, 25.0, 30.0]
    for i, upper in enumerate(cumulative):
        lower = cumulative[i - 1] if i > 0 else 0.0
        midpoint = (lower + upper) / 2.0
        result = varga_of(midpoint, 30)
        assert result.division_index == i
    for i, boundary in enumerate(cumulative[:-1], start=1):
        just_below = varga_of(boundary - 1e-9, 30)
        at_boundary = varga_of(boundary, 30)
        assert just_below.division_index == i - 1
        assert at_boundary.division_index == i


# -- Checklist item 4 (implicit in the task list): a longitude at a division
# boundary lands deterministically -- calling twice gives the same answer. --


@pytest.mark.parametrize("divisor", IMPLEMENTED_VARGAS)
def test_division_boundary_is_deterministic(divisor):
    longitude = 15.0  # an arbitrary boundary-ish longitude, mid-sign
    first = varga_of(longitude, divisor)
    second = varga_of(longitude, divisor)
    assert first == second


# -- Checklist item: the three unimplemented vargas raise rather than guess. --


@pytest.mark.parametrize("divisor", sorted(UNATTESTED_VARGAS))
def test_unattested_vargas_raise_named_gap_error(divisor):
    with pytest.raises(UnattestedVargaError) as excinfo:
        varga_of(10.0, divisor)
    message = str(excinfo.value)
    assert f"D{divisor}" in message
    # each message must name the specific textual gap, not a generic refusal
    assert len(message) > 40


def test_d3_gap_message_cites_the_movable_sign_qualifier():
    with pytest.raises(UnattestedVargaError, match="movable"):
        varga_of(10.0, 3)


def test_d27_gap_message_cites_the_unparsed_formula():
    with pytest.raises(UnattestedVargaError, match="6.26"):
        varga_of(10.0, 27)


def test_d60_gap_message_cites_the_undecoded_divisor_word():
    with pytest.raises(UnattestedVargaError, match="yama-arka"):
        varga_of(10.0, 60)


def test_divisor_outside_the_sixteen_raises_value_error():
    for bad_divisor in (5, 6, 8, 11, 13, 0, -1):
        with pytest.raises(ValueError):
            varga_of(10.0, bad_divisor)


def test_unattested_vargas_are_exactly_d3_d27_d60():
    assert set(UNATTESTED_VARGAS) == {3, 27, 60}
    assert set(IMPLEMENTED_VARGAS) == {1, 2, 4, 7, 9, 10, 12, 16, 20, 24, 30, 40, 45}
    assert set(UNATTESTED_VARGAS) | set(IMPLEMENTED_VARGAS) == set(VARGA_NAMES)


# -- Checklist item: the aśvin/mṛgendra/mṛga false-friend warning is
# respected -- D16's dual-sign start and D20's dual-sign start must not
# collapse onto each other or onto Makara (mṛga, an entirely different
# sign's epithet). --


def test_d16_dvisvabhava_start_is_dhanus_not_makara():
    """BPHS 6.16's 'asvin' (dual -> confidence: medium-high) must resolve to
    Dhanus, never to Makara (Capricorn's own separate 'mrga' epithet,
    BJ 1.05)."""
    # Mithuna (index 2) is a dvisvabhava sign.
    result = varga_of(2 * 30.0, 16)
    assert result.sign_name == "Dhanus"
    assert result.sign_name != "Makara"


def test_d20_dvisvabhava_start_is_simha_not_makara_or_dhanus():
    """BPHS 6.17's 'mrgendra' (dual -> Simha) must not be confused with
    'mrga' (Makara's epithet) despite the shared transliterated root."""
    result = varga_of(2 * 30.0, 20)  # Mithuna, dvisvabhava
    assert result.sign_name == "Siṃha"
    assert result.sign_name not in ("Makara", "Dhanus")


def test_d16_and_d45_share_the_same_quality_to_start_mapping():
    """[[sodasavarga]]: D45 states the identical movable/fixed/dual triad
    with unambiguous plain names, which is exactly what upgrades D16's
    'asvin' reading to Dhanus. The two vargas' quality->start assignment
    must therefore agree, sign by sign."""
    for sign_index in range(12):
        longitude = sign_index * 30.0
        d16 = varga_of(longitude, 16)
        d45 = varga_of(longitude, 45)
        assert d16.sign_name == d45.sign_name


def test_d16_and_d20_disagree_on_fixed_and_dual_starts():
    """The same fire-trine triad, but D16 and D20 assign it to the opposite
    quality-pair (D16: fixed->Simha, dual->Dhanus; D20: fixed->Dhanus,
    dual->Simha) -- a genuine textual distinction, not an error."""
    # Vrsabha (index 1) is a sthira (fixed) sign.
    longitude = 1 * 30.0
    d16 = varga_of(longitude, 16)
    d20 = varga_of(longitude, 20)
    assert d16.sign_name == "Siṃha"
    assert d20.sign_name == "Dhanus"
    assert d16.sign_name != d20.sign_name


# -- Other implemented vargas: spot-check each rule against its own verse,
# for basic correctness beyond the checklist's required items. --


def test_d1_ksetra_is_the_sign_itself():
    for sign_index in range(12):
        result = varga_of(sign_index * 30.0 + 12.3, 1)
        assert result.sign_index == sign_index
        assert result.sign_name == RASI_NAMES[sign_index]


@pytest.mark.parametrize(
    "sign_index,degrees_in_sign,expected_lord",
    [
        (0, 5.0, Graha.SURYA),  # Mesa (odd), first half -> Sun
        (0, 20.0, Graha.CANDRA),  # Mesa (odd), second half -> Moon
        (1, 5.0, Graha.CANDRA),  # Vrsabha (even), first half -> Moon
        (1, 20.0, Graha.SURYA),  # Vrsabha (even), second half -> Sun
    ],
)
def test_d2_hora_odd_even_reversal(sign_index, degrees_in_sign, expected_lord):
    result = varga_of(sign_index * 30.0 + degrees_in_sign, 2)
    assert result.lord == expected_lord
    assert result.sign_index is None


def test_d4_turyamsa_kendra_spacing():
    """BPHS 6.09: 1st = own, 2nd = 4th from it, 3rd = 7th (opposite), 4th =
    10th from it -- a step of 3 signs per division."""
    # Mesa (index 0), each of the 4 divisions is 7.5 degrees wide.
    expected = [0, 3, 6, 9]  # Mesa, Karkata, Tula, Makara
    for division_index, expected_sign in enumerate(expected):
        longitude = division_index * 7.5 + 1.0
        result = varga_of(longitude, 4)
        assert result.sign_index == expected_sign


def test_d7_saptamsa_odd_even():
    # Mesa (odd, index 0): starts at itself.
    assert varga_of(1.0, 7).sign_index == 0
    # Vrsabha (even, index 1): starts at the 7th sign from it (index 7).
    assert varga_of(31.0, 7).sign_index == 7


def test_d10_dasamsa_odd_even():
    # Mesa (odd): starts at itself.
    assert varga_of(1.0, 10).sign_index == 0
    # Vrsabha (even): starts at the 9th from it (index 1 + 8 = 9).
    assert varga_of(31.0, 10).sign_index == 9


def test_d12_dvadasamsa_is_uniform_own_sign_start():
    for sign_index in range(12):
        result = varga_of(sign_index * 30.0 + 1.0, 12)
        assert result.sign_index == sign_index


def test_d24_caturvimsamsa_odd_even():
    # Mesa (odd): starts at Simha.
    assert varga_of(1.0, 24).sign_index == 4
    # Vrsabha (even): starts at Karkata.
    assert varga_of(31.0, 24).sign_index == 3


def test_d40_khavedamsa_odd_even():
    # D40's divisions are 0.75 degrees wide -- keep the offset well inside
    # the first division so this checks the *starting sign*, not a later one.
    # Mesa (odd): starts at Mesa (Kriya).
    assert varga_of(0.1, 40).sign_index == 0
    # Vrsabha (even): starts at Tula.
    assert varga_of(30.1, 40).sign_index == 6


def test_d45_aksavedamsa_quality_based():
    # D45's divisions are 0.667 degrees wide -- same reasoning as D40 above.
    # Mesa (cara): starts at Mesa.
    assert varga_of(0.1, 45).sign_index == 0
    # Vrsabha (sthira): starts at Simha.
    assert varga_of(30.1, 45).sign_index == 4
    # Mithuna (dvisvabhava): starts at Dhanus.
    assert varga_of(60.1, 45).sign_index == 8


# -- Provenance / confidence table: every varga carries a grade a caller can
# read, per the task's requirement. --


def test_every_named_varga_has_a_confidence_grade():
    assert set(VARGA_CONFIDENCE) == set(VARGA_NAMES)
    for divisor in UNATTESTED_VARGAS:
        assert "gap" in VARGA_CONFIDENCE[divisor]


def test_varga_names_cover_all_sixteen_bphs_divisors():
    assert len(VARGA_NAMES) == 16
    assert set(VARGA_NAMES) == {
        1,
        2,
        3,
        4,
        7,
        9,
        10,
        12,
        16,
        20,
        24,
        27,
        30,
        40,
        45,
        60,
    }


# -- Purity: no I/O, no swisseph import (CLAUDE.md, the ephemeris boundary). --


def test_module_does_not_import_swisseph():
    """CLAUDE.md: `vedic/ephemeris.py` is the only module allowed to import
    `swisseph`. Checks for an actual import statement, not the bare word
    'swisseph' (which legitimately appears in this module's own docstrings,
    explaining why it does *not* import it)."""
    import vedic.sodasavarga as mod

    source = inspect.getsource(mod)
    assert "import swisseph" not in source
    assert "import swe" not in source
    assert not hasattr(mod, "swisseph")
    assert not hasattr(mod, "swe")


def test_varga_of_is_a_pure_function_of_its_arguments():
    a = varga_of(123.456, 9)
    b = varga_of(123.456, 9)
    assert a == b
    assert isinstance(a, VargaPlacement)


# -- Sanity: rasi_of and varga_of agree on which sign a longitude starts in
# for the D1 case, tying this module back to vedic/rasi.py rather than
# restating its arithmetic. --


def test_d1_matches_rasi_of_directly():
    for longitude in (0.0, 47.5, 123.4, 359.9):
        assert varga_of(longitude, 1).sign_index == rasi_of(longitude).index
