"""Build one self-contained prompt for the user to paste into their own LLM.

Same shape as the sibling chart-casting project's `prompt.py`: no API, no
key, no network -- the prompt is text the user copies themselves. Privacy is
unchanged; nothing here is transmitted anywhere by this module.

**The core split this project rests on** (CLAUDE.md's contract line for this
module): the engine supplies verified mechanical facts -- planet positions,
sign/house/nakṣatra placements, the Vimśottarī daśā sequence, all traceable
to Swiss Ephemeris and to cited verses -- and the model does the
*interpreting*. That division only works if the model is told, in the prompt
itself, exactly where the engine's authority stops. A model handed a bare
chart will not stop at the edge of what was actually computed; it will fill
every gap confidently, because filling gaps is what a language model does by
default. So this prompt states, in its own text, every seam CLAUDE.md's
"What the texts do not decide" identifies, every provenance flag the wiki
records for a rule this engine applies, and the explicit list of what the
engine does **not** compute at all -- so the model has no room to mistake
"we didn't compute this" for "this isn't present in the chart."

Three classes of thing are carried, each because a bare `Chart` object would
not surface it on its own:

1. **The three open questions** (ayanāṃśa, house division, diagram layout --
   `chart-calculation-pipeline.md`'s "Recorded finding" for each) -- with the
   *reasoning* the wiki gives, not just the setting in force, because a model
   that only sees "ayanamsa=lahiri" has no way to know that is a choice
   rather than a fact.
2. **Provenance flags** on specific rules this engine implements -- the
   13°20' nakṣatra arithmetic, the Vimśottarī Mercury=17 emendation, the
   status of Vimśottarī itself among daśā systems, the antardaśā formula,
   and the daśā year-length convention -- each graded the way the wiki
   grades it (`engine`/derived/emended/standard-practice), not silently
   presented as scripture.
3. **What the engine does not compute at all** -- dṛṣṭi, dignity,
   ṣoḍaśavarga, yoga, aṣṭakavarga, āyurdāya -- from
   chart-calculation-pipeline.md's "What this domain still owes a builder".

Also carried: the domain-wide caution (`_domain.md`) that Parāśarī and
Jaimini are two distinct predictive traditions that must never be blended,
and that a rule sourced to one must be named as such.
"""

import dataclasses
import datetime
import zoneinfo

from . import __version__
from .dasa import jd_to_datetime
from .types import GRAHA_ORDER, BirthInput, Chart

__all__ = ["build_prompt", "NOT_COMPUTED", "OPEN_QUESTIONS", "PROVENANCE_LEDGER"]


def _dms(degrees_in_sign: float) -> str:
    deg = int(degrees_in_sign)
    minute = int(round((degrees_in_sign - deg) * 60.0))
    if minute == 60:
        minute = 0
        deg += 1
    if deg >= 30:  # pragma: no cover -- guards float rounding at the sign edge
        deg, minute = 29, 59
    return f"{deg}°{minute:02d}'"


def _dasa_tz_name(birth: BirthInput | None) -> str | None:
    """The zone daśā boundary dates should be read in -- mirrors
    `markdown._dasa_tz_name`: the birth's own IANA zone when `build_prompt`
    was given a `BirthInput` carrying `tz_name`, else `None` (fall back to
    UT, labelled)."""
    if birth is not None and birth.tz_name is not None:
        return birth.tz_name
    return None


def _dasa_date_str(jd: float, tz_name: str | None) -> str:
    """A daśā boundary as a calendar date only -- no time-of-day, and in the
    birth's own civil frame when known. Same reasoning as
    `markdown._dasa_date_str`: the daśā-year-length convention (see item 5
    of PROVENANCE_LEDGER) shifts every boundary by weeks over a multi-decade
    span, so a clock time would print precision this method does not have,
    and UT is a frame the user never entered their birth data in."""
    dt = jd_to_datetime(jd).replace(tzinfo=datetime.timezone.utc)
    if tz_name is not None:
        dt = dt.astimezone(zoneinfo.ZoneInfo(tz_name))
    return dt.strftime("%Y-%m-%d")


