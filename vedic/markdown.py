"""Render a cast `Chart` (and its Vimśottarī daśā) as a Markdown report.

Companion to `render.to_svg`: the SVG is for looking at, this is for reading,
diffing and pasting into notes. Matches the sibling chart-casting project's
`markdown.py`, whose deliverable is likewise a self-describing Markdown
report.

**Always emits the `ChartConfig` section** (CLAUDE.md, `vedic/markdown.py`'s
own contract line): several fields here are open questions the classical
texts do not settle (ayanāṃśa, house division, daśā system, daśā year
length -- see `config.py`), so a chart that omits them is not reproducible.
CLAUDE.md rule 2 additionally requires the active ayanāṃśa to be stated **by
name and numeric value** in every output; this module states it twice --
once in a lead-in callout, once as a `ChartConfig` row -- so it cannot be
skimmed past.

`Chart` itself does not carry the original civil birth data: per
`types.ChartMoment`'s docstring, local time and time zone are "fully
discharged by `timeutil.resolve` before a `ChartMoment` exists," which is
what lets the rule layer be tested against bare longitudes. So this module
takes the original `BirthInput` as a separate, optional argument -- when
given, the report can show the birth **as given** side by side with the
resolved UT/Julian Day, which is the point of step ① being "the single most
common source of a wholly wrong chart" (chart-calculation-pipeline.md):
making the normalisation visible is what lets a reader audit it.
"""

import dataclasses
import datetime
import zoneinfo

from . import __version__
from . import fragility as _fragility
from .dasa import jd_to_datetime
from .drsti import RASI_DRSTI_SCHOOL_AFFINITY
from .rasi import RASI_LORDS, RASI_NAMES, RASI_QUALITY, RASI_TRIKONA
from .sodasavarga import VARGA_CONFIDENCE, VARGA_NAMES
from .types import GRAHA_ORDER, BirthInput, Chart

__all__ = ["to_markdown"]

# Display labels only -- the identifiers stored on ChartConfig (rule 6) are
# the IAST/ASCII strings themselves and must never be replaced by these in
# code; these dicts exist purely so a human-facing table also gives a
# familiar name alongside the stable identifier.
_AYANAMSA_LABEL = {
    "lahiri": "Lahiri (Chitrapakṣa)",
    "raman": "Raman",
    "krishnamurti": "Krishnamurti (KP)",
    "true_citra": "True Citrā",
    "lahiri_icrc": "Lahiri ICRC",
}
_NODE_MODE_LABEL = {"mean": "mean node (Indian practice, predominant)", "true": "true node"}
_HOUSE_SYSTEM_LABEL = {
    "W": "whole sign (default, matches classical usage)",
    "N": "whole sign from 0° Aries",
    "S": "Śrīpati",
    "P": "Placidus (KP practice)",
    "O": "Porphyry",
    "B": "Alcabitius",
}
_DASA_YEAR_LENGTH_LABEL = {
    "sidereal_mean": "365.256363 days (mean sidereal year)",
    "civil_360": "360.0 days (civil/savana year)",
    "tropical_365_25": "365.25 days (Julian calendar year)",
}
# rasi.py's RASI_QUALITY values (rule 6: those are stable ASCII identifiers,
# depended on by tests and callers, and must not change) are not the IAST the
# wiki and this module's own prose use when *displaying* them -- "dvisvabhava"
# has no macron, matching neither wiki convention nor this module's heading.
# Display-only mapping, mirrors the wiki's own convention: ASCII in
# filenames/identifiers, diacritics in displayed titles.
_RASI_QUALITY_LABEL = {
    "cara": "cara",
    "sthira": "sthira",
    "dvisvabhava": "dvisvabhāva",
}
# DignityGrade's ASCII values (dignity.py rule 6: stable identifiers, not
# display strings) mapped to IAST for display -- same convention as
# _RASI_QUALITY_LABEL above.
_DIGNITY_GRADE_LABEL = {
    "ucca": "ucca (exalted)",
    "mulatrikona": "mūlatrikoṇa",
    "svaksetra": "svakṣetra (own sign)",
    "nica": "nīca (debilitated)",
    "neutral": "neutral",
}
_MULATRIKONA_SOURCE_LABEL = {
    "bphs_arc": "BPHS 3.51-54 degree-arc",
    "bj_sign": "BJ 1.14 whole-sign",
}


