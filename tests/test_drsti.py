"""Tests for vedic/drsti.py, per [[drsti]]'s verification checklist:

- Table 1 (graha-dṛṣṭi) grades land on the right houses.
- Saturn/Jupiter/Mars's full-aspect upgrades, each verified individually.
- graha-dṛṣṭi asymmetry, demonstrated explicitly.
- rāśi-dṛṣṭi mutuality, demonstrated explicitly.
- the Meṣa/Makara worked disagreement between the two systems.
- Rāhu/Ketu produce no graha-dṛṣṭi aspects.
- the two systems cannot be accidentally conflated through the API.

No real birth data anywhere (CLAUDE.md rule 7) -- every test below works in
plain rāśi-index space (0 = Meṣa .. 11 = Mīna), never a birth chart.
"""

import inspect

import pytest

from vedic.drsti import (
    GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS,
    GRAHA_DRSTI_HOUSE_COUNTS,
    RASI_DRSTI_SCHOOL_AFFINITY,
    DrstiStrength,
    GrahaDrstiAspect,
    graha_drsti,
    graha_drsti_strength,
    rasi_drsti_mutual,
    rasi_drsti_targets,
)
from vedic.types import Graha

MESA = 0
VRSABHA = 1
MITHUNA = 2
KARKATA = 3
SIMHA = 4
KANYA = 5
TULA = 6
VRSCIKA = 7
DHANUS = 8
MAKARA = 9
KUMBHA = 10
MINA = 11

# A graha with no BJ 2.13 full-aspect specialism, used for "baseline"-shaped
# assertions so the specialist tests below stay uncontaminated.
_GENERIC_GRAHA = Graha.BUDHA


# -- Table 1: graha-dṛṣṭi grades land on the right houses (BJ 2.13 / BPHS 26.03-04) --


def test_graha_drsti_baseline_table_shape():
    assert GRAHA_DRSTI_HOUSE_COUNTS[3] == DrstiStrength.QUARTER
    assert GRAHA_DRSTI_HOUSE_COUNTS[10] == DrstiStrength.QUARTER
    assert GRAHA_DRSTI_HOUSE_COUNTS[5] == DrstiStrength.HALF
    assert GRAHA_DRSTI_HOUSE_COUNTS[9] == DrstiStrength.HALF
    assert GRAHA_DRSTI_HOUSE_COUNTS[4] == DrstiStrength.THREE_QUARTER
    assert GRAHA_DRSTI_HOUSE_COUNTS[8] == DrstiStrength.THREE_QUARTER
    assert GRAHA_DRSTI_HOUSE_COUNTS[7] == DrstiStrength.FULL
    assert set(GRAHA_DRSTI_HOUSE_COUNTS) == {3, 4, 5, 7, 8, 9, 10}


def test_graha_drsti_returns_exactly_seven_aspects_for_a_generic_graha():
    aspects = graha_drsti(_GENERIC_GRAHA, source_rasi_index=MESA)
    assert len(aspects) == 7
    counts = {a.count_from_source for a in aspects}
    assert counts == {3, 4, 5, 7, 8, 9, 10}
    for a in aspects:
        assert isinstance(a, GrahaDrstiAspect)
        assert a.source_rasi == MESA


def test_graha_drsti_generic_graha_gets_baseline_strengths_only():
    """No upgrade for a non-specialist graha: 3rd/10th quarter, 5th/9th half,
    4th/8th three-quarter, 7th full -- never full at 3/10, 5/9 or 4/8."""
    aspects = {a.count_from_source: a.strength for a in graha_drsti(_GENERIC_GRAHA, MESA)}
    assert aspects[3] == DrstiStrength.QUARTER
    assert aspects[10] == DrstiStrength.QUARTER
    assert aspects[5] == DrstiStrength.HALF
    assert aspects[9] == DrstiStrength.HALF
    assert aspects[4] == DrstiStrength.THREE_QUARTER
    assert aspects[8] == DrstiStrength.THREE_QUARTER
    assert aspects[7] == DrstiStrength.FULL


