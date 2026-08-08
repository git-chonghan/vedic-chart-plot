"""Steps ②③④: Swiss Ephemeris positions, ayanāṃśa, lagna.

**This is the only module in this package permitted to `import swisseph`.**
Everything it returns to callers is a plain float (a longitude, a speed, a
Julian day already consumed) -- no Julian days leak back out, no timezones, no
latitude/longitude past this point except as already-consumed inputs, and no
`swisseph` flag constants. That boundary is what lets the rule layer
(`rasi.py`, `bhava.py`, `naksatra.py`) be tested against fixed longitudes with
no ephemeris at all, and what will let a later `parity_check.py` tell a rule
bug from an astronomy bug. `tests/test_ephemeris_boundary.py` greps the
package to enforce this mechanically.

**The `rflags` guard is the highest-value guard in this codebase.** With no
`.se1` data files present, `swe.calc_ut(..., FLG_SWIEPH)` **silently falls
back to the Moshier ephemeris** -- it does not raise, and pyswisseph does not
surface swisseph's internal `serr` string on that path. The only observable
signal is that the `SEFLG_SWIEPH` bit is cleared and `SEFLG_MOSEPH` is set in
the second return value of `calc_ut`. Measured cost of not noticing, over
1900-2100: up to 2.00 arcsec on the Moon and 41.14 arcsec on the true node.
Every `calc_ut` call in this module is followed by `_assert_rflags`.

`swe.houses_ex` (used for the lagna and house cusps) does not return
`rflags` at all -- pyswisseph's binding gives no signal to check there. This
is not the gap it looks like: the ascendant/cusp computation is a geometric
function of sidereal time and the Earth's obliquity, not a lookup into the
file-based planetary ephemeris, so the SWIEPH-vs-Moshier fallback this guard
exists to catch does not apply to it (verified empirically: `houses_ex`'s
ascendant is bit-identical with and without `.se1` files present, while
`calc_ut` for a real body is not). The guard's scope is exactly the bodies
CLAUDE.md's measured cost table names: the Moon and the (true) node, both
`calc_ut` targets.
"""

import swisseph as swe

from .config import ChartConfig
from .types import ChartMoment, Graha, GrahaLongitude

__all__ = ["ChartAstronomy", "EphemerisError", "compute"]


class EphemerisError(RuntimeError):
    """Swiss Ephemeris did not compute what was asked for.

    Most commonly: the `.se1` data files are missing, or `ephe_path` points at
    the wrong directory, so `swe.calc_ut` silently substituted the Moshier
    analytic ephemeris for the requested file-based Swiss Ephemeris one (see
    CLAUDE.md's "Rules that are not negotiable" #1).

    Fix: point `ephe_path` (the `compute()`/`chart.cast()` argument) or the
    `SE_EPHE_PATH` environment variable at a directory containing
    `sepl_*.se1` / `semo_*.se1` (available from
    https://www.astro.com/ftp/swisseph/ephe/), or set
    `ChartConfig.ephemeris_mode = "moseph"` if degraded precision is expected
    and acceptable.
    """


class ChartAstronomy:
    """Raw astronomical output of steps ②③④, before any jyotiṣa rule is applied.

    Deliberately not a frozen dataclass in `types.py`: this type is internal
    plumbing between `ephemeris.py` and `chart.py` and is not part of the
    package's public data contract (`Chart` is). `cusps` is exposed only
    because `bhava.py` needs it and must not import `swisseph` itself.
    """

    __slots__ = ("ayanamsa_value", "lagna_longitude", "cusps", "grahas")

    def __init__(self, ayanamsa_value, lagna_longitude, cusps, grahas):
        self.ayanamsa_value = ayanamsa_value
        self.lagna_longitude = lagna_longitude
        self.cusps = cusps
        self.grahas = grahas


# Step ②: verified against upstream swephexp.h (chart-calculation-pipeline.md).
_GRAHA_TO_SWE = {
    Graha.SURYA: swe.SUN,
    Graha.CANDRA: swe.MOON,
    Graha.MANGALA: swe.MARS,
    Graha.BUDHA: swe.MERCURY,
    Graha.GURU: swe.JUPITER,
    Graha.SUKRA: swe.VENUS,
    Graha.SHANI: swe.SATURN,
}

_AYANAMSA_TO_SWE = {
    "lahiri": swe.SIDM_LAHIRI,
    "raman": swe.SIDM_RAMAN,
    "krishnamurti": swe.SIDM_KRISHNAMURTI,
    "true_citra": swe.SIDM_TRUE_CITRA,
    "lahiri_icrc": swe.SIDM_LAHIRI_ICRC,
}

_NODE_TO_SWE = {
    "mean": swe.MEAN_NODE,
    "true": swe.TRUE_NODE,
}

_EPHEMERIS_MODE_TO_SWE = {
    "swieph": swe.FLG_SWIEPH,
    "moseph": swe.FLG_MOSEPH,
}


