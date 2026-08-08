import pytest

from vedic.naksatra import NAKSATRA_NAMES, NAKSATRA_SPAN, PADA_SPAN, naksatra_of


def test_naksatra_names_count_is_27_no_abhijit():
    """[[naksatra]]: abhijit (the intercalary 28th nakshatra some other texts
    use) has zero occurrences in either Bhrhajjataka source or BPHS -- BJ
    ch. 16 names exactly 27 and stops."""
    assert len(NAKSATRA_NAMES) == 27
    assert "Abhijit" not in NAKSATRA_NAMES
    assert NAKSATRA_NAMES[0] == "Aśvinī"
    assert NAKSATRA_NAMES[-1] == "Revatī"


def test_span_arithmetic_is_derived_not_a_verse_value():
    assert NAKSATRA_SPAN == pytest.approx(13 + 20 / 60)  # 13 deg 20'
    assert PADA_SPAN == pytest.approx(3 + 20 / 60)  # 3 deg 20'
    assert 27 * NAKSATRA_SPAN == pytest.approx(360.0)
    assert 4 * PADA_SPAN == pytest.approx(NAKSATRA_SPAN)


@pytest.mark.parametrize(
    "longitude,expected_index,expected_pada",
    [
        (0.0, 0, 1),
        (3.0, 0, 1),
        (3.5, 0, 2),
        (6.9, 0, 3),
        (10.1, 0, 4),
        (13.0 + 19.9 / 60, 0, 4),  # just under the Asvini/Bharani boundary
        (13.0 + 20 / 60, 1, 1),  # exactly at the boundary -> Bharani starts
        (359.9, 26, 4),  # end of Revati
    ],
)
def test_naksatra_of_boundaries(longitude, expected_index, expected_pada):
    placement = naksatra_of(longitude)
    assert placement.index == expected_index
    assert placement.pada == expected_pada


def test_naksatra_of_wraps_longitude_outside_0_360():
    assert naksatra_of(360.0).index == 0
    assert naksatra_of(370.0).index == naksatra_of(10.0).index


def test_naksatra_name_matches_index():
    placement = naksatra_of(200.0)
    assert placement.name == NAKSATRA_NAMES[placement.index]