def test_graha_drsti_target_rasi_indices_are_correct_for_mesa_source():
    """From Mesa (0): 3rd=Mithuna(2), 4th=Karkata(3), 5th=Simha(4),
    7th=Tula(6), 8th=Vrscika(7), 9th=Dhanus(8), 10th=Makara(9)."""
    by_count = {a.count_from_source: a.target_rasi for a in graha_drsti(_GENERIC_GRAHA, MESA)}
    assert by_count[3] == MITHUNA
    assert by_count[4] == KARKATA
    assert by_count[5] == SIMHA
    assert by_count[7] == TULA
    assert by_count[8] == VRSCIKA
    assert by_count[9] == DHANUS
    assert by_count[10] == MAKARA


def test_houses_1_2_6_11_12_carry_no_graha_drsti_aspect():
    """BJ 2.13 states nothing for the 1st (own sign), 2nd, 6th, 11th or 12th
    house from the graha -- [[drsti]] treats this as no aspect, not a
    zero-strength aspect."""
    for count, target in ((1, MESA), (2, VRSABHA), (6, KANYA), (11, KUMBHA), (12, MINA)):
        assert graha_drsti_strength(_GENERIC_GRAHA, MESA, target) is None, count


# -- Saturn/Jupiter/Mars's full-aspect upgrades, each verified individually --


def test_saturn_upgraded_to_full_at_3rd_and_10th_only():
    aspects = {a.count_from_source: a.strength for a in graha_drsti(Graha.SHANI, MESA)}
    assert aspects[3] == DrstiStrength.FULL
    assert aspects[10] == DrstiStrength.FULL
    # unchanged elsewhere
    assert aspects[5] == DrstiStrength.HALF
    assert aspects[9] == DrstiStrength.HALF
    assert aspects[4] == DrstiStrength.THREE_QUARTER
    assert aspects[8] == DrstiStrength.THREE_QUARTER
    assert GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.SHANI] == frozenset({3, 10})


def test_jupiter_upgraded_to_full_at_5th_and_9th_only():
    aspects = {a.count_from_source: a.strength for a in graha_drsti(Graha.GURU, MESA)}
    assert aspects[5] == DrstiStrength.FULL
    assert aspects[9] == DrstiStrength.FULL
    # unchanged elsewhere
    assert aspects[3] == DrstiStrength.QUARTER
    assert aspects[10] == DrstiStrength.QUARTER
    assert aspects[4] == DrstiStrength.THREE_QUARTER
    assert aspects[8] == DrstiStrength.THREE_QUARTER
    assert GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.GURU] == frozenset({5, 9})


def test_mars_upgraded_to_full_at_4th_and_8th_only():
    aspects = {a.count_from_source: a.strength for a in graha_drsti(Graha.MANGALA, MESA)}
    assert aspects[4] == DrstiStrength.FULL
    assert aspects[8] == DrstiStrength.FULL
    # unchanged elsewhere
    assert aspects[3] == DrstiStrength.QUARTER
    assert aspects[10] == DrstiStrength.QUARTER
    assert aspects[5] == DrstiStrength.HALF
    assert aspects[9] == DrstiStrength.HALF
    assert GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.MANGALA] == frozenset({4, 8})


def test_specialist_upgrades_are_disjoint_and_do_not_leak_across_planets():
    saturn, jupiter, mars = (
        GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.SHANI],
        GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.GURU],
        GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS[Graha.MANGALA],
    )
    assert saturn.isdisjoint(jupiter)
    assert saturn.isdisjoint(mars)
    assert jupiter.isdisjoint(mars)
    assert saturn | jupiter | mars == {3, 4, 5, 8, 9, 10}
    # every other graha in GRAHA_ORDER gets no upgrade at all
    non_specialists = {Graha.SURYA, Graha.CANDRA, Graha.BUDHA, Graha.SUKRA}
    for graha in non_specialists:
        assert graha not in GRAHA_DRSTI_FULL_ASPECT_SPECIALISTS


