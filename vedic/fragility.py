"""Birth-time fragility: how much of a chart survives a wrong clock.

A reported birth time is rarely better than "about half past two", and in
jyotiṣa a few minutes are not a small quantity. Three things move fast enough
that a plausible clock error changes them outright:

* **The lagna**, which advances roughly a degree every four minutes -- so its
  *rāśi* turns over about every two hours, and with it every bhāva in the chart.
* **The navāṃśa (D9) lagna**, nine times faster still: a new division roughly
  every thirteen minutes. Any reading that leans on D9 rests on a clock nobody
  checked.
* **The Vimśottarī daśā**, which is anchored to the Moon's position *within* its
  nakṣatra. The Moon covers about 0.27° in half an hour -- 2% of a nakṣatra --
  and 2% of a twenty-year mahādaśā is roughly five months of drift in every
  period boundary. This one shifts on **every** chart, including charts whose
  placements are otherwise rock solid, which is exactly why it is reported as a
  magnitude rather than as a changed/unchanged flag.

Method: recast the chart at a few offsets either side of the stated moment and
diff the results, so every reported change is two runs of the same engine
disagreeing rather than an estimate. The three "how wrong would the clock have
to be" figures are computed instead from the measured rate of motion at the
birth moment, because sampling can only ever round up to the nearest offset
tried.

What this does not do: it does not find the true birth time, and a stable
verdict is stability against *clock* error alone. A wrong date, wrong
coordinates, or a different ayanāṃśa are separate questions -- the config block
already names the last of those.
"""

import dataclasses
import datetime

from .chart import cast
from .config import DEFAULT_CONFIG
from .types import BirthInput, Graha

__all__ = [
    "DEFAULT_OFFSETS",
    "Delta",
    "Variant",
    "Fragility",
    "assess",
    "headline",
    "to_lines",
    "to_markdown",
]

# +-30 minutes is about the coarsest error a stated birth time usually carries,
# and it is under half a lagna-rāśi, so the stated time still sits nearer its own
# rāśi than either neighbour. +-15 catches the birth recorded "about half past".
DEFAULT_OFFSETS = (-30, -15, 15, 30)

LAGNA = "lagna"
GRAHA = "graha"
NAKSATRA = "nakṣatra"
DASA = "daśā"

_KIND_ORDER = (LAGNA, NAKSATRA, DASA, GRAHA)

# A rāśi is 30°; a navāṃśa is a ninth of that.
_RASI_DEGREES = 30.0
_NAVAMSA_DEGREES = _RASI_DEGREES / 9.0
# One nakṣatra spans 360/27; a pāda is a quarter of it.
_NAKSATRA_DEGREES = 360.0 / 27.0
_PADA_DEGREES = _NAKSATRA_DEGREES / 4.0

# Placements that re-seat the chart rather than adjust it: the lagna's rāśi
# moves every bhāva, and the Moon's nakṣatra/pāda moves the daśā anchor.
_STRUCTURAL_KINDS = (LAGNA, NAKSATRA, DASA)


@dataclasses.dataclass(frozen=True)
class Delta:
    """One difference between the stated chart and a recast one."""

    kind: str
    subject: str
    base: str
    variant: str

    def __str__(self) -> str:
        return f"{self.subject} {self.base} -> {self.variant}"


@dataclasses.dataclass(frozen=True)
class Variant:
    """The chart as it would stand if the birth moment were `offset` off."""

    offset: int
    """Minutes, signed."""
    moment: datetime.datetime
    deltas: tuple[Delta, ...]
    dasa_shift_days: float
    """Largest movement of any mahādaśā boundary, in days. Non-zero on nearly
    every chart -- see the module docstring."""

    @property
    def changed(self) -> bool:
        return bool(self.deltas)

    @property
    def label(self) -> str:
        return f"{self.offset:+d} min"


@dataclasses.dataclass(frozen=True)
class Fragility:
    """Verdict for one chart: what a small clock error would and would not move."""

    minutes_to_lagna_rasi_change: float
    lagna_change_is_ahead: bool
    minutes_to_navamsa_change: float
    minutes_to_pada_change: float
    variants: tuple[Variant, ...]

    @property
    def severity(self) -> str:
        order = ("stable", "material", "structural")
        worst = "stable"
        for variant in self.variants:
            for delta in variant.deltas:
                level = "structural" if delta.kind in _STRUCTURAL_KINDS else "material"
                if order.index(level) > order.index(worst):
                    worst = level
        return worst

    @property
    def stable(self) -> bool:
        return self.severity == "stable"

    @property
    def max_dasa_shift_days(self) -> float:
        return max((v.dasa_shift_days for v in self.variants), default=0.0)


