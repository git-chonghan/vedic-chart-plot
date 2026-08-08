import pytest

from vedic.bhava import bhava_index


def _whole_sign_cusps(lagna_sign_start: float) -> tuple:
    """12 cusps for whole-sign ('W') houses: sign boundaries starting at the
    lagna's own sign, per config.py's house_system='W' docstring."""
    return tuple((lagna_sign_start + 30.0 * i) % 360.0 for i in range(12))


def test_whole_sign_lagna_itself_is_house_1():
    cusps = _whole_sign_cusps(lagna_sign_start=60.0)  # ascendant somewhere in Gemini
    assert bhava_index(65.0, cusps) == 1


def test_whole_sign_wraps_around_360():
    cusps = _whole_sign_cusps(lagna_sign_start=330.0)  # ascendant in Pisces
    assert bhava_index(340.0, cusps) == 1  # still Pisces -> house 1
    assert bhava_index(15.0, cusps) == 2  # Aries -> house 2, wrapped past 360


def test_whole_sign_opposite_house_is_7():
    cusps = _whole_sign_cusps(lagna_sign_start=60.0)
    assert bhava_index(245.0, cusps) == 7  # Sagittarius, 7 signs on from Gemini


def test_equal_from_aries_scheme_n_differs_from_whole_sign():
    """config.py: 'N' (equal, house 1 fixed at 0 Aries) is a different scheme
    from 'W' -- confirm bhava_index reads the two differently given cusps
    from each."""
    n_cusps = tuple(30.0 * i for i in range(12))  # house 1 = 0-30 Aries, always
    w_cusps = _whole_sign_cusps(lagna_sign_start=60.0)  # house 1 = Gemini

    longitude = 10.0  # Aries
    assert bhava_index(longitude, n_cusps) == 1
    assert bhava_index(longitude, w_cusps) != 1


def test_cuspal_scheme_uneven_arcs():
    """A non-whole-sign scheme (e.g. Placidus/'P') produces unequal arcs; the
    function must not assume 30-degree spacing."""
    cusps = (10.0, 50.0, 70.0, 100.0, 130.0, 160.0, 190.0, 230.0, 250.0, 280.0, 310.0, 340.0)
    assert bhava_index(30.0, cusps) == 1  # between cusp0 (10) and cusp1 (50)
    assert bhava_index(60.0, cusps) == 2  # between cusp1 (50) and cusp2 (70)
    assert bhava_index(5.0, cusps) == 12  # wraps past 360 back to cusp0


def test_rejects_wrong_number_of_cusps():
    with pytest.raises(ValueError):
        bhava_index(10.0, (0.0, 30.0))
