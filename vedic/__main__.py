"""Cast a chart from the command line and write it out.

    python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090
    python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090 \\
        --format prompt
    python -m vedic 1990-05-17 06:45 --tz Asia/Kolkata --latitude 28.6139 --longitude 77.2090 \\
        --format svg --style south --out chart.svg

Nothing is stored: the birth data lives only in the process and in whatever
file `--out` points at. Follows the sibling chart-casting project's
`__main__.py` for argument style and output conventions.

SVG output is an optional code path: `vedic/render.py` is imported lazily,
only when `--format svg` is actually requested, and a missing/broken renderer
degrades to a clear stderr message and a non-zero exit rather than making
`python -m vedic` uninvokable for Markdown/prompt output.
"""

import argparse
import datetime
import sys
import zoneinfo

from . import fragility
from .chart import cast
from .config import ChartConfig
from .ephemeris import EphemerisError
from .markdown import to_markdown
from .prompt import DEFAULT_FOCUS, FOCUS_AREAS, build_prompt
from .types import BirthInput

_CONFIG_FIELDS = (
    "ayanamsa",
    "node_mode",
    "house_system",
    "dasa_system",
    "dasa_year_length",
    "ephemeris_mode",
)


def _parse_args(argv):
    p = argparse.ArgumentParser(
        prog="vedic", description="Jyotiṣa (Vedic astrology) chart-casting engine"
    )
    p.add_argument("date", help="civil birth date, YYYY-MM-DD")
    p.add_argument("time", help="civil birth time, HH:MM or HH:MM:SS")
    p.add_argument("--tz", help="IANA time zone name, e.g. Asia/Kolkata (preferred)")
    p.add_argument(
        "--utc-offset",
        type=float,
        help="explicit UTC offset in hours, east-positive (testing/back-compat only "
        "-- see BirthInput.utc_offset_hours; --tz is preferred because it resolves "
        "the offset actually in force on the birth date)",
    )
    p.add_argument("--latitude", type=float, required=True, help="degrees, north positive")
    p.add_argument("--longitude", type=float, required=True, help="degrees, east positive")

    p.add_argument("--out", help="write output here (default: stdout)")
    p.add_argument(
        "--format",
        default="md",
        choices=["md", "prompt", "svg"],
        help="output format (default: md)",
    )
    p.add_argument(
        "--style",
        default="north",
        choices=["north", "south"],
        help="diagram style for --format svg (default: north)",
    )
    p.add_argument("--font", help="font-family for the SVG")
    p.add_argument(
        "--focus",
        action="append",
        choices=sorted(FOCUS_AREAS),
        help="topic to scope --format prompt to (repeatable; default: "
        + ", ".join(DEFAULT_FOCUS) + ")",
    )
    p.add_argument(
        "--no-fragility",
        action="store_true",
        help="skip the birth-time fragility check (md/prompt carry it by default)",
    )
    p.add_argument("--ephe-path", help="directory containing sepl_*.se1/semo_*.se1")

    for field in _CONFIG_FIELDS:
        p.add_argument(f"--{field.replace('_', '-')}", help="ChartConfig override")

    return p.parse_args(argv)


def _parse_moment(date_str, time_str):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(f"{date_str} {time_str}", fmt)
        except ValueError:
            continue
    raise SystemExit(
        f"could not read birth date/time from date={date_str!r} time={time_str!r} -- "
        "expected YYYY-MM-DD and HH:MM (or HH:MM:SS)"
    )


def _validate_coordinates(latitude, longitude):
    """Fail loudly on an out-of-range or plausibly-swapped lat/long.

    CLAUDE.md's step ① warning is about time; the geographic twin of that
    mistake is swapping latitude and longitude, which silently produces a
    confidently wrong lagna (④ is "the most time- *and place*-sensitive
    quantity in the chart"). Latitude is bounded to +-90 by definition, so a
    value outside that range is either a typo or a swapped pair -- both are
    worth failing on rather than silently clamping or wrapping.
    """
    if not (-90.0 <= latitude <= 90.0):
        raise SystemExit(
            f"--latitude {latitude} is out of range [-90, 90] -- "
            "did you swap --latitude and --longitude?"
        )
    if not (-180.0 <= longitude <= 180.0):
        raise SystemExit(f"--longitude {longitude} is out of range [-180, 180]")


def _validate_tz(tz_name):
    try:
        zoneinfo.ZoneInfo(tz_name)
    except zoneinfo.ZoneInfoNotFoundError:
        raise SystemExit(
            f"--tz {tz_name!r} is not a known IANA time zone name -- "
            "use a name like 'Asia/Kolkata' or 'America/New_York' "
            "(a fixed offset like 'IST' or 'GMT+5:30' is not a valid IANA zone; "
            "use --utc-offset for an explicit numeric offset instead, though --tz "
            "is preferred since it resolves the offset actually in force on the "
            "birth date -- see BirthInput's docstring)"
        )


def _build_config(args):
    overrides = {
        field: getattr(args, field)
        for field in _CONFIG_FIELDS
        if getattr(args, field) is not None
    }
    try:
        return ChartConfig(**overrides).validate()
    except ValueError as exc:
        raise SystemExit(str(exc))


def main(argv=None):
    args = _parse_args(argv if argv is not None else sys.argv[1:])

    if (args.tz is None) == (args.utc_offset is None):
        raise SystemExit(
            "give exactly one of --tz or --utc-offset -- "
            f"got --tz={args.tz!r} --utc-offset={args.utc_offset!r}"
        )
    if args.tz is not None:
        _validate_tz(args.tz)

    _validate_coordinates(args.latitude, args.longitude)

    moment = _parse_moment(args.date, args.time)

    birth = BirthInput(
        moment=moment,
        tz_name=args.tz,
        utc_offset_hours=args.utc_offset,
        latitude=args.latitude,
        longitude=args.longitude,
    )

    config = _build_config(args)

    try:
        chart = cast(birth, config, ephe_path=args.ephe_path)
    except EphemerisError as exc:
        raise SystemExit(f"ephemeris error: {exc}")
    except ValueError as exc:
        raise SystemExit(f"could not cast chart: {exc}")

    # The SVG has nowhere to put it, so the recasts are only paid for when a
    # text-shaped format will actually print the result.
    frag = None
    if args.format in ("md", "prompt") and not args.no_fragility:
        try:
            frag = fragility.assess(birth, config, ephe_path=args.ephe_path)
        except EphemerisError as exc:
            raise SystemExit(f"ephemeris error during fragility check: {exc}")

    if args.format == "md":
        output = to_markdown(chart, birth=birth, fragility=frag)
    elif args.format == "prompt":
        output = build_prompt(chart, birth=birth, focus=args.focus, fragility=frag)
    else:
        try:
            from .render import to_svg
        except ImportError as exc:
            raise SystemExit(
                "SVG output requested (--format svg) but vedic/render.py is not "
                f"available yet ({exc}). Use --format md or --format prompt instead, "
                "or install/complete the renderer."
            )
        kwargs = {"style": args.style}
        if args.font:
            kwargs["font_family"] = args.font
        try:
            output = to_svg(chart, **kwargs)
        except Exception as exc:  # noqa: BLE001 -- surface any renderer failure actionably
            raise SystemExit(f"SVG rendering failed: {exc}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(output)
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