# --------------------------------------------------------------------------
# The three things the classical texts do not decide, with the wiki's own
# reasoning carried along -- CLAUDE.md's "What the texts do not decide",
# expanded with the supporting evidence each item's wiki page/section gives.
# --------------------------------------------------------------------------
OPEN_QUESTIONS = """\
1. **Ayanāṃśa (sidereal offset).** *ayanāṃśa* occurs **0 times** in the BPHS (all 97
   chapters checked), and the Bṛhajjātaka -- a *horā* (natal) text -- does not address it
   either; it is a *gaṇita* (computational) question the jātaka literature this domain has
   ingested simply does not reach. Lahiri, Raman and Krishnamurti/KP are **competing modern
   standards, not degrees of correctness** -- picking one is a choice, not a lookup, and this
   chart's choice is stated below. Never silently mix ayanāṃśas across planets, lagna,
   cusps, nakṣatra boundaries or daśā within one reading.
2. **House division (rāśi -> bhāva).** Neither Bṛhajjātaka ch. 20 (*bhāva*, results of
   direct planetary occupancy) nor BPHS ch. 11 -- titled *bhāva-viveka*, "discrimination of
   the bhāvas," which sounds like exactly the right place -- specifies how to locate house
   cusps. A search of the full BPHS text for *bhāva-madhya* and related terms
   (*bhāva-sandhi*, *sphuṭa-bhāva*, *calita-bhāva*, and 8 further variants -- 11 in total)
   returned **0 occurrences**. This engine defaults to whole-sign houses (`W`) because that
   is what the North/South Indian diagram styles themselves assume -- but that default is a
   builder's choice, not a textual finding, and this chart's actual setting is stated below.
3. **Diagram layout (North/South/East Indian).** No source consulted attributes any diagram
   convention to Varāhamihira or to the BPHS. These are regional drawing conventions from a
   later, unattributed period of practice, not scriptural prescriptions -- treat a diagram's
   *shape* as notation, never as doctrine.\
"""

# --------------------------------------------------------------------------
# Provenance flags on specific rules this engine implements. Each entry
# names the grade the wiki itself assigns, so the model sees "this is
# derived/emended/standard-practice" rather than a flat assertion.
# --------------------------------------------------------------------------
PROVENANCE_LEDGER = """\
- **Nakṣatra/pāda arithmetic (13°20' / 3°20') -- derived, not verse-stated.** The word
  *trayodaśa* ("thirteen") appears **0 times** in a nakṣatra context in either the
  Bṛhajjātaka or the BPHS source held by this project's wiki. What BJ 1.04 actually states
  is a *count* -- 12 rāśis x 9 pādas = 108 pādas, matching 27 nakṣatras x 4 pādas -- and
  360°/27 = 13°20', 13°20'/4 = 3°20' follow as elementary arithmetic from that count, not
  from any degree-figure the text itself gives. Treat the *counting* relationship as
  well-attested and the *degree conversion* as this domain's own (uncontroversial) arithmetic
  on top of it.
- **Vimśottarī Mercury = 17 years -- an emendation, not the text as transmitted.** The BPHS
  46.15 source transcription used by this project prints *nava-candrā* ("9,1" = 19) **twice**,
  which cannot be right (the row would not total 120, and Mercury's period would be missing
  entirely). The wiki emends the second occurrence to *sapta-candrā* ("7,1" = 17) on internal
  evidence: BPHS 46.20 uses exactly *sapta-candrāś ca* for 17 in the (unrelated) Aṣṭottarī
  list, and 17 is exactly what makes this row sum to the 120 that BPHS 46.14 itself derives
  one verse earlier. This is treated as a transcription corruption, not a variant doctrine --
  but it has not been checked against a second edition, so hold it with that caveat.
- **Vimśottarī is not "the" daśā system -- do not attribute it to Varāhamihira.** BPHS 46.03
  calls Vimśottarī "principal" (*mukhyā*) only **among many**: the same chapter goes on to
  name Aṣṭottarī, Ṣoḍaśottarī and over twenty further schemes, several explicitly gated on
  chart conditions (Aṣṭottarī at BPHS 46.17, 46.23) rather than used universally. Vimśottarī
  has **0 occurrences in the Bṛhajjātaka** -- Varāhamihira's own principal daśā (BJ ch. 7-8)
  is a wholly different, longevity-derived (*āyurdāya*) scheme. A Bṛhajjātaka-faithful
  reading of this native would use a different system entirely. **Never present a
  Vimśottarī-based judgement as though Varāhamihira endorsed it.**
- **Antardaśā (sub-period) arithmetic -- standard modern practice, not a wiki-stated rule.**
  BPHS devotes chapters 51-65 to *antardaśā* but the wiki records only that these are
  "results-level detail, not summarised" from the primary text. The proportional formula
  this engine uses (an antardaśā's length = mahādaśā lord's nominal years x antardaśā lord's
  nominal years / 120, sequenced from the mahādaśā lord in the same cyclic order) is standard
  practice carried into this engine the way the nakṣatra arithmetic above is -- not something
  BPHS ch. 51 itself was read to spell out verse by verse.
- **Daśā year-length -- a builder's choice that shifts every date by weeks.** BPHS 46.15-16
  gives period lengths in bare *years* and the balance rule in bare fractions; neither verse
  states a day-count for one daśā "year". This chart's setting (below) is one of three
  candidates this engine supports (mean sidereal year, 360-day civil/*savana* year, or a
  365.25-day calendar year) -- changing it moves every mahādaśā/antardaśā date by weeks to
  months over a multi-decade span.\
"""

