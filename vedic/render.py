"""Render a cast `Chart` as a standalone SVG *kuṇḍalī* (कुण्डली, birth chart).

Two diagram styles, per [[chart-layout]] (`wiki/concepts/chart-layout.md`,
step ⑨ of the pipeline):

* **North Indian** (`style="north"`) -- houses fixed at the four compass
  points, signs rotate counter-clockwise. Geometry: a square with both
  diagonals drawn corner-to-corner plus an inner diamond connecting the
  midpoints of the four sides, giving 4 rhombus ("kite") cells at the
  compass points (the *kendra* houses 1/4/7/10) and 8 triangular cells, two
  per corner.
* **South Indian** (`style="south"`) -- signs fixed in a 4x4 grid with the
  central 2x2 block removed, houses rotate clockwise. The lagna is marked
  (diagonal line + "Asc" label) in whichever fixed cell its sign falls in.

**East Indian/Bengali is deliberately out of scope.** [[chart-layout]] rates
that section `confidence: low` on unresolved source conflicts between its own
cited sources, and explicitly instructs: "do not wire an East Indian renderer
from this page alone." `to_svg` accepts only `"north"`/`"south"`.

Both diagram styles are inherently whole-sign constructions -- the wiki notes
North Indian houses "match classical usage... and the North/South Indian
diagram styles, which assume it" (whole-sign houses). So the *cell a graha is
drawn in* here is always derived directly from its rāśi relative to the
lagna's rāśi (`(rasi.index - lagna.index) % 12 + 1`), independent of
`ChartConfig.house_system` -- which may differ from `GrahaPlacement.bhava`
when a non-whole-sign house system is configured. That divergence, if any, is
exactly why the mandatory annotation below states the configured house system
by name: a reader who sees "House system: S" and a South-Indian-style diagram
knows to treat the diagram's house numbers as the whole-sign convention, not
as `bhava`.

## Mandatory annotation (CLAUDE.md rule 2)

Every rendered chart states its ayanāṃśa (name + numeric value), node mode and
house system in a legible header -- not a comment. A chart that does not
state these is not reproducible.

## Divisional charts (varga)

`to_varga_svg` renders one divisional chart (D9, D10, ...) using this exact
same North/South Indian geometry, fed `sodasavarga`'s division-sign
placements instead of D1's own rāśi placements -- a varga chart is not a
second diagram style, just this one renderer fed different signs. Every
varga rendering carries a bold, high-contrast banner naming the divisor and
its IAST name (e.g. "Divisional chart: D9 -- Navāṃśa") above the usual
ayanāṃśa/node/house-system line, so it can never be mistaken for the D1
rāśi cakra at a glance -- see `_header`'s `varga_label` parameter.

**D2 (horā) and D30 (triṃśāṃśa) are refused, not rendered empty.** BPHS
names a graha *lord* per division for these two, not a rāśi (see
`sodasavarga.py`'s module docstring) -- there is no sign to place in a
cell. `to_varga_svg` raises `ValueError` for them rather than drawing a
blank diagram or inventing a lord-to-sign mapping; present them as a lord
table instead (the caller's job -- see `markdown.py`'s `_vargas_section`
for the table shape this project already uses).

## Cell contents

Per [[chart-layout]] "What is written inside a cell": each *graha* present
gets its three-letter code (`vedic.types.Graha` -- the *only* naming layer
CLAUDE.md rule 4 permits; mixing an English-name table with a
Sanskrit-epithet one is the documented Ravi/Rāhu collision), its degrees
*into* the rāśi (0-29 deg 59', never the absolute longitude) and a `(R)`
marker driven by `GrahaPlacement.is_retrograde` -- never hand-maintained.
North Indian cells additionally print the rotating sign number (1-12), since
the sign is not otherwise fixed there.

## SVG constraints -- read before touching colour code

Mirrors the sibling project's `render.py`'s hard-won constraints (same
reasoning applies here verbatim):

* **Standalone.** Must render correctly in `cairosvg`, an image viewer, or
  pasted into a document -- not just a browser. That rules out CSS
  `var()`: a renderer that cannot resolve it computes every fill as black,
  and because CSS outranks presentation attributes, the attributes cannot
  save it. Light mode therefore rides entirely on SVG presentation
  attributes (`fill="..."` on each element); the embedded `<style>` block
  carries *only* the dark-mode `@media`/`[data-theme]` overrides, so a
  renderer with no CSS support simply never matches them and falls through
  to the correct light-mode attributes.
* No external fonts, no external images, no network references.
* A rhombus or triangle cell holding several conjunct grahas plus a sign
  number is the stress case (see North Indian geometry above -- triangles
  are small and taper to a point). Text first shrinks (`_fit_lines`,
  `_size_ladder`), and if it still would not fit a triangle's actual width
  at a given height (`_horizontal_span`, checked by `_fit_north_cell_rows`
  rather than assumed from the bounding box), the cell truncates to a
  "+N more" line rather than spilling past an edge.
"""