def _fmt_minutes(minutes: float) -> str:
    if minutes >= 120.0:
        return f"{minutes / 60.0:.1f} h"
    return f"{minutes:.0f} min"


def _fmt_days(days: float) -> str:
    if days >= 60.0:
        return f"{days / 30.44:.1f} months"
    return f"{days:.1f} days"


def _signature(chart) -> dict[str, dict[str, str]]:
    """Everything worth diffing, flattened, keyed by kind.

    Absolute longitudes are deliberately absent. They differ on every recast by
    construction, so including them would report "everything changed" for every
    chart and drown the placements that genuinely turned over.
    """
    lagna = {"lagna rāśi": chart.lagna.name}
    grahas = {}
    for gp in chart.grahas:
        grahas[f"{gp.graha.value} rāśi"] = gp.rasi.name
        grahas[f"{gp.graha.value} bhāva"] = str(gp.bhava)
    moon = chart.moon
    naksatra = {
        "Moon nakṣatra": moon.naksatra.name,
        "Moon pāda": str(moon.naksatra.pada),
    }
    dasa = {"daśā starting lord": chart.dasa.starting_lord.value}
    # Varga lagnas are deliberately not diffed. A navāṃśa division is under
    # four minutes wide, so D9 changes at every offset on every chart -- listing
    # it would make the verdict read "material" universally and teach the reader
    # to ignore the whole block. The exact figure is reported instead, as
    # `minutes_to_navamsa_change`, which says the same thing without crying wolf.
    return {
        LAGNA: lagna,
        NAKSATRA: naksatra,
        DASA: dasa,
        GRAHA: grahas,
    }


def _diff(base, other) -> tuple[Delta, ...]:
    deltas = []
    for kind in _KIND_ORDER:
        left, right = base[kind], other[kind]
        for subject in left:
            if left[subject] != right.get(subject, "-"):
                deltas.append(
                    Delta(kind=kind, subject=subject,
                          base=left[subject], variant=right.get(subject, "-"))
                )
    return tuple(deltas)


def _dasa_shift_days(base_chart, other_chart) -> float:
    """Largest movement of a mahādaśā boundary, in days.

    Compared position by position, and only where the two sequences still name
    the same lord at that position. Keying by lord instead looks safer and is
    not: the listing spans a full 120-year cycle from birth, so the starting
    lord appears at both ends, and a lord-keyed lookup silently pairs the first
    occurrence with the last -- reporting a hundred-year "shift" for a chart
    whose dates moved by an afternoon. If the starting lord itself changed the
    sequences are rotated and no boundary is comparable, which the deltas
    already report as a structural change.
    """
    worst = 0.0
    for base_period, other_period in zip(
        base_chart.dasa.mahadasas, other_chart.dasa.mahadasas
    ):
        if base_period.graha is other_period.graha:
            worst = max(worst, abs(other_period.start_jd - base_period.start_jd))
    return worst


def _rate_probe(birth: BirthInput, config, ephe_path, base_chart):
    """Degrees per minute for the lagna and the Moon, measured, not assumed.

    One extra cast one minute later. The lagna's rate varies with latitude and
    with the rāśi rising, so a textbook "1° per 4 minutes" would be wrong by a
    factor of two at high latitudes -- and the whole point of these figures is
    that they are exact for *this* chart.
    """
    later = cast(
        dataclasses.replace(birth, moment=birth.moment + datetime.timedelta(minutes=1)),
        config, ephe_path=ephe_path,
    )
    lagna_rate = (later.lagna_longitude - base_chart.lagna_longitude) % 360.0
    moon_rate = (later.moon.longitude - base_chart.moon.longitude) % 360.0
    return lagna_rate, moon_rate


def _minutes_to_edge(position_in_span: float, span: float, rate: float):
    """(minutes to the next boundary, minutes since the previous one)."""
    if rate <= 0.0:
        return float("inf"), float("inf")
    return (span - position_in_span) / rate, position_in_span / rate


