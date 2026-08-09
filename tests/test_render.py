"""Tests for render.py -- step (9), Chart -> standalone SVG.

Mirrors chart-layout.md's own verification checklist (see CLAUDE.md's
"Testing" section: "a rule is not done until its checklist item has a
test"). Charts here are built directly from `vedic.types` dataclasses (no
ephemeris call) -- the whole point of the ephemeris boundary (types.py's
docstring) is that the rule/rendering layers can be tested against fixed
longitudes with no ephemeris at all. No real birth data anywhere, per
CLAUDE.md rule 7.
"""

import re
import xml.etree.ElementTree as ET

import pytest

from vedic import naksatra, rasi, render, sodasavarga
from vedic.config import ChartConfig, DEFAULT_CONFIG
from vedic.types import (
    Chart,
    ChartMoment,
    Graha,
    GRAHA_ORDER,
    GrahaPlacement,
    GrahaVargaPlacement,
    VargaChart,
    VimsottariDasa,
)

_MOMENT = ChartMoment(jd_ut=2451545.0, latitude=0.0, longitude=0.0)
_DUMMY_DASA = VimsottariDasa(starting_lord=Graha.SURYA, balance_years=1.0, mahadasas=())
_NS = {"svg": "http://www.w3.org/2000/svg"}


def _synthetic_chart(
    lagna_longitude,
    graha_longitudes=None,
    retrograde=frozenset(),
    config=DEFAULT_CONFIG,
    ayanamsa_value=24.5,
    vargas=(),
):
    """A `Chart` built directly from fixed longitudes -- no ephemeris, no
    real birth data. `graha_longitudes` maps `Graha` -> longitude; grahas not
    given default to somewhere clearly outside any test's sign of interest.
    `retrograde` is the set of grahas whose `speed_longitude` should be
    negative. `vargas` is a tuple of divisors -- if given, `chart.vargas` is
    populated the same way `chart.cast` composes it (`sodasavarga.varga_of`
    over the lagna and every graha longitude above), so `render.to_varga_svg`
    can be exercised without an ephemeris call either.
    """
    graha_longitudes = dict(graha_longitudes or {})
    grahas = []
    for i, name in enumerate(GRAHA_ORDER):
        lon = graha_longitudes.get(name, 200.0 + i)  # arbitrary, spread out
        r = rasi.rasi_of(lon)
        speed = -1.0 if name in retrograde else 1.0
        grahas.append(
            GrahaPlacement(
                graha=name,
                longitude=lon,
                speed_longitude=speed,
                rasi=r,
                bhava=1,  # not used by render.py -- see its module docstring
                naksatra=naksatra.naksatra_of(lon),
            )
        )
    grahas = tuple(grahas)
    lagna_rasi = rasi.rasi_of(lagna_longitude)
    varga_charts = tuple(
        VargaChart(
            divisor=divisor,
            lagna=sodasavarga.varga_of(lagna_longitude, divisor),
            grahas=tuple(
                GrahaVargaPlacement(
                    graha=gp.graha, placement=sodasavarga.varga_of(gp.longitude, divisor)
                )
                for gp in grahas
            ),
        )
        for divisor in vargas
    )
    return Chart(
        moment=_MOMENT,
        config=config,
        ayanamsa_name=config.ayanamsa,
        ayanamsa_value=ayanamsa_value,
        lagna_longitude=lagna_longitude,
        lagna=lagna_rasi,
        grahas=grahas,
        dasa=_DUMMY_DASA,
        vargas=varga_charts,
    )


def _parse(svg_text):
    return ET.fromstring(svg_text)


def _north_house_cells(svg_text):
    """{house: {"rasi": int, "text": " ".join(all text in the cell)}}."""
    root = _parse(svg_text)
    out = {}
    for g in root.iter("{http://www.w3.org/2000/svg}g"):
        if g.get("class") != "house-cell":
            continue
        house = int(g.get("data-house"))
        rasi_index = int(g.get("data-rasi"))
        texts = [t.text or "" for t in g.iter("{http://www.w3.org/2000/svg}text")]
        out[house] = {"rasi": rasi_index, "text": " ".join(texts)}
    return out


