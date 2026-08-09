"""Data contract for the jyotiṣa chart-casting pipeline.

Every module in this package agrees on these types. The flow (per
chart-calculation-pipeline.md) is:

    BirthInput  --timeutil.resolve-->  ChartMoment  --chart.cast-->  Chart

`ChartMoment` is the only thing `ephemeris.py` -- and everything downstream of
it -- is allowed to see of the birth: a Universal Time Julian Day and a place.
Local civil time, time zones and calendars are fully discharged by
`timeutil.resolve` before a `ChartMoment` exists. This is the ephemeris
boundary described in the project `CLAUDE.md`: no module past `ephemeris.py`
ever sees a Julian day, a timezone, or a `swisseph` flag again -- only sidereal
longitudes and speeds.

Sanskrit technical terms are kept in IAST, per the wiki's naming convention
(`_domain.md`); English gloss given once, in parentheses, on first use.
"""

import dataclasses
import datetime
import enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Forward-reference-only imports: `dignity.py`, `drsti.py` and
    # `sodasavarga.py` all import `Graha` from *this* module, so an
    # unconditional top-level import here would be circular. `Chart.config`
    # solves the identical problem below (config.py <-> types.py) by typing
    # the field as `"object"`; the fields added here instead use quoted
    # forward references to the real types, resolved only for static
    # type-checkers, never evaluated at runtime (dataclasses do not evaluate
    # string annotations).
    from .dignity import DignityState
    from .drsti import GrahaDrstiAspect
    from .sodasavarga import VargaPlacement

__all__ = [
    "Graha",
    "GRAHA_ORDER",
    "BirthInput",
    "ChartMoment",
    "GrahaLongitude",
    "RasiPlacement",
    "NaksatraPlacement",
    "GrahaPlacement",
    "DasaPeriod",
    "VimsottariDasa",
    "GrahaDrstiCast",
    "RasiDrstiCast",
    "GrahaVargaPlacement",
    "VargaChart",
    "Chart",
]


class Graha(enum.Enum):
    """The nine *graha* (ग्रह, "seizer" -- planet/planetary point) of jyotiṣa.

    BJ ch. 2 (*graha-bheda*) treats Sūrya through Śani plus Rāhu/Ketu as one
    set of nine (see [[graha]]). The enum value is the three-letter
    abbreviation code -- the *only* naming layer CLAUDE.md permits for output
    (rule 4): mixing an English-name table with a Sanskrit-epithet one
    produces a real collision, since the Sun's common name *Ravi* would
    abbreviate to "Ra", identical to Rāhu's standard code. These codes must
    stay stable; they are identifiers, not display strings to be improved.
    """

    SURYA = "Sun"
    CANDRA = "Moo"
    MANGALA = "Mar"
    BUDHA = "Mer"
    GURU = "Jup"
    SUKRA = "Ven"
    SHANI = "Sat"
    RAHU = "Rah"
    KETU = "Ket"


# Canonical display/iteration order: the seven classical grahas Sun->Saturn
# (BJ 2.01's own sequence), then the two nodes (BJ 2.03), Rahu before Ketu.
GRAHA_ORDER = (
    Graha.SURYA,
    Graha.CANDRA,
    Graha.MANGALA,
    Graha.BUDHA,
    Graha.GURU,
    Graha.SUKRA,
    Graha.SHANI,
    Graha.RAHU,
    Graha.KETU,
)


@dataclasses.dataclass(frozen=True)
class BirthInput:
    """Raw civil birth data, exactly as a user would type it into a form.

    Exactly one of `tz_name` / `utc_offset_hours` must be given -- see
    `timeutil.resolve`. `tz_name` (an IANA zone) is the one that should
    normally be used: it lets the historical offset *at that date* be
    resolved, which is the whole point of `timeutil.py` (see its module
    docstring). `utc_offset_hours` exists only for testing / for callers who
    have already done that resolution themselves and must not be reached for
    casually -- see CLAUDE.md's warning that a modern offset applied to a
    historical birth is "the single most common source of a wholly wrong
    chart."
    """

    moment: datetime.datetime
    """Naive local wall-clock time (no `tzinfo`) at the birth place."""
    tz_name: str | None = None
    """IANA zone name, e.g. `"Asia/Kolkata"`. Preferred over `utc_offset_hours`."""
    utc_offset_hours: float | None = None
    """Explicit UTC offset override, hours east-positive. Testing/back-compat only."""
    latitude: float = 0.0
    """Degrees, north positive."""
    longitude: float = 0.0
    """Degrees, east positive."""