def assess(birth: BirthInput, config=DEFAULT_CONFIG, offsets=DEFAULT_OFFSETS,
           ephe_path: str | None = None) -> Fragility:
    """Recast `birth` at each offset and report what moved."""
    base_chart = cast(birth, config, ephe_path=ephe_path)
    base_sig = _signature(base_chart)
    lagna_rate, moon_rate = _rate_probe(birth, config, ephe_path, base_chart)

    variants = []
    for offset in sorted(offsets, key=lambda o: (abs(o), o)):
        if offset == 0:
            continue
        moment = birth.moment + datetime.timedelta(minutes=offset)
        other = cast(dataclasses.replace(birth, moment=moment), config, ephe_path=ephe_path)
        variants.append(Variant(
            offset=offset,
            moment=moment,
            deltas=_diff(base_sig, _signature(other)),
            dasa_shift_days=_dasa_shift_days(base_chart, other),
        ))

    lagna_deg = base_chart.lagna.degrees_in_sign
    to_rasi, since_rasi = _minutes_to_edge(lagna_deg, _RASI_DEGREES, lagna_rate)
    to_navamsa, since_navamsa = _minutes_to_edge(
        lagna_deg % _NAVAMSA_DEGREES, _NAVAMSA_DEGREES, lagna_rate)
    to_pada, since_pada = _minutes_to_edge(
        base_chart.moon.longitude % _PADA_DEGREES, _PADA_DEGREES, moon_rate)

    return Fragility(
        minutes_to_lagna_rasi_change=min(to_rasi, since_rasi),
        lagna_change_is_ahead=to_rasi <= since_rasi,
        minutes_to_navamsa_change=min(to_navamsa, since_navamsa),
        minutes_to_pada_change=min(to_pada, since_pada),
        variants=tuple(variants),
    )


def _grouped(deltas, limit=None) -> list[str]:
    out = []
    for kind in _KIND_ORDER:
        items = [d for d in deltas if d.kind == kind]
        if not items:
            continue
        shown = items if limit is None else items[:limit]
        text = "; ".join(str(d) for d in shown)
        if limit is not None and len(items) > limit:
            text += f"; ... {len(items) - limit} more"
        out.append(f"{kind}: {text}")
    return out


def to_lines(frag: Fragility, limit: int = 6) -> list[str]:
    """Bullet lines shared by the Markdown report, the prompt and the terminal."""
    direction = "later" if frag.lagna_change_is_ahead else "earlier"
    lines = [
        f"- Lagna rāśi turns over if the stated time is **{direction} by "
        f"{_fmt_minutes(frag.minutes_to_lagna_rasi_change)}** -- that re-seats every bhāva.",
        f"- Navāṃśa (D9) lagna changes within "
        f"{_fmt_minutes(frag.minutes_to_navamsa_change)}.",
        f"- Moon's pāda changes within {_fmt_minutes(frag.minutes_to_pada_change)} "
        "-- the daśā anchor.",
        f"- Verdict: **{frag.severity}** over the offsets tried "
        f"({', '.join(v.label for v in frag.variants)}).",
    ]
    for variant in frag.variants:
        drift = _fmt_days(variant.dasa_shift_days)
        if variant.changed:
            body = " | ".join(_grouped(variant.deltas, limit=limit))
            lines.append(f"- {variant.label}: {body} (daśā dates move {drift})")
        else:
            lines.append(
                f"- {variant.label}: placements unchanged, but daśā dates move {drift}")
    lines.append(
        "- Note: daśā boundaries move on almost every chart, because the balance at birth "
        "is a fraction of the Moon's position inside its nakṣatra. A date given to the day "
        "claims a precision the birth time does not have."
    )
    return lines


def headline(frag: Fragility) -> str:
    """One line, for a page banner or a status bar."""
    direction = "later" if frag.lagna_change_is_ahead else "earlier"
    return (
        f"{frag.severity} — lagna rāśi turns over {direction} by "
        f"{_fmt_minutes(frag.minutes_to_lagna_rasi_change)}; "
        f"D9 lagna within {_fmt_minutes(frag.minutes_to_navamsa_change)}; "
        f"daśā dates move up to {_fmt_days(frag.max_dasa_shift_days)} "
        "for a ±30 min error."
    )


def to_markdown(frag: Fragility, limit: int = 6) -> str:
    return "\n".join(["## Birth-time fragility", "", *to_lines(frag, limit=limit)])
