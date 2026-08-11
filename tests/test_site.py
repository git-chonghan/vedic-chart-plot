"""Tests for the static site's Python bridge and its build artefacts.

The bridge lives inside `docs/app.js` as a template literal, so it is
invisible to every other test and to linters -- easy to let drift out of
step with the package it calls. These tests extract that exact source and
run it under native CPython, which catches API drift without needing a
browser.

What they cannot catch: a broken wheel, a micropip install failure, or
anything about the Pyodide virtual filesystem. That is Phase 6's job (a
headless-browser check), not this file's.
"""

import datetime
import hashlib
import json
import pathlib
import re

import pytest

import build_wheels
from vedic import fragility
from vedic.chart import cast
from vedic.config import ChartConfig
from vedic.markdown import to_markdown
from vedic.render import to_svg
from vedic.tzlookup import lookup as tzlookup
from vedic.types import BirthInput

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
VENDOR = DOCS / "vendor"
EPHE_DIR = VENDOR / "ephe"
APP_JS = DOCS / "app.js"
MAP_PICKER = DOCS / "map-picker.js"
INDEX = DOCS / "index.html"
HEADERS = DOCS / "_headers"

SPEC = {
    "date": "1990-05-17", "time": "06:45",
    "latitude": "28.6139", "longitude": "77.2090", "tz": "Asia/Kolkata",
    "ayanamsa": "lahiri", "node_mode": "mean", "house_system": "W",
    "dasa_system": "vimsottari", "dasa_year_length": "sidereal_mean",
}

_SYNTHETIC_BIRTH = BirthInput(
    moment=datetime.datetime(1990, 5, 17, 6, 45),
    tz_name="Asia/Kolkata", latitude=28.6139, longitude=77.2090,
)


def bridge_namespace(monkeypatch=None):
    """Execute the BRIDGE source embedded in app.js and return its namespace.

    Points `VEDIC_EPHE_PATH` at the real `docs/vendor/ephe/` -- the bridge
    itself defaults to the Pyodide-only virtual path "/ephe" (see app.js's
    comment on `_EPHE_PATH`), which does not exist under plain CPython. This
    is the same real-data fixture `tests/test_ephemeris.py` already uses
    (`_DOCS_EPHE`), so both suites are consistent about where "real Swiss
    Ephemeris data" comes from in this checkout.
    """
    import os

    assert EPHE_DIR.is_dir(), (
        f"{EPHE_DIR} is missing -- run `python build_wheels.py` first "
        "(this repo's own site must ship real ephemeris data)"
    )
    if monkeypatch is not None:
        monkeypatch.setenv("VEDIC_EPHE_PATH", str(EPHE_DIR))
        os.environ["VEDIC_EPHE_PATH"] = str(EPHE_DIR)
    else:
        os.environ["VEDIC_EPHE_PATH"] = str(EPHE_DIR)

    source = re.search(r"const BRIDGE = `(.*?)`;", APP_JS.read_text("utf-8"), re.S)
    assert source, "BRIDGE template literal not found in docs/app.js"
    namespace = {}
    exec(compile(source.group(1), "<app.js BRIDGE>", "exec"), namespace)
    return namespace


# ── the bridge itself ────────────────────────────────────────────────────────

def test_bridge_builds_a_chart():
    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    assert result["svg_north"].startswith("<svg")
    assert result["svg_south"].startswith("<svg")
    assert "Rāśi Cakra" in result["md"]
    assert result["ayanamsa_name"] == "lahiri"
    assert 20.0 < result["ayanamsa_value"] < 25.0
    assert result["jd_ut"] > 0


def test_bridge_output_is_identical_to_the_library():
    """The site must not quietly render something different from the CLI."""
    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    chart = cast(_SYNTHETIC_BIRTH, ChartConfig(), ephe_path=str(EPHE_DIR))
    assert result["svg_north"] == to_svg(chart, style="north")
    assert result["svg_south"] == to_svg(chart, style="south")
    frag = fragility.assess(_SYNTHETIC_BIRTH, ChartConfig(), ephe_path=str(EPHE_DIR))
    assert result["md"] == to_markdown(chart, birth=_SYNTHETIC_BIRTH, fragility=frag)


def test_bridge_reports_the_resolved_utc_offset_and_jd():
    """CLAUDE.md's Website section requires the resolved UTC offset and
    Julian Day be visible on the page -- this is what the page reads to
    show them (see app.js's updateMeta)."""
    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    assert result["utc_offset_hours"] == pytest.approx(5.5)  # IST, no DST
    assert result["resolved_utc"] == "1990-05-17 01:15:00 UTC"