# --------------------------------------------------------------------------
# What the engine does not compute -- chart-calculation-pipeline.md's
# "What this domain still owes a builder", plus the pipeline's own explicit
# scope note ("none is needed to plot a D1 chart").
# --------------------------------------------------------------------------
NOT_COMPUTED = """\
- **dṛṣṭi (aspects)** -- neither BJ's planetary aspect rules nor BPHS ch. 8's *rāśi-dṛṣṭi*
  are computed. Do not describe planets as aspecting, opposing or "seeing" one another; that
  is not in the data below.
- **dignity** -- exaltation (*ucca*), debilitation (*nīca*), mūlatrikoṇa and own-sign status
  are not computed or annotated. Do not grade a placement as strong or weak on dignity
  grounds; that grading is not in the data below.
- **ṣoḍaśavarga (divisional charts)** -- no navāṃśa (D9) or any other divisional chart is
  computed. This is the D1 (rāśi) chart only. Do not reason about a navāṃśa placement.
- **yoga** -- no planetary combination (rāja yoga, dhana yoga, and the like) is detected or
  flagged. If you identify what looks like a yoga from the raw positions below, say so as
  your own inference, not as something the engine verified.
- **aṣṭakavarga** -- no bindu counts or aṣṭakavarga tables are computed.
- **āyurdāya (longevity)** -- no lifespan estimate is computed, by any method (Bṛhajjātaka's
  survey of competing methods at BJ ch. 7, or otherwise). Never state or imply a longevity
  figure.

None of the above is "we checked and found nothing" -- it is "not computed by this engine at
all." Treat every item above as a genuine gap, not a signal that the chart lacks it.\
"""

PARASARI_JAIMINI_CAUTION = """\
This engine computes the **Parāśarī** stream (mainstream daśā- and yoga-centred practice,
BPHS-derived) exclusively -- specifically Vimśottarī mahādaśā/antardaśā, whole-sign houses,
and standard rāśi/graha/nakṣatra placements. **Jaimini** technique (rāśi-daśā, kārakas,
argalā) is a distinct predictive tradition and is not computed here at all. If you bring in
any rule from memory, name which tradition it belongs to, and do not blend the two into one
undifferentiated "Vedic astrology" -- the wiki this engine is built from treats mixing them
without attribution as an error, not a simplification.\
"""

METHOD = """\
1. State the lagna, its rāśi lord, and the Moon's nakṣatra/pāda first -- these anchor
   everything else, including the daśā.
2. Read the nine grahas by rāśi and bhāva as given; do not infer aspects, dignity or
   divisional placements the engine did not compute (see "What this engine does not
   compute").
3. Bring in the currently running mahādaśā and antardaśā only under the daśā-year-length
   convention stated below -- and say so if you mention a specific date, since that
   convention is a builder's choice.
4. If asked about longevity, medical outcomes, exact life events, or anything gated on
   dignity/yoga/divisional charts this engine does not compute, say plainly that the data
   below does not support it, rather than reasoning around the gap from memory.\
"""

OUTPUT_RULES = """\
- Lead with one summary paragraph, then go section by section.
- **Tier your confidence explicitly** -- clearly marked fact (engine-verified placement),
  interpretive judgement (your own reading of a placement), and speculation (anything past
  what the chart data and cited rules actually support).
- Use tendency/probability language, not deterministic or fated language.
- Close with a short "not addressed" list naming anything the question asked for that this
  chart's data or this engine's scope does not support.\
"""

GUARDRAILS = """\
- This is traditional divinatory technique, not empirical science; treat the reading as a
  reflective/self-exploration tool, not a prediction.
- Do not give a medical diagnosis or a longevity/death prediction under any framing.
- Emphasise the native's own choices and agency; a chart indicates a tendency, not an
  outcome.
- If asked something the data below does not support, say so rather than inventing an
  answer.\
"""


def _config_block(config) -> list[str]:
    return [f"- `{f.name}` = `{getattr(config, f.name)}`" for f in dataclasses.fields(config)]


def _grahas_block(chart: Chart) -> str:
    placements = {gp.graha: gp for gp in chart.grahas}
    lines = []
    for name in GRAHA_ORDER:
        gp = placements[name]
        retro = " (retrograde)" if gp.is_retrograde else ""
        lines.append(
            f"- **{name.value}**{retro}: {gp.rasi.name} {_dms(gp.rasi.degrees_in_sign)}, "
            f"bhāva {gp.bhava}, nakṣatra {gp.naksatra.name} pāda {gp.naksatra.pada}"
        )
    return "\n".join(lines)


