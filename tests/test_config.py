import pytest

from vedic.config import ChartConfig, DEFAULT_CONFIG


def test_default_config_is_valid():
    assert DEFAULT_CONFIG.ayanamsa == "lahiri"
    assert DEFAULT_CONFIG.node_mode == "mean"
    assert DEFAULT_CONFIG.house_system == "W"
    assert DEFAULT_CONFIG.ephemeris_mode == "swieph"
    DEFAULT_CONFIG.validate()  # must not raise


@pytest.mark.parametrize(
    "field,value",
    [
        ("ayanamsa", "fagan_bradley"),  # a real swisseph mode, but not exposed here
        ("ayanamsa", "typo"),
        ("node_mode", "average"),
        ("house_system", "X"),
        ("house_system", "w"),  # case-sensitive: lowercase is not the same code
        ("ephemeris_mode", "jpl"),
    ],
)
def test_validate_rejects_unknown_options(field, value):
    config = ChartConfig(**{field: value})
    with pytest.raises(ValueError):
        config.validate()


def test_validate_accepts_every_documented_ayanamsa():
    for value in ("lahiri", "raman", "krishnamurti", "true_citra", "lahiri_icrc"):
        ChartConfig(ayanamsa=value).validate()


def test_lahiri_icrc_is_distinct_from_lahiri():
    """CLAUDE.md/[[ayanamsa]]: SE_SIDM_LAHIRI_ICRC (46) must never be a silent
    substitute for plain lahiri (1) -- they must at least be distinct strings."""
    assert ChartConfig().ayanamsa != ChartConfig(ayanamsa="lahiri_icrc").ayanamsa


def test_house_system_w_and_n_are_distinct_codes():
    """CLAUDE.md: 'N' (whole signs from 0 Aries) is a different thing from 'W'
    (whole sign from the lagna's own sign) -- do not confuse them."""
    assert ChartConfig(house_system="W").house_system != ChartConfig(house_system="N").house_system