def _south_sign_cells(svg_text):
    """{rasi_index: {"has_lagna_marker": bool, "text": ...}}."""
    root = _parse(svg_text)
    out = {}
    for g in root.iter("{http://www.w3.org/2000/svg}g"):
        if g.get("class") != "sign-cell":
            continue
        rasi_index = int(g.get("data-rasi"))
        has_marker = any(
            child.tag.endswith("line") and child.get("class") == "lagna-diag"
            for child in g
        )
        texts = [t.text or "" for t in g.iter("{http://www.w3.org/2000/svg}text")]
        out[rasi_index] = {"has_lagna_marker": has_marker, "text": " ".join(texts)}
    return out


# --- Well-formed XML -------------------------------------------------------


def test_svg_is_well_formed_xml_both_styles():
    chart = _synthetic_chart(lagna_longitude=10.0)
    for style in ("north", "south"):
        svg = render.to_svg(chart, style=style)
        root = _parse(svg)  # raises ParseError if malformed
        assert root.tag.endswith("svg")


# --- The single highest-value test: fixed-vs-rotating ----------------------


def test_north_indian_lagna_in_mesa_shows_sign_1_top_centre_ccw():
    chart = _synthetic_chart(lagna_longitude=10.0)  # Mesa, index 0
    cells = _north_house_cells(render.to_svg(chart, style="north"))
    # House 1 is always the top-centre rhombus; with lagna in Mesa it shows
    # sign 1, and 2..12 follow counter-clockwise in zodiacal order.
    assert cells[1]["rasi"] == 0
    for house in range(1, 13):
        assert cells[house]["rasi"] == (house - 1) % 12


def test_south_indian_mesa_fixed_in_its_cell_with_lagna_marker():
    chart = _synthetic_chart(lagna_longitude=10.0)  # Mesa
    cells = _south_sign_cells(render.to_svg(chart, style="south"))
    # Mesa (rasi index 0) is fixed at "second cell from the left, top row".
    assert render._SOUTH_GRID[0] == (0, 1)
    assert cells[0]["has_lagna_marker"] is True
    # No other cell carries the marker.
    assert sum(c["has_lagna_marker"] for c in cells.values()) == 1


def test_north_and_south_agree_on_different_lagna_karkata():
    """The wiki's own named worst-failure-mode check: re-render with a
    different lagna and confirm North Indian's houses stay anchored while
    the sign numbers shift, and South Indian's signs stay fixed while only
    the lagna marker moves.
    """
    karkata_longitude = 100.0  # Karkata, rasi index 3
    chart = _synthetic_chart(lagna_longitude=karkata_longitude)
    assert chart.lagna.index == 3

    north_cells = _north_house_cells(render.to_svg(chart, style="north"))
    # Top-centre rhombus (house 1) now shows "4" (Karkata is rasi #4, 1-indexed).
    assert north_cells[1]["rasi"] == 3
    # Houses still anchored top/left/bottom/right at 1/4/7/10 (structural --
    # the geometry table itself never depends on the chart).
    assert render._NORTH_POLY_FRAC[1][0] == (0.5, 0.0)  # top
    assert render._NORTH_POLY_FRAC[4][0] == (0.0, 0.5)  # left
    assert render._NORTH_POLY_FRAC[7][0] == (0.5, 1.0)  # bottom
    assert render._NORTH_POLY_FRAC[10][0] == (1.0, 0.5)  # right

    south_cells = _south_sign_cells(render.to_svg(chart, style="south"))
    # Mesa (index 0) has NOT moved -- still no lagna marker there.
    assert render._SOUTH_GRID[0] == (0, 1)
    assert south_cells[0]["has_lagna_marker"] is False
    # The lagna marker has moved to Karkata's fixed cell.
    assert south_cells[3]["has_lagna_marker"] is True
    assert sum(c["has_lagna_marker"] for c in south_cells.values()) == 1


