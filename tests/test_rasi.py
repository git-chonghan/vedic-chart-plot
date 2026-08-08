import pytest

from vedic.rasi import (
    RASI_LORDS,
    RASI_NAMES,
    RASI_QUALITY,
    RASI_TRIKONA,
    TRIKONA_GROUPS,
    rasi_lord,
    rasi_of,
    rasi_quality,
    rasi_trikona,
)
from vedic.types import Graha


def test_rasi_names_are_meza_first_twelve_signs():
    assert len(RASI_NAMES) == 12
    assert RASI_NAMES[0] == "Meṣa"
    assert RASI_NAMES[-1] == "Mīna"


@pytest.mark.parametrize(
    "longitude,expected_index,expected_name",
    [
        (0.0, 0, "Meṣa"),
        (15.0, 0, "Meṣa"),
        (29.999, 0, "Meṣa"),
        (30.0, 1, "Vṛṣabha"),
        (59.999, 1, "Vṛṣabha"),
        (60.0, 2, "Mithuna"),
        (350.0, 11, "Mīna"),
        (359.999, 11, "Mīna"),
    ],
)
def test_rasi_of_boundaries(longitude, expected_index, expected_name):
    placement = rasi_of(longitude)
    assert placement.index == expected_index
    assert placement.name == expected_name


def test_rasi_of_degrees_in_sign():
    placement = rasi_of(47.5)
    assert placement.index == 1
    assert placement.degrees_in_sign == pytest.approx(17.5)


def test_rasi_of_wraps_longitude_outside_0_360():
    assert rasi_of(360.0).index == 0
    assert rasi_of(370.0).index == rasi_of(10.0).index
    assert rasi_of(-10.0).index == rasi_of(350.0).index


# -- Part B: the per-rasi attribute tables (rasi.md), added in Phase 2 --


def test_rasi_lords_table_matches_bj_1_06():
    """BJ 1.06's own sequence, Mesa->Mina: Mars, Venus, Mercury, Moon, Sun,
    Mercury, Venus, Mars, Jupiter, Saturn, Saturn, Jupiter. confidence: high
    on [[rasi]] -- directly stated."""
    assert len(RASI_LORDS) == 12
    expected = (
        Graha.MANGALA,
        Graha.SUKRA,
        Graha.BUDHA,
        Graha.CANDRA,
        Graha.SURYA,
        Graha.BUDHA,
        Graha.SUKRA,
        Graha.MANGALA,
        Graha.GURU,
        Graha.SHANI,
        Graha.SHANI,
        Graha.GURU,
    )
    assert RASI_LORDS == expected
    for index, name in enumerate(RASI_NAMES):
        assert rasi_lord(index) == RASI_LORDS[index], name


def test_no_rasi_lord_is_a_node():
    """Rahu/Ketu are never a classical sign-lord -- BJ 1.06 lists only the
    seven classical grahas as gṛha-aṃśaka-pāḥ."""
    assert Graha.RAHU not in RASI_LORDS
    assert Graha.KETU not in RASI_LORDS


def test_rasi_quality_repeating_triad_from_mesa():
    """BJ 1.11 names cara/sthira/dvisvabhava but, per [[rasi]], never lists
    them sign-by-sign in that verse; the assignment used here (the standard
    repeating triad from Mesa) is `confidence: medium-high` -- cross-checked
    against BJ 1.06/1.14's vargottama rule rather than asserted outright.
    Flagged here the same way, not treated as verse-stated fact."""
    assert len(RASI_QUALITY) == 12
    assert RASI_QUALITY[0] == "cara"  # Mesa
    assert RASI_QUALITY[1] == "sthira"  # Vrsabha
    assert RASI_QUALITY[2] == "dvisvabhava"  # Mithuna
    for index in range(12):
        assert rasi_quality(index) == RASI_QUALITY[index]
    # the triad must repeat exactly every 3 signs
    for index in range(12):
        assert RASI_QUALITY[index] == RASI_QUALITY[index % 3]


def test_rasi_quality_groups_are_the_documented_signs():
    cara = {RASI_NAMES[i] for i in range(12) if RASI_QUALITY[i] == "cara"}
    sthira = {RASI_NAMES[i] for i in range(12) if RASI_QUALITY[i] == "sthira"}
    dvisvabhava = {RASI_NAMES[i] for i in range(12) if RASI_QUALITY[i] == "dvisvabhava"}
    assert cara == {"Meṣa", "Karkaṭa", "Tulā", "Makara"}
    assert sthira == {"Vṛṣabha", "Siṃha", "Vṛścika", "Kumbha"}
    assert dvisvabhava == {"Mithuna", "Kanyā", "Dhanus", "Mīna"}


def test_rasi_trikona_groups_match_bj_1_11():
    """BJ 1.11: East = Mesa/Simha/Dhanus, South = Vrsabha/Kanya/Makara,
    West = Mithuna/Tula/Kumbha, North = Karkata/Vrscika/Mina.
    confidence: high -- directly stated."""
    assert len(RASI_TRIKONA) == 12
    for index in range(12):
        assert rasi_trikona(index) == RASI_TRIKONA[index]
    assert TRIKONA_GROUPS["East"] == ("Meṣa", "Siṃha", "Dhanus")
    assert TRIKONA_GROUPS["South"] == ("Vṛṣabha", "Kanyā", "Makara")
    assert TRIKONA_GROUPS["West"] == ("Mithuna", "Tulā", "Kumbha")
    assert TRIKONA_GROUPS["North"] == ("Karkaṭa", "Vṛścika", "Mīna")
    # every rasi's own trikona label must place it inside its group's tuple
    for index, name in enumerate(RASI_NAMES):
        group = RASI_TRIKONA[index]
        assert name in TRIKONA_GROUPS[group]


def test_trikona_groups_are_disjoint_and_exhaustive():
    seen = set()
    for names in TRIKONA_GROUPS.values():
        assert len(names) == 3
        seen.update(names)
    assert seen == set(RASI_NAMES)