import html

from .sodasavarga import VARGA_NAMES
from .types import Chart, Graha, GRAHA_ORDER

__all__ = ["to_svg", "to_varga_svg", "LIGHT", "DARK", "STYLES"]

STYLES = ("north", "south")

# South Indian's fixed sign -> (row, col) mapping in the 4x4-minus-centre
# grid. Per [[chart-layout]]'s "Fixed sign-cell mapping" table: top row
# Mina..Mithuna, then clockwise down the right column, along the bottom row
# reversed, and up the left column back to Mina. Never varies chart to
# chart -- this is why South Indian charts don't need to print the sign name.
_SOUTH_GRID = {
    11: (0, 0),  # Mina
    0: (0, 1),  # Mesa (Aries)
    1: (0, 2),  # Vrsabha
    2: (0, 3),  # Mithuna
    3: (1, 3),  # Karkata
    4: (2, 3),  # Simha
    5: (3, 3),  # Kanya
    6: (3, 2),  # Tula
    7: (3, 1),  # Vrscika
    8: (3, 0),  # Dhanus
    9: (2, 0),  # Makara
    10: (1, 0),  # Kumbha
}

# North Indian fixed geometry, expressed as fractions of the square's side
# S (0..1), scaled to actual pixels in `_north_polygons`. Derived from the
# construction in [[chart-layout]] ("Draw both diagonals... then draw a
# second, smaller square rotated 45 degrees by connecting the midpoints of
# the four outer sides"): the outer square's two diagonals and the inner
# diamond's four edges partition it into 4 kites (at the edge midpoints) and
# 8 corner triangles. House->polygon assignment below matches the fixed
# table (1 top, 4 left, 7 bottom, 10 right; 2/3, 5/6, 8/9, 11/12 in the
# corners) and the counter-clockwise reading order.
_T, _R, _B, _L = (0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5)
_TL, _TR, _BR, _BL = (0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)
_C = (0.5, 0.5)
_Q_TL, _Q_TR, _Q_BR, _Q_BL = (0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)

_NORTH_POLY_FRAC = {
    1: (_T, _Q_TL, _C, _Q_TR),
    4: (_L, _Q_BL, _C, _Q_TL),
    7: (_B, _Q_BR, _C, _Q_BL),
    10: (_R, _Q_TR, _C, _Q_BR),
    2: (_TL, _T, _Q_TL),
    3: (_TL, _Q_TL, _L),
    5: (_BL, _L, _Q_BL),
    6: (_BL, _Q_BL, _B),
    8: (_BR, _B, _Q_BR),
    9: (_BR, _Q_BR, _R),
    11: (_TR, _R, _Q_TR),
    12: (_TR, _Q_TR, _T),
}
_KENDRA_HOUSES = frozenset((1, 4, 7, 10))  # rhombus cells; everything else is a triangle

AYANAMSA_DISPLAY = {
    "lahiri": "Lahiri",
    "raman": "Raman",
    "krishnamurti": "Krishnamurti (KP)",
    "true_citra": "True Citrā",
    "lahiri_icrc": "Lahiri ICRC",
}
NODE_MODE_DISPLAY = {"mean": "mean node", "true": "true node"}