def test_south_indian_fixed_sign_grid_matches_the_wiki_table():
    """chart-layout.md's "Fixed sign-cell mapping" table, checked directly
    against the constant (not observed through a render)."""
    # Top row, left->right: Mina, Mesa, Vrsabha, Mithuna.
    assert render._SOUTH_GRID[11] == (0, 0)
    assert render._SOUTH_GRID[0] == (0, 1)
    assert render._SOUTH_GRID[1] == (0, 2)
    assert render._SOUTH_GRID[2] == (0, 3)
    # Right column, top->bottom: Karkata, Simha.
    assert render._SOUTH_GRID[3] == (1, 3)
    assert render._SOUTH_GRID[4] == (2, 3)
    # Bottom row, right->left: Kanya, Tula, Vrscika, Dhanus.
    assert render._SOUTH_GRID[5] == (3, 3)
    assert render._SOUTH_GRID[6] == (3, 2)
    assert render._SOUTH_GRID[7] == (3, 1)
    assert render._SOUTH_GRID[8] == (3, 0)
    # Left column, bottom->top: Makara, Kumbha.
    assert render._SOUTH_GRID[9] == (2, 0)
    assert render._SOUTH_GRID[10] == (1, 0)


# --- Every graha lands in the cell its sign dictates ------------------------


def test_every_graha_lands_in_its_own_signs_cell_north_and_south():
    placements = {
        Graha.SURYA: 5.0,  # Mesa (0)
        Graha.CANDRA: 95.0,  # Karkata (3)
        Graha.MANGALA: 185.0,  # Tula (6)
        Graha.BUDHA: 275.0,  # Makara (9)
        Graha.GURU: 35.0,  # Vrsabha (1)
        Graha.SUKRA: 125.0,  # Simha (4)
        Graha.SHANI: 215.0,  # Vrscika (7)
        Graha.RAHU: 305.0,  # Kumbha (10)
        Graha.KETU: 65.0,  # Mithuna (2)
    }
    chart = _synthetic_chart(lagna_longitude=10.0, graha_longitudes=placements)

    north_cells = _north_house_cells(render.to_svg(chart, style="north"))
    south_cells = _south_sign_cells(render.to_svg(chart, style="south"))

    for name, lon in placements.items():
        expected_rasi = rasi.rasi_of(lon).index
        code = name.value

        # North: find the house whose rasi matches, confirm the graha's
        # code appears there and nowhere else.
        matches = [h for h, data in north_cells.items() if code in data["text"].split()]
        assert matches == [
            h for h in north_cells if north_cells[h]["rasi"] == expected_rasi
        ], f"{code} not exactly in its own north cell"
        assert north_cells[matches[0]]["rasi"] == expected_rasi

        # South: the graha's code appears in exactly the fixed cell for its sign.
        assert code in south_cells[expected_rasi]["text"].split()
        for other_index, data in south_cells.items():
            if other_index != expected_rasi:
                assert code not in data["text"].split()


# --- Degrees display ---------------------------------------------------------


def test_degrees_shown_are_into_sign_and_never_reach_30():
    # 29.99 degrees into Mesa (sidereal longitude 29.99) should round to
    # 29 deg 59', never roll into "30 deg" or the next sign's cell. Parsed
    # via ElementTree (not regex on the raw string) so XML entity-escaping
    # of the apostrophe (`&#x27;`) doesn't matter.
    placements = {Graha.SURYA: 29.99}
    chart = _synthetic_chart(lagna_longitude=10.0, graha_longitudes=placements)
    svg = render.to_svg(chart, style="north")
    root = _parse(svg)
    all_text = " ".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))

    match = re.search(r"Sun (\d+)°(\d+)'", all_text)
    assert match is not None, all_text
    deg, minute = int(match.group(1)), int(match.group(2))
    assert deg < 30
    assert 0 <= minute < 60

    for deg_str in re.findall(r"(\d+)°\d+'", all_text):
        assert int(deg_str) < 30