@dataclasses.dataclass(frozen=True)
class ChartMoment:
    """Birth reduced to the numbers step ② onward needs: a UT Julian Day and a place.

    This is the *only* time/place representation `ephemeris.py` accepts. Once
    a `ChartMoment` exists, the local time and time zone that produced it are
    gone for good -- which is deliberate: it is what lets the rule layer
    (`rasi.py`, `bhava.py`, `naksatra.py`) be tested against fixed longitudes
    with no ephemeris at all.
    """

    jd_ut: float
    """Julian Day Number, Universal Time (the convention `swe_julday` uses)."""
    latitude: float
    """Degrees, north positive."""
    longitude: float
    """Degrees, east positive."""


@dataclasses.dataclass(frozen=True)
class GrahaLongitude:
    """One graha's raw ephemeris output: sidereal longitude and speed.

    This is the boundary type `ephemeris.py` hands to everything downstream --
    a longitude and a speed, nothing else. No Julian days, no swisseph flags,
    no `rflags`: those were all resolved (or asserted) inside `ephemeris.py`.
    """

    graha: Graha
    longitude: float
    """Sidereal ecliptic longitude, degrees, 0-360, ayanāṃśa already applied."""
    speed_longitude: float
    """Degrees/day of longitude motion. Sign gives retrogression (pipeline ②):
    negative means retrograde, per `SEFLG_SPEED`'s documented convention."""

    @property
    def is_retrograde(self) -> bool:
        return self.speed_longitude < 0.0


@dataclasses.dataclass(frozen=True)
class RasiPlacement:
    """A longitude resolved into a *rāśi* (sign) -- step ⑤. See `rasi.py`."""

    index: int
    """0 = Meṣa (Aries) .. 11 = Mīna (Pisces), per BJ 1.04's own order."""
    name: str
    """IAST sign name, e.g. `"Meṣa"`."""
    degrees_in_sign: float
    """0-30, the longitude's offset from the start of its rāśi."""


@dataclasses.dataclass(frozen=True)
class NaksatraPlacement:
    """A longitude resolved into a *nakṣatra* and *pāda* -- step ⑦. See `naksatra.py`."""

    index: int
    """0 = Aśvinī .. 26 = Revatī, BJ ch. 16's own walking order."""
    name: str
    """IAST nakṣatra name, e.g. `"Aśvinī"`."""
    pada: int
    """1-4, the quarter-nakṣatra (3°20') the longitude falls in."""


@dataclasses.dataclass(frozen=True)
class GrahaPlacement:
    """One graha, fully placed: raw ephemeris output plus every rule-layer
    reading composed by `chart.py`. `chart.py` holds no rules itself -- every
    field past `speed_longitude` here was computed by a sibling rule module.
    """

    graha: Graha
    longitude: float
    speed_longitude: float
    rasi: RasiPlacement
    bhava: int
    """1-12, lagna-relative house (step ⑥). Scheme is `ChartConfig.house_system`."""
    naksatra: NaksatraPlacement

    @property
    def is_retrograde(self) -> bool:
        return self.speed_longitude < 0.0


@dataclasses.dataclass(frozen=True)
class DasaPeriod:
    """One daśā period -- a mahādaśā, or (nested) one of its antardaśās.

    Step ⑧ (`dasa.py`). `start_jd`/`end_jd` are UT Julian Day numbers, the
    same convention `ChartMoment.jd_ut` uses -- not a naive calendar date,
    since nothing past the ephemeris boundary carries a timezone to attach
    one to. Convert for display in a later phase (`markdown.py`/`prompt.py`).
    """

    graha: Graha
    start_jd: float
    end_jd: float
    years: float
    """This period's actual length in daśā-years (`ChartConfig.dasa_year_length`
    sets the day-count of one such year). May be shorter than the graha's
    nominal Vimśottarī period -- e.g. the birth mahādaśā (already partly
    elapsed before birth, BPHS 46.16) or the final period of a fixed-span
    listing, both of which are legitimately truncated."""
    antardasas: tuple["DasaPeriod", ...] = ()
    """Sub-periods, populated on mahādaśās only; empty on an antardaśā
    itself -- this phase nests one level deep (see `dasa.py`)."""


