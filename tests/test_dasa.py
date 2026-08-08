"""Tests for dasa.py -- step 8, Vimsottari daśā.

Mirrors dasa.md's 4-item verification checklist (per CLAUDE.md's Testing
section): (1) the 46.15 Mercury emendation sums to 120, (2) the ÷9 remainder
convention's one given sanity check (Krttika -> first lord), (3) the 46.16
balance-at-birth fraction arithmetic, (4) nakshatra/ayanamsa consistency is
exercised indirectly via chart.cast in the last test below.

All birth data below is synthetic (an arbitrary date/time/place), never a
real person's, per CLAUDE.md rule 7 / the wiki's privacy rule.
"""

import datetime

import pytest

from vedic import dasa
from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.naksatra import NAKSATRA_NAMES, NAKSATRA_SPAN
from vedic.types import BirthInput, Graha


def test_vimsottari_years_sum_to_120():
    """BPHS 46.14 derives 120 as the total; the Mercury=17 reading at 46.15
    is an emendation of a duplicated 'nava-candra' (19) -- this assertion is
    exactly what the module docstring promises: an edit to VIMSOTTARI_YEARS
    that breaks the 120 total fails loudly here, rather than silently."""
    assert dasa.VIMSOTTARI_CYCLE_YEARS == pytest.approx(120.0)
    assert sum(dasa.VIMSOTTARI_YEARS.values()) == pytest.approx(120.0)


def test_mercury_period_is_the_emended_17_not_transmitted_19():
    assert dasa.VIMSOTTARI_YEARS[Graha.BUDHA] == pytest.approx(17.0)


def test_lord_order_matches_period_table_row_order():
    assert dasa.VIMSOTTARI_LORD_ORDER == (
        Graha.SURYA,
        Graha.CANDRA,
        Graha.MANGALA,
        Graha.RAHU,
        Graha.GURU,
        Graha.SHANI,
        Graha.BUDHA,
        Graha.KETU,
        Graha.SUKRA,
    )


def test_starting_lord_krttika_sanity_check():
    """dasa.md's own sanity check: "Krttika is nakshatra 3 (1-indexed), and
    counting from Krttika itself gives count 1, which must map to the
    *first* lord" -- i.e. Sun. This is the one fixed point the wiki gives;
    everything else about the +9 remainder convention is documented choice,
    not re-derived here (see dasa.py's module docstring)."""
    krttika_index = NAKSATRA_NAMES.index("Kṛttikā")
    assert krttika_index == 2  # 3rd nakshatra, 1-indexed
    assert dasa.starting_lord(krttika_index) is Graha.SURYA


def test_starting_lord_cycles_every_9_nakshatras():
    """BPHS 46.12: the lords run 'three times through the 27 nakshatras' --
    i.e. the 9-lord cycle repeats exactly 3 times over 27 nakshatras, so the
    same lord must recur every 9 nakshatras from any starting point."""
    for index in range(27):
        assert dasa.starting_lord(index) is dasa.starting_lord((index + 9) % 27)


def test_starting_lord_uses_every_lord_exactly_three_times_over_27():
    from collections import Counter

    counts = Counter(dasa.starting_lord(i) for i in range(27))
    assert set(counts) == set(dasa.VIMSOTTARI_LORD_ORDER)
    assert all(count == 3 for count in counts.values())


def test_no_hardcoded_naksatra_to_lord_dict():
    """[[naksatra]]'s verification checklist forbids importing
    Vimsottari-lord attributions from general nakshatra lore -- dasa.py must
    compute the lord via the +9 rule, not look it up in a table keyed by
    nakshatra name/index. Structural check: no module-level object in
    dasa.py maps a nakshatra name (or all 27 names) to a Graha -- unlike
    naksatra.py's NAKSATRA_BJ_EPITHET, dasa.py should have no such
    dict/tuple at all keyed on the 27 nakshatra names."""
    for value in vars(dasa).values():
        if isinstance(value, dict):
            keys = set(value.keys())
            assert not keys.issuperset(set(NAKSATRA_NAMES)), (
                "dasa.py must not hard-code a nakshatra-name-keyed lord "
                "table -- the starting lord must be computed via "
                "starting_lord()'s +9 rule"
            )