def test_bridge_rejects_an_invalid_config():
    with pytest.raises(ValueError):
        bridge_namespace()["build"](json.dumps({**SPEC, "ayanamsa": "nonsense"}))


def test_bridge_rejects_an_unresolvable_timezone():
    with pytest.raises(Exception):
        bridge_namespace()["build"](json.dumps({**SPEC, "tz": "Not/AZone"}))


def test_bridge_honours_the_config_flags():
    ns = bridge_namespace()
    a = json.loads(ns["build"](json.dumps({**SPEC, "house_system": "W"})))
    b = json.loads(ns["build"](json.dumps({**SPEC, "house_system": "N"})))
    assert a["md"] != b["md"]
    assert "`N`" in b["md"]


def test_bridge_tolerates_a_spec_missing_optional_config_keys():
    """A cached page and a fresh wheel can fall out of step across a deploy.

    A missing optional key must fall back to the engine default, not raise a
    KeyError in front of the user.
    """
    lean = {k: v for k, v in SPEC.items()
            if k not in ("node_mode", "dasa_system", "dasa_year_length")}
    result = json.loads(bridge_namespace()["build"](json.dumps(lean)))
    assert result["svg_north"].startswith("<svg")
    assert "`mean`" in result["md"]                # fell back to the default
    assert "`sidereal_mean`" in result["md"]        # fell back to the default


def test_bridge_builds_a_prompt_from_the_cast_chart():
    """The prompt must come from the chart already cast, not a re-cast one."""
    ns = bridge_namespace()
    ns["build"](json.dumps(SPEC))
    text = ns["make_prompt"]()
    assert "jyotiṣa" in text
    assert "Ayanāṃśa: lahiri" in text


def test_prompt_bridge_refuses_before_a_chart_exists():
    with pytest.raises(RuntimeError):
        bridge_namespace()["make_prompt"]()


def test_available_timezones_matches_zoneinfo():
    import zoneinfo

    zones = json.loads(bridge_namespace()["available_timezones"]())
    assert zones == sorted(zoneinfo.available_timezones())
    assert "Asia/Kolkata" in zones


def test_suggest_timezone_matches_the_engine_directly():
    ns = bridge_namespace()
    result = json.loads(ns["suggest_timezone"](28.6139, 77.2090))
    assert result["zone"] == tzlookup(28.6139, 77.2090)
    assert result["zone"] == "Asia/Kolkata"


def test_suggest_timezone_returns_null_never_a_guess_for_a_gap_point():
    """tzlookup.lookup returns None for ocean/gap cells and never guesses --
    the bridge must pass that through as JSON null, not silently substitute
    anything (see CLAUDE.md's Website section, "Timezone UX")."""
    ns = bridge_namespace()
    # Interior Antarctica, far from any coastline or research station --
    # confirmed against vedic.tzlookup.lookup directly, an ocean/gap
    # fallback cell in the vendored dataset.
    assert tzlookup(-80.0, -140.0) is None
    result = json.loads(ns["suggest_timezone"](-80.0, -140.0))
    assert result["zone"] is None


def test_engine_version_exposed_by_the_bridge():
    from vedic import __version__

    assert bridge_namespace()["engine_version"]() == __version__


# ── dignity / drsti / vargas payloads (v2 rules layer) ────────────────────────


def test_bridge_includes_dignity_drsti_and_vargas_payloads():
    """The four v2 fields (Chart.dignity/graha_drsti/rasi_drsti/vargas) must
    reach the page through the bridge, not just the CLI's to_markdown."""
    from vedic.types import GRAHA_ORDER

    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    assert len(result["dignity"]) == len(GRAHA_ORDER)
    assert len(result["graha_drsti"]) == len(GRAHA_ORDER)
    assert len(result["rasi_drsti"]["rows"]) == 12
    # SPEC carries no "vargas" key -> falls back to ChartConfig()'s default,
    # (1, 9) -- see build()'s tolerant-missing-key handling.
    assert sorted(v["divisor"] for v in result["vargas"]) == [1, 9]
    for v in result["vargas"]:
        assert v["has_sign"] is True
        assert "svg_north" in v and v["svg_north"].startswith("<svg")
        assert "svg_south" in v and v["svg_south"].startswith("<svg")


def test_bridge_dignity_matches_the_library_directly():
    from vedic.chart import cast
    from vedic.config import ChartConfig
    from vedic.types import GRAHA_ORDER

    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    chart = cast(_SYNTHETIC_BIRTH, ChartConfig(), ephe_path=str(EPHE_DIR))
    placements = {d.graha: d for d in chart.dignity}
    for row, name in zip(result["dignity"], GRAHA_ORDER):
        assert row["graha"] == name.value
        assert row["grade"] == placements[name].grade.value