@dataclasses.dataclass(frozen=True)
class VimsottariDasa:
    """A full Vimśottarī reading anchored to one chart's Moon nakṣatra --
    step ⑧. See `dasa.py` for the BPHS 46.12-16 rules this implements."""

    starting_lord: Graha
    """The mahādaśā lord running at birth (BPHS 46.12-13)."""
    balance_years: float
    """Years of the starting mahādaśā still to run at birth (BPHS 46.16)."""
    mahadasas: tuple[DasaPeriod, ...]
    """The mahādaśā sequence from birth, in `dasa.VIMSOTTARI_LORD_ORDER`,
    spanning one full 120-year cycle (BPHS 46.14) -- see `dasa.py`."""


@dataclasses.dataclass(frozen=True)
class GrahaDrstiCast:
    """One graha's outgoing *graha-dṛṣṭi* (planet-based aspect, BJ 2.13 /
    BPHS 26.03-04), cast from wherever `graha` actually sits in this chart.

    `chart.py` composes this by pairing each graha's own rāśi with
    `drsti.graha_drsti` -- the rule itself lives entirely in `drsti.py`; this
    type only carries the graha identity `GrahaDrstiAspect` itself does not
    (it never names *which* graha cast it, by design -- see that
    dataclass's docstring).

    `aspects` is `()` for Rāhu/Ketu -- `drsti.graha_drsti` returns no
    aspects for the nodes because neither BJ 2.13 nor BPHS 26.03-04 names
    them in a dṛṣṭi verse; this is carried through unchanged, not papered
    over with an inferred rule.
    """

    graha: Graha
    source_rasi_index: int
    """0=Meṣa..11=Mīna, the rāśi `graha` occupies in this chart."""
    aspects: "tuple[GrahaDrstiAspect, ...]"


@dataclasses.dataclass(frozen=True)
class RasiDrstiCast:
    """One rāśi's outgoing *rāśi-dṛṣṭi* (sign-based aspect, BPHS ch. 8 only)
    targets, per `drsti.rasi_drsti_targets`. **Structurally separate from**
    `GrahaDrstiCast` above -- rāśi-dṛṣṭi is a property of sign modality
    alone and never takes a graha argument (see `drsti.py`'s module
    docstring on why the two systems must not be merged into one
    aspected/not-aspected verdict, and `_domain.md`'s Parāśarī/Jaimini
    caution -- rāśi-dṛṣṭi carries a Jaimini affinity, graha-dṛṣṭi does not).

    Mutual by construction (BPHS 8.02b): if rāśi B is in rāśi A's `targets`,
    rāśi A is also in rāśi B's `targets` (`drsti.rasi_drsti_mutual` asserts
    this on every call).
    """

    rasi_index: int
    """0=Meṣa..11=Mīna."""
    targets: "frozenset[int]"
    """Rāśi indices this rāśi sees (and is seen by)."""


@dataclasses.dataclass(frozen=True)
class GrahaVargaPlacement:
    """One graha's placement in one divisional chart (varga), pairing the
    graha identity with `sodasavarga.varga_of`'s result. See `VargaChart`
    and `sodasavarga.VargaPlacement`'s own docstring for the D2/D30
    lord-not-sign distinction this carries through untouched."""

    graha: Graha
    placement: "VargaPlacement"


@dataclasses.dataclass(frozen=True)
class VargaChart:
    """One divisional chart (varga) worth of placements -- lagna plus all
    nine grahas -- at one BPHS 6.03-04 divisor, computed by `chart.py`
    composing `sodasavarga.varga_of` over every relevant longitude. Which
    divisors are present on a given `Chart` is set by
    `ChartConfig.vargas` (validated against
    `sodasavarga.IMPLEMENTED_VARGAS`/`UNATTESTED_VARGAS` in
    `ChartConfig.validate()` -- D3/D27/D60 can never reach here).

    For D2 (horā) and D30 (triṃśāṃśa), every placement here (lagna and each
    graha) has `sign_index`/`sign_name` `None` and `lord` set instead -- see
    `sodasavarga`'s module docstring. This type does not normalise that
    away; a caller must handle both shapes.
    """

    divisor: int
    lagna: "VargaPlacement"
    grahas: "tuple[GrahaVargaPlacement, ...]"
    """The nine grahas, in `GRAHA_ORDER`."""


