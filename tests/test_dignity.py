"""Verification checklist from [[dignity]] (wiki concepts/dignity.md),
"Verification checklist (engine layer)" -- each bullet has a test below.

No real birth data anywhere (CLAUDE.md rule 7) -- every longitude here is a
synthetic float chosen to land on a specific rasi/degree, not a birth chart.
"""

import pytest

from vedic.dignity import (
    DEGREE_TOLERANCE,
    EXALTATION,
    MULATRIKONA_ARC,
    MULATRIKONA_SIGN,
    NODE_DIGNITY,
    DignityGrade,
    debilitation_degree,
    debilitation_sign,
    dignity_state,
    exaltation_degree,
    exaltation_sign,
    is_at_debilitation_degree,
    is_at_exaltation_degree,
    is_debilitated,
    is_exalted,
    is_mulatrikona_arc,
    is_mulatrikona_sign,
    is_own_sign,
    mulatrikona_arc,
    mulatrikona_sign,
    node_own_signs,
    own_signs,
)
from vedic.rasi import rasi_of
from vedic.types import Graha

CLASSICAL_SEVEN = (
    Graha.SURYA,
    Graha.CANDRA,
    Graha.MANGALA,
    Graha.BUDHA,
    Graha.GURU,
    Graha.SUKRA,
    Graha.SHANI,
)
NODES = (Graha.RAHU, Graha.KETU)


def _lon(rasi_index: int, degrees_in_sign: float) -> float:
    return rasi_index * 30.0 + degrees_in_sign


# -- Checklist item 1: exaltation/debilitation degree table (§A) --


def test_exaltation_table_matches_dignity_md_section_a():
    """[[dignity]] §A's full table, BJ 1.13 + BPHS 3.49-50."""
    expected = {
        Graha.SURYA: (0, 10.0),    # Mesa
        Graha.CANDRA: (1, 3.0),    # Vrsabha
        Graha.MANGALA: (9, 28.0),  # Makara
        Graha.BUDHA: (5, 15.0),    # Kanya
        Graha.GURU: (3, 5.0),      # Karkata
        Graha.SUKRA: (11, 27.0),   # Mina
        Graha.SHANI: (6, 20.0),    # Tula
    }
    for graha, (rasi_index, degree) in expected.items():
        assert exaltation_sign(graha) == rasi_index, graha
        assert exaltation_degree(graha) == pytest.approx(degree), graha


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_every_exaltation_degree_lands_in_the_stated_sign(graha):
    """The stated degree (0-30) must itself fall inside the ucca rasi."""
    degree = exaltation_degree(graha)
    assert 0.0 <= degree < 30.0
    lon = _lon(exaltation_sign(graha), degree)
    assert rasi_of(lon).index == exaltation_sign(graha)
    assert is_exalted(lon, graha)


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_debilitation_is_exactly_180_degrees_opposite_and_same_degree(graha):
    """Both texts state nica as the 7th sign from ucca (BJ 1.13's
    asta-nicah; BPHS 3.50's saptama-bham), at the same degree (BPHS 3.50:
    taih eva amsaih)."""
    ucca_lon = _lon(exaltation_sign(graha), exaltation_degree(graha))
    nica_lon = _lon(debilitation_sign(graha), debilitation_degree(graha))
    assert (nica_lon - ucca_lon) % 360.0 == pytest.approx(180.0)
    assert debilitation_degree(graha) == exaltation_degree(graha)
    assert is_debilitated(nica_lon, graha)


def test_no_bj_word_numeral_confidence_grade_is_invented():
    """The wiki flags four specific word-numeral decodings as medium
    (manu-yuk, tri-navaka on the BJ side; astasvyah, bhamitah on the BPHS
    side) -- those exact four, no more, no fewer, per [[dignity]] §A."""
    medium_bj = {g for g, e in EXALTATION.items() if e.bj_confidence == "medium"}
    medium_bphs = {g for g, e in EXALTATION.items() if e.bphs_confidence == "medium"}
    assert medium_bj == {Graha.MANGALA, Graha.SUKRA}  # manu-yuk, tri-navaka
    assert medium_bphs == {Graha.MANGALA, Graha.SUKRA}  # astasvyah, bhamitah
    high_bj = {g for g, e in EXALTATION.items() if e.bj_confidence == "high"}
    assert high_bj == set(CLASSICAL_SEVEN) - medium_bj