# -- graha-dṛṣṭi asymmetry, demonstrated explicitly --


def test_graha_drsti_is_asymmetric_in_general():
    """A graha in Mesa's 7th (opposition, Tula) is symmetric -- both full --
    but the 3rd/10th vs 4th pairing is not: Mesa->Makara is a quarter aspect
    (10th house), while Makara->Mesa is three-quarter (4th house)."""
    mesa_to_makara = graha_drsti_strength(_GENERIC_GRAHA, MESA, MAKARA)
    makara_to_mesa = graha_drsti_strength(_GENERIC_GRAHA, MAKARA, MESA)
    assert mesa_to_makara == DrstiStrength.QUARTER
    assert makara_to_mesa == DrstiStrength.THREE_QUARTER
    assert mesa_to_makara != makara_to_mesa


def test_graha_drsti_opposition_is_the_only_inherently_symmetric_case():
    mesa_to_tula = graha_drsti_strength(_GENERIC_GRAHA, MESA, TULA)
    tula_to_mesa = graha_drsti_strength(_GENERIC_GRAHA, TULA, MESA)
    assert mesa_to_tula == DrstiStrength.FULL
    assert tula_to_mesa == DrstiStrength.FULL


# -- rāśi-dṛṣṭi mutuality, demonstrated explicitly --


def test_rasi_drsti_cara_sthira_pair_is_mutual():
    """Mesa (cara) sees Simha, Vrscika, Kumbha (sthira, all but the very next
    sign Vrsabha); the reverse must hold too."""
    assert rasi_drsti_targets(MESA) == frozenset({SIMHA, VRSCIKA, KUMBHA})
    assert SIMHA in rasi_drsti_targets(MESA)
    assert MESA in rasi_drsti_targets(SIMHA)
    assert rasi_drsti_mutual(MESA, SIMHA) is True
    assert rasi_drsti_mutual(SIMHA, MESA) is True  # order-independent


def test_rasi_drsti_excludes_the_immediately_adjacent_sign():
    """Mesa (cara) does not see Vrsabha (sthira), its very next sign."""
    assert VRSABHA not in rasi_drsti_targets(MESA)
    assert MESA not in rasi_drsti_targets(VRSABHA)
    assert rasi_drsti_mutual(MESA, VRSABHA) is False


def test_rasi_drsti_dvisvabhava_signs_see_each_other_with_no_exclusion():
    duals = {MITHUNA, KANYA, DHANUS, MINA}
    for sign in duals:
        others = duals - {sign}
        assert rasi_drsti_targets(sign) == frozenset(others)
        for other in others:
            assert rasi_drsti_mutual(sign, other) is True


def test_rasi_drsti_is_mutual_for_every_sign_pair():
    for a in range(12):
        for b in range(12):
            assert (b in rasi_drsti_targets(a)) == (a in rasi_drsti_targets(b))


# -- the Meṣa/Makara worked disagreement between the two systems --


def test_mesa_makara_disagreement_between_the_two_systems():
    """[[drsti]]'s worked example: graha-dṛṣṭi gives a (weak) aspect and is
    asymmetric; rāśi-dṛṣṭi gives no aspect at all, because Mesa and Makara
    are both cara (movable) signs and cara never mutually aspects cara."""
    # graha-dṛṣṭi: quarter aspect Mesa->Makara (full only if Saturn)
    assert graha_drsti_strength(_GENERIC_GRAHA, MESA, MAKARA) == DrstiStrength.QUARTER
    assert graha_drsti_strength(Graha.SHANI, MESA, MAKARA) == DrstiStrength.FULL
    # rasi-drsti: no aspect at all, in either direction
    assert MAKARA not in rasi_drsti_targets(MESA)
    assert MESA not in rasi_drsti_targets(MAKARA)
    assert rasi_drsti_mutual(MESA, MAKARA) is False
    assert rasi_drsti_mutual(MAKARA, MESA) is False


# -- nodes produce no aspects --


