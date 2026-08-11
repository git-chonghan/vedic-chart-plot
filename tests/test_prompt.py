"""Tests for prompt.py -- one copyable LLM prompt carrying the engine's
provenance contract.

All birth data below is synthetic (an arbitrary date/time/place), never a
real person's, per CLAUDE.md rule 7 / the wiki's privacy rule.
"""

import datetime

from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.prompt import build_prompt
from vedic.types import BirthInput

_SYNTHETIC_BIRTH = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45, 0),
    tz_name="Asia/Kolkata",
    latitude=28.6139,
    longitude=77.2090,
)
_MOSEPH = ChartConfig(ephemeris_mode="moseph").validate()
_CHART = cast(_SYNTHETIC_BIRTH, _MOSEPH)


def test_prompt_states_ayanamsa_name_and_numeric_value():
    """CLAUDE.md rule 2 + the prompt.py contract line."""
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "lahiri" in text
    assert f"{_CHART.ayanamsa_value:.6f}" in text


def test_prompt_states_node_mode_and_house_system():
    text = build_prompt(_CHART)
    assert "node_mode" in text and "`mean`" in text
    assert "house_system" in text and "`W`" in text


def test_prompt_states_the_three_open_questions_with_reasoning():
    text = build_prompt(_CHART)
    # 1. ayanamsa
    assert "occurs **0 times** in the BPHS" in text
    assert "horā" in text
    # 2. house division
    assert "bhāva-viveka" in text
    assert "11 Devanagari" in text or "11 in total" in text
    # 3. diagram layout
    assert "Varāhamihira" in text
    assert "North/South/East Indian" in text or "regional drawing" in text


def test_prompt_flags_naksatra_arithmetic_as_derived():
    text = build_prompt(_CHART)
    assert "trayodaśa" in text
    assert "13°20'" in text or "13°20'" in text
    assert "derived" in text.lower()


def test_prompt_flags_mercury_17_as_emendation():
    text = build_prompt(_CHART)
    assert "nava-candrā" in text
    assert "sapta-candrā" in text
    assert "emendation" in text.lower()
    assert "46.20" in text


def test_prompt_states_vimsottari_is_not_the_only_dasa_system():
    text = build_prompt(_CHART)
    assert "principal" in text
    assert "0 occurrences in the Bṛhajjātaka" in text
    assert "Varāhamihira" in text
    # must never let the prompt imply Varahamihira endorsed a Vimsottari judgement
    assert "Never present a" in text or "never" in text.lower()


def test_prompt_flags_antardasa_arithmetic_as_standard_practice_not_wiki_stated():
    text = build_prompt(_CHART)
    assert "Antardaśā" in text
    assert "standard" in text.lower()
    assert "51-65" in text or "51–65" in text


def test_prompt_states_dasa_year_length_is_a_builder_choice():
    text = build_prompt(_CHART)
    assert "dasa_year_length" in text
    assert "sidereal_mean" in text
    assert "weeks" in text


def test_prompt_lists_what_is_not_computed():
    text = build_prompt(_CHART)
    for item in ("dṛṣṭi", "dignity", "ṣoḍaśavarga", "yoga", "aṣṭakavarga", "āyurdāya"):
        assert item in text, f"{item!r} missing from the not-computed list"


def test_prompt_carries_parasari_vs_jaimini_caution():
    text = build_prompt(_CHART)
    assert "Parāśarī" in text
    assert "Jaimini" in text
    assert "argalā" in text or "kārakas" in text


def test_prompt_includes_grahas_lagna_and_moon_naksatra():
    text = build_prompt(_CHART)
    assert chart_lagna_name(_CHART) in text
    for gp in _CHART.grahas:
        assert gp.graha.value in text
    assert _CHART.moon.naksatra.name in text


def chart_lagna_name(chart):
    return chart.lagna.name


def test_prompt_includes_dasa_dates():
    text = build_prompt(_CHART)
    for md in _CHART.dasa.mahadasas:
        assert md.graha.value in text


def test_prompt_dasa_dates_are_calendar_dates_in_the_birth_timezone():
    """Same fix as markdown.py's daśā tables: calendar dates only, resolved
    into the birth's own IANA zone when known, not UT with false
    second/minute-level precision."""
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    dasa_section = text.split("## 9. Vim", 1)[1]
    assert "UTC" not in dasa_section
    assert "Asia/Kolkata" in dasa_section


def test_prompt_dasa_dates_fall_back_to_labelled_ut_without_a_birth_timezone():
    text = build_prompt(_CHART)  # no birth supplied
    dasa_section = text.split("## 9. Vim", 1)[1]
    assert "UT" in dasa_section
    assert "Asia/Kolkata" not in dasa_section


def test_prompt_never_states_facts_only_verdicts_it_does_not_have():
    """Sanity: the prompt should not claim to compute things it doesn't --
    a light heuristic that the not-computed section actually appears after
    the mechanical facts, not before them (i.e. it's a genuine disclosure,
    not buried noise), and that it explicitly instructs the model not to
    fill the gaps."""
    text = build_prompt(_CHART)
    not_computed_idx = text.index("What this engine does NOT compute")
    grahas_idx = text.index("## 7. Grahas")
    assert grahas_idx < not_computed_idx
    assert "do not fill" in text.lower() or "not to fill" in text.lower() or \
        "fill those gaps" in text.lower()


# The three blocks below are not jyotiṣa -- they are what makes a reading
# checkable afterwards, and nothing else in the prompt breaks if they vanish.

def test_prompt_demands_evidence_for_every_claim():
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "Every claim names its evidence" in text
    assert "Inference:" in text


def test_prompt_demands_a_counter_indication():
    """Nine grahas and twelve bhāvas will support any conclusion asked of them."""
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "strongest counter-indication" in text
    assert "no counter-indication found" in text
    assert "undetermined" in text


def test_prompt_asks_for_checkable_past_windows():
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    assert "Checkable past windows" in text
    assert "already elapsed" in text
    assert "longevity or medical outcomes" in text


def test_focus_defaults_and_narrows():
    from vedic.prompt import DEFAULT_FOCUS

    default = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH)
    for key in DEFAULT_FOCUS:
        assert f"**{key}**" in default

    narrowed = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH, focus=["career"])
    assert "**career**" in narrowed
    assert "**wealth**" not in narrowed


def test_unknown_focus_is_rejected_rather_than_ignored():
    import pytest

    with pytest.raises(ValueError, match="unknown focus area"):
        build_prompt(_CHART, birth=_SYNTHETIC_BIRTH, focus=["astrocartography"])


def test_prompt_carries_the_fragility_verdict_when_given_one():
    from vedic.fragility import assess

    frag = assess(_SYNTHETIC_BIRTH, _MOSEPH)
    text = build_prompt(_CHART, birth=_SYNTHETIC_BIRTH, fragility=frag)
    assert "Birth-time fragility" in text
    assert "Lagna rāśi turns over" in text
    # A steady chart must not be told to hedge -- that would train the model to
    # discount every reading regardless of what the clock check actually found.
    assert frag.stable
    assert "depends on the exact birth time" not in text
    assert "never to the day" in text