def test_bridge_graha_drsti_marks_nodes_not_applicable_not_blank():
    """Rahu/Ketu must be distinguishable from a classical graha that
    happened to cast zero aspects (which never actually happens, but the
    payload shape must not rely on that) -- see drsti.py's module
    docstring and CLAUDE.md rule 5."""
    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    by_graha = {row["graha"]: row for row in result["graha_drsti"]}
    for code in ("Rah", "Ket"):
        assert by_graha[code]["is_node"] is True
        assert by_graha[code]["aspects"] == []
    for row in result["graha_drsti"]:
        if row["graha"] not in ("Rah", "Ket"):
            assert row["is_node"] is False
            assert len(row["aspects"]) > 0


def test_bridge_rasi_drsti_carries_the_jaimini_affinity_label():
    from vedic.drsti import RASI_DRSTI_SCHOOL_AFFINITY

    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    assert result["rasi_drsti"]["affinity"] == RASI_DRSTI_SCHOOL_AFFINITY
    assert "Jaimini" in result["rasi_drsti"]["affinity"]


def test_bridge_vargas_d2_and_d30_report_lord_not_sign_no_diagram():
    """D2/D30 must reach the page as a lord table's worth of data, never an
    empty/invented diagram -- see render.py's to_varga_svg docstring."""
    spec = {**SPEC, "vargas": [2, 30]}
    result = json.loads(bridge_namespace()["build"](json.dumps(spec)))
    assert {v["divisor"] for v in result["vargas"]} == {2, 30}
    for v in result["vargas"]:
        assert v["has_sign"] is False
        assert "svg_north" not in v and "svg_south" not in v
        assert "lagna_lord" in v and v["lagna_lord"]
        assert all("lord" in g and "sign" not in g for g in v["grahas"])


def test_bridge_vargas_refuses_unattested_divisors_with_the_reason():
    """D3/D27/D60 raise the same UnattestedVargaError the engine always
    has, surfaced through the bridge as a ValueError a stale/tampered page
    can't route around."""
    for divisor in (3, 27, 60):
        spec = {**SPEC, "vargas": [divisor]}
        with pytest.raises(ValueError):
            bridge_namespace()["build"](json.dumps(spec))


def test_bridge_honours_mulatrikona_source():
    """Mirrors `test_bridge_honours_the_config_flags`'s own pattern (checking
    the setting reaches `ChartConfig` and shows up in the rendered report) --
    not a positional check on this particular synthetic birth's degrees,
    since whether any graha actually falls in the narrow arc where BPHS/BJ
    disagree depends on the birth moment, not on whether the field is wired
    up at all."""
    ns = bridge_namespace()
    a = json.loads(ns["build"](json.dumps({**SPEC, "mulatrikona_source": "bphs_arc"})))
    b = json.loads(ns["build"](json.dumps({**SPEC, "mulatrikona_source": "bj_sign"})))
    assert "`bphs_arc`" in a["md"]
    assert "`bj_sign`" in b["md"]
    assert a["md"] != b["md"]


def test_varga_catalog_matches_sodasavarga_exactly():
    from vedic.config import ChartConfig
    from vedic.sodasavarga import IMPLEMENTED_VARGAS, UNATTESTED_VARGAS

    catalog = json.loads(bridge_namespace()["varga_catalog"]())
    assert sorted(v["divisor"] for v in catalog["implemented"]) == sorted(IMPLEMENTED_VARGAS)
    assert sorted(v["divisor"] for v in catalog["unattested"]) == sorted(UNATTESTED_VARGAS)
    for v in catalog["unattested"]:
        assert v["reason"] == UNATTESTED_VARGAS[v["divisor"]]
    assert catalog["default"] == list(ChartConfig().vargas)


# ── new tabs / controls on the page (v2 rules layer UI) ───────────────────────


def test_page_has_dignity_drsti_and_vargas_tabs():
    html = INDEX.read_text("utf-8")
    for view in ("vargas", "dignity", "graha-drsti", "rasi-drsti"):
        assert f'data-view="{view}"' in html, view


def test_graha_drsti_and_rasi_drsti_are_never_merged_into_one_aspects_tab():
    """`drsti.py` went to structural lengths to keep the two systems apart
    (no shared graha/rasi function signature) -- the UI must not undo that
    by collapsing them into a single "aspects" panel."""
    html = INDEX.read_text("utf-8")
    assert 'data-view="graha-drsti"' in html
    assert 'data-view="rasi-drsti"' in html
    assert 'data-view="aspects"' not in html
    assert "graha-drsti-table" in html and "rasi-drsti-table" in html
    app = APP_JS.read_text("utf-8")
    assert "function renderGrahaDrsti" in app
    assert "function renderRasiDrsti" in app


