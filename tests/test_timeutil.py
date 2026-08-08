import datetime
import zoneinfo

import pytest

from vedic import timeutil
from vedic.types import BirthInput


def test_julian_day_ut_matches_swiss_ephemeris_reference_values():
    """Cross-check `timeutil.julian_day_ut` against `swe.julday`. Importing
    swisseph here is fine -- the ephemeris boundary (CLAUDE.md) binds only the
    `vedic` package, not the test suite; see test_ephemeris_boundary.py."""
    swe = pytest.importorskip("swisseph")

    cases = [
        (2000, 1, 1, 12, 0, 0),
        (1985, 6, 20, 0, 0, 0),
        (2024, 2, 29, 18, 30, 45),  # leap day
        (1947, 8, 15, 0, 0, 0),  # a historical date, no personal significance
    ]
    for year, month, day, hour, minute, second in cases:
        expected = swe.julday(year, month, day, hour + minute / 60 + second / 3600)
        dt = datetime.datetime(year, month, day, hour, minute, second, tzinfo=datetime.timezone.utc)
        actual = timeutil.julian_day_ut(dt)
        assert actual == pytest.approx(expected, abs=1e-8)


def test_resolve_requires_exactly_one_of_tz_name_or_offset():
    naive = datetime.datetime(2020, 1, 1, 12, 0, 0)
    with pytest.raises(ValueError):
        timeutil.resolve(BirthInput(moment=naive))  # neither given
    with pytest.raises(ValueError):
        timeutil.resolve(BirthInput(moment=naive, tz_name="UTC", utc_offset_hours=0.0))  # both given


def test_resolve_utc_offset_hours_path():
    naive = datetime.datetime(2020, 1, 1, 12, 0, 0)
    resolved_via_offset = timeutil.resolve(BirthInput(moment=naive, utc_offset_hours=5.5))
    resolved_via_zone = timeutil.resolve(BirthInput(moment=naive, tz_name="Asia/Kolkata"))
    # 2020-01-01 in Kolkata is IST (UTC+5:30) with no DST wrinkle, so both
    # paths should agree for this particular date.
    assert resolved_via_offset.jd_ut == pytest.approx(resolved_via_zone.jd_ut, abs=1e-9)


def test_historical_timezone_resolves_historical_offset_not_modern():
    """chart-calculation-pipeline.md (1): a modern UTC offset applied to a
    historical birth is 'a classic error' and 'the single most common source
    of a wholly wrong chart'. Europe/Amsterdam is the textbook case: it used
    Amsterdam Mean Time (UTC+00:19:32) as its legal civil time until 1937,
    not the modern CET/CEST offset -- a fact carried by the IANA tz database
    itself (tzdata), not asserted here from memory.
    """
    zone = zoneinfo.ZoneInfo("Europe/Amsterdam")
    historical_moment = datetime.datetime(1900, 1, 1, 12, 0, 0)  # pre-1970, no personal data
    modern_moment = datetime.datetime(2024, 1, 1, 12, 0, 0)

    historical_offset = historical_moment.replace(tzinfo=zone).utcoffset()
    modern_offset = modern_moment.replace(tzinfo=zone).utcoffset()
    # Sanity: the zone's own database really does carry a different offset
    # for these two dates -- otherwise this test would prove nothing.
    assert historical_offset != modern_offset

    resolved = timeutil.resolve(BirthInput(moment=historical_moment, tz_name="Europe/Amsterdam"))

    correct_utc = historical_moment.replace(tzinfo=zone).astimezone(datetime.timezone.utc)
    correct_jd = timeutil.julian_day_ut(correct_utc)
    assert resolved.jd_ut == pytest.approx(correct_jd, abs=1e-9)

    # What a "modern offset applied to a historical birth" bug would produce --
    # confirm timeutil.resolve does NOT match this wrong answer.
    wrong_utc = (historical_moment - modern_offset).replace(tzinfo=datetime.timezone.utc)
    wrong_jd = timeutil.julian_day_ut(wrong_utc)
    assert resolved.jd_ut != pytest.approx(wrong_jd, abs=1e-6)