def _dms(degrees_in_sign: float) -> str:
    """Degrees-into-the-rāśi as `D°M'`, per `render.py`'s own `_format_dms`
    convention (kept as a small local copy rather than an import, so this
    module has no dependency on the renderer)."""
    deg = int(degrees_in_sign)
    minute = int(round((degrees_in_sign - deg) * 60.0))
    if minute == 60:
        minute = 0
        deg += 1
    if deg >= 30:  # pragma: no cover -- guards float rounding at the sign edge
        deg, minute = 29, 59
    return f"{deg}°{minute:02d}'"


def _utc_str(jd: float) -> str:
    dt = jd_to_datetime(jd)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _dasa_tz_name(birth: BirthInput | None) -> str | None:
    """The zone daśā boundary dates should be read in: the birth's own IANA
    zone, when `to_markdown` was given a `BirthInput` carrying `tz_name`
    (rather than a raw `utc_offset_hours`, or no birth at all) -- else
    `None`, meaning callers must fall back to UT and say so explicitly."""
    if birth is not None and birth.tz_name is not None:
        return birth.tz_name
    return None


def _dasa_date_str(jd: float, tz_name: str | None) -> str:
    """A daśā boundary as a calendar date only -- no time-of-day.

    Two reasons, both from the wiki's own dasa.md and this module's own
    disclaimer in `_dasa_section`: (1) the daśā-year-length convention is a
    builder's choice that shifts every boundary by *weeks* over a
    multi-decade span, so a clock time would print false precision the
    method does not have; (2) it is resolved into `tz_name` -- the birth's
    own civil frame, when known -- rather than left in UT, because the date
    a reader actually checks a daśā transition against is the one on their
    own calendar, not a UTC one they never entered.
    """
    dt = jd_to_datetime(jd).replace(tzinfo=datetime.timezone.utc)
    if tz_name is not None:
        dt = dt.astimezone(zoneinfo.ZoneInfo(tz_name))
    return dt.strftime("%Y-%m-%d")


def _birth_section(chart: Chart, birth: BirthInput | None) -> str:
    lines = ["## Birth data", ""]
    if birth is not None:
        tz_desc = (
            f"`{birth.tz_name}`" if birth.tz_name is not None
            else f"UTC{birth.utc_offset_hours:+g} (explicit offset, not an IANA zone)"
        )
        lines += [
            "**As given (local civil time):**",
            "",
            f"| Field | Value |",
            f"|---|---|",
            f"| Date/time | `{birth.moment.isoformat(sep=' ')}` |",
            f"| Time zone | {tz_desc} |",
            f"| Latitude | {birth.latitude:+.6f}° |",
            f"| Longitude | {birth.longitude:+.6f}° |",
            "",
        ]
    lines += [
        "**Resolved (step ① of the pipeline -- local -> UT -> Julian Day):**",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Universal Time | `{_utc_str(chart.moment.jd_ut)}` |",
        f"| Julian Day (UT) | `{chart.moment.jd_ut:.6f}` |",
        f"| Latitude used | {chart.moment.latitude:+.6f}° |",
        f"| Longitude used | {chart.moment.longitude:+.6f}° |",
        "",
        "> A modern UTC offset applied to a historical birth is, per the wiki's chart-"
        "calculation-pipeline synthesis, \"the single most common source of a wholly "
        "wrong chart\" -- the resolved UT/Julian Day above is what the rest of this "
        "report is actually computed from, so check it against the birth data as given.",
    ]
    return "\n".join(lines)


def _config_section(chart: Chart) -> str:
    """The `ChartConfig` in force. Always emitted -- CLAUDE.md's contract
    line for this module: "a chart is not reproducible without knowing
    which settings were in force." """
    config = chart.config
    rows = []
    for f in dataclasses.fields(config):
        value = getattr(config, f.name)
        rows.append(f"| `{f.name}` | `{value}` |")
    return (
        "## Chart configuration\n\n"
        "Three of the fields below are decisions the classical texts do not make "
        "(ayanāṃśa, house division, and -- for the diagram, not this report -- layout); "
        "two more (daśā system, daśā year length) are later additions the sources leave "
        "equally open. Two further fields expose a specific rule scope rather than a "
        "silent choice: `mulatrikona_source` names a real BJ 1.14 / BPHS 3.51-54 "
        "divergence (see the Dignity section below), and `vargas` is which divisional "
        "charts are computed (see Divisional charts below; D3/D27/D60 can never appear "
        "there -- they are refused, not merely unimplemented). Changing any of these "
        "fields changes the chart.\n\n"
        "| Setting | Value |\n|---|---|\n" + "\n".join(rows)
    )