# --- Retrograde marker -------------------------------------------------------


def test_retrograde_marker_follows_speed_sign_not_hardcoded():
    placements = {Graha.MANGALA: 40.0, Graha.SHANI: 220.0}
    chart = _synthetic_chart(
        lagna_longitude=10.0,
        graha_longitudes=placements,
        retrograde={Graha.MANGALA},  # Mars retrograde, Saturn direct
    )
    svg = render.to_svg(chart, style="north")
    assert "Mar" in svg and "Sat" in svg
    mars_line = re.search(r"Mar [^<]*", svg).group(0)
    saturn_line = re.search(r"Sat [^<]*", svg).group(0)
    assert "(R)" in mars_line
    assert "(R)" not in saturn_line

    # Flip it: same chart shape, Saturn retrograde instead -- the marker
    # must follow, proving it isn't a static per-planet assumption.
    chart2 = _synthetic_chart(
        lagna_longitude=10.0,
        graha_longitudes=placements,
        retrograde={Graha.SHANI},
    )
    svg2 = render.to_svg(chart2, style="north")
    mars_line2 = re.search(r"Mar [^<]*", svg2).group(0)
    saturn_line2 = re.search(r"Sat [^<]*", svg2).group(0)
    assert "(R)" not in mars_line2
    assert "(R)" in saturn_line2


# --- Abbreviation table audit ------------------------------------------------


def test_graha_abbreviations_are_unique_three_letter_codes():
    codes = [g.value for g in Graha]
    assert len(codes) == len(set(codes)), "duplicate graha abbreviation"
    for code in codes:
        assert len(code) == 3
    # The Ravi/Rahu collision CLAUDE.md rule 4 warns about: the Sun's code
    # must be the neutral "Sun", never an epithet-derived "Ra".
    assert Graha.SURYA.value == "Sun"
    assert Graha.RAHU.value == "Rah"
    assert Graha.SURYA.value != Graha.RAHU.value
    # The South Indian lagna label ("Asc") must not collide with any code.
    assert "Asc" not in codes


# --- Mandatory ayanamsa/node/house-system annotation -------------------------


def test_ayanamsa_and_node_and_house_system_are_stated_in_output():
    config = ChartConfig(ayanamsa="raman", node_mode="true", house_system="S").validate()
    chart = _synthetic_chart(lagna_longitude=10.0, config=config, ayanamsa_value=21.875)
    svg = render.to_svg(chart, style="north")
    assert "Raman" in svg
    assert "21.8750" in svg or "21.875" in svg
    assert "true node" in svg
    assert "House system: S" in svg


def test_default_config_annotation_present_in_both_styles():
    chart = _synthetic_chart(lagna_longitude=10.0)
    for style in ("north", "south"):
        svg = render.to_svg(chart, style=style)
        assert "Lahiri" in svg
        assert "mean node" in svg
        assert "House system: W" in svg


# --- East Indian is out of scope ---------------------------------------------


def test_east_indian_style_is_rejected():
    chart = _synthetic_chart(lagna_longitude=10.0)
    with pytest.raises(ValueError, match="East Indian"):
        render.to_svg(chart, style="east")


def test_unknown_style_is_rejected():
    chart = _synthetic_chart(lagna_longitude=10.0)
    with pytest.raises(ValueError):
        render.to_svg(chart, style="bogus")


# --- Crowded-cell stress case: text must not spill out of its cell ----------