# -- Checklist item 2: Jupiter's exaltation degree specifically --


def test_jupiter_exaltation_degree_rests_on_bj_and_iyer_not_bphs():
    """[[dignity]]'s one flagged-unresolved item: BPHS 3.50's `aksah`
    (expected 5) is NOT independently confirmed on the wiki author's own
    reading -- encode Jupiter's degree from BJ 1.13 + Iyer 1885 (solid),
    and keep the BPHS-side gap visible rather than assuming it away."""
    entry = EXALTATION[Graha.GURU]
    assert entry.degree == pytest.approx(5.0)
    assert entry.bj_confidence == "high"  # BJ 1.13's "indriya" + Iyer's digit-check
    assert entry.bphs_confidence == "unconfirmed"  # aksah -- see module docstring
    assert entry.bphs_word == "aksah"


# -- Boundary behaviour: exact exaltation/debilitation degree ("deepest") --


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_graha_at_exact_exaltation_degree_reports_deepest_exaltation(graha):
    lon_exact = _lon(exaltation_sign(graha), exaltation_degree(graha))
    assert is_at_exaltation_degree(lon_exact, graha)

    lon_off = _lon(exaltation_sign(graha), (exaltation_degree(graha) + 5.0) % 29.0)
    # only assert "not deepest" when the offset genuinely moved us away
    if abs(lon_off - lon_exact) > DEGREE_TOLERANCE:
        assert not is_at_exaltation_degree(lon_off, graha)
    # still exalted (whole-sign), just not at the peak
    assert is_exalted(lon_off, graha)


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_graha_at_exact_debilitation_degree_reports_deepest_debilitation(graha):
    lon_exact = _lon(debilitation_sign(graha), debilitation_degree(graha))
    assert is_at_debilitation_degree(lon_exact, graha)
    assert dignity_state(lon_exact, graha).is_deepest


def test_is_at_exaltation_degree_false_outside_the_sign_even_at_matching_degree_number():
    """A matching degree *number* in the wrong sign must not count."""
    sun_degree = exaltation_degree(Graha.SURYA)  # 10 deg, but in Mesa (sign 0)
    wrong_sign_lon = _lon(1, sun_degree)  # 10 deg Vrsabha, not Mesa
    assert not is_at_exaltation_degree(wrong_sign_lon, Graha.SURYA)


# -- Checklist item 3 + boundary: mulatrikona degree-arcs (§B) --


def test_mulatrikona_arcs_match_dignity_md_section_b():
    expected = {
        Graha.SURYA: (4, 0.0, 20.0),
        Graha.CANDRA: (1, 3.0, 30.0),
        Graha.MANGALA: (0, 0.0, 12.0),
        Graha.BUDHA: (5, 15.0, 20.0),
        Graha.GURU: (8, 0.0, 10.0),
        Graha.SUKRA: (6, 0.0, 15.0),
        Graha.SHANI: (10, 0.0, 20.0),
    }
    for graha, (rasi_index, start, end) in expected.items():
        arc = mulatrikona_arc(graha)
        assert arc.rasi_index == rasi_index, graha
        assert arc.start_degree == pytest.approx(start), graha
        assert arc.end_degree == pytest.approx(end), graha


def test_mulatrikona_arc_boundary_start_inclusive_end_exclusive():
    """Saturn: mulatrikona arc is Kumbha 0-20; the rest of Kumbha (20-30)
    is Saturn's own sign (svaksetra), not mulatrikona. Kumbha is not
    Saturn's exaltation sign (Tula is), so this boundary is not masked by
    the higher-priority ucca branch in dignity_state."""
    just_inside = _lon(10, 19.999999)
    at_boundary = _lon(10, 20.0)
    just_outside = _lon(10, 20.000001)

    assert is_mulatrikona_arc(just_inside, Graha.SHANI)
    assert not is_mulatrikona_arc(at_boundary, Graha.SHANI)
    assert not is_mulatrikona_arc(just_outside, Graha.SHANI)

    assert dignity_state(at_boundary, Graha.SHANI).grade == DignityGrade.SVAKSETRA
    assert is_own_sign(at_boundary, Graha.SHANI)


