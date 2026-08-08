"""Tests for markdown.py -- Chart (+ dasa) -> Markdown report.

All birth data below is synthetic (an arbitrary date/time/place), never a
real person's, per CLAUDE.md rule 7 / the wiki's privacy rule.
"""

import dataclasses
import datetime
import re

from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.markdown import to_markdown
from vedic.types import BirthInput

_SYNTHETIC_BIRTH = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45, 0),
    tz_name="Asia/Kolkata",
    latitude=28.6139,
    longitude=77.2090,
)
_MOSEPH = ChartConfig(ephemeris_mode="moseph").validate()
_CHART = cast(_SYNTHETIC_BIRTH, _MOSEPH)


def test_report_states_the_ayanamsa_by_name_and_numeric_value():
    """CLAUDE.md rule 2: every output states its ayanamsa by name and value."""
    report = to_markdown(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "lahiri" in report
    assert f"{_CHART.ayanamsa_value:.6f}" in report


def test_report_always_emits_the_chartconfig_section():
    """markdown.py's own contract: never drop the ChartConfig section, even
    without a `birth` argument -- a chart is not reproducible without it."""
    report = to_markdown(_CHART)
    assert "## Chart configuration" in report
    for f in dataclasses.fields(_CHART.config):
        assert f"`{f.name}`" in report
        assert f"`{getattr(_CHART.config, f.name)}`" in report


def test_report_states_node_mode_house_system_dasa_settings():
    report = to_markdown(_CHART)
    assert "`mean`" in report  # node_mode default
    assert "`W`" in report  # house_system default
    assert "`vimsottari`" in report  # dasa_system default
    assert "`sidereal_mean`" in report  # dasa_year_length default


def test_report_includes_birth_data_as_given_when_supplied():
    report = to_markdown(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "## Birth data" in report
    assert "Asia/Kolkata" in report
    assert "28.613900" in report
    assert "77.209000" in report
    # resolved UT/Julian Day must also be present and auditable
    assert f"{_CHART.moment.jd_ut:.6f}" in report


def test_report_omits_as_given_block_but_still_shows_resolved_time_without_birth():
    report = to_markdown(_CHART)
    assert "As given" not in report
    assert f"{_CHART.moment.jd_ut:.6f}" in report


def test_report_lists_all_nine_grahas_with_rasi_bhava_naksatra_pada():
    report = to_markdown(_CHART)
    assert "## Grahas" in report
    for gp in _CHART.grahas:
        assert gp.graha.value in report
        assert gp.rasi.name in report
        assert gp.naksatra.name in report
        assert str(gp.naksatra.pada) in report


def test_report_calls_out_moon_naksatra_and_pada_separately():
    report = to_markdown(_CHART)
    assert "## Moon's nakṣatra" in report
    moon = _CHART.moon
    # the moon section must exist as its own block, distinct from the table
    section = report.split("## Moon's nakṣatra")[1].split("##")[0]
    assert moon.naksatra.name in section
    assert str(moon.naksatra.pada) in section


def test_report_includes_lagna():
    report = to_markdown(_CHART)
    assert "## Lagna" in report
    assert _CHART.lagna.name in report


def test_report_includes_rasi_lords_and_qualities_table():
    report = to_markdown(_CHART)
    assert "## Rāśi lords and qualities" in report
    assert "Meṣa" in report
    assert "cara" in report
    assert "sthira" in report
    # displayed with the IAST macron ("dvisvabhāva"), never the raw ASCII
    # identifier rasi.py stores ("dvisvabhava") -- see markdown.py's
    # _RASI_QUALITY_LABEL display mapping.
    assert "dvisvabhāva" in report
    assert "cāra" not in report  # the "cara" heading typo this fix corrects


def test_report_includes_vimsottari_mahadasas_with_dates_and_antardasas():
    report = to_markdown(_CHART)
    assert "## Vimśottarī daśā" in report
    assert "### Antardaśās" in report
    for md in _CHART.dasa.mahadasas:
        assert md.graha.value in report
    # at least one antardasa lord for the first mahadasa should be present
    first_antardasa = _CHART.dasa.mahadasas[0].antardasas[0]
    assert first_antardasa.graha.value in report


def test_dasa_dates_are_calendar_dates_in_the_birth_timezone_no_seconds():
    """Fix: daśā/antardaśā boundaries print as calendar dates only (no
    time-of-day, no seconds), resolved into the birth's own IANA zone --
    not UT with false second-level precision. The "Resolved (step ①)"
    audit block is exempt and intentionally stays precise/UT; this only
    covers the daśā tables."""
    report = to_markdown(_CHART, birth=_SYNTHETIC_BIRTH)
    dasa_section = report.split("## Vimśottarī daśā", 1)[1]
    assert ":00:00 UTC" not in dasa_section
    assert re.search(r"\b\d{4}-\d{2}-\d{2}\b", dasa_section)
    assert "birth's own local zone, `Asia/Kolkata`" in dasa_section


def test_dasa_dates_fall_back_to_labelled_ut_without_a_birth_timezone():
    report = to_markdown(_CHART)  # no birth supplied
    dasa_section = report.split("## Vimśottarī daśā", 1)[1]
    assert "**UT**" in dasa_section
    assert "Asia/Kolkata" not in dasa_section


def test_report_uses_only_the_three_letter_graha_codes():
    """CLAUDE.md rule 4: one naming layer only -- the three-letter codes."""
    report = to_markdown(_CHART)
    # Sanskrit epithets (e.g. from graha.md) must not leak in as a second
    # abbreviation scheme; a spot check on a couple of common ones.
    assert "Ravi" not in report
    assert "Kuja" not in report