# Light-mode literals, mirrored by the dark-mode CSS rules below (the
# sibling project's render.py's pattern: no CSS custom properties anywhere --
# see module docstring's "SVG constraints").
LIGHT = {
    "surface": "#fcfcfb",
    "cell": "#ffffff",
    "cell-lagna": "#f4f1e8",
    "line": "#8a8880",
    "ink": "#0b0b0b",
    "ink-2": "#52514e",
    "ink-3": "#8a8880",
    "retro": "#c02b2b",
    "accent": "#b9ab7e",
    "header-bg": "#f4f1e8",
}

DARK = {
    "surface": "#1a1a19",
    "cell": "#232322",
    "cell-lagna": "#2b2921",
    "line": "#8f8e85",
    "ink": "#ffffff",
    "ink-2": "#c3c2b7",
    "ink-3": "#9c9a90",
    "retro": "#e66767",
    "accent": "#c9b97a",
    "header-bg": "#232322",
}

DEFAULT_FONT = '"DejaVu Sans","Noto Sans","Helvetica","Arial",sans-serif'


def _esc(text):
    return html.escape(str(text), quote=True)


def _format_dms(degrees_in_sign: float) -> str:
    """Degrees-into-the-rasi as `D°M'`. Always < 30 deg -- guards the
    rounding-to-60' edge case rather than letting it roll into the next sign.
    """
    deg = int(degrees_in_sign)
    minute = int(round((degrees_in_sign - deg) * 60.0))
    if minute == 60:
        minute = 0
        deg += 1
    if deg >= 30:  # pragma: no branch -- guards float rounding at the sign edge
        deg, minute = 29, 59
    return f"{deg}°{minute:02d}'"


def _graha_lines(chart: Chart) -> dict[int, list[str]]:
    """rasi index (0-11) -> list of one-line-per-graha strings, in
    `GRAHA_ORDER`. The retrograde marker is read straight off
    `GrahaPlacement.is_retrograde` (ephemeris longitude-speed sign), never
    hand-maintained -- per the checklist's retrograde item.
    """
    by_rasi: dict[int, list[str]] = {i: [] for i in range(12)}
    placements = {gp.graha: gp for gp in chart.grahas}
    for name in GRAHA_ORDER:
        gp = placements[name]
        marker = "(R)" if gp.is_retrograde else ""
        line = f"{name.value} {_format_dms(gp.rasi.degrees_in_sign)}{marker}"
        by_rasi[gp.rasi.index].append(line)
    return by_rasi


def _varga_graha_lines(chart: Chart, varga_chart) -> dict[int, list[str]]:
    """rasi index (0-11) -> list of one-line-per-graha strings for one
    divisional chart's placements (`varga_chart.grahas`, in `GRAHA_ORDER`
    per `VargaChart`'s docstring).

    Unlike `_graha_lines`, no degrees-into-sign figure is shown: a varga
    division is itself the finest unit `sodasavarga.varga_of` reports (a
    `division_index`, not a further continuous degree within the varga
    sign) -- printing a fabricated sub-degree would imply a precision this
    scheme does not carry. The retrograde marker is still read off the
    *original* `GrahaPlacement.is_retrograde` -- retrogression is a fact
    about the graha's own motion, unchanged by which division scheme is
    being viewed.

    Only called for a `varga_chart` whose placements carry a `sign_index`
    (`to_varga_svg` refuses to call this for D2/D30's lord-only shape) --
    but guards each placement individually regardless, matching the
    defensive style of this module's other internals.
    """
    by_rasi: dict[int, list[str]] = {i: [] for i in range(12)}
    is_retro = {gp.graha: gp.is_retrograde for gp in chart.grahas}
    for gvp in varga_chart.grahas:
        placement = gvp.placement
        if placement.sign_index is None:  # pragma: no cover -- guarded by to_varga_svg
            continue
        marker = " (R)" if is_retro.get(gvp.graha, False) else ""
        by_rasi[placement.sign_index].append(f"{gvp.graha.value}{marker}")
    return by_rasi


def _fit_lines(n: int, base_size: float, capacity: int, min_size: float = 6.5):
    """Font size + line-height for `n` stacked lines in a cell sized for
    about `capacity` lines at `base_size`. Degrades gracefully (smaller font,
    tighter leading) rather than letting text overflow the cell -- the
    rhombus/triangle-with-four-grahas-plus-a-sign-number stress case the
    module docstring calls out.
    """
    if n <= capacity or n == 0:
        size = base_size
    else:
        size = max(min_size, base_size * capacity / n)
    leading = size * 1.15
    return size, leading