def test_mulatrikona_arcs_dont_overlap_own_sign_arcs_incorrectly():
    """For the five grahas whose mulatrikona sign is also (one of) their
    own sign(s), the BPHS arc must fall strictly inside 0-30 and the
    remainder of that same sign must read back as svaksetra, not
    mulatrikona -- the two must partition the sign, not overlap."""
    for graha in (Graha.MANGALA, Graha.GURU, Graha.SUKRA, Graha.SHANI):
        arc = mulatrikona_arc(graha)
        assert arc.rasi_index in own_signs(graha)
        # a point past the arc, still in-sign, is own -- not mulatrikona
        remainder_degree = (arc.end_degree + 30.0) / 2.0 if arc.end_degree < 30.0 else None
        if remainder_degree is not None:
            lon = _lon(arc.rasi_index, remainder_degree)
            assert not is_mulatrikona_arc(lon, graha)
            assert is_own_sign(lon, graha)
            # Sun/Mars/Jupiter/Venus/Saturn's mulatrikona sign isn't their
            # ucca sign, so dignity_state should agree with is_own_sign here
            assert dignity_state(lon, graha).grade == DignityGrade.SVAKSETRA


# -- Checklist item 4: never attribute mulatrikona arcs to BJ; the BJ/BPHS
# divergence must be observable through the API --


def test_bj_gives_no_degree_arc_only_a_sign():
    """BJ 1.14's mulatrikona is sign-only -- MULATRIKONA_SIGN carries no
    degree information at all (it is a dict[Graha, int], not an arc)."""
    for graha in CLASSICAL_SEVEN:
        assert isinstance(mulatrikona_sign(graha), int)
    # and it must equal the *sign* half of the BPHS arc, not a coincidence:
    for graha in CLASSICAL_SEVEN:
        assert mulatrikona_sign(graha) == mulatrikona_arc(graha).rasi_index


def test_bj_vs_bphs_mulatrikona_divergence_is_observable_via_dignity_state():
    """The money test for [[dignity]] §B's recorded disagreement: Mars at
    20 deg Mesa is past BPHS's mulatrikona arc (0-12 deg) -- BPHS calls it
    plain own sign -- but BJ 1.14 draws no finer line within Mesa at all,
    so the whole-sign reading still calls it mulatrikona. Both answers are
    correct readings of their respective text; the API must expose both,
    not silently pick one."""
    lon = _lon(0, 20.0)  # 20 deg Mesa -- Mars's mulatrikona sign, past the BPHS arc

    assert is_mulatrikona_sign(lon, Graha.MANGALA)  # BJ: yes, whole sign
    assert not is_mulatrikona_arc(lon, Graha.MANGALA)  # BPHS: no, past the arc

    bphs_state = dignity_state(lon, Graha.MANGALA, mulatrikona_source="bphs_arc")
    bj_state = dignity_state(lon, Graha.MANGALA, mulatrikona_source="bj_sign")

    assert bphs_state.grade == DignityGrade.SVAKSETRA
    assert bj_state.grade == DignityGrade.MULATRIKONA
    assert bj_state.mulatrikona_basis == "bj_sign"
    assert bphs_state.mulatrikona_basis is None  # svaksetra, not mulatrikona


def test_do_not_attribute_mulatrikona_arc_to_bj_at_the_data_level():
    """Structural guard: the BJ-sourced table has no arc type at all, so a
    future edit cannot silently smuggle a BPHS-only degree into it."""
    assert set(MULATRIKONA_ARC) == set(CLASSICAL_SEVEN)
    assert all(isinstance(v, int) for v in MULATRIKONA_SIGN.values())


# -- Checklist item 5: Rahu/Ketu return weaker/absent states, not fabricated ones --


@pytest.mark.parametrize("graha", NODES)
def test_node_exaltation_sign_known_but_degree_is_not(graha):
    assert isinstance(exaltation_sign(graha), int)
    with pytest.raises(ValueError):
        exaltation_degree(graha)


@pytest.mark.parametrize("graha", NODES)
def test_node_has_no_debilitation_at_all(graha):
    with pytest.raises(ValueError):
        debilitation_sign(graha)
    with pytest.raises(ValueError):
        debilitation_degree(graha)


@pytest.mark.parametrize("graha", NODES)
def test_node_mulatrikona_sign_known_but_arc_is_not(graha):
    assert isinstance(mulatrikona_sign(graha), int)
    with pytest.raises(ValueError):
        mulatrikona_arc(graha)
    lon = _lon(mulatrikona_sign(graha), 15.0)
    with pytest.raises(ValueError):
        is_mulatrikona_arc(lon, graha)