def test_rasi_drsti_tab_labels_the_jaimini_affinity():
    html = INDEX.read_text("utf-8")
    assert 'id="rasi-drsti-affinity"' in html
    app = APP_JS.read_text("utf-8")
    assert "RASI_DRSTI_SCHOOL_AFFINITY" in app
    assert '$("rasi-drsti-affinity")' in app


def test_graha_drsti_tab_marks_nodes_not_applicable_in_the_ui_too():
    app = APP_JS.read_text("utf-8")
    assert "Not applicable" in app


def test_page_exposes_a_vargas_config_control():
    """config.vargas must be a control, not a silent default -- see
    CLAUDE.md's 'What the texts do not decide' rule of thumb."""
    html = INDEX.read_text("utf-8")
    assert 'id="vargas-config"' in html
    assert 'id="vargas-unattested"' in html
    app = APP_JS.read_text("utf-8")
    assert "function populateVargaConfig" in app
    assert "function readVargasConfig" in app
    assert "varga_catalog" in app


def test_page_never_offers_d3_d27_or_d60_as_checkboxes_only_as_reasons():
    """D3/D27/D60 must appear only in the unattested/disabled list, with
    their reason text -- never as a selectable divisor."""
    app = APP_JS.read_text("utf-8")
    assert '#vargas-config input[type="checkbox"]:checked' in app
    assert "catalog.unattested" in app
    assert "unattested-reason" in app


def test_page_exposes_mulatrikona_source_control():
    html = INDEX.read_text("utf-8")
    assert 'id="mulatrikona_source"' in html
    app = APP_JS.read_text("utf-8")
    assert "mulatrikona_source" in app


def test_varga_chart_svg_inherits_the_phone_scroll_treatment():
    """Varga charts share D1's exact geometry (render.py's to_varga_svg) so
    they must inherit the same intrinsic-width, no-shrink-below-592px
    treatment on small screens -- not a separate, possibly-forgotten rule."""
    html = INDEX.read_text("utf-8")
    assert "#varga-chart svg" in html
    # Both selectors must appear together in the same no-shrink rule, not
    # just somewhere on the page independently.
    block = html.split("min-width: 592px")[0][-400:]
    assert "#chart svg" in block and "#varga-chart svg" in block


def test_varga_tab_has_a_style_toggle_and_download_action():
    html = INDEX.read_text("utf-8")
    for el in ("varga-select", "varga-style-north", "varga-style-south", "dl-varga-svg"):
        assert f'id="{el}"' in html, el
    app = APP_JS.read_text("utf-8")
    assert "function showVarga(" in app
    assert "function showVargaStyle(" in app


# ── build artefacts ──────────────────────────────────────────────────────────

def test_vendored_wheels_exist_and_manifest_matches_disk():
    manifest = json.loads((DOCS / "wheels.json").read_text("utf-8"))
    on_disk = sorted(p.name for p in VENDOR.glob("*.whl"))
    assert len(manifest) == len(on_disk) == 3

    manifest_names = set()
    for rel in manifest:
        path, _, query = rel.partition("?")
        wheel = DOCS / path
        assert wheel.exists(), f"{path} missing -- run build_wheels.py / build_site.py"
        manifest_names.add(wheel.name)

        assert query.startswith("v="), f"{rel} has no cache-busting key"
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()[:12]
        assert query == f"v={digest}", f"{wheel.name} cache key is stale -- re-run build_site.py"

    assert manifest_names == set(on_disk), "manifest must list every wheel actually present"


def test_engine_and_tzdata_wheels_are_pure_python():
    """pyswisseph is the one deliberate exception -- see build_wheels.py's
    module docstring for why it cannot be a pure wheel. Everything else
    micropip installs must be, since Pyodide's micropip cannot compile C."""
    for name in VENDOR.glob("*.whl"):
        if name.name.startswith("pyswisseph-"):
            continue
        assert name.name.endswith("py3-none-any.whl") or name.name.endswith("py2.py3-none-any.whl"), (
            f"{name.name} is not a pure-Python wheel; micropip cannot install it"
        )


def test_pyswisseph_wheel_carries_the_expected_platform_tag():
    wheels = list(VENDOR.glob("pyswisseph-*.whl"))
    assert len(wheels) == 1, wheels
    assert build_wheels.WHEEL_PLATFORM_TAG in wheels[0].name