def _ayanamsa_callout(chart: Chart) -> str:
    """CLAUDE.md rule 2: every output states its ayanāṃśa by name **and**
    numeric value. Stated here as a standalone callout in addition to its
    row in the `ChartConfig` table, so it cannot be missed."""
    label = _AYANAMSA_LABEL.get(chart.ayanamsa_name, chart.ayanamsa_name)
    return (
        f"> **Ayanāṃśa in force: {label}** (`{chart.ayanamsa_name}`) = "
        f"**{chart.ayanamsa_value:.6f}°** at this moment "
        "(from `swe_get_ayanamsa_ex_ut`, not a static table). "
        "Every longitude in this report -- planets, lagna, bhāva cusps, nakṣatra "
        "boundaries, daśā -- uses this one offset, never mixed with another."
    )


def _grahas_table(chart: Chart) -> str:
    rows = [
        "| Graha | Rāśi | Deg in sign | Retrograde | Bhāva | Nakṣatra | Pāda |",
        "|---|---|---|---|---|---|---|",
    ]
    placements = {gp.graha: gp for gp in chart.grahas}
    for name in GRAHA_ORDER:
        gp = placements[name]
        retro = "R" if gp.is_retrograde else "--"
        rows.append(
            f"| {name.value} | {gp.rasi.name} | {_dms(gp.rasi.degrees_in_sign)} | {retro} "
            f"| {gp.bhava} | {gp.naksatra.name} | {gp.naksatra.pada} |"
        )
    return "\n".join(rows)


def _lagna_section(chart: Chart) -> str:
    return (
        "## Lagna (ascendant)\n\n"
        f"**{chart.lagna.name}**, {_dms(chart.lagna.degrees_in_sign)} "
        f"(absolute sidereal longitude {chart.lagna_longitude:.4f}°)"
    )


def _moon_section(chart: Chart) -> str:
    """The Moon's nakṣatra/pāda called out separately -- the Vimśottarī daśā
    is anchored to it (BPHS 46.12-13), so it earns its own visibility beyond
    the grahas table row."""
    moon = chart.moon
    return (
        "## Moon's nakṣatra (daśā anchor)\n\n"
        f"**{moon.naksatra.name}**, pāda **{moon.naksatra.pada}** "
        f"-- rāśi {moon.rasi.name} {_dms(moon.rasi.degrees_in_sign)}\n\n"
        "The Vimśottarī mahādaśā sequence below is computed entirely from this "
        "placement (BPHS 46.12-16): the starting lord from the Kṛttikā-origin ÷9 rule, "
        "and the birth balance from how much of this nakṣatra's arc the Moon had "
        "already traversed (*bhayāta* ÷ *bhabhoga*)."
    )


def _rasi_reference_table(chart: Chart) -> str:
    """Rāśi lords/qualities/trikoṇa (BJ 1.06, 1.11) -- reference table, with
    the lagna's and Moon's own rāśi marked so the report doesn't force a
    reader to cross-reference the grahas table by hand."""
    lagna_idx = chart.lagna.index
    moon_idx = chart.moon.rasi.index
    rows = [
        "| Rāśi | Lord | Quality | Trikoṇa | |",
        "|---|---|---|---|---|",
    ]
    for i in range(12):
        marks = []
        if i == lagna_idx:
            marks.append("lagna")
        if i == moon_idx:
            marks.append("Moon")
        mark = ", ".join(marks)
        quality_label = _RASI_QUALITY_LABEL.get(RASI_QUALITY[i], RASI_QUALITY[i])
        rows.append(
            f"| {RASI_NAMES[i]} | {RASI_LORDS[i].value} | {quality_label} "
            f"| {RASI_TRIKONA[i]} | {mark} |"
        )
    return (
        "## Rāśi lords and qualities\n\n"
        "Sign lordships (BJ 1.06), *cara*/*sthira*/*dvisvabhāva* quality and "
        "trikoṇa (trine) grouping (BJ 1.11), for reference.\n\n" + "\n".join(rows)
    )


