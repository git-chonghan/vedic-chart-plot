"""Composition layer: `BirthInput` in, cast `Chart` out.

This module owns pipeline steps ①-⑧ (chart-calculation-pipeline.md) and
nothing else: it sequences `timeutil`, `ephemeris`, `rasi`, `bhava`,
`naksatra` and `dasa`, and holds no rules of its own. If you find yourself
writing a rule here, it belongs in a sibling module instead (per CLAUDE.md).
"""

from . import bhava, dasa, ephemeris, naksatra, rasi, timeutil
from .config import ChartConfig, DEFAULT_CONFIG
from .types import BirthInput, Chart, Graha, GrahaPlacement

__all__ = ["cast"]


def cast(
    birth: BirthInput,
    config: ChartConfig = DEFAULT_CONFIG,
    ephe_path: str | None = None,
) -> Chart:
    """Cast a *rāśi cakra* (D1 birth chart) from raw civil birth data.

    `ephe_path`, if given, tells Swiss Ephemeris where to find the `.se1`
    data files (see `ephemeris.compute`'s docstring); omit it to use
    swisseph's own default search path.
    """
    config.validate()

    # ① local civil time -> UT Julian Day
    moment = timeutil.resolve(birth)

    # ②③④ graha longitudes/speeds, ayanamsa, lagna + house cusps
    astro = ephemeris.compute(moment, config, ephe_path=ephe_path)

    # ⑤ lagna's own rasi
    lagna_rasi = rasi.rasi_of(astro.lagna_longitude)

    # ⑤⑥⑦ per-graha rasi, bhava, nakshatra+pada
    grahas = tuple(
        GrahaPlacement(
            graha=gl.graha,
            longitude=gl.longitude,
            speed_longitude=gl.speed_longitude,
            rasi=rasi.rasi_of(gl.longitude),
            bhava=bhava.bhava_index(gl.longitude, astro.cusps),
            naksatra=naksatra.naksatra_of(gl.longitude),
        )
        for gl in astro.grahas
    )

    # ⑧ Vimsottari daśā, anchored to the Moon's longitude and the birth epoch.
    moon_longitude = next(gl.longitude for gl in astro.grahas if gl.graha is Graha.CANDRA)
    vimsottari = dasa.compute(moon_longitude, moment.jd_ut, config)

    return Chart(
        moment=moment,
        config=config,
        ayanamsa_name=config.ayanamsa,
        ayanamsa_value=astro.ayanamsa_value,
        lagna_longitude=astro.lagna_longitude,
        lagna=lagna_rasi,
        grahas=grahas,
        dasa=vimsottari,
    )