def test_pyodide_version_pinned_in_app_js_matches_the_wheel_it_was_built_against():
    """The vendored pyswisseph wheel's ABI tag is fixed by the exact
    Pyodide/Emscripten pair build_wheels.py cross-compiled it against
    (`XBUILDENV_VERSION`). If app.js ever pins a different Pyodide version,
    micropip rejects the wheel at *install time* in the browser with a
    confusing ValueError -- this test is what should catch that instead,
    per CLAUDE.md's Website section."""
    app = APP_JS.read_text("utf-8")
    match = re.search(r'PYODIDE_VERSION\s*=\s*"([\d.]+)"', app)
    assert match, "no PYODIDE_VERSION pin found in docs/app.js"
    assert match.group(1) == build_wheels.XBUILDENV_VERSION, (
        f"docs/app.js pins Pyodide {match.group(1)!r} but the vendored "
        f"pyswisseph wheel was built against xbuildenv "
        f"{build_wheels.XBUILDENV_VERSION!r} -- these must match exactly "
        "(see build_wheels.py's module docstring)."
    )


def test_ephemeris_data_files_are_shipped_with_the_expected_byte_counts():
    for name, size in build_wheels.EPHE_FILES.items():
        path = EPHE_DIR / name
        assert path.exists(), f"{path} missing -- run build_wheels.py"
        assert path.stat().st_size == size


def test_build_id_exists_and_is_shown():
    """The engine version does not move for a CSS-only fix, so it cannot
    answer 'did my deploy land?' on its own. The build id changes with any
    shipped file."""
    build = json.loads((DOCS / "build.json").read_text("utf-8"))["build"]
    assert len(build) == 8
    assert 'id="build"' in INDEX.read_text("utf-8")
    assert 'fetch("build.json"' in APP_JS.read_text("utf-8")


def test_build_id_matches_what_is_actually_shipped():
    """Stale build.json is worse than none -- it would claim a deploy landed
    when it didn't. Mirrors build_site.py's own digest exactly."""
    digest = hashlib.sha256()
    for path in sorted(p for p in DOCS.rglob("*")
                        if p.is_file() and p.name != "build.json"):
        digest.update(path.relative_to(DOCS).as_posix().encode())
        digest.update(path.read_bytes())
    expected = digest.hexdigest()[:8]
    actual = json.loads((DOCS / "build.json").read_text("utf-8"))["build"]
    assert actual == expected, "build.json is stale -- re-run build_site.py"


def test_build_json_is_not_cached_immutably():
    headers = HEADERS.read_text("utf-8")
    block = headers.split("/build.json", 1)[1].split("/*", 1)[0]
    assert "no-cache" in block


def test_manifest_is_not_cached_immutably():
    headers = HEADERS.read_text("utf-8")
    manifest_rule = headers.split("/wheels.json", 1)
    assert len(manifest_rule) == 2, "no explicit rule for /wheels.json"
    block = manifest_rule[1].split("/*", 1)[0]
    assert "no-cache" in block
    assert "immutable" not in block


def test_manifest_lives_outside_the_vendor_wildcard():
    """The manifest must not be nested under /vendor/*: Cloudflare Pages
    appends the headers of every rule whose path matches rather than letting
    a more specific rule override a broader one, so docs/vendor/wheels.json
    would ship both "immutable" (from /vendor/*) and "no-cache" (from its own
    rule) on the same response -- exactly the cache inversion the no-cache
    rule exists to prevent. See docs/_headers and build_wheels.py's
    write_manifest for the full story."""
    assert (DOCS / "wheels.json").exists()
    assert not (VENDOR / "wheels.json").exists()


def test_headers_file_caches_the_vendor_dir_immutably():
    headers = HEADERS.read_text("utf-8")
    assert "/vendor/*" in headers
    assert "immutable" in headers


def test_app_fetches_manifest_and_build_with_no_cache():
    app = APP_JS.read_text("utf-8")
    assert app.count('cache: "no-cache"') >= 2


def _parse_headers_rules(text):
    """Parse a Cloudflare Pages `_headers` file into `[(path, {header: value})]`.

    A rule is a non-indented, non-comment, non-blank line naming a path,
    followed by indented `Name: value` lines until the next such line (or
    EOF). Good enough for this project's `_headers` file; not a general
    parser."""
    rules = []
    path = None
    headers = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not raw[:1].isspace():
            if path is not None:
                rules.append((path, headers))
            path = line
            headers = {}
        else:
            name, _, value = line.partition(":")
            headers[name.strip()] = value.strip()
    if path is not None:
        rules.append((path, headers))
    return rules