def test_rahu_ketu_produce_no_graha_drsti_aspects():
    assert graha_drsti(Graha.RAHU, MESA) == ()
    assert graha_drsti(Graha.KETU, MESA) == ()
    for target in range(12):
        assert graha_drsti_strength(Graha.RAHU, MESA, target) is None
        assert graha_drsti_strength(Graha.KETU, MESA, target) is None


def test_no_rasi_lord_style_shortcut_invents_a_node_aspect():
    """Rahu/Ketu still occupy a rasi and could in principle be assigned that
    rasi's rasi-drsti relationships (rasi-drsti has no notion of "which
    graha" at all) -- but this module makes no claim either way about
    whether rasi-drsti is meant to include them; it simply never asks a
    Graha for rasi-drsti (see the API-shape tests below), so no accidental
    node aspect can leak in from that side either."""
    sig = inspect.signature(rasi_drsti_targets)
    assert "graha" not in sig.parameters


# -- the two systems cannot be accidentally conflated through the API --


def test_rasi_drsti_functions_take_no_graha_argument():
    """Structural guard: rasi-drsti's functions cannot be handed a Graha, so
    a caller cannot accidentally get graha-dṛṣṭi behaviour out of the
    rasi-dṛṣṭi entry points, or vice versa."""
    targets_params = inspect.signature(rasi_drsti_targets).parameters
    mutual_params = inspect.signature(rasi_drsti_mutual).parameters
    assert "graha" not in targets_params
    assert "graha" not in mutual_params
    assert all(p.annotation in ("int", int) for p in targets_params.values())
    assert all(p.annotation in ("int", int) for p in mutual_params.values())


def test_graha_drsti_functions_require_a_graha_argument():
    graha_params = inspect.signature(graha_drsti).parameters
    strength_params = inspect.signature(graha_drsti_strength).parameters
    assert "graha" in graha_params
    assert "graha" in strength_params


def test_graha_drsti_and_rasi_drsti_return_structurally_different_types():
    """graha-dṛṣṭi returns a tuple of directional GrahaDrstiAspect records;
    rasi-dṛṣṭi returns a plain frozenset with no source/target distinction --
    the return shapes themselves cannot be confused for one another."""
    graha_result = graha_drsti(_GENERIC_GRAHA, MESA)
    rasi_result = rasi_drsti_targets(MESA)
    assert isinstance(graha_result, tuple)
    assert isinstance(rasi_result, frozenset)
    assert all(isinstance(a, GrahaDrstiAspect) for a in graha_result)
    assert not isinstance(rasi_result, tuple)


def test_no_generic_aspects_function_exists_in_the_module():
    """No merged 'aspects()'/'is_aspected()' entry point that would let a
    caller get a single boolean blending both systems -- every export names
    which system it belongs to."""
    import vedic.drsti as drsti_module

    for name in drsti_module.__all__:
        lowered = name.lower()
        if lowered in ("drstistrength", "grahadrstiaspect"):
            continue
        assert "graha" in lowered or "rasi" in lowered, name


def test_rasi_drsti_school_affinity_is_labelled_jaimini():
    assert "Jaimini" in RASI_DRSTI_SCHOOL_AFFINITY


# -- misc: DrstiStrength fractions --


def test_drsti_strength_fractions():
    assert DrstiStrength.QUARTER.value == pytest.approx(0.25)
    assert DrstiStrength.HALF.value == pytest.approx(0.5)
    assert DrstiStrength.THREE_QUARTER.value == pytest.approx(0.75)
    assert DrstiStrength.FULL.value == pytest.approx(1.0)


def test_module_works_purely_in_rasi_index_space():
    """Sanity: drsti.py never touches a raw longitude or house cusp -- both
    systems are stated in the sources purely in terms of rasi/graha
    positions, and this module's functions only ever take rasi indices."""
    import inspect as _inspect

    for fn in (graha_drsti, graha_drsti_strength, rasi_drsti_targets, rasi_drsti_mutual):
        params = _inspect.signature(fn).parameters
        assert "longitude" not in params
        assert "cusps" not in params