def _text_block(cx, cy_top, cy_bottom, lines, base_size, capacity, role="ink-2", cls="cell-line"):
    """Vertically centred block of `lines`, each its own `<text>`, sized to
    fit between `cy_top` and `cy_bottom` via `_fit_lines`.
    """
    if not lines:
        return ""
    size, leading = _fit_lines(len(lines), base_size, capacity)
    total_h = leading * len(lines)
    avail = cy_bottom - cy_top
    y0 = cy_top + max(0.0, (avail - total_h) / 2.0) + size * 0.8
    out = []
    for i, line in enumerate(lines):
        out.append(
            f'<text class="{cls}" x="{cx:.1f}" y="{y0 + i * leading:.1f}" '
            f'text-anchor="middle" font-size="{size:.2f}" fill="{LIGHT[role]}">'
            f"{_esc(line)}</text>"
        )
    return "".join(out)


def _row_baselines(cy_top, cy_bottom, rows):
    """Baseline y for each of `rows` -- `(text, size, weight, fill_role,
    css_class)` -- stacked and vertically centred between `cy_top`/`cy_bottom`.
    """
    leadings = [size * 1.15 for _, size, _, _, _ in rows]
    total_h = sum(leadings)
    avail = cy_bottom - cy_top
    y = cy_top + max(0.0, (avail - total_h) / 2.0)
    baselines = []
    for size, leading in zip((r[1] for r in rows), leadings):
        y += size * 0.85
        baselines.append(y)
        y += leading - size * 0.85
    return baselines


def _stacked_rows(cx, cy_top, cy_bottom, rows):
    """Render a vertically centred stack of heterogeneous `rows` -- see
    `_row_baselines`. Used for a North Indian cell's
    sign-number-plus-graha-lines block: the naive approach (anchor the sign
    number at the cell's bounding-box top, independent of the graha lines
    below it) put the number right at a kite vertex -- the narrowest point
    of the shape -- for the left/right/bottom rhombi, since their
    bounding-box top is a side vertex, not directly above the centroid the
    way top/bottom cells' is. Treating the number as just the first row of
    one centred stack keeps the whole block inside the cell's true vertical
    extent through its centroid (which, for these kite/triangle shapes,
    does equal the bounding-box height -- see render.py's geometry
    derivation) regardless of which compass point the cell sits at.
    """
    if not rows:
        return ""
    out = []
    for (text, size, weight, role, cls), y in zip(rows, _row_baselines(cy_top, cy_bottom, rows)):
        out.append(
            f'<text class="{cls}" x="{cx:.1f}" y="{y:.1f}" text-anchor="middle" '
            f'font-size="{size:.2f}" font-weight="{weight}" fill="{LIGHT[role]}">'
            f"{_esc(text)}</text>"
        )
    return "".join(out)


def _horizontal_span(points, y):
    """Where the horizontal line at `y` crosses convex polygon `points` --
    `(x_min, x_max)`, or `None` if `y` is outside the polygon's y-range.
    Used to size text against a cell's *actual* width at a given height,
    not its bounding box -- load-bearing for triangle cells, which taper to
    a point and would otherwise let text spill past a diagonal edge (see
    `_fit_north_cell_rows`).
    """
    xs = []
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        if y1 == y2:
            if y1 == y:
                xs += [x1, x2]
            continue
        if min(y1, y2) <= y <= max(y1, y2):
            t = (y - y1) / (y2 - y1)
            xs.append(x1 + t * (x2 - x1))
    if not xs:
        return None
    return min(xs), max(xs)


def _text_width_est(text, size):
    """Conservative average-character-width estimate for the sans-serif
    stack in `DEFAULT_FONT` -- good enough to decide whether a line fits a
    cell, not to lay out glyph-perfect text."""
    return len(text) * size * 0.6