@dataclasses.dataclass(frozen=True)
class Chart:
    """A fully cast *rāśi cakra* (D1 birth chart).

    Reproducibility (CLAUDE.md rule 2/3): `ayanamsa_name`/`ayanamsa_value` and
    `config` must always be carried alongside the numbers -- a chart that does
    not state its ayanāṃśa is not a chart, it is an unlabelled set of numbers.
    """

    moment: ChartMoment
    config: "object"
    """The `ChartConfig` this chart was cast under (typed loosely here to
    avoid a config.py <-> types.py import cycle; see config.py)."""
    ayanamsa_name: str
    ayanamsa_value: float
    """The ayanāṃśa actually used, in degrees, at this moment -- from
    `swe_get_ayanamsa_ex_ut`, not looked up from a table."""
    lagna_longitude: float
    lagna: RasiPlacement
    grahas: tuple[GrahaPlacement, ...]
    """The nine grahas, in `GRAHA_ORDER`."""
    dasa: VimsottariDasa
    """Step ⑧'s daśā reading, under `config.dasa_system` (currently always
    Vimśottarī -- see `config.py`'s `dasa_system` field)."""
    dignity: "tuple[DignityState, ...]" = ()
    """Each graha's strongest-applicable dignity grade (*ucca*/mūlatrikoṇa/
    svakṣetra/*nīca*/neutral), one per graha in `GRAHA_ORDER`, computed by
    `dignity.dignity_state` under `config.mulatrikona_source`. See
    `dignity.py`'s module docstring -- Rāhu/Ketu never reach `SVAKSETRA`
    here even though BPHS records an own-house sign for them (see
    `dignity.node_own_signs`), because that fact is separately and more
    weakly sourced than the classical seven's BJ 1.06 lordship."""
    graha_drsti: "tuple[GrahaDrstiCast, ...]" = ()
    """*Graha-dṛṣṭi* (planet-based aspect, BJ 2.13 / BPHS 26.03-04), one
    `GrahaDrstiCast` per graha in `GRAHA_ORDER`, cast from wherever that
    graha sits in this chart. Kept structurally separate from `rasi_drsti`
    below -- see `drsti.py`'s module docstring for why the two systems must
    never be merged into one aspected/not-aspected verdict."""
    rasi_drsti: "tuple[RasiDrstiCast, ...]" = ()
    """*Rāśi-dṛṣṭi* (sign-based aspect, BPHS ch. 8 only -- a Jaimini-affiliated
    doctrine absent from BJ), one `RasiDrstiCast` per rāśi, indices 0-11
    (Meṣa..Mīna). Property of sign modality alone; never keyed by graha. See
    `graha_drsti` above and `drsti.py`'s module docstring."""
    vargas: "tuple[VargaChart, ...]" = ()
    """Divisional-chart (*ṣoḍaśavarga*) placements, one `VargaChart` per
    divisor named in `config.vargas`, in that order. Empty if `config.vargas`
    is empty. See `VargaChart`'s docstring for the D2/D30 lord-not-sign
    shape it may contain."""

    # The four fields above default to empty for the same reason
    # `LunarBirth.lunar_year` is optional in the sibling engine: they are
    # *derived views* that `chart.cast` always populates, but a `Chart` built
    # directly -- as the renderer's tests do, deliberately, to stay on the
    # far side of the ephemeris boundary -- has no ephemeris to derive them
    # from. Empty therefore means "not derived", never "derived and found
    # nothing": `cast` fills all four unconditionally, and `config.vargas`
    # is what makes `vargas` legitimately empty. Do not read emptiness here
    # as an astrological statement.

    def graha(self, name: Graha) -> GrahaPlacement:
        """The named graha's placement."""
        return next(gp for gp in self.grahas if gp.graha is name)

    @property
    def moon(self) -> GrahaPlacement:
        """Candra's placement -- convenience accessor; the Moon's nakṣatra and
        pāda anchor the Vimśottarī daśā (step ⑧, a later phase)."""
        return self.graha(Graha.CANDRA)

    def dignity_of(self, name: Graha) -> "DignityState":
        """The named graha's `DignityState`."""
        return next(d for d in self.dignity if d.graha is name)

    def graha_drsti_of(self, name: Graha) -> GrahaDrstiCast:
        """The named graha's outgoing `GrahaDrstiCast`."""
        return next(c for c in self.graha_drsti if c.graha is name)

    def rasi_drsti_of(self, rasi_index: int) -> RasiDrstiCast:
        """The named rāśi's outgoing `RasiDrstiCast`."""
        return next(c for c in self.rasi_drsti if c.rasi_index == rasi_index)

    def varga(self, divisor: int) -> VargaChart:
        """The `VargaChart` for `divisor` (e.g. `9` for D9/navāṃśa). Raises
        `StopIteration` if `divisor` was not in `config.vargas` when this
        chart was cast."""
        return next(v for v in self.vargas if v.divisor == divisor)