def _rule_paths_can_collide(a, b):
    """Could some concrete request path be matched by both `a` and `b`?

    IMPORTANT: Cloudflare Pages does not let a more specific `_headers` rule
    override a broader one that also matches -- it APPENDS the headers of
    every matching rule to the response. That is exactly the assumption
    that was wrong about the old `/vendor/*` + `/vendor/wheels.json` pair
    (see docs/_headers): both rules matched `/vendor/wheels.json`, so the
    response carried both `immutable` and `no-cache` and which one a given
    cache honoured was undefined. A rule is therefore only safe from another
    rule's headers if their path patterns can never both match the same
    request -- not if one merely "looks more specific" textually.

    This only needs to understand the wildcard forms actually used in this
    project's `_headers`: an exact path, or a path ending in `*` (a prefix
    match, per Cloudflare's docs). Two prefix patterns collide iff one
    prefix starts with the other; an exact path collides with a prefix
    pattern iff the exact path starts with that prefix; two exact paths
    collide iff they are equal."""
    def prefix(p):
        return p[:-1] if p.endswith("*") else None

    pa, pb = prefix(a), prefix(b)
    if pa is not None and pb is not None:
        return pa.startswith(pb) or pb.startswith(pa)
    if pa is not None:
        return b.startswith(pa)
    if pb is not None:
        return a.startswith(pb)
    return a == b


def test_no_headers_rule_path_is_both_immutable_and_no_cache():
    """Regression test for the wheels.json cache inversion: no two rules in
    docs/_headers whose path patterns can collide on the same concrete
    request may disagree on `immutable` vs `no-cache`, because Cloudflare
    Pages appends (never overrides) the headers of every matching rule. See
    `_rule_paths_can_collide`'s docstring for why textual "specificity" is
    not the right test."""
    rules = _parse_headers_rules(HEADERS.read_text("utf-8"))
    assert len(rules) >= 2, "expected multiple rules in docs/_headers"

    for i, (path_a, headers_a) in enumerate(rules):
        cc_a = headers_a.get("Cache-Control", "")
        for path_b, headers_b in rules[i + 1:]:
            cc_b = headers_b.get("Cache-Control", "")
            immutable_vs_no_cache = (
                ("immutable" in cc_a and "no-cache" in cc_b)
                or ("no-cache" in cc_a and "immutable" in cc_b)
            )
            if immutable_vs_no_cache:
                assert not _rule_paths_can_collide(path_a, path_b), (
                    f"{path_a!r} and {path_b!r} can both match the same "
                    "request, but one is immutable and the other is "
                    "no-cache -- Cloudflare Pages appends both rules' "
                    "headers rather than letting the more specific one "
                    "win, so the response would carry both directives."
                )


# ── the page ──────────────────────────────────────────────────────────────────

def test_page_loads_app_and_map_picker():
    html = INDEX.read_text("utf-8")
    assert 'src="app.js"' in html
    assert 'src="map-picker.js"' in html
    # No static <script src=".../pyodide.js">: the version is pinned (and
    # commented) in app.js instead, so there is exactly one place a future
    # upgrade has to touch -- see PYODIDE_VERSION above.
    assert "pyodide.js" not in html


def test_page_states_the_privacy_property():
    html = INDEX.read_text("utf-8")
    assert "never leaves your device" in html or "never uploaded" in html


def test_page_exposes_every_config_flag_the_bridge_reads():
    """A flag the bridge honours but the form cannot set is a silent default."""
    html = INDEX.read_text("utf-8")
    for flag in ("ayanamsa", "node_mode", "house_system", "dasa_system", "dasa_year_length"):
        assert f'id="{flag}"' in html, flag


def test_page_requires_both_coordinates_and_a_timezone():
    """Unlike the predecessor project this site is ported from, this engine
    cannot cast any chart at all without both coordinates -- see CLAUDE.md's
    Website section."""
    html = INDEX.read_text("utf-8")
    for field in ("latitude", "longitude"):
        block = html.split(f'id="{field}"')[1].split(">")[0]
        assert "required" in block, f"{field} must be a required field"
    tz_block = html.split('id="tz"')[1].split(">")[0]
    assert "required" in tz_block


def test_coordinate_fields_accept_decimals():
    html = INDEX.read_text("utf-8")
    for field, lo, hi in (("latitude", "-90", "90"), ("longitude", "-180", "180")):
        block = html.split(f'id="{field}"')[1].split(">")[0]
        assert 'step="any"' in block, f"{field} must accept arbitrary decimals"
        assert f'min="{lo}"' in block and f'max="{hi}"' in block