def _dignity_section(chart: Chart) -> str:
    """Dignity (ucca/mūlatrikoṇa/svakṣetra/nīca), per `dignity.py`, under
    `config.mulatrikona_source` -- see that field's docstring for the BJ
    1.14 / BPHS 3.51-54 divergence this setting decides."""
    config = chart.config
    source_label = _MULATRIKONA_SOURCE_LABEL.get(
        config.mulatrikona_source, config.mulatrikona_source
    )
    placements = {d.graha: d for d in chart.dignity}
    rows = [
        "| Graha | Grade | Rāśi | Deg in sign | Deepest point | Mūlatrikoṇa basis |",
        "|---|---|---|---|---|---|",
    ]
    for name in GRAHA_ORDER:
        d = placements[name]
        grade_label = _DIGNITY_GRADE_LABEL.get(d.grade.value, d.grade.value)
        deepest = "yes" if d.is_deepest else "--"
        basis = d.mulatrikona_basis or "--"
        rows.append(
            f"| {name.value} | {grade_label} | {RASI_NAMES[d.rasi_index]} | "
            f"{_dms(d.degrees_in_sign)} | {deepest} | {basis} |"
        )
    return (
        "## Dignity (ucca / mūlatrikoṇa / svakṣetra / nīca)\n\n"
        f"Mūlatrikoṇa source in force: **{source_label}** (`{config.mulatrikona_source}`) -- "
        "BJ 1.14 names the mūlatrikoṇa sign only; BPHS 3.51-54 alone additionally gives the "
        "degree-arc within it, a genuine BJ/BPHS divergence, not an elaboration (see "
        "`dignity.py`'s module docstring). Exaltation degrees are unusually well-attested -- "
        "triple-sourced across BJ 1.13's word-numerals, Iyer's 1885 translation, and BPHS "
        "3.49-50's own word-numerals -- except **Guru (Jupiter)**, whose BPHS word (*akṣāḥ*) "
        "could not be confirmed (`bphs_confidence: unconfirmed`; the 5° figure used here rests "
        "on BJ 1.13 + Iyer 1885 only), and **Maṅgala (Mars)**/**Śukra (Venus)**, whose "
        "word-numeral readings are `medium`-confidence on both texts. Rāhu/Ketu never reach "
        "`svakṣetra` here even though BPHS 46.36 records an own-house sign for them, because "
        "that fact is separately and more weakly sourced than the classical seven's BJ 1.06 "
        "lordship (see `dignity.node_own_signs`).\n\n" + "\n".join(rows)
    )


def _graha_drsti_section(chart: Chart) -> str:
    """Graha-dṛṣṭi (planet-based aspect), BJ 2.13 / BPHS 26.03-04."""
    casts = {c.graha: c for c in chart.graha_drsti}
    rows = ["| Graha | Own rāśi | Aspects cast (target rāśi @ strength) |", "|---|---|---|"]
    for name in GRAHA_ORDER:
        cast = casts[name]
        if cast.aspects:
            detail = ", ".join(
                f"{RASI_NAMES[a.target_rasi]} @ {a.strength.value:.2f}" for a in cast.aspects
            )
        else:
            detail = "--"
        rows.append(f"| {name.value} | {RASI_NAMES[cast.source_rasi_index]} | {detail} |")
    return (
        "## Graha-dṛṣṭi (planetary aspect, BJ 2.13 / BPHS 26.03-04)\n\n"
        "Distance-graded aspect cast forward from each graha's own rāśi (1st = own sign): "
        "3rd & 10th = quarter, 5th & 9th = half, 4th & 8th = three-quarter, 7th = full for "
        "every graha, with Śani, Guru and Maṅgala each upgraded to a full aspect at one "
        "specific non-7th group. BPHS 26.03-04 gives a near-identical rule and credits it to "
        "*pūrvācāryaiḥ* (\"earlier teachers\") -- a rare point of agreement between the two "
        "texts. `confidence: high`. **Asymmetric**: a graha in one sign does not necessarily "
        "receive back the aspect it casts (see `drsti.py`'s Meṣa/Makara example). BPHS's own "
        "degree-precise *ati-sphuṭā* refinement (26.05b-26.12) is **deliberately not "
        "implemented** (graded `confidence: low` -- a dense, multi-case numeric formula the "
        "wiki declined to reconstruct rather than risk a wrong digit). **Rāhu/Ketu cast no "
        "aspects at all here** -- neither text names them in any dṛṣṭi verse, and this engine "
        "does not extend the classical seven's rule to them by inference.\n\n" + "\n".join(rows)
    )


