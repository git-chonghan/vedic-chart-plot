"""Tests for ephemeris.py: the rflags guard, ayanamsa sanity, retrograde
detection, and the mean/true node fork. All dates below are arbitrary
calendar dates chosen for their astronomical properties, not birth data.
"""

import datetime
import pathlib

import pytest

from vedic import ephemeris, timeutil
from vedic.config import ChartConfig
from vedic.types import BirthInput, Graha

# Ephemeris data shipped for the website build (docs/, out of this phase's
# scope -- see CLAUDE.md) doubles as a convenient real-swieph fixture here.
# Tests must not *require* it: everything below also runs, unaffected, with
# ephemeris_mode="moseph" and no data files at all.
_DOCS_EPHE = pathlib.Path(__file__).resolve().parents[1] / "docs" / "vendor" / "ephe"


def _moment(year=2025, month=6, day=15, hour=12.0, lat=0.0, lon=0.0):
    dt = datetime.datetime(year, month, day, tzinfo=datetime.timezone.utc) + datetime.timedelta(
        hours=hour
    )
    return timeutil.resolve(BirthInput(moment=dt.replace(tzinfo=None), tz_name="UTC", latitude=lat, longitude=lon))


def test_swieph_without_data_files_raises_ephemeris_error(tmp_path):
    """CLAUDE.md rule 1: with no .se1 files, SEFLG_SWIEPH silently falls back
    to Moshier. `tmp_path` is a guaranteed-empty directory (pytest fixture),
    so this is deterministic regardless of what earlier tests or the
    environment set swe's ephemeris path to."""
    moment = _moment()
    config = ChartConfig(ephemeris_mode="swieph").validate()
    with pytest.raises(ephemeris.EphemerisError, match="SEFLG_SWIEPH"):
        ephemeris.compute(moment, config, ephe_path=str(tmp_path))


def test_moseph_mode_works_without_any_data_files(tmp_path):
    """The escape hatch: explicitly requesting Moshier must succeed even with
    no .se1 files present -- that's the entire point of exposing the mode."""
    moment = _moment()
    config = ChartConfig(ephemeris_mode="moseph").validate()
    astro = ephemeris.compute(moment, config, ephe_path=str(tmp_path))
    assert len(astro.grahas) == 9


@pytest.mark.skipif(not _DOCS_EPHE.is_dir(), reason="docs/vendor/ephe not present in this checkout")
def test_swieph_succeeds_with_real_data_files():
    moment = _moment()
    config = ChartConfig(ephemeris_mode="swieph").validate()
    astro = ephemeris.compute(moment, config, ephe_path=str(_DOCS_EPHE))
    assert len(astro.grahas) == 9


def test_ayanamsa_sanity_mid_2020s():
    """ayanamsa.md checklist #1 / pipeline checklist #2: Lahiri should be
    approximately 24 degrees for the mid-2020s; a value near 0 would mean the
    sidereal flag never took effect."""
    moment = _moment(year=2025)
    config = ChartConfig(ayanamsa="lahiri", ephemeris_mode="moseph").validate()
    astro = ephemeris.compute(moment, config)
    assert 23.5 < astro.ayanamsa_value < 24.5


def test_retrograde_mercury_has_negative_speed():
    """pipeline checklist #6. Rather than trust a memorised 'known retrograde'
    date, scan a full year and confirm the engine reports both signs --
    Mercury has 3-4 retrograde periods per year, so 2024 must contain both.
    """
    config = ChartConfig(ephemeris_mode="moseph").validate()
    saw_retrograde = False
    saw_direct = False
    for day_of_year in range(0, 365, 5):
        moment = _moment(year=2024, month=1, day=1)
        moment = timeutil.resolve(
            BirthInput(
                moment=datetime.datetime(2024, 1, 1) + datetime.timedelta(days=day_of_year),
                tz_name="UTC",
            )
        )
        astro = ephemeris.compute(moment, config)
        mercury = next(g for g in astro.grahas if g.graha is Graha.BUDHA)
        if mercury.is_retrograde:
            saw_retrograde = True
        else:
            saw_direct = True
        if saw_retrograde and saw_direct:
            break
    assert saw_retrograde, "expected at least one retrograde Mercury day in 2024"
    assert saw_direct, "expected at least one direct Mercury day in 2024"


def test_ketu_is_always_rahu_plus_180():
    config = ChartConfig(ephemeris_mode="moseph").validate()
    moment = _moment()
    astro = ephemeris.compute(moment, config)
    rahu = next(g for g in astro.grahas if g.graha is Graha.RAHU)
    ketu = next(g for g in astro.grahas if g.graha is Graha.KETU)
    assert ketu.longitude == pytest.approx((rahu.longitude + 180.0) % 360.0, abs=1e-9)


def test_mean_vs_true_node_changes_both_rahu_and_ketu():
    moment = _moment()
    mean_config = ChartConfig(node_mode="mean", ephemeris_mode="moseph").validate()
    true_config = ChartConfig(node_mode="true", ephemeris_mode="moseph").validate()

    mean_astro = ephemeris.compute(moment, mean_config)
    true_astro = ephemeris.compute(moment, true_config)

    mean_rahu = next(g for g in mean_astro.grahas if g.graha is Graha.RAHU)
    true_rahu = next(g for g in true_astro.grahas if g.graha is Graha.RAHU)
    mean_ketu = next(g for g in mean_astro.grahas if g.graha is Graha.KETU)
    true_ketu = next(g for g in true_astro.grahas if g.graha is Graha.KETU)

    assert mean_rahu.longitude != pytest.approx(true_rahu.longitude, abs=1e-4)
    assert mean_ketu.longitude != pytest.approx(true_ketu.longitude, abs=1e-4)
    # Still exactly opposite within each mode.
    assert mean_ketu.longitude == pytest.approx((mean_rahu.longitude + 180.0) % 360.0, abs=1e-9)
    assert true_ketu.longitude == pytest.approx((true_rahu.longitude + 180.0) % 360.0, abs=1e-9)
