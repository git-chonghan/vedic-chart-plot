"""Tests for birth-time fragility.

The claim is narrow and checkable: a chart cast near a lagna-rāśi boundary is a
different chart half an hour either side, and one cast mid-rāśi is not. Both
halves matter -- a flag that fires on every chart carries no information, which
is exactly why the navāṃśa lagna (which really does change at every offset) is
reported as a measured interval rather than as a delta.

Birth data here is synthetic, per CLAUDE.md rule 7.

`moseph` is used throughout: these tests are about recasting and diffing, not
about ephemeris precision, and the Moshier fallback needs no `.se1` files.
"""

import datetime

import pytest

from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.fragility import DASA, LAGNA, assess, headline, to_lines, to_markdown
from vedic.types import BirthInput

_MOSEPH = ChartConfig(ephemeris_mode="moseph").validate()


def a_birth(hour, minute):
    return BirthInput(
        moment=datetime.datetime(1990, 5, 17, hour, minute, 0),
        tz_name="Asia/Kolkata",
        latitude=28.6139,
        longitude=77.2090,
    )


def _lagna_boundary_birth():
    """A birth within a couple of minutes of a lagna-rāśi change.

    Found by walking the clock rather than hard-coded: the lagna's rate depends
    on latitude and on the rāśi rising, so a literal time here would be a fact
    about one ephemeris version rather than about the boundary.
    """
    base = cast(a_birth(6, 0), _MOSEPH)
    for minutes in range(0, 180):
        birth = a_birth(6 + minutes // 60, minutes % 60)
        if cast(birth, _MOSEPH).lagna.name != base.lagna.name:
            return a_birth(6 + (minutes - 1) // 60, (minutes - 1) % 60)
    pytest.skip("no lagna change within the window searched")


def test_mid_rasi_birth_keeps_every_placement():
    frag = assess(a_birth(6, 45), _MOSEPH)
    assert frag.stable
    assert frag.severity == "stable"
    assert all(not v.changed for v in frag.variants)


def test_a_birth_on_the_lagna_boundary_reseats_the_chart():
    frag = assess(_lagna_boundary_birth(), _MOSEPH)
    assert frag.severity == "structural"
    changed = [d for v in frag.variants for d in v.deltas]
    assert any(d.kind == LAGNA for d in changed)
    # Re-seating the lagna moves the bhāvas with it; that is the whole point.
    assert any("bhāva" in d.subject for d in changed)


def test_the_boundary_really_is_a_different_chart():
    """A claim about jyotiṣa, not about this module -- kept honest separately."""
    birth = _lagna_boundary_birth()
    before = cast(birth, _MOSEPH)
    after = cast(
        BirthInput(
            moment=birth.moment + datetime.timedelta(minutes=5),
            tz_name=birth.tz_name,
            latitude=birth.latitude,
            longitude=birth.longitude,
        ),
        _MOSEPH,
    )
    assert before.lagna.name != after.lagna.name


def test_the_lagna_interval_beats_the_offsets_tried():
    """Sampling could only ever answer in multiples of 15 minutes."""
    frag = assess(_lagna_boundary_birth(), _MOSEPH)
    assert 0.0 <= frag.minutes_to_lagna_rasi_change < 15.0


def test_navamsa_is_reported_as_an_interval_not_as_a_delta():
    """D9 divisions are minutes wide, so diffing them would flag every chart."""
    frag = assess(a_birth(6, 45), _MOSEPH)
    assert frag.minutes_to_navamsa_change < frag.minutes_to_lagna_rasi_change
    assert not any(
        "D9" in d.subject for v in frag.variants for d in v.deltas
    ), "varga lagnas must stay out of the diff -- see _signature()"


def test_dasa_dates_move_even_when_nothing_else_does():
    """The Vimśottarī balance is a fraction of the Moon inside its nakṣatra."""
    frag = assess(a_birth(6, 45), _MOSEPH)
    assert frag.stable
    assert frag.max_dasa_shift_days > 1.0
    assert all(v.dasa_shift_days > 0.0 for v in frag.variants)


def test_dasa_shift_is_not_confused_by_the_lord_recurring():
    """The 120-year listing repeats the starting lord at the far end.

    Keying the comparison by lord pairs the first occurrence with the last and
    reports a century-long "shift" for a chart whose dates moved by weeks.
    """
    frag = assess(a_birth(6, 45), _MOSEPH)
    assert frag.max_dasa_shift_days < 365.0


def test_a_changed_starting_lord_is_structural():
    """If it ever fires, it must not be filed as a minor placement change."""
    assert DASA in ("daśā",)  # the kind name is part of the rendered output
    frag = assess(a_birth(6, 45), _MOSEPH)
    for variant in frag.variants:
        for delta in variant.deltas:
            if delta.kind == DASA:
                assert frag.severity == "structural"


def test_report_states_the_consequence_not_just_the_number():
    text = to_markdown(assess(_lagna_boundary_birth(), _MOSEPH))
    assert "Birth-time fragility" in text
    assert "re-seats every bhāva" in text
    assert "structural" in text


def test_headline_fits_on_one_line():
    line = headline(assess(a_birth(6, 45), _MOSEPH))
    assert "\n" not in line
    assert "lagna" in line and "daśā" in line


def test_long_delta_lists_are_capped_but_counted():
    lines = to_lines(assess(_lagna_boundary_birth(), _MOSEPH), limit=2)
    changed = [line for line in lines if "->" in line]
    assert changed
    assert any("more" in line for line in changed)