def _rasi_drsti_section(chart: Chart) -> str:
    """Rāśi-dṛṣṭi (sign-based aspect), BPHS ch. 8 only -- structurally kept
    apart from graha-dṛṣṭi above; see this function's own callout."""
    casts = {c.rasi_index: c for c in chart.rasi_drsti}
    rows = ["| Rāśi | Quality | Sees |", "|---|---|---|"]
    for i in range(12):
        cast = casts[i]
        quality_label = _RASI_QUALITY_LABEL.get(RASI_QUALITY[i], RASI_QUALITY[i])
        targets = ", ".join(RASI_NAMES[t] for t in sorted(cast.targets))
        rows.append(f"| {RASI_NAMES[i]} | {quality_label} | {targets} |")
    return (
        "## Rāśi-dṛṣṭi (sign aspect, BPHS ch. 8 only)\n\n"
        f"**{RASI_DRSTI_SCHOOL_AFFINITY}.** This system has **no Bṛhajjātaka counterpart** (0 "
        "occurrences of any rāśi-dṛṣṭi vocabulary in BJ) and is kept **structurally separate** "
        "from graha-dṛṣṭi above -- per `_domain.md`, Parāśarī and Jaimini technique must never "
        "be blended, and this system's own functions never take a graha argument at all, so "
        "there is no planet-specific variant to confuse it with. Mutual by construction (BPHS "
        "8.02b): *cara* signs see every *sthira* sign except the one immediately following "
        "them, and vice versa; *dvisvabhāva* signs see the other three *dvisvabhāva* signs "
        "with no exclusion. `confidence: medium` -- this is the wiki's own reconstruction from "
        "the general principle plus BPHS's ch. 8 *dṛṣṭi-cakra* diagram, not a verse-by-verse "
        "enumeration, and it asks that this be checked against a commentary before being "
        "relied on for anything load-bearing. **The two dṛṣṭi systems can disagree outright** "
        "(see `drsti.py`'s module docstring for a worked example) -- do not merge them into a "
        "single aspected/not-aspected verdict.\n\n" + "\n".join(rows)
    )


def _vargas_section(chart: Chart) -> str:
    """Divisional charts (*ṣoḍaśavarga*) requested by `config.vargas`."""
    if not chart.vargas:
        return (
            "## Divisional charts (ṣoḍaśavarga)\n\n"
            "No vargas requested -- `config.vargas` is empty."
        )
    parts = [
        "## Divisional charts (ṣoḍaśavarga)",
        "",
        "Only the divisors listed under `vargas` in Chart configuration below are computed. "
        "**D3, D27 and D60 are refused by this engine, not merely unimplemented** -- BPHS's "
        "own verses leave a genuine, named gap for each (see the LLM prompt export's "
        "provenance ledger for the specific unparsed word in each case).",
        "",
    ]
    for vc in chart.vargas:
        name = VARGA_NAMES.get(vc.divisor, f"D{vc.divisor}")
        confidence = VARGA_CONFIDENCE.get(vc.divisor, "")
        parts.append(f"### D{vc.divisor} -- {name}")
        parts.append("")
        parts.append(f"Confidence: {confidence}")
        parts.append("")
        if vc.lagna.sign_index is not None:
            parts.append(f"Lagna: **{vc.lagna.sign_name}**")
        else:
            parts.append(
                f"Lagna: lord **{vc.lagna.lord.value}** -- BPHS names a graha lord for this "
                "division, not a rāśi; see the note below."
            )
        parts.append("")
        rows = ["| Graha | Result |", "|---|---|"]
        for gvp in vc.grahas:
            p = gvp.placement
            result = p.sign_name if p.sign_index is not None else f"lord {p.lord.value}"
            rows.append(f"| {gvp.graha.value} | {result} |")
        parts.append("\n".join(rows))
        if vc.divisor in (2, 30):
            parts.append("")
            parts.append(
                f"> BPHS names a *graha* lord for each division of D{vc.divisor}, not a rāśi -- "
                "`sign_index`/`sign_name` are `None` throughout this varga by design "
                "(`sodasavarga.py`'s module docstring). This engine does not invent a "
                "lord-to-sign mapping: for D30 in particular, each of the five lords owns "
                "**two** signs, so any such mapping would be modern convention, not text."
            )
        parts.append("")
    return "\n".join(parts)