def test_node_own_house_has_a_recorded_kenacit_alternate():
    """BPHS 46.36 records its own alternate view for the nodes' own
    house -- both values must be exposed, neither silently dropped."""
    rahu_primary, rahu_alt = node_own_signs(Graha.RAHU)
    ketu_primary, ketu_alt = node_own_signs(Graha.KETU)
    assert rahu_primary == 10  # Kumbha
    assert rahu_alt == 5       # Kanya, kenacit
    assert ketu_primary == 7   # Vrscika
    assert ketu_alt == 11      # Mina, kenacit
    assert rahu_primary != rahu_alt
    assert ketu_primary != ketu_alt


def test_node_own_signs_raises_for_a_classical_graha():
    with pytest.raises(ValueError):
        node_own_signs(Graha.SURYA)


@pytest.mark.parametrize("graha", NODES)
def test_node_never_gets_svaksetra_or_nica_via_own_signs(graha):
    """Rahu/Ketu are never a RASI_LORDS entry (rasi.py's own test asserts
    this) -- own_signs()/is_own_sign() must reflect that, not silently
    substitute the weaker BPHS own-house fact."""
    assert own_signs(graha) == ()
    for rasi_index in range(12):
        assert not is_own_sign(_lon(rasi_index, 10.0), graha)


@pytest.mark.parametrize("graha", NODES)
def test_node_dignity_state_never_fabricates_svaksetra_or_nica(graha):
    """Sweep every sign: dignity_state for a node may only ever report
    UCCA, MULATRIKONA, or NEUTRAL -- never SVAKSETRA (that BPHS fact is
    exposed only via node_own_signs, deliberately not folded in here) and
    never NICA (no source states one)."""
    seen_grades = set()
    for rasi_index in range(12):
        for degree in (0.0, 15.0, 29.0):
            state = dignity_state(_lon(rasi_index, degree), graha)
            seen_grades.add(state.grade)
            assert state.grade not in (DignityGrade.SVAKSETRA, DignityGrade.NICA)
            assert not state.is_deepest  # nodes have no stated degree to be "deepest" at
    assert DignityGrade.UCCA in seen_grades
    assert DignityGrade.MULATRIKONA in seen_grades
    assert DignityGrade.NEUTRAL in seen_grades


def test_node_at_its_own_bphs_house_is_not_silently_promoted_to_svaksetra():
    """Direct demonstration of 'do not silently give them the same
    treatment as the seven classical grahas': Rahu sitting in its own
    BPHS-declared house (Kumbha) -- which is neither its ucca sign
    (Vrsabha) nor its mulatrikona sign (Mithuna) -- reports NEUTRAL
    through the combined accessor, not SVAKSETRA."""
    rahu_own_rasi, _ = node_own_signs(Graha.RAHU)
    lon = _lon(rahu_own_rasi, 10.0)
    assert dignity_state(lon, Graha.RAHU).grade == DignityGrade.NEUTRAL


def test_node_ucca_and_mulatrikona_signs_match_bphs_46_35():
    assert NODE_DIGNITY[Graha.RAHU].ucca_rasi == 1        # Vrsabha
    assert NODE_DIGNITY[Graha.RAHU].mulatrikona_rasi == 2  # Mithuna
    assert NODE_DIGNITY[Graha.KETU].ucca_rasi == 7         # Vrscika
    assert NODE_DIGNITY[Graha.KETU].mulatrikona_rasi == 8  # Dhanus


@pytest.mark.parametrize("graha", NODES)
def test_node_dignity_state_reports_ucca_at_its_bphs_exaltation_sign(graha):
    lon = _lon(exaltation_sign(graha), 12.0)
    state = dignity_state(lon, graha)
    assert state.grade == DignityGrade.UCCA
    assert state.mulatrikona_basis is None


@pytest.mark.parametrize("graha", NODES)
def test_node_dignity_state_reports_mulatrikona_with_node_basis_label(graha):
    lon = _lon(NODE_DIGNITY[graha].mulatrikona_rasi, 12.0)
    state = dignity_state(lon, graha)
    assert state.grade == DignityGrade.MULATRIKONA
    assert state.mulatrikona_basis == "bphs_sign_node"


# -- Checklist item 6: keep the three strength schemes separate (out of scope) --