@pytest.mark.parametrize(
    "config_kwargs",
    [
        {},
        {"dasa_year_length": "civil_360"},
        {"dasa_year_length": "tropical_365_25"},
    ],
)
def test_balance_at_birth_zero_elapsed_gives_full_nominal_balance(config_kwargs):
    """BPHS 46.16: if the Moon sits exactly at the start of its nakshatra
    (bhayata = 0), nothing has elapsed, so the balance equals the full
    nominal period."""
    config = ChartConfig(**config_kwargs).validate()
    # Exactly at the start of Krttika (index 2) -> lord Surya, 6 years.
    longitude = 2 * NAKSATRA_SPAN
    result = dasa.compute(longitude, birth_jd_ut=2451545.0, config=config)
    assert result.starting_lord is Graha.SURYA
    assert result.balance_years == pytest.approx(6.0, abs=1e-6)


def test_balance_at_birth_halfway_through_naksatra():
    """Halfway through the nakshatra (bhayata = bhabhoga / 2) -> half the
    nominal period elapsed, half remains -- BPHS 46.16's own ratio rule."""
    longitude = 2 * NAKSATRA_SPAN + NAKSATRA_SPAN / 2.0  # halfway through Krttika
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    assert result.starting_lord is Graha.SURYA
    assert result.balance_years == pytest.approx(3.0, abs=1e-6)


def test_balance_at_birth_just_before_naksatra_end_gives_small_balance():
    longitude = 3 * NAKSATRA_SPAN - 0.01  # just before Krttika ends
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    assert 0.0 < result.balance_years < 0.01


@pytest.mark.parametrize("longitude", [0.0, 12.3, 47.9, 100.0, 199.99, 300.5, 359.9])
def test_mahadasas_tile_a_full_120_year_span(longitude):
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    total_years = sum(m.years for m in result.mahadasas)
    assert total_years == pytest.approx(120.0, abs=1e-6)
    # contiguous: each period starts exactly where the previous one ended
    for earlier, later in zip(result.mahadasas, result.mahadasas[1:]):
        assert later.start_jd == pytest.approx(earlier.end_jd, abs=1e-6)
    assert result.mahadasas[0].start_jd == pytest.approx(2451545.0, abs=1e-9)


@pytest.mark.parametrize("longitude", [0.0, 12.3, 47.9, 100.0, 199.99, 300.5, 359.9])
def test_antardasas_sum_to_their_mahadasa_years(longitude):
    """The proportional rule (mahalord_years * antarlord_years / 120) must
    tile each mahadasha exactly, whether that mahadasha is the birth-balance
    one (partly elapsed before birth) or a later, full or span-clipped one."""
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    for maha in result.mahadasas:
        antar_total = sum(a.years for a in maha.antardasas)
        assert antar_total == pytest.approx(maha.years, abs=1e-4)
        for earlier, later in zip(maha.antardasas, maha.antardasas[1:]):
            assert later.start_jd == pytest.approx(earlier.end_jd, abs=1e-6)


def test_first_mahadasa_antardasa_sequence_starts_at_mahadasa_lord_when_nothing_elapsed():
    """'the sequence within a mahadasha starts from the mahadasha lord
    itself' -- directly visible only when nothing has elapsed pre-birth
    (otherwise the already-elapsed head is correctly dropped, see the
    partial-first-antardasha test below)."""
    longitude = 2 * NAKSATRA_SPAN  # exactly at the start of Krttika/Surya
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    first_maha = result.mahadasas[0]
    assert first_maha.graha is Graha.SURYA
    assert first_maha.antardasas[0].graha is Graha.SURYA
    assert len(first_maha.antardasas) == 9