def test_many_conjunct_grahas_in_one_cell_stay_inside_it():
    """The module docstring's stress case: several grahas plus the sign
    number, crammed into a small triangle cell. Renders (not just fits)
    every text row and checks each one's estimated half-width against the
    polygon's *actual* width at that row's own baseline -- not the cell's
    bounding box -- which is exactly what caused a real overflow bug during
    development (see render.py's `_horizontal_span`).
    """
    # Put all nine grahas in the same sign, landing in a known triangle
    # house. Lagna in Mesa -> house 2 (Vrsabha) is a triangle cell.
    lon = 35.0  # Vrsabha
    placements = {name: lon + i * 0.3 for i, name in enumerate(GRAHA_ORDER)}
    chart = _synthetic_chart(lagna_longitude=10.0, graha_longitudes=placements)
    svg = render.to_svg(chart, style="north")
    _parse(svg)  # still well-formed

    root = _parse(svg)
    for g in root.iter("{http://www.w3.org/2000/svg}g"):
        if g.get("class") != "house-cell" or int(g.get("data-house")) != 2:
            continue
        polygon = g.find("{http://www.w3.org/2000/svg}polygon")
        points = [
            tuple(map(float, pair.split(",")))
            for pair in polygon.get("points").split()
        ]
        for text in g.iter("{http://www.w3.org/2000/svg}text"):
            y = float(text.get("y"))
            size = float(text.get("font-size"))
            cx = float(text.get("x"))
            span = render._horizontal_span(points, y)
            assert span is not None, "text baseline fell outside its own cell"
            avail_half = min(cx - span[0], span[1] - cx)
            needed_half = render._text_width_est(text.text or "", size) / 2.0
            assert needed_half <= avail_half + 0.5, (
                f"{text.text!r} at size {size} overflows its cell "
                f"(needs {needed_half:.1f}, has {avail_half:.1f})"
            )
        break
    else:
        pytest.fail("house 2 cell not found in rendered SVG")


# --- Divisional chart (varga) rendering --------------------------------------


def test_varga_svg_labels_divisor_and_differs_from_d1():
    """The module docstring's core requirement: a varga chart is D1's
    renderer fed different placements, and must be unmistakably labelled as
    such."""
    lagna_longitude = 5.0  # Mesa (cara), 5 deg -- D9 moves it to Vrsabha
    chart = _synthetic_chart(lagna_longitude=lagna_longitude, vargas=(1, 9))
    d1_svg = render.to_svg(chart, style="north")
    d9_svg = render.to_varga_svg(chart, 9, style="north")

    assert "D9" in d9_svg
    assert "Navāṃś" in d9_svg  # Navamsa's IAST varga name
    # The D1 chart's own SVG must carry none of this -- a D9 label bleeding
    # into D1 (or vice versa) is exactly the mislabelling this module's
    # docstring warns against.
    assert "D9" not in d1_svg
    assert "Divisional chart" not in d1_svg

    d9_placement = sodasavarga.varga_of(lagna_longitude, 9)
    assert d9_placement.sign_index != rasi.rasi_of(lagna_longitude).index

    d1_cells = _north_house_cells(d1_svg)
    d9_cells = _north_house_cells(d9_svg)
    # House 1 (top-centre rhombus) shows a genuinely different rasi in the
    # two diagrams -- proof the placements, not just the label, differ.
    assert d1_cells[1]["rasi"] != d9_cells[1]["rasi"]
    assert d9_cells[1]["rasi"] == d9_placement.sign_index


def test_varga_svg_well_formed_xml_both_styles():
    chart = _synthetic_chart(lagna_longitude=5.0, vargas=(9,))
    for style in ("north", "south"):
        svg = render.to_varga_svg(chart, 9, style=style)
        root = _parse(svg)
        assert root.tag.endswith("svg")


def test_varga_svg_south_indian_also_labelled_and_shifted():
    lagna_longitude = 5.0
    chart = _synthetic_chart(lagna_longitude=lagna_longitude, vargas=(1, 9))
    d1_svg = render.to_svg(chart, style="south")
    d9_svg = render.to_varga_svg(chart, 9, style="south")
    assert "D9" in d9_svg and "D9" not in d1_svg

    d9_placement = sodasavarga.varga_of(lagna_longitude, 9)
    d1_cells = _south_sign_cells(d1_svg)
    d9_cells = _south_sign_cells(d9_svg)
    # South Indian signs are fixed in the grid -- only the lagna marker
    # moves, to the D9 lagna's fixed cell.
    assert d1_cells[rasi.rasi_of(lagna_longitude).index]["has_lagna_marker"] is True
    assert d9_cells[d9_placement.sign_index]["has_lagna_marker"] is True
    assert d9_cells[rasi.rasi_of(lagna_longitude).index]["has_lagna_marker"] is False