def test_ayanamsa_and_resolved_time_are_shown_prominently():
    """CLAUDE.md rule 2: every output states its ayanāṃśa by name and value.
    The Website section additionally requires this be visible on the page
    itself, not only inside the generated SVG/Markdown/prompt, alongside the
    resolved UTC offset and Julian Day."""
    html = INDEX.read_text("utf-8")
    for meta_id in ("meta-ayanamsa", "meta-utc", "meta-offset", "meta-jd"):
        assert f'id="{meta_id}"' in html, meta_id
    app = APP_JS.read_text("utf-8")
    assert "function updateMeta" in app
    assert '$("meta-ayanamsa")' in app and '$("meta-jd")' in app


def test_page_has_the_prompt_panel_and_tabs():
    html = INDEX.read_text("utf-8")
    for el in ("build-prompt", "copy-prompt", "tabs"):
        assert f'id="{el}"' in html, el
    for view in ("chart", "md", "prompt"):
        assert f'data-view="{view}"' in html, view


def test_prompt_panel_states_it_is_local_only():
    html = INDEX.read_text("utf-8")
    assert "nothing is sent to any server" in html or "Generated on this device only" in html


def test_chart_offers_both_north_and_south_indian_styles():
    html = INDEX.read_text("utf-8")
    assert 'id="style-north"' in html and 'id="style-south"' in html
    app = APP_JS.read_text("utf-8")
    assert "function showStyle" in app
    assert '"north"' in app and '"south"' in app


def test_inputs_are_16px_on_small_screens():
    html = INDEX.read_text("utf-8")
    assert "font-size: 16px" in html


def test_page_does_not_shrink_the_chart_into_illegibility_on_phones():
    html = INDEX.read_text("utf-8")
    assert "min-width: 592px" in html
    assert "scroll-hint" in html


def test_disabled_controls_are_visibly_greyed():
    html = INDEX.read_text("utf-8")
    assert "button:disabled" in html
    assert "not-allowed" in html


def test_loading_shows_progress():
    html = INDEX.read_text("utf-8")
    app = APP_JS.read_text("utf-8")
    assert 'id="progress"' in html and 'id="progress-bar"' in html
    assert "function setProgress" in app


def test_report_is_rendered_not_dumped_as_raw_markdown():
    app = APP_JS.read_text("utf-8")
    assert "function renderReport" in app
    assert '$("md").innerHTML = renderReport(' in app
    assert "function escapeHtml" in app


def test_version_is_single_sourced():
    from vedic import __version__

    pyproject = (ROOT / "pyproject.toml").read_text("utf-8")
    assert f'version = "{__version__}"' in pyproject

    html = INDEX.read_text("utf-8")
    assert 'id="version"' in html and 'id="version-foot"' in html
    app = APP_JS.read_text("utf-8")
    assert "engine_version" in app
    # Not hard-coded in the page -- it comes from the wheel that is actually
    # loaded, not typed into the HTML by hand.
    assert __version__ not in html


def test_app_js_has_no_stale_element_references():
    """Every $("id") in app.js must exist in the page."""
    app = APP_JS.read_text("utf-8")
    html = INDEX.read_text("utf-8")
    for ident in sorted(set(re.findall(r'\$\("([\w-]+)"\)', app))):
        assert f'id="{ident}"' in html, f'app.js references missing #{ident}'


GATED_CONTROLS = ("dl-svg", "dl-md", "copy-md", "build-prompt",
                  "copy-prompt", "dl-prompt", "style-north", "style-south")


def test_post_cast_controls_are_gated_not_hidden():
    """Visible but inert. A control that looks live and then errors reads as
    a bug, and one that appears out of nowhere is confusing."""
    app = APP_JS.read_text("utf-8")
    html = INDEX.read_text("utf-8")

    assert "function setHasChart" in app
    assert "setHasChart(false)" in app, "controls must start disabled"
    for control in GATED_CONTROLS:
        assert f'"{control}"' in app, control
        assert f'id="{control}"' in html, control

    assert '<div class="tabs" id="tabs">' in html
    assert 'id="chart-actions">' in html


def test_editing_the_birth_data_invalidates_the_cast_chart():
    """A chart cast from earlier form values must not stay downloadable --
    producing a correct-looking SVG or prompt for the wrong birth data is
    worse than an error, because nothing signals it."""
    app = APP_JS.read_text("utf-8")
    assert "function markStale" in app
    assert '$("form").addEventListener("input", markStale)' in app
    assert '$("form").addEventListener("change", markStale)' in app
    assert "changed -- cast the chart again" in app


def test_disabled_tabs_do_not_switch_view():
    assert "!e.target.disabled" in APP_JS.read_text("utf-8")