def _rows_fit(points, cx, cy_top, cy_bottom, rows):
    """Would `rows` (see `_row_baselines`), stacked at `cx`, fit inside
    convex polygon `points` both vertically and -- checked against the
    polygon's actual width at each row's baseline, via `_horizontal_span`
    -- horizontally?
    """
    if not rows:
        return True
    total_h = sum(size * 1.15 for _, size, _, _, _ in rows)
    if total_h > (cy_bottom - cy_top) + 1e-6:
        return False
    for (text, size, *_rest), y in zip(rows, _row_baselines(cy_top, cy_bottom, rows)):
        span = _horizontal_span(points, y)
        if span is None:
            return False
        avail_half = min(cx - span[0], span[1] - cx)
        if avail_half <= 1.0:
            return False
        if _text_width_est(text, size) / 2.0 + 1.5 > avail_half:
            return False
    return True


def _size_ladder(base_size, min_size, steps=6):
    if base_size <= min_size:
        return [min_size]
    return [base_size - i * (base_size - min_size) / (steps - 1) for i in range(steps)]


def _fit_north_cell_rows(points, cx, cy_top, cy_bottom, rasi_index, graha_lines, num_size, base_body_size):
    """The sign-number row plus as many `graha_lines` as fit `points` --
    shrinking the font first, then truncating with a "+N more" marker if
    even the smallest font would spill outside the cell. This is the
    module docstring's stress case: several conjunct grahas plus the sign
    number, inside a small triangle cell.
    """
    number_row = (str(rasi_index + 1), num_size, 700, "accent", "sign-num")
    total = len(graha_lines)
    n_shown = total
    sizes = _size_ladder(base_body_size, min_size=6.0)
    while True:
        if n_shown < total:
            kept = graha_lines[: max(0, n_shown - 1)]
            shown = kept + [f"+{total - len(kept)} more"]
        else:
            shown = graha_lines
        for size in sizes:
            rows = [number_row] + [(line, size, 400, "ink-2", "cell-line") for line in shown]
            if _rows_fit(points, cx, cy_top, cy_bottom, rows):
                return rows
        if n_shown <= 0:
            return [number_row]  # best effort: at least the sign number always fits
        n_shown -= 1


def _fill_class(fill_role):
    """CSS class carrying *only* the dark-mode override for a given
    light-mode fill role, so lagna-highlighted cells and plain cells can be
    told apart in the dark-mode stylesheet without a CSS var()."""
    return "fill-lagna" if fill_role == "cell-lagna" else "fill-cell"


def _polygon(points, cls, fill_role, stroke_role="line", stroke_width=1.5):
    pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    return (
        f'<polygon class="{cls} {_fill_class(fill_role)}" points="{pts}" '
        f'fill="{LIGHT[fill_role]}" '
        f'stroke="{LIGHT[stroke_role]}" stroke-width="{stroke_width}" stroke-linejoin="round"/>'
    )


def _polygon_centroid(points):
    x = sum(p[0] for p in points) / len(points)
    y = sum(p[1] for p in points) / len(points)
    return x, y


def _north_diagram(lagna_index, by_rasi, size, ox, oy):
    """One `<g>` for the whole North Indian square, translated to (ox, oy).

    Takes `lagna_index` and `by_rasi` (rasi index -> cell lines) directly
    rather than a `Chart`, so `to_svg` and `to_varga_svg` can both drive
    this exact same geometry off different sign placements -- a varga
    chart is D1's renderer fed different placements, not a second
    renderer (see module docstring's "Divisional charts" section).
    """
    out = [f'<g transform="translate({ox:.1f},{oy:.1f})">']
    out.append(
        f'<rect class="north-bg" x="0" y="0" width="{size}" height="{size}" '
        f'fill="{LIGHT["cell"]}" stroke="{LIGHT["line"]}" stroke-width="2"/>'
    )

    for house in range(1, 13):
        frac_points = _NORTH_POLY_FRAC[house]
        points = [(fx * size, fy * size) for fx, fy in frac_points]
        rasi_index = (lagna_index + house - 1) % 12
        is_kendra = house in _KENDRA_HOUSES
        fill_role = "cell-lagna" if house == 1 else "cell"
        cls = "cell-rhombus" if is_kendra else "cell-triangle"
        # `data-house`/`data-rasi` are not read by any renderer -- they exist
        # so tests can locate "the house 1 cell" structurally instead of by
        # guessing pixel coordinates (see test_render.py).
        out.append(f'<g class="house-cell" data-house="{house}" data-rasi="{rasi_index}">')
        out.append(_polygon(points, cls, fill_role))

        # `cx` and the (top, bottom) bounding-box y-extent both fall exactly
        # on the vertical line through the shape's own centroid for every
        # cell in this construction (verified in `_stacked_rows`'s
        # docstring) -- so a single vertically-centred stack at `cx` covers
        # the cell's true available height, not just its bounding box.
        cx, _cy = _polygon_centroid(points)
        ys = [p[1] for p in points]
        top, bottom = min(ys), max(ys)
        lines = by_rasi.get(rasi_index, [])
        num_size = 13 if is_kendra else 10
        base_body_size = 11 if is_kendra else 9
        rows = _fit_north_cell_rows(
            points, cx, top + 2, bottom - 2, rasi_index, lines, num_size, base_body_size
        )
        out.append(_stacked_rows(cx, top + 2, bottom - 2, rows))
        out.append("</g>")

    out.append("</g>")
    return "".join(out)


