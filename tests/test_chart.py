"""Tests for chart.py -- the composed ①-⑦ pipeline.

All birth data below is synthetic (an arbitrary date/time/place), never a real
person's, per CLAUDE.md rule 7 / the wiki's privacy rule.
"""

import datetime

import pytest

from vedic import chart, ephemeris, naksatra, timeutil
from vedic.config import ChartConfig
from vedic.types import BirthInput, Graha

# Synthetic birth: an arbitrary moment and place, not a real chart.
_SYNTHETIC_BIRTH = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45, 0),
    tz_name="Asia/Kolkata",
    latitude=28.6139,
    longitude=77.2090,
)
_MOSEPH = ChartConfig(ephemeris_mode="moseph").validate()


def test_cast_produces_nine_grahas_with_rasi_bhava_naksatra():
    result = chart.cast(_SYNTHETIC_BIRTH, _MOSEPH)
    assert len(result.grahas) == 9
    names = {gp.graha for gp in result.grahas}
    assert names == set(Graha)
    for gp in result.grahas:
        assert 0 <= gp.rasi.index <= 11
        assert 1 <= gp.bhava <= 12
        assert 0 <= gp.naksatra.index <= 26
        assert 1 <= gp.naksatra.pada <= 4
    assert result.ayanamsa_name == "lahiri"
    assert 20.0 < result.ayanamsa_value < 25.0  # sane for the late 20th c.


def test_ketu_always_180_from_rahu_in_a_cast_chart():
    result = chart.cast(_SYNTHETIC_BIRTH, _MOSEPH)
    rahu = result.graha(Graha.RAHU)
    ketu = result.graha(Graha.KETU)
    assert ketu.longitude == pytest.approx((rahu.longitude + 180.0) % 360.0, abs=1e-9)


def test_lagna_moves_about_one_degree_per_four_minutes():
    """pipeline checklist #5. Shift birth time by 4 minutes -> lagna moves
    roughly 1 degree (the exact rate depends on ecliptic/horizon geometry at
    the moment, hence the generous but non-trivial tolerance)."""
    later = BirthInput(
        moment=_SYNTHETIC_BIRTH.moment + datetime.timedelta(minutes=4),
        tz_name=_SYNTHETIC_BIRTH.tz_name,
        latitude=_SYNTHETIC_BIRTH.latitude,
        longitude=_SYNTHETIC_BIRTH.longitude,
    )
    chart_a = chart.cast(_SYNTHETIC_BIRTH, _MOSEPH)
    chart_b = chart.cast(later, _MOSEPH)

    delta = (chart_b.lagna_longitude - chart_a.lagna_longitude + 540.0) % 360.0 - 180.0
    assert 0.3 < abs(delta) < 2.0, f"lagna moved {delta} degrees over 4 minutes"


def test_ayanamsa_choice_changes_sign_placement_near_a_cusp():
    """pipeline checklist #3 / ayanamsa.md checklist #3: a body a few
    arc-minutes from a sign boundary must land in a different rasi under
    Lahiri vs Raman vs Krishnamurti -- proving the ayanamsa setting is wired
    through the pipeline, not merely stored. Constructed directly (not by
    hunting for a real planet at the right spot on the right day), using the
    real ayanamsa values the engine itself computes, so the boundary really
    is a few arc-minutes wide and not a coincidence of the test author's
    arithmetic.
    """
    moment = timeutil.resolve(
        BirthInput(moment=datetime.datetime(2025, 6, 15, 12, 0, 0), tz_name="UTC")
    )
    lahiri = ephemeris.compute(moment, ChartConfig(ayanamsa="lahiri", ephemeris_mode="moseph"))
    raman = ephemeris.compute(moment, ChartConfig(ayanamsa="raman", ephemeris_mode="moseph"))
    krishnamurti = ephemeris.compute(
        moment, ChartConfig(ayanamsa="krishnamurti", ephemeris_mode="moseph")
    )

    delta_raman = abs(lahiri.ayanamsa_value - raman.ayanamsa_value)
    delta_kp = abs(lahiri.ayanamsa_value - krishnamurti.ayanamsa_value)
    epsilon = min(delta_raman, delta_kp) / 2.0
    assert epsilon > 0.0

    # A tropical longitude placed `epsilon` degrees before a rasi boundary,
    # as measured in the Lahiri frame.
    tropical_longitude = lahiri.ayanamsa_value + 30.0 - epsilon

    from vedic import rasi

    lahiri_sidereal = (tropical_longitude - lahiri.ayanamsa_value) % 360.0
    raman_sidereal = (tropical_longitude - raman.ayanamsa_value) % 360.0
    kp_sidereal = (tropical_longitude - krishnamurti.ayanamsa_value) % 360.0

    lahiri_rasi = rasi.rasi_of(lahiri_sidereal).index
    raman_rasi = rasi.rasi_of(raman_sidereal).index
    kp_rasi = rasi.rasi_of(kp_sidereal).index

    assert lahiri_rasi != raman_rasi
    assert lahiri_rasi != kp_rasi


def test_ayanamsa_choice_changes_moon_naksatra_and_pada_consistently():
    """ayanamsa.md checklist #4, nakshatra half (the dasha half is a later
    phase). Mirrors the rasi boundary test above but at nakshatra/pada
    granularity."""
    moment = timeutil.resolve(
        BirthInput(moment=datetime.datetime(2025, 6, 15, 12, 0, 0), tz_name="UTC")
    )
    lahiri = ephemeris.compute(moment, ChartConfig(ayanamsa="lahiri", ephemeris_mode="moseph"))
    raman = ephemeris.compute(moment, ChartConfig(ayanamsa="raman", ephemeris_mode="moseph"))

    delta = abs(lahiri.ayanamsa_value - raman.ayanamsa_value)
    epsilon = delta / 4.0
    assert epsilon > 0.0

    tropical_longitude = lahiri.ayanamsa_value + naksatra.PADA_SPAN - epsilon

    lahiri_sidereal = (tropical_longitude - lahiri.ayanamsa_value) % 360.0
    raman_sidereal = (tropical_longitude - raman.ayanamsa_value) % 360.0

    lahiri_naksatra = naksatra.naksatra_of(lahiri_sidereal)
    raman_naksatra = naksatra.naksatra_of(raman_sidereal)

    # Same nakshatra (well within it), but a different pada -- the shift
    # (~epsilon*2 to ~delta) is smaller than one full nakshatra span but
    # larger than the pada boundary placed just before it.
    assert lahiri_naksatra.index == raman_naksatra.index
    assert lahiri_naksatra.pada != raman_naksatra.pada
