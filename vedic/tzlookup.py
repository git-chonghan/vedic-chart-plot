"""Coordinate -> IANA time zone name lookup, pure Python, fully offline.

A Vedic chart needs the historical UTC offset in force at the birth's own
date (`timeutil.py`), which needs an IANA zone name (`zoneinfo` + `tzdata`
resolve *that*). The user only supplies coordinates -- picked from a map --
so something has to bridge latitude/longitude to a zone name. This module is
that bridge, and it must run **offline, client-side, under Pyodide**: no
network call is acceptable at chart time in a project whose whole pitch is
that birth data never leaves the device (see CLAUDE.md, "Website").

That ruled out the obvious library, `timezonefinder`: since v6.1.0 it needs
`cffi`/`h3`/`numpy` C extensions, with ~55 MB wheels -- not installable
under Pyodide's micropip (pure-wheel only) and absurd for one lookup even
where it is installable.

## Provenance and licence

The data and algorithm here are ported from the npm package
`@photostructure/tz-lookup`, version 11.6.0 (fetched from
https://registry.npmjs.org/@photostructure/tz-lookup), **CC0-1.0**
licensed -- public-domain-equivalent, and so compatible with this project's
AGPL-3.0-or-later (see CLAUDE.md, "Licence"). That package is itself a
maintained fork of the abandoned `darkskyapp/tz-lookup-oss`; the underlying
simplified zone-boundary polygons come from Evan Siroky's
`timezone-boundary-builder`. Full provenance and licence text is repeated
next to the vendored data itself, in
`vedic/data/TZ_BOUNDARIES_NOTICE.txt`.

Nothing here shells out to Node, and no JavaScript is vendored: the encoding
scheme and the lookup algorithm were reverse-engineered from `tz-lookup`'s
minified `tz.js` and reimplemented line-for-line in pure Python below (see
`_decode_digit_pair` and `lookup`). The reimplementation was cross-checked
against the original JS, via Node, over 3000 random coordinates and a
~2.5-degree global raster (10512 points): zero mismatches.

## How the encoding works

The dataset (`vedic/data/tz_boundaries.json`) has two parts:

- `zones` -- a flat, alphabetically-sorted table of the 436 IANA zone names
  the dataset can return.
- `cells` -- one long string encoding a quadtree over the whole globe.
  Every 2-character chunk is one base-56 "digit pair", using the ASCII
  35 ('#') .. 90 ('Z') alphabet (56 printable characters), decoding to an
  integer in `[0, 3136)` (`56**2`). The top-level string region encodes a
  flat 48 (longitude) x 24 (latitude) grid; each subsequent quadtree level
  refines whichever cell the point fell in by halving it in both axes, 2
  characters per sub-cell, until the decoded value lands in the top
  `zones`-sized slice of the code space, `[3136 - len(zones), 3136)`, at
  which point it is a leaf: `zones[code + len(zones) - 3136]`. A decoded
  value below that slice is instead a relative pointer to the next node's
  position within `cells`, and the walk continues.

## Accuracy -- read before trusting a result

These are **simplified** boundaries, traded for the ~70 KB/near-instant
lookup this module offers. Per the upstream README's own measurements
against the accurate (but 900 KB, non-pure-Python) `geo-tz` library:
roughly 30% of random global points disagree, dropping to ~10% for
points in inhabited areas, ~5% once zones sharing the same standard-time
offset (e.g. `Europe/Vienna` vs `Europe/Berlin`) are treated as equivalent.
**Disagreements cluster near timezone borders, especially far from
population centres; a point in a city centre resolving to the wrong zone
would be a bug in this port, not expected behaviour.**

## What "unknown" means here

`lookup()` returns `None`, never a guess, when the query lands on one of
this dataset's ocean/gap fallback cells -- any `Etc/GMT`, `Etc/GMT+-N` or
`Etc/UTC` leaf, plus the exact geographic north pole (which the original
algorithm special-cases to the same `Etc/GMT` fallback). Those cells carry
no historical DST rule and are not a resolved political zone -- returning
them as if they were an ordinary answer would let a caller silently cast a
chart against a fabricated timezone. Callers should treat `None` as "fall
back to a manual zone picker", exactly as CLAUDE.md's `timeutil.py` section
already treats a fixed `utc_offset_hours` as the deliberate escape hatch
from `tz_name` resolution.
"""

from __future__ import annotations

import functools
import importlib.resources
import json
import math

__all__ = ["lookup", "available_zones"]

_ALPHABET_BASE = ord("#")
"""First character of the 56-character digit alphabet (ASCII 35)."""

_ALPHABET_SIZE = 56
"""ASCII 35 ('#') through 90 ('Z') inclusive -- 56 printable characters."""

_CODE_SPACE = _ALPHABET_SIZE * _ALPHABET_SIZE
"""3136 -- every 2-character chunk of `cells` decodes to one integer in
`[0, _CODE_SPACE)`; values in the top `len(zones)`-sized slice are leaves,
everything below is a pointer to another node. See the module docstring."""

_DIGIT_PAIR_OFFSET = _ALPHABET_BASE * (_ALPHABET_SIZE + 1)
"""`56*ord(a) + ord(b) - _DIGIT_PAIR_OFFSET` recovers the encoded integer
from two alphabet characters at `ord('#') == _ALPHABET_BASE == 35`."""

_TOP_LEVEL_COLUMNS = 48
_TOP_LEVEL_ROWS = 24
_TOP_LEVEL_CELLS = _TOP_LEVEL_COLUMNS * _TOP_LEVEL_ROWS * 2
"""2304 -- `cells[:_TOP_LEVEL_CELLS]` is the flat top-level 48x24 grid (two
characters per cell); every deeper quadtree node lives after this prefix."""