def test_varga_svg_omits_fabricated_sub_degree_text():
    """A varga division is the finest unit sodasavarga reports -- no further
    continuous degree exists within it, so unlike D1's cells (which always
    show degrees-into-sign), a varga cell must never print a fabricated
    sub-degree figure."""
    chart = _synthetic_chart(lagna_longitude=5.0, vargas=(9,))
    svg = render.to_varga_svg(chart, 9, style="north")
    cells = _north_house_cells(svg)
    for data in cells.values():
        assert "°" not in data["text"]  # degree sign


def test_varga_svg_carries_retrograde_marker_from_original_placement():
    chart = _synthetic_chart(
        lagna_longitude=5.0,
        graha_longitudes={Graha.MANGALA: 40.0},
        retrograde={Graha.MANGALA},
        vargas=(9,),
    )
    svg = render.to_varga_svg(chart, 9, style="north")
    mars_line = re.search(r"Mar[^<]*", svg)
    assert mars_line is not None
    assert "(R)" in mars_line.group(0)


def test_varga_svg_refuses_d2_and_d30_lord_only_vargas():
    """D2/D30 report a graha lord, not a rasi (sodasavarga.py's module
    docstring) -- to_varga_svg must refuse to draw an empty/invented
    diagram for either."""
    chart = _synthetic_chart(lagna_longitude=5.0, vargas=(2, 30))
    for divisor in (2, 30):
        with pytest.raises(ValueError, match="lord"):
            render.to_varga_svg(chart, divisor)


def test_varga_svg_refuses_a_divisor_not_computed_on_the_chart():
    chart = _synthetic_chart(lagna_longitude=5.0, vargas=(9,))
    with pytest.raises(ValueError, match="D10"):
        render.to_varga_svg(chart, 10)


def test_varga_svg_rejects_east_indian_and_unknown_styles():
    chart = _synthetic_chart(lagna_longitude=5.0, vargas=(9,))
    with pytest.raises(ValueError, match="East Indian"):
        render.to_varga_svg(chart, 9, style="east")
    with pytest.raises(ValueError):
        render.to_varga_svg(chart, 9, style="bogus")


def test_varga_svg_still_states_ayanamsa_node_house_system():
    """CLAUDE.md rule 2 applies to every output, varga charts included."""
    config = ChartConfig(ayanamsa="raman", node_mode="true", house_system="S").validate()
    chart = _synthetic_chart(
        lagna_longitude=5.0, config=config, ayanamsa_value=21.875, vargas=(9,)
    )
    svg = render.to_varga_svg(chart, 9, style="north")
    assert "Raman" in svg
    assert "true node" in svg
    assert "House system: S" in svg


def test_fit_north_cell_rows_truncates_when_even_min_size_cannot_fit():
    """Direct unit test of the degrade-then-truncate path: a polygon too
    small for any font size to hold many lines must fall back to a
    "+N more" marker rather than emit rows that don't fit.
    """
    tiny_triangle = [(0.0, 0.0), (20.0, 0.0), (10.0, 20.0)]
    many_lines = [f"Xyz {i}°00'" for i in range(9)]
    rows = render._fit_north_cell_rows(
        tiny_triangle, cx=10.0, cy_top=2.0, cy_bottom=18.0,
        rasi_index=0, graha_lines=many_lines, num_size=13, base_body_size=11,
    )
    texts = [r[0] for r in rows]
    assert texts[0] == "1"  # sign number always present
    assert any("more" in t for t in texts[1:]) or len(texts) - 1 < len(many_lines)
