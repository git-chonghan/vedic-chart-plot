"""Tests for __main__.py -- the CLI.

All birth data below is synthetic (an arbitrary date/time/place), never a
real person's, per CLAUDE.md rule 7 / the wiki's privacy rule. `moseph` is
used throughout so these tests do not depend on `.se1` ephemeris data files
being present at a discoverable path, matching test_chart.py's convention.
"""

import pytest

from vedic.__main__ import main

_SYNTHETIC_ARGS = [
    "1990-05-17",
    "06:45",
    "--tz",
    "Asia/Kolkata",
    "--latitude",
    "28.6139",
    "--longitude",
    "77.2090",
    "--ephemeris-mode",
    "moseph",
]


def test_default_format_is_markdown(capsys):
    rc = main(_SYNTHETIC_ARGS)
    assert rc == 0
    out = capsys.readouterr().out
    assert "# Vedic Birth Chart" in out
    assert "## Chart configuration" in out


def test_format_prompt_emits_the_llm_prompt(capsys):
    rc = main(_SYNTHETIC_ARGS + ["--format", "prompt"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "jyotiṣa" in out
    assert "What this engine does NOT compute" in out


def test_writes_to_file_when_out_given(tmp_path, capsys):
    out_file = tmp_path / "chart.md"
    rc = main(_SYNTHETIC_ARGS + ["--out", str(out_file)])
    assert rc == 0
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")
    assert "# Vedic Birth Chart" in content
    err = capsys.readouterr().err
    assert "wrote" in err


def test_config_overrides_are_applied(capsys):
    rc = main(_SYNTHETIC_ARGS + ["--ayanamsa", "raman", "--house-system", "N"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "`raman`" in out
    assert "`N`" in out


def test_invalid_timezone_fails_with_actionable_message():
    args = [
        "1990-05-17",
        "06:45",
        "--tz",
        "Mars/Olympus_Mons",
        "--latitude",
        "28.6139",
        "--longitude",
        "77.2090",
    ]
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    message = str(excinfo.value)
    assert "Mars/Olympus_Mons" in message
    assert "IANA" in message


def test_swapped_latitude_longitude_fails_loudly():
    """Latitude is bounded to +-90 by definition; a synthetic place at
    (~35N, 139E) with the pair swapped would silently claim a latitude of
    139 degrees, which is out of range and must be rejected rather than
    silently wrapped or clamped."""
    args = [
        "1990-05-17",
        "06:45",
        "--tz",
        "Asia/Tokyo",
        "--latitude",
        "139.0",
        "--longitude",
        "35.0",
    ]
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    message = str(excinfo.value)
    assert "out of range" in message
    assert "swap" in message.lower()


def test_missing_both_tz_and_utc_offset_fails():
    args = ["1990-05-17", "06:45", "--latitude", "28.6139", "--longitude", "77.2090"]
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    assert "exactly one of" in str(excinfo.value)


def test_both_tz_and_utc_offset_fails():
    args = _SYNTHETIC_ARGS + ["--utc-offset", "5.5"]
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    assert "exactly one of" in str(excinfo.value)


def test_bad_date_format_fails_with_actionable_message():
    args = [
        "17-05-1990",
        "06:45",
        "--tz",
        "Asia/Kolkata",
        "--latitude",
        "28.6139",
        "--longitude",
        "77.2090",
    ]
    with pytest.raises(SystemExit) as excinfo:
        main(args)
    assert "could not read birth date/time" in str(excinfo.value)


def test_bad_config_override_fails_loudly():
    rc_args = _SYNTHETIC_ARGS + ["--ayanamsa", "not-a-real-ayanamsa"]
    with pytest.raises(SystemExit) as excinfo:
        main(rc_args)
    assert "not-a-real-ayanamsa" in str(excinfo.value)


def test_utc_offset_path_works_without_tz():
    args = [
        "1990-05-17",
        "06:45",
        "--utc-offset",
        "5.5",
        "--latitude",
        "28.6139",
        "--longitude",
        "77.2090",
        "--ephemeris-mode",
        "moseph",
    ]
    rc = main(args)
    assert rc == 0


def test_svg_format_degrades_gracefully_or_succeeds(capsys):
    """render.py may or may not exist depending on the concurrent agent's
    progress; either a rendered SVG or an actionable SystemExit is
    acceptable, but a raw ImportError/AttributeError traceback is not."""
    try:
        rc = main(_SYNTHETIC_ARGS + ["--format", "svg"])
    except SystemExit as exc:
        assert "SVG" in str(exc) or "render" in str(exc).lower()
        return
    assert rc == 0
    out = capsys.readouterr().out
    assert "<svg" in out


def test_markdown_and_prompt_carry_the_fragility_check_by_default(capsys):
    main(_SYNTHETIC_ARGS)
    assert "Birth-time fragility" in capsys.readouterr().out
    main(_SYNTHETIC_ARGS + ["--format", "prompt"])
    assert "Birth-time fragility" in capsys.readouterr().out


def test_no_fragility_skips_the_extra_casts(capsys):
    main(_SYNTHETIC_ARGS + ["--no-fragility"])
    assert "Birth-time fragility" not in capsys.readouterr().out


def test_focus_narrows_the_prompt(capsys):
    main(_SYNTHETIC_ARGS + ["--format", "prompt", "--focus", "career"])
    out = capsys.readouterr().out
    assert "**career**" in out
    assert "**wealth**" not in out


def test_unknown_focus_is_rejected_by_argparse():
    with pytest.raises(SystemExit):
        main(_SYNTHETIC_ARGS + ["--format", "prompt", "--focus", "astrocartography"])