_NODE_STRIDE = 8
"""Each deeper quadtree node is 4 sub-cells x 2 characters each."""

_OCEAN_FALLBACK_PREFIX = "Etc/GMT"
_OCEAN_FALLBACK_EXACT = "Etc/UTC"


@functools.cache
def _dataset() -> tuple[tuple[str, ...], str]:
    """Load and cache the vendored boundary dataset (see module docstring).

    Returns `(zones, cells)`. Cached at module scope: the dataset is
    immutable and reloading a ~70 KB JSON file per lookup would be wasteful
    for a module whose whole point is feeling instant in a browser.
    """
    raw = (
        importlib.resources.files(__package__)
        .joinpath("data", "tz_boundaries.json")
        .read_text(encoding="ascii")
    )
    payload = json.loads(raw)
    return tuple(payload["zones"]), payload["cells"]


def available_zones() -> tuple[str, ...]:
    """Every IANA zone name `lookup()` can return from the vendored dataset.

    For callers building a manual zone-picker fallback (for when `lookup()`
    returns `None`), and for the test that checks every name here still
    constructs a `zoneinfo.ZoneInfo` -- see `tests/test_tzlookup.py`.
    """
    zones, _cells = _dataset()
    return zones


def _decode_digit_pair(cells: str, index: int) -> int:
    """The base-56 integer encoded by `cells[index]` and `cells[index + 1]`."""
    return 56 * ord(cells[index]) + ord(cells[index + 1]) - _DIGIT_PAIR_OFFSET


def _is_ocean_fallback(zone: str) -> bool:
    """True for the dataset's ocean/gap leaves -- see "What unknown means"."""
    return zone == _OCEAN_FALLBACK_EXACT or zone.startswith(_OCEAN_FALLBACK_PREFIX)


def lookup(latitude: float, longitude: float) -> str | None:
    """Coordinates -> IANA zone name, or `None` if genuinely unknown.

    `latitude`/`longitude` are degrees, north/east positive -- the same
    convention `BirthInput` and `ChartMoment` use elsewhere in this package
    (see `types.py`). Raises `ValueError` if either is out of its valid
    range (`-90..90` / `-180..180`); this also catches the classic swapped
    lat/long bug whenever the swap pushes a value out of range for its
    *position* -- e.g. passing a longitude like `-73.9` as latitude is fine
    (in range), but passing a latitude like `51.5` as longitude only fails
    if it happens to exceed the longitude's own bound, so a swap between two
    values that both happen to lie within +-90 degrees is **not**
    detectable from range alone. Callers with an independent way to know
    which axis is which (e.g. a map widget) should not rely on this check
    in place of getting the argument order right.

    Returns `None`, never a guess, for points this dataset resolves only to
    an ocean/gap fallback cell -- see "What unknown means" in the module
    docstring. Otherwise returns a name `zoneinfo.ZoneInfo` accepts (see
    `tests/test_tzlookup.py`), suitable for `BirthInput.tz_name`.

    Read the module docstring's "Accuracy" section before trusting a result
    near a timezone border: these are simplified boundaries, not the real
    ones.
    """
    latitude = float(latitude)
    longitude = float(longitude)
    if not (-90.0 <= latitude <= 90.0):
        raise ValueError(
            f"latitude={latitude!r} is out of range [-90, 90] -- if this "
            "looks like a longitude value, latitude and longitude may have "
            "been passed in the wrong order"
        )
    if not (-180.0 <= longitude <= 180.0):
        raise ValueError(f"longitude={longitude!r} is out of range [-180, 180]")

    if latitude >= 90.0:
        return None  # exact north pole -- upstream's own special case, an
        # ocean-fallback zone under a different name; see _is_ocean_fallback.

    zones, cells = _dataset()
    zone_count = len(zones)

    # Position within the top-level 48 (longitude) x 24 (latitude) grid.
    # The literal divisors below (not plain 360.0/180.0) are inherited
    # verbatim from the upstream encoder -- the dataset's cell boundaries
    # were computed against these exact values, so reproducing them exactly
    # (not simplifying to 360.0/180.0) matters for cells on a boundary.
    lon_frac = _TOP_LEVEL_COLUMNS * (180.0 + longitude) / 360.00000000000006
    lat_frac = _TOP_LEVEL_ROWS * (90.0 - latitude) / 180.00000000000003
    col = int(lon_frac)
    row = int(lat_frac)

    index = _TOP_LEVEL_COLUMNS * 2 * row + 2 * col
    code = _decode_digit_pair(cells, index)

    node = -1
    while code + zone_count < _CODE_SPACE:
        node = node + code + 1
        # JS `%` (used by the original encoder) takes the sign of the
        # dividend, like `math.fmod` -- not Python `%`, which takes the
        # sign of the divisor. Both operands here are meant to stay
        # non-negative, but using `fmod` matches the reference algorithm
        # exactly rather than relying on that always holding under
        # floating-point rounding.
        lat_frac = math.fmod(2.0 * (lat_frac - row), 2.0)
        row = int(lat_frac)
        lon_frac = math.fmod(2.0 * (lon_frac - col), 2.0)
        col = int(lon_frac)
        index = _NODE_STRIDE * node + 4 * row + 2 * col + _TOP_LEVEL_CELLS
        code = _decode_digit_pair(cells, index)

    zone = zones[code + zone_count - _CODE_SPACE]
    if _is_ocean_fallback(zone):
        return None
    return zone
