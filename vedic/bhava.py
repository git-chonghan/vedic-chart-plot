"""Step ⑥: rāśi/lagna -> bhāva (house) -- a decision the texts do not make.

Per [[bhava]]: neither BJ ch. 20 (*bhāva*, results of a graha's direct
occupancy of each house) nor BPHS ch. 11 (titled *bhāva-viveka*,
"discrimination of the bhāvas", but delivering significations and lordship,
not a division method) specifies how to locate house cusps. A broader search
of the full BPHS text for *bhāva-madhya* and related terms (*bhāva-sandhi*,
*sphuṭa-bhāva*) returned no matches either -- see [[bhava]]'s "On
bhāva-madhya / house division". `ChartConfig.house_system` (default `"W"`,
whole sign) is therefore an engineering choice, made explicit rather than
silently assumed -- see config.py.

**How this module reads a house, once a scheme is chosen.** Given the 12
house-cusp longitudes `swe_houses_ex` returns for *any* scheme -- whole sign,
equal-from-Aries, Śrīpati, Placidus, whatever `ChartConfig.house_system`
names -- a "house" is just the arc from one cusp to the next in zodiacal
order. That arc-membership test is identical arithmetic regardless of which
scheme produced the cusps, so this module does not special-case `"W"` vs
`"N"` vs `"S"`/`"P"`: it is a single scheme-agnostic function, fed whatever
cusps `ephemeris.py` computed under the configured scheme. This is an
engineering choice about *how to read the result*, not a claim about which
house-division scheme is correct -- that choice remains entirely
`ChartConfig.house_system`'s.
"""

__all__ = ["bhava_index"]


def bhava_index(longitude: float, cusps: tuple[float, ...]) -> int:
    """Which of 12 houses (1-12) `longitude` falls in, given `cusps[0..11]`.

    `cusps` are house-cusp sidereal longitudes in house order (`cusps[0]` is
    the 1st-house cusp, i.e. the lagna under most schemes), as returned by
    `ephemeris.py`. Works for any `ChartConfig.house_system` without
    special-casing -- see module docstring.
    """
    if len(cusps) != 12:
        raise ValueError(f"expected 12 house cusps, got {len(cusps)}")

    lon = longitude % 360.0
    for house in range(12):
        start = cusps[house] % 360.0
        end = cusps[(house + 1) % 12] % 360.0
        span = (end - start) % 360.0
        if span == 0.0:
            span = 360.0
        offset = (lon - start) % 360.0
        if offset < span:
            return house + 1
    raise AssertionError(  # pragma: no cover -- the 12 arcs always tile 360 degrees
        f"longitude {longitude} did not fall in any of the 12 house arcs {cusps}"
    )