def test_sticky_bar_yields_while_the_map_is_open():
    """It otherwise floats over the picker and swallows taps meant for the
    map."""
    html = INDEX.read_text("utf-8")
    assert ".form-map-open .submit-bar" in html
    assert "form-map-open" in MAP_PICKER.read_text("utf-8")


# ── map picker ──────────────────────────────────────────────────────────────

def test_map_picker_is_vendored_not_a_cdn():
    """Leaflet is served from the site, like the wheels -- no third-party
    script, per this project's privacy contract (CLAUDE.md's Website
    section: Leaflet's own JS/CSS is not one of the two exceptions)."""
    lib = DOCS / "lib" / "leaflet"
    assert (lib / "leaflet.js").exists() and (lib / "leaflet.css").exists()
    picker = MAP_PICKER.read_text("utf-8")
    assert "lib/leaflet/leaflet.js" in picker
    assert "cdn" not in picker.lower()


def test_map_picker_is_opt_in():
    """A visitor who never opens the map must cause zero OSM/Nominatim
    traffic."""
    html = INDEX.read_text("utf-8")
    assert 'id="map-panel" hidden' in html
    assert 'id="pick-on-map"' in html
    assert "Only connects to OpenStreetMap once you press this" in html


def test_map_picker_captures_both_coordinates_not_just_longitude():
    """The required change from the predecessor project this is ported from:
    a Vedic chart needs both latitude and longitude (swe_houses_ex takes
    both -- the lagna and house cusps are a real function of latitude), so
    unlike that predecessor's `place()` -- which deliberately discards
    latitude because true solar time there only needs longitude -- this
    port must write both fields."""
    picker = MAP_PICKER.read_text("utf-8")
    place_body = picker.split("function place(lat, lng)")[1].split("\n  function ")[0]
    assert '$("latitude")' in place_body
    assert '$("longitude")' in place_body
    assert "latField.value" in place_body and "lngField.value" in place_body


def test_map_picker_does_not_carry_the_stale_predecessor_copy():
    """The predecessor project's status text ('latitude not used: true solar
    time needs only longitude') is factually wrong here and must not survive
    a naive port."""
    picker = MAP_PICKER.read_text("utf-8")
    assert "纬度不用" not in picker
    assert "not used" not in picker.lower()


def test_map_picker_never_silently_applies_a_timezone():
    """A coordinate is not a civil/historical fact by itself -- suggestion
    only, via the engine's own tzlookup, never applied without it being
    visible (and changeable) in the dropdown."""
    picker = MAP_PICKER.read_text("utf-8")
    assert "onMapPick" in picker
    app = APP_JS.read_text("utf-8")
    assert "window.onMapPick" in app
    assert "suggestTimezone" in app
    assert '$("tz").value = zone' in app


def test_search_is_debounced_to_respect_nominatim():
    picker = MAP_PICKER.read_text("utf-8")
    assert "DEBOUNCE_MS = 1000" in picker


def test_map_picker_provides_manual_entry_fallback():
    """Unlike the predecessor project (which degrades gracefully without the
    map), this engine
    cannot produce any chart at all without coordinates, so the latitude/
    longitude number fields must exist and work independently of the map --
    already covered by test_page_requires_both_coordinates_and_a_timezone,
    this asserts the map explicitly treats manual entry as the fallback
    (never forces the map open, never disables manual typing)."""
    html = INDEX.read_text("utf-8")
    # The lat/long inputs are plain <input type="number">, not readonly/disabled,
    # and exist outside of (before) the opt-in #map-panel.
    before_map = html.split('id="map-panel"')[0]
    assert 'id="latitude"' in before_map
    assert 'id="longitude"' in before_map
    assert "readonly" not in html.split('id="latitude"')[1].split(">")[0]


def test_bridge_reports_the_clock_fragility():
    """The page must say how much of the chart survives a wrong birth time."""
    result = json.loads(bridge_namespace()["build"](json.dumps(SPEC)))
    assert result["fragility"]["severity"] in ("stable", "material", "structural")
    assert "lagna" in result["fragility"]["headline"]
    assert "Birth-time fragility" in result["md"]


def test_bridge_prompt_carries_the_fragility_verdict():
    ns = bridge_namespace()
    ns["build"](json.dumps(SPEC))
    text = ns["make_prompt"]()
    assert "Birth-time fragility" in text
    assert "Checkable past windows" in text


def test_page_shows_the_fragility_banner_above_the_tabs():
    html = INDEX.read_text("utf-8")
    assert 'id="fragility"' in html
    assert html.index('id="fragility"') < html.index('id="tabs"')
    assert "is-fragile" in html, "the banner needs a state for a fragile chart"