def compute(
    moment: ChartMoment, config: ChartConfig, ephe_path: str | None = None
) -> ChartAstronomy:
    """Steps ②③④: graha longitudes/speeds, ayanāṃśa, lagna and house cusps.

    `ephe_path`, if given, is passed to `swe.set_ephe_path` before computing.
    It is deliberately not a `ChartConfig` field: per config.py's rule of
    thumb ("if a divergence is documented in a source, it belongs here as a
    flag"), a data-file search path is not a jyotiṣa open question, so it
    does not belong in `ChartConfig` at all.
    """
    config.validate()

    if ephe_path is not None:
        swe.set_ephe_path(ephe_path)

    swe.set_sid_mode(_AYANAMSA_TO_SWE[config.ayanamsa], 0, 0)

    ephemeris_flag = _EPHEMERIS_MODE_TO_SWE[config.ephemeris_mode]
    # SEFLG_SPEED matters because retrogression is read from the sign of the
    # longitude speed (pipeline ②); SEFLG_SIDEREAL applies the ayanāṃśa set
    # above to every body computed below.
    graha_flags = swe.FLG_SPEED | swe.FLG_SIDEREAL | ephemeris_flag

    grahas = []
    for graha in (
        Graha.SURYA,
        Graha.CANDRA,
        Graha.MANGALA,
        Graha.BUDHA,
        Graha.GURU,
        Graha.SUKRA,
        Graha.SHANI,
    ):
        xx, rflags = swe.calc_ut(moment.jd_ut, _GRAHA_TO_SWE[graha], graha_flags)
        _assert_rflags(rflags, ephemeris_flag, f"calc_ut({graha.name})")
        grahas.append(GrahaLongitude(graha, xx[0] % 360.0, xx[3]))

    # Rahu/Ketu: BJ ch. 2 names them but gives no signification, colour or
    # gender -- the classical text does not settle mean-vs-true, so it is a
    # ChartConfig flag (see config.py). Ketu is always Rahu + 180 degrees --
    # not a separate ephemeris body; there is no SE_* constant for it.
    node_body = _NODE_TO_SWE[config.node_mode]
    xx, rflags = swe.calc_ut(moment.jd_ut, node_body, graha_flags)
    _assert_rflags(rflags, ephemeris_flag, f"calc_ut(node/{config.node_mode})")
    rahu_longitude = xx[0] % 360.0
    node_speed = xx[3]
    grahas.append(GrahaLongitude(Graha.RAHU, rahu_longitude, node_speed))
    grahas.append(
        GrahaLongitude(Graha.KETU, (rahu_longitude + 180.0) % 360.0, node_speed)
    )

    # Step ③, printed value: swe_get_ayanamsa_ex_ut, not a static lookup
    # table, so it reflects nutation etc. at this exact moment.
    ayan_rflags, ayanamsa_value = swe.get_ayanamsa_ex_ut(moment.jd_ut, ephemeris_flag)
    _assert_rflags(ayan_rflags, ephemeris_flag, "get_ayanamsa_ex_ut")

    # Step ④: lagna is ascmc[0] (index 0); MC is index 1 (unused here).
    # House-cusp scheme is ChartConfig.house_system (see its docstring for
    # the W-vs-N distinction); the cusps are handed to bhava.py unchanged so
    # that module can be scheme-agnostic.
    hsys = config.house_system.encode("ascii")
    cusps, ascmc = swe.houses_ex(
        moment.jd_ut,
        moment.latitude,
        moment.longitude,
        hsys=hsys,
        flags=swe.FLG_SIDEREAL,
    )

    return ChartAstronomy(
        ayanamsa_value=ayanamsa_value,
        lagna_longitude=ascmc[0] % 360.0,
        cusps=tuple(c % 360.0 for c in cusps),
        grahas=tuple(grahas),
    )


def _assert_rflags(rflags: int, requested_ephemeris_flag: int, context: str) -> None:
    """Raise `EphemerisError` unless `rflags` confirms the requested engine ran.

    See the module docstring and CLAUDE.md rule 1 for why this exists and what
    it costs to skip.
    """
    if requested_ephemeris_flag == swe.FLG_SWIEPH:
        if not (rflags & swe.FLG_SWIEPH):
            got = "Moshier (moseph)" if rflags & swe.FLG_MOSEPH else f"rflags={rflags:#x}"
            raise EphemerisError(
                f"{context}: requested Swiss Ephemeris (SEFLG_SWIEPH) but the "
                f"engine actually used was {got}. This happens silently when "
                "the .se1 data files are missing or swe.set_ephe_path() points "
                "at the wrong directory. Fix: point ephe_path at a directory "
                "containing sepl_*.se1 / semo_*.se1, or set "
                "ChartConfig.ephemeris_mode='moseph' if degraded precision "
                "(up to 2\" on the Moon, 41\" on the true node) is expected."
            )
    elif requested_ephemeris_flag == swe.FLG_MOSEPH:
        if not (rflags & swe.FLG_MOSEPH):
            raise EphemerisError(
                f"{context}: requested Moshier (SEFLG_MOSEPH) but rflags="
                f"{rflags:#x} does not confirm it -- Swiss Ephemeris used a "
                "different engine than configured."
            )
    else:  # pragma: no cover -- defensive; _EPHEMERIS_MODE_TO_SWE is exhaustive
        raise AssertionError(f"unhandled ephemeris flag {requested_ephemeris_flag!r}")