def _antardasa_table(mahadasa, tz_name: str | None) -> str:
    rows = ["| Antardaśā lord | Start | End | Years |", "|---|---|---|---|"]
    for antar in mahadasa.antardasas:
        rows.append(
            f"| {antar.graha.value} | {_dasa_date_str(antar.start_jd, tz_name)} "
            f"| {_dasa_date_str(antar.end_jd, tz_name)} | {antar.years:.3f} |"
        )
    return "\n".join(rows)


def _dasa_section(chart: Chart, birth: BirthInput | None) -> str:
    dasa = chart.dasa
    config = chart.config
    year_len_label = _DASA_YEAR_LENGTH_LABEL.get(config.dasa_year_length, config.dasa_year_length)
    tz_name = _dasa_tz_name(birth)
    tz_desc = (
        f"the birth's own local zone, `{tz_name}`" if tz_name is not None
        else "**UT** (labelled, not the birth's local zone -- this chart's `BirthInput` "
        "did not carry an IANA `tz_name`)"
    )
    lines = [
        "## Vimśottarī daśā",
        "",
        f"Starting mahādaśā lord at birth: **{dasa.starting_lord.value}**, "
        f"with **{dasa.balance_years:.3f} years** of it remaining "
        "(BPHS 46.16's balance rule).",
        "",
        f"Daśā-year length in force: {year_len_label} (`{config.dasa_year_length}`) -- a "
        "builder's choice; BPHS 46.15-16 never states a day-count for a daśā \"year\", "
        "and this setting shifts every date below by weeks over a multi-decade span.",
        "",
        f"> Start/end below are **calendar dates only**, in {tz_desc} -- not a precise "
        "instant. The year-length convention above already dominates their accuracy at "
        "this range, so printing a time-of-day would be false precision.",
        "",
        "| Mahādaśā lord | Start | End | Years |",
        "|---|---|---|---|",
    ]
    for md in dasa.mahadasas:
        lines.append(
            f"| {md.graha.value} | {_dasa_date_str(md.start_jd, tz_name)} "
            f"| {_dasa_date_str(md.end_jd, tz_name)} | {md.years:.3f} |"
        )
    lines += ["", "### Antardaśās", ""]
    for md in dasa.mahadasas:
        lines += [
            f"**{md.graha.value} mahādaśā** ({_dasa_date_str(md.start_jd, tz_name)} -- "
            f"{_dasa_date_str(md.end_jd, tz_name)})",
            "",
            _antardasa_table(md, tz_name),
            "",
        ]
    return "\n".join(lines)


def to_markdown(
    chart: Chart,
    birth: BirthInput | None = None,
    title: str = "Vedic Birth Chart (Rāśi Cakra)",
    fragility=None,
) -> str:
    """Render `chart` as a Markdown report.

    `birth`, if given, is the original `BirthInput` used to cast `chart` --
    `Chart` itself does not retain it (see module docstring) -- and lets the
    report show the birth data as given alongside the resolved UT/Julian Day.

    `fragility`, if given, is a `fragility.Fragility`. It is computed by the
    caller rather than here because it needs the civil `BirthInput` and the
    ephemeris path, neither of which a cast `Chart` carries.
    """
    parts = [
        f"# {title}",
        "",
        _ayanamsa_callout(chart),
        "",
        _birth_section(chart, birth),
        "",
        *([_fragility.to_markdown(fragility), ""] if fragility is not None else []),
        _lagna_section(chart),
        "",
        "## Grahas",
        "",
        _grahas_table(chart),
        "",
        _moon_section(chart),
        "",
        _rasi_reference_table(chart),
        "",
        _dignity_section(chart),
        "",
        _graha_drsti_section(chart),
        "",
        _rasi_drsti_section(chart),
        "",
        _vargas_section(chart),
        "",
        _dasa_section(chart, birth),
        "",
        _config_section(chart),
        "",
        "---",
        "",
        f"<sub>Generated by vedic-chart-generator v{__version__}. Astronomy from Swiss "
        "Ephemeris; jyotiṣa rules cited by verse (BJ = Bṛhajjātaka, BPHS = Bṛhat Parāśara "
        "Horā Śāstra) against the project wiki. Dignity, dṛṣṭi (both graha- and rāśi-dṛṣṭi) "
        "and the vargas listed under `vargas` above are computed -- see their sections "
        "above and the LLM prompt export's provenance ledger for grading and caveats. "
        "*Yoga*, *aṣṭakavarga* and *āyurdāya* (longevity) are still not computed at all -- "
        "see the LLM prompt export for the full list.</sub>",
        "",
    ]
    return "\n".join(parts)