def _south_diagram(lagna_index, by_rasi, cell, ox, oy):
    """One `<g>` for the whole South Indian 4x4-minus-centre grid.

    Same `lagna_index`/`by_rasi` split as `_north_diagram` -- see that
    function's docstring.
    """
    out = [f'<g transform="translate({ox:.1f},{oy:.1f})">']

    for rasi_index, (row, col) in _SOUTH_GRID.items():
        x, y = col * cell, row * cell
        is_lagna = rasi_index == lagna_index
        fill_role = "cell-lagna" if is_lagna else "cell"
        out.append(f'<g class="sign-cell" data-rasi="{rasi_index}">')
        out.append(
            f'<rect class="cell-south {_fill_class(fill_role)}" x="{x:.1f}" y="{y:.1f}" '
            f'width="{cell}" height="{cell}" fill="{LIGHT[fill_role]}" '
            f'stroke="{LIGHT["line"]}" stroke-width="1.5"/>'
        )
        if is_lagna:
            # Lagna marker: a diagonal line across the cell plus an "Asc"
            # label, per [[chart-layout]]'s "Lagna marking" section.
            out.append(
                f'<line class="lagna-diag" x1="{x:.1f}" y1="{y:.1f}" '
                f'x2="{x + cell * 0.42:.1f}" y2="{y + cell * 0.42:.1f}" '
                f'stroke="{LIGHT["accent"]}" stroke-width="2"/>'
            )
            out.append(
                f'<text class="asc-label" x="{x + 4:.1f}" y="{y + 13:.1f}" '
                f'font-size="10" font-weight="700" fill="{LIGHT["accent"]}">Asc</text>'
            )

        lines = by_rasi.get(rasi_index, [])
        cx = x + cell / 2.0
        body_top = y + (16 if is_lagna else 4)
        out.append(_text_block(cx, body_top, y + cell - 4, lines, 11, 4))
        out.append("</g>")

    out.append("</g>")
    return "".join(out)


