"""Composition layer: `BirthInput` in, cast `Chart` out.

This module owns pipeline steps ①-⑧ (chart-calculation-pipeline.md) and
nothing else: it sequences `timeutil`, `ephemeris`, `rasi`, `bhava`,
`naksatra` and `dasa`, and holds no rules of its own. If you find yourself
writing a rule here, it belongs in a sibling module instead (per CLAUDE.md).
"""

from . import bhava, dasa, dignity, drsti, ephemeris, naksatra, rasi, sodasavarga, timeutil
from .config import ChartConfig, DEFAULT_CONFIG
from .types import (
    BirthInput,
    Chart,
    Graha,
    GrahaDrstiCast,
    GrahaPlacement,
    GrahaVargaPlacement,
    RasiDrstiCast,
    VargaChart,
)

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

    # Dignity (ucca/nica/mulatrikona/svaksetra) -- config.mulatrikona_source
    # selects the BJ 1.14 vs BPHS 3.51-54 mulatrikona reading; see dignity.py
    # and ChartConfig.mulatrikona_source's docstring for the divergence this
    # exposes rather than resolves silently.
    dignities = tuple(
        dignity.dignity_state(
            gp.longitude, gp.graha, mulatrikona_source=config.mulatrikona_source
        )
        for gp in grahas
    )

    # Graha-drsti (BJ 2.13 / BPHS 26.03-04) -- cast from each graha's own
    # rasi. () for Rahu/Ketu (drsti.py invents no rule the sources do not
    # state); carried through unchanged, not papered over here.
    graha_drsti = tuple(
        GrahaDrstiCast(
            graha=gp.graha,
            source_rasi_index=gp.rasi.index,
            aspects=drsti.graha_drsti(gp.graha, gp.rasi.index),
        )
        for gp in grahas
    )

    # Rasi-drsti (BPHS ch. 8 only) -- a property of sign modality alone, kept
    # structurally separate from graha-drsti above (drsti.py's module
    # docstring; _domain.md's Parasari/Jaimini caution). Computed for all
    # twelve rasis regardless of occupancy.
    rasi_drsti = tuple(
        RasiDrstiCast(rasi_index=i, targets=drsti.rasi_drsti_targets(i)) for i in range(12)
    )

    # Vargas (divisional charts) -- only the divisors config.vargas requests
    # (already validated against sodasavarga.IMPLEMENTED_VARGAS/
    # UNATTESTED_VARGAS by ChartConfig.validate() above; D3/D27/D60 can never
    # reach here). D2/D30 placements carry a lord, not a sign -- see
    # sodasavarga.py's module docstring; not normalised here.
    varga_charts = tuple(
        VargaChart(
            divisor=divisor,
            lagna=sodasavarga.varga_of(astro.lagna_longitude, divisor),
            grahas=tuple(
                GrahaVargaPlacement(
                    graha=gp.graha, placement=sodasavarga.varga_of(gp.longitude, divisor)
                )
                for gp in grahas
            ),
        )
        for divisor in config.vargas
    )

    return Chart(
        moment=moment,
        config=config,
        ayanamsa_name=config.ayanamsa,
        ayanamsa_value=astro.ayanamsa_value,
        lagna_longitude=astro.lagna_longitude,
        lagna=lagna_rasi,
        grahas=grahas,
        dasa=vimsottari,
        dignity=dignities,
        graha_drsti=graha_drsti,
        rasi_drsti=rasi_drsti,
        vargas=varga_charts,
    )
