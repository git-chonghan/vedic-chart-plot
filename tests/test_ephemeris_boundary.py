"""Enforces the ephemeris boundary described in CLAUDE.md:

    "vedic/ephemeris.py is the only module that may import swisseph."

This is what lets the rule layer (rasi.py, bhava.py, naksatra.py) be tested
against fixed longitudes with no ephemeris at all, and what lets a later
parity_check.py tell a rule bug from an astronomy bug.
"""

import pathlib
import re

import vedic

PACKAGE_DIR = pathlib.Path(vedic.__file__).parent

_IMPORT_RE = re.compile(r"^\s*(import\s+swisseph\b|from\s+swisseph\b)", re.MULTILINE)


def test_only_ephemeris_module_imports_swisseph():
    hits = []
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if _IMPORT_RE.search(text):
            hits.append(path.relative_to(PACKAGE_DIR).as_posix())
    assert hits == ["ephemeris.py"], (
        f"only ephemeris.py may import swisseph; found swisseph imports in: {hits}"
    )
