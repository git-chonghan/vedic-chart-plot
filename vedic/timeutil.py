"""Step ①: local civil time -> Universal Time -> Julian Day.

Per chart-calculation-pipeline.md ①: "Engineering, not jyotiṣa -- but the
single most common source of a wholly wrong chart." A modern UTC offset
applied to a historical birth is called out there as "a classic error"; this
module exists to make that error structurally hard to make, by taking an IANA
zone name (not a raw offset) and resolving the offset *at the birth's own
date*, via `zoneinfo` + the `tzdata` package.

This module may **not** import `swisseph` -- see the ephemeris boundary in
CLAUDE.md (`ephemeris.py` is the only module permitted to). The Julian Day
conversion below is therefore the standard Gregorian-calendar algorithm
(Meeus, *Astronomical Algorithms*, ch. 7), not a call to `swe_julday` --
cross-checked against it in tests/test_timeutil.py, where importing
`swisseph` for comparison purposes is fine (only the `vedic` package itself is
bound by the boundary).
"""

import datetime
import zoneinfo

from .types import BirthInput, ChartMoment

__all__ = ["resolve", "julian_day_ut"]


def resolve(birth: BirthInput) -> ChartMoment:
    """`BirthInput` (local civil time) -> `ChartMoment` (UT Julian Day + place).

    Exactly one of `birth.tz_name` / `birth.utc_offset_hours` must be set.
    `tz_name` is resolved to the offset in force *at `birth.moment`'s own
    date* -- this is the whole point of the module, and the reason a raw
    `utc_offset_hours` is not the preferred path: a fixed offset cannot know
    whether DST or a since-changed zone rule applied on a historical date.
    """
    if (birth.tz_name is None) == (birth.utc_offset_hours is None):
        raise ValueError(
            "BirthInput needs exactly one of tz_name or utc_offset_hours -- "
            f"got tz_name={birth.tz_name!r}, utc_offset_hours={birth.utc_offset_hours!r}"
        )

    if birth.tz_name is not None:
        zone = zoneinfo.ZoneInfo(birth.tz_name)
        aware = birth.moment.replace(tzinfo=zone)
        utc_dt = aware.astimezone(datetime.timezone.utc)
    else:
        offset = datetime.timedelta(hours=birth.utc_offset_hours)
        utc_dt = (birth.moment - offset).replace(tzinfo=datetime.timezone.utc)

    return ChartMoment(
        jd_ut=julian_day_ut(utc_dt),
        latitude=birth.latitude,
        longitude=birth.longitude,
    )


def julian_day_ut(utc_dt: datetime.datetime) -> float:
    """Gregorian-calendar UTC date/time -> Julian Day Number.

    Standard astronomical algorithm, independent of Swiss Ephemeris. Valid for
    the Gregorian calendar era (from 1582-10-15), which covers every birth
    this engine is meant for.
    """
    year, month, day = utc_dt.year, utc_dt.month, utc_dt.day
    hour = (
        utc_dt.hour
        + utc_dt.minute / 60.0
        + (utc_dt.second + utc_dt.microsecond / 1e6) / 3600.0
    )

    y, m = year, month
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    jd = (
        int(365.25 * (y + 4716))
        + int(30.6001 * (m + 1))
        + day
        + b
        - 1524.5
        + hour / 24.0
    )
    return jd