def _header(chart, width, height, varga_label=None):
    """The mandatory ayanamsa/node/house-system annotation (CLAUDE.md rule
    2) -- legible header text, not a comment. `chart.config` is typed
    loosely as `object` in types.py to avoid an import cycle; the fields
    read here (`node_mode`, `house_system`) are `ChartConfig`'s own.

    `varga_label`, when given (`to_varga_svg` only), adds a bold,
    contrasting banner line above the usual ayanamsa/node/house-system
    text -- naming the divisor and its IAST name so a divisional chart can
    never be mistaken for the D1 rāśi cakra at a glance (module docstring's
    "Divisional charts" section).
    """
    ayanamsa_label = AYANAMSA_DISPLAY.get(chart.ayanamsa_name, chart.ayanamsa_name.title())
    node_mode = getattr(chart.config, "node_mode", "mean")
    node_label = NODE_MODE_DISPLAY.get(node_mode, node_mode)
    house_system = getattr(chart.config, "house_system", "W")
    text = (
        f"Ayanāṃśa: {ayanamsa_label} "
        f"({chart.ayanamsa_value:.4f}°) · {node_label} · "
        f"House system: {house_system}"
    )
    if varga_label is None:
        return (
            f'<rect class="header-bg" x="0" y="0" width="{width}" height="{height}" '
            f'fill="{LIGHT["header-bg"]}"/>'
            f'<text class="header" x="{width / 2:.1f}" y="{height / 2 + 5:.1f}" '
            f'text-anchor="middle" font-size="14" font-weight="600" fill="{LIGHT["ink"]}">'
            f"{_esc(text)}</text>"
        )
    band_h = 24
    return (
        f'<rect class="header-bg" x="0" y="0" width="{width}" height="{height}" '
        f'fill="{LIGHT["header-bg"]}"/>'
        f'<rect class="varga-band" x="0" y="0" width="{width}" height="{band_h}" '
        f'fill="{LIGHT["accent"]}"/>'
        f'<text class="varga-label" x="{width / 2:.1f}" y="{band_h / 2 + 5:.1f}" '
        f'text-anchor="middle" font-size="14" font-weight="700" fill="{LIGHT["surface"]}">'
        f"{_esc(varga_label)}</text>"
        f'<text class="header" x="{width / 2:.1f}" y="{band_h + (height - band_h) / 2 + 5:.1f}" '
        f'text-anchor="middle" font-size="12" font-weight="500" fill="{LIGHT["ink"]}">'
        f"{_esc(text)}</text>"
    )


def _dark_rules():
    d = DARK
    pairs = [
        (".bg", f"fill:{d['surface']}"),
        (".header-bg", f"fill:{d['header-bg']}"),
        (".header", f"fill:{d['ink']}"),
        (".north-bg", f"fill:{d['cell']};stroke:{d['line']}"),
        (".cell-rhombus,.cell-triangle,.cell-south", f"stroke:{d['line']}"),
        (".fill-cell", f"fill:{d['cell']}"),
        (".fill-lagna", f"fill:{d['cell-lagna']}"),
        (".sign-num,.asc-label", f"fill:{d['accent']}"),
        (".cell-line", f"fill:{d['ink-2']}"),
        (".lagna-diag", f"stroke:{d['accent']}"),
        (".title", f"fill:{d['ink']}"),
        (".varga-band", f"fill:{d['accent']}"),
        (".varga-label", f"fill:{d['surface']}"),
    ]
    return "".join(f"{sel}{{{decl}}}" for sel, decl in pairs)


def _scoped(rules, scope):
    out = []
    for rule in rules.split("}")[:-1]:
        sel, _, decl = rule.partition("{")
        selectors = ",".join(f"{scope} {s.strip()}" for s in sel.split(","))
        out.append(f"{selectors}{{{decl}}}")
    return "".join(out)


# Light mode rides entirely on presentation attributes above; this
# stylesheet carries only the dark-mode override -- see module docstring's
# "SVG constraints" (identical reasoning to the sibling project's render.py,
# no CSS var()). A renderer with no CSS support (cairosvg, many PDF pipelines)
# never matches these rules and falls through to the correct light-mode
# attributes.
_STYLE = (
    "@media (prefers-color-scheme: dark){"
    + _scoped(_dark_rules(), ':root:where(:not([data-theme="light"]))')
    + "}"
    + _scoped(_dark_rules(), ':root[data-theme="dark"]')
)