def test_bala_formulas_are_out_of_scope_not_reproduced():
    """[[dignity]] §D is explicit that BJ 20.11's fraction table, BPHS
    45.5-6's Jagrat/Svapna/Susupti scheme and BPHS 27's uccabala/
    sthana-bala formulas are separate mechanisms, flagged as pointers, not
    reproduced on this page -- this module must not quietly grow any of
    them under a plausible-looking name."""
    import vedic.dignity as dignity_module

    out_of_scope_names = (
        "uccabala",
        "sthanabala",
        "sthana_bala",
        "spashtabala",
        "spashta_bala",
        "jagrat",
        "svapna",
        "susupti",
        "grahavastha",
    )
    for name in out_of_scope_names:
        assert not hasattr(dignity_module, name)


# -- Svakshetra: derived from rasi.RASI_LORDS, not restated --


def test_own_signs_matches_rasi_lords_and_is_not_a_separate_table():
    from vedic.rasi import RASI_LORDS

    for graha in CLASSICAL_SEVEN:
        expected = tuple(i for i, lord in enumerate(RASI_LORDS) if lord is graha)
        assert own_signs(graha) == expected
        assert len(expected) >= 1


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_is_own_sign_true_throughout_the_lorded_sign(graha):
    for rasi_index in own_signs(graha):
        assert is_own_sign(_lon(rasi_index, 0.0), graha)
        assert is_own_sign(_lon(rasi_index, 29.9), graha)


# -- Combined dignity_state: general shape / priority checks --


def test_dignity_state_grade_is_neutral_when_nothing_applies():
    # Sun in Kumbha (Aquarius): not exalted, not mulatrikona, not own, not debilitated
    state = dignity_state(_lon(10, 15.0), Graha.SURYA)
    assert state.grade == DignityGrade.NEUTRAL
    assert not state.is_deepest
    assert state.mulatrikona_basis is None


def test_dignity_state_invalid_mulatrikona_source_raises():
    with pytest.raises(ValueError):
        dignity_state(0.0, Graha.SURYA, mulatrikona_source="bogus")


def test_dignity_state_rasi_index_and_degrees_match_rasi_of():
    lon = _lon(7, 12.5)
    state = dignity_state(lon, Graha.BUDHA)
    placement = rasi_of(lon)
    assert state.rasi_index == placement.index
    assert state.degrees_in_sign == pytest.approx(placement.degrees_in_sign)


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_ucca_outranks_mulatrikona_for_the_moon_style_sign_coincidence(graha):
    """Wherever a graha's ucca sign and mulatrikona sign coincide (only
    the Moon, per [[dignity]] §B), the combined state must report UCCA for
    the whole sign, not MULATRIKONA, even inside the BPHS arc."""
    if exaltation_sign(graha) != mulatrikona_sign(graha):
        pytest.skip(f"{graha} has no ucca/mulatrikona sign coincidence")
    lon = _lon(exaltation_sign(graha), mulatrikona_arc(graha).start_degree + 1.0)
    assert dignity_state(lon, graha).grade == DignityGrade.UCCA


def test_moon_ucca_and_mulatrikona_sign_coincide_taurus():
    assert exaltation_sign(Graha.CANDRA) == mulatrikona_sign(Graha.CANDRA) == 1


def test_mercury_triple_coincidence_sign():
    """Exaltation, mulatrikona and own sign are all Kanya for Mercury --
    dignity_state must still resolve to exactly one grade (UCCA, ranked
    highest), never raise or return an ambiguous result."""
    assert exaltation_sign(Graha.BUDHA) == mulatrikona_sign(Graha.BUDHA) == 5
    assert 5 in own_signs(Graha.BUDHA)
    for degree in (0.0, 14.9, 17.0, 25.0, 29.9):
        state = dignity_state(_lon(5, degree), Graha.BUDHA)
        assert state.grade == DignityGrade.UCCA


@pytest.mark.parametrize("graha", CLASSICAL_SEVEN)
def test_every_nica_sign_differs_from_every_own_and_mulatrikona_sign(graha):
    """Sanity check that the classical seven's nica sign never collides
    with their own dignity signs -- so dignity_state's branch order never
    has to arbitrate a real conflict for nica."""
    nica = debilitation_sign(graha)
    assert nica not in own_signs(graha)
    assert nica != mulatrikona_sign(graha)
    assert nica != exaltation_sign(graha)