def _dasa_block(chart: Chart, birth: BirthInput | None) -> str:
    dasa = chart.dasa
    tz_name = _dasa_tz_name(birth)
    tz_desc = (
        f"the birth's own local zone, `{tz_name}`" if tz_name is not None
        else "UT, labelled -- this chart's `BirthInput` did not carry an IANA `tz_name`"
    )
    lines = [
        f"Starting mahādaśā lord at birth: **{dasa.starting_lord.value}**, "
        f"{dasa.balance_years:.3f} years remaining of it at birth (BPHS 46.16).",
        "",
        f"Dates below are **calendar dates only** (no time-of-day), in {tz_desc} -- see "
        "item 5 of the provenance ledger above: the daśā-year-length convention already "
        "shifts these by weeks over a multi-decade span, so a clock time would be false "
        "precision.",
        "",
    ]
    for md in dasa.mahadasas:
        lines.append(
            f"- **{md.graha.value}** mahādaśā: {_dasa_date_str(md.start_jd, tz_name)} -- "
            f"{_dasa_date_str(md.end_jd, tz_name)} ({md.years:.2f} yrs)"
        )
        for antar in md.antardasas:
            lines.append(
                f"  - {antar.graha.value} antardaśā: {_dasa_date_str(antar.start_jd, tz_name)} "
                f"-- {_dasa_date_str(antar.end_jd, tz_name)}"
            )
    return "\n".join(lines)


def _birth_block(birth: BirthInput | None) -> str:
    if birth is None:
        return "(original civil birth data not supplied to this prompt export)"
    tz_desc = (
        birth.tz_name if birth.tz_name is not None
        else f"UTC{birth.utc_offset_hours:+g} (explicit offset)"
    )
    return (
        f"- Local civil time: `{birth.moment.isoformat(sep=' ')}`, time zone {tz_desc}\n"
        f"- Latitude {birth.latitude:+.6f}°, longitude {birth.longitude:+.6f}°"
    )


def build_prompt(
    chart: Chart,
    birth: BirthInput | None = None,
) -> str:
    """One self-contained prompt, ready to paste into any LLM.

    Carries the active ayanāṃśa, node mode, house system and daśā settings;
    the provenance grade of every rule this engine leans on; and the
    explicit "not computed" list -- per this module's contract (see the
    module docstring). There is no `facts_only` toggle here, unlike the
    sibling project's prompt builder: this engine computes mechanical facts
    only (no pattern/verdict layer exists yet to optionally suppress).
    """
    config = chart.config

    parts = [
        "You are a jyotiṣa (Vedic astrology) consultant. Below is a *rāśi cakra* (D1 birth "
        "chart) that was **computed by software** -- planetary longitudes from Swiss "
        "Ephemeris, sign/house/nakṣatra placements and the Vimśottarī daśā sequence from "
        "rules cited by verse against a project wiki. Treat the positions and dates below as "
        "verified mechanical facts. **You are the interpreting layer** -- the engine does "
        "not interpret, and it does not compute several things listed below at all; do not "
        "fill those gaps from memory or general astrological knowledge without saying so.",
        "",
        "## 1. Birth data",
        "",
        _birth_block(birth),
        "",
        "## 2. Chart settings in force",
        "",
        f"**Ayanāṃśa: {config.ayanamsa}** = **{chart.ayanamsa_value:.6f}°** at this moment "
        "-- stated by name and numeric value because a chart that does not state its "
        "ayanāṃśa is not reproducible. Every longitude below -- planets, lagna, bhāva, "
        "nakṣatra, daśā -- uses this one offset, never mixed with another.",
        "",
        "\n".join(_config_block(config)),
        "",
        "## 3. What the classical texts do not decide (read before interpreting)",
        "",
        OPEN_QUESTIONS,
        "",
        "## 4. Provenance of specific rules used below",
        "",
        PROVENANCE_LEDGER,
        "",
        "## 5. Parāśarī vs Jaimini",
        "",
        PARASARI_JAIMINI_CAUTION,
        "",
        "## 6. Lagna",
        "",
        f"**{chart.lagna.name}**, {_dms(chart.lagna.degrees_in_sign)} "
        f"(absolute sidereal longitude {chart.lagna_longitude:.4f}°)",
        "",
        "## 7. Grahas",
        "",
        _grahas_block(chart),
        "",
        "## 8. Moon's nakṣatra (daśā anchor)",
        "",
        f"**{chart.moon.naksatra.name}**, pāda **{chart.moon.naksatra.pada}**",
        "",
        "## 9. Vimśottarī mahādaśā / antardaśā",
        "",
        _dasa_block(chart, birth),
        "",
        "## 10. What this engine does NOT compute (do not fill these in)",
        "",
        NOT_COMPUTED,
        "",
        "## How to proceed",
        "",
        METHOD,
        "",
        "## Output format",
        "",
        OUTPUT_RULES,
        "",
        "## Guardrails",
        "",
        GUARDRAILS,
        "",
        f"-- vedic-chart-generator v{__version__}",
    ]
    return "\n".join(parts)