def to_svg(chart: Chart, style: str = "north", font_family: str = DEFAULT_FONT) -> str:
    """Return a standalone SVG document rendering `chart` in the given
    `style` ("north" or "south" -- East Indian is out of scope, see module
    docstring).
    """
    if style not in STYLES:
        raise ValueError(
            f"style must be one of {STYLES}, got {style!r} "
            "(East Indian is deliberately out of scope -- see render.py's module docstring)"
        )

    margin = 16
    header_h = 34
    if style == "north":
        diagram = 560
        width = diagram + margin * 2
        height = diagram + margin * 2 + header_h
        body = _north_diagram(chart.lagna.index, _graha_lines(chart), diagram, margin, margin + header_h)
    else:
        cell = 130
        diagram = cell * 4
        width = diagram + margin * 2
        height = diagram + margin * 2 + header_h
        body = _south_diagram(chart.lagna.index, _graha_lines(chart), cell, margin, margin + header_h)

    ayanamsa_label = AYANAMSA_DISPLAY.get(chart.ayanamsa_name, chart.ayanamsa_name.title())
    style_label = "North Indian" if style == "north" else "South Indian"
    aria = (
        f"{style_label} rāśi cakra, lagna in {chart.lagna.name}, "
        f"ayanāṃśa {ayanamsa_label}"
    )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" font-family={font_family!r} '
        f'aria-label="{_esc(aria)}">',
        f"<title>{_esc(aria)}</title>",
        f"<style>{_STYLE}</style>",
        f'<rect class="bg" x="0" y="0" width="{width}" height="{height}" fill="{LIGHT["surface"]}"/>',
        _header(chart, width, header_h),
        body,
        "</svg>",
    ]
    return "".join(parts)


def to_varga_svg(chart: Chart, divisor: int, style: str = "north", font_family: str = DEFAULT_FONT) -> str:
    """Render one divisional chart (varga) already computed on `chart`
    (`divisor` must be in `chart.config.vargas` at cast time -- see
    `chart.varga`) using this exact same North/South Indian geometry, fed
    `sodasavarga`'s division-sign placements instead of D1's own. See
    module docstring's "Divisional charts" section.

    Raises `ValueError` for:
    * an unknown `style` (same as `to_svg`);
    * a `divisor` not present on `chart.vargas` (it must be listed in
      `ChartConfig.vargas` before the chart is cast -- `chart.py` never
      computes a varga on demand);
    * D2 or D30 -- BPHS names a graha *lord* per division for these, not a
      rāśi (`sodasavarga.py`'s module docstring), so there is no sign to
      draw. This function refuses rather than rendering an empty diagram
      or inventing a lord-to-sign mapping -- present these two as a lord
      table instead (the caller's job).
    """
    if style not in STYLES:
        raise ValueError(
            f"style must be one of {STYLES}, got {style!r} "
            "(East Indian is deliberately out of scope -- see module docstring)"
        )
    try:
        varga = chart.varga(divisor)
    except StopIteration:
        raise ValueError(
            f"D{divisor} was not computed for this chart -- it must be listed in "
            "ChartConfig.vargas before the chart is cast (see config.py/chart.py); "
            "to_varga_svg never computes a varga on demand"
        ) from None
    if varga.lagna.sign_index is None:
        raise ValueError(
            f"D{divisor} has no rāśi to draw -- BPHS names a graha lord per division "
            "here, not a sign (see sodasavarga.py's module docstring), so this "
            "function refuses to invent one. Present D2/D30 as a lord table instead "
            "of calling to_varga_svg for them."
        )

    lagna_index = varga.lagna.sign_index
    by_rasi = _varga_graha_lines(chart, varga)
    varga_name = VARGA_NAMES.get(divisor, f"D{divisor}")
    varga_label = f"Divisional chart: D{divisor} — {varga_name}"

    margin = 16
    header_h = 58  # 24px varga banner + the usual 34px ayanamsa/node/house line
    if style == "north":
        diagram = 560
        width = diagram + margin * 2
        height = diagram + margin * 2 + header_h
        body = _north_diagram(lagna_index, by_rasi, diagram, margin, margin + header_h)
    else:
        cell = 130
        diagram = cell * 4
        width = diagram + margin * 2
        height = diagram + margin * 2 + header_h
        body = _south_diagram(lagna_index, by_rasi, cell, margin, margin + header_h)

    style_label = "North Indian" if style == "north" else "South Indian"
    aria = (
        f"{style_label} D{divisor} ({varga_name}) divisional chart, "
        f"lagna in {varga.lagna.sign_name}"
    )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" font-family={font_family!r} '
        f'aria-label="{_esc(aria)}">',
        f"<title>{_esc(aria)}</title>",
        f"<style>{_STYLE}</style>",
        f'<rect class="bg" x="0" y="0" width="{width}" height="{height}" fill="{LIGHT["surface"]}"/>',
        _header(chart, width, header_h, varga_label=varga_label),
        body,
        "</svg>",
    ]
    return "".join(parts)