def test_first_mahadasa_antardasa_sequence_drops_already_elapsed_head():
    """When part of the birth mahadasha has already elapsed (the ordinary
    case), the antardasha actually running at birth need not be the
    mahadasha lord's own antardasha -- the already-elapsed portion (BPHS
    46.16) legitimately consumes it."""
    longitude = 2 * NAKSATRA_SPAN + NAKSATRA_SPAN * 0.9  # 90% through Krttika/Surya
    result = dasa.compute(longitude, birth_jd_ut=2451545.0)
    first_maha = result.mahadasas[0]
    assert first_maha.graha is Graha.SURYA
    # 90% of a 6-year mahadasha elapsed -- well past Surya's own antardasha
    # (6*6/120 = 0.3 years, i.e. 5% of the mahadasha), so the antardasha in
    # force at birth is a later lord's, not Surya's own.
    assert first_maha.antardasas[0].graha is not Graha.SURYA
    # But every antardasha shown belongs to the fixed cyclic order from Surya.
    order = dasa.VIMSOTTARI_LORD_ORDER
    start_idx = order.index(Graha.SURYA)
    expected_cycle = [order[(start_idx + i) % 9] for i in range(9)]
    shown = [a.graha for a in first_maha.antardasas]
    assert shown == expected_cycle[-len(shown):]


def test_unsupported_dasa_system_raises_rather_than_silently_computing():
    with pytest.raises(ValueError):
        ChartConfig(dasa_system="astottari").validate()


def test_compute_rejects_unimplemented_dasa_system_even_if_config_not_prevalidated():
    # A config that individually validates but is not "vimsottari" (there is
    # only one valid value today, so this exercises compute()'s own guard by
    # constructing a config object directly with a bypassed field).
    import dataclasses

    config = dataclasses.replace(ChartConfig(), dasa_system="vimsottari")
    dasa.compute(45.0, 2451545.0, config)  # must not raise -- sanity check
    bad_config = dataclasses.replace(config, dasa_system="astottari")
    with pytest.raises(ValueError):
        dasa.compute(45.0, 2451545.0, bad_config)


def test_dasa_year_length_choice_shifts_dates():
    """The 360-day vs sidereal-year vs Julian-year choice is a real,
    documented divergence -- not a cosmetic difference -- per config.py's
    dasa_year_length docstring."""
    savana = dasa.compute(45.0, 2451545.0, ChartConfig(dasa_year_length="civil_360"))
    julian = dasa.compute(45.0, 2451545.0, ChartConfig(dasa_year_length="tropical_365_25"))
    # Same balance in *years*, but different end dates in JD, since a "year"
    # is a different number of days under each config.
    assert savana.balance_years == pytest.approx(julian.balance_years, abs=1e-9)
    assert savana.mahadasas[0].end_jd != pytest.approx(julian.mahadasas[0].end_jd, abs=1e-3)


def test_jd_to_datetime_round_trips_against_a_known_epoch():
    """JD 2451545.0 is the well-known J2000.0 epoch: 2000-01-01 12:00 UTC."""
    dt = dasa.jd_to_datetime(2451545.0)
    assert dt == datetime.datetime(2000, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)


def test_chart_cast_wires_dasa_in_and_reports_the_config():
    """Integration: chart.cast (composition layer, no rules of its own)
    must populate Chart.dasa from the same Moon longitude it places into
    Chart.grahas, under the active ChartConfig.dasa_system."""
    synthetic_birth = BirthInput(
        moment=datetime.datetime(1985, 3, 21, 14, 30, 0),
        tz_name="America/New_York",
        latitude=40.7128,
        longitude=-74.0060,
    )
    config = ChartConfig(ephemeris_mode="moseph").validate()
    result = cast(synthetic_birth, config)

    assert result.config.dasa_system == "vimsottari"
    assert result.dasa.starting_lord in dasa.VIMSOTTARI_LORD_ORDER
    assert 0.0 <= result.dasa.balance_years <= 20.0
    assert len(result.dasa.mahadasas) >= 9
    assert sum(m.years for m in result.dasa.mahadasas) == pytest.approx(120.0, abs=1e-6)

    # The daśā must be anchored to the same Moon longitude naksatra.naksatra_of
    # would independently place -- cross-check via starting_lord's own rule.
    from vedic import naksatra

    moon_naksatra = naksatra.naksatra_of(result.moon.longitude)
    assert result.dasa.starting_lord is dasa.starting_lord(moon_naksatra.index)
