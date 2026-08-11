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
   the daśā year-length convention, dignity's triple-sourced exaltation
   degrees (with Jupiter's named exception), the BJ/BPHS mūlatrikoṇa
   divergence, both dṛṣṭi systems' grading (and the nodes' exclusion from
   both), and the ṣoḍaśavarga scope (thirteen computed, three refused) --
   each graded the way the wiki grades it (`engine`/derived/emended/
   standard-practice/high/medium/unconfirmed), not silently presented as
   scripture.
3. **What the engine does not compute at all** -- *now* only **yoga**,
   **aṣṭakavarga** and **āyurdāya** (dṛṣṭi, dignity and ṣoḍaśavarga moved out
   of this list once `chart.py` was wired to compute them; see sections 10-13
   below and item 2's provenance flags for their scope and caveats) -- from
   chart-calculation-pipeline.md's "What this domain still owes a builder".

Also carried: the domain-wide caution (`_domain.md`) that Parāśarī and
Jaimini are two distinct predictive traditions that must never be blended,
and that a rule sourced to one must be named as such.
"""

import dataclasses
import datetime
import zoneinfo

from . import __version__
from . import fragility as _fragility
from .dasa import jd_to_datetime
from .rasi import RASI_NAMES
from .sodasavarga import VARGA_NAMES
from .types import GRAHA_ORDER, BirthInput, Chart, Graha

__all__ = [
    "build_prompt",
    "FOCUS_AREAS",
    "CALIBRATION",
    "CITATION",
    "COUNTER_EVIDENCE",
    "NOT_COMPUTED",
    "NOW_COMPUTED_NOTE",
    "OPEN_QUESTIONS",
    "PROVENANCE_LEDGER",
]

# Topic scoping, matching the sibling projects' focus lists. A whole-life
# reading is where a model waffles most; naming the bhāvas and kārakas that
# bear on one question narrows both the answer and the room for invention.
FOCUS_AREAS = {
    "temperament": "Lagna and its lord, the Moon's rāśi and nakṣatra -- disposition, not fate",
    "career": "10th bhāva and its lord, grahas in it and aspecting it, Sun and Saturn as kārakas",
    "wealth": "2nd and 11th bhāvas and their lords, Jupiter and Venus as kārakas",
    "relationship": "7th bhāva and its lord, Venus as kāraka, grahas aspecting the 7th",
    "education": "4th and 5th bhāvas and their lords, Mercury and Jupiter as kārakas",
    "health": "6th bhāva, lagna lord's strength -- lifestyle framing only, never diagnosis",
    "timing": "Which mahādaśā/antardaśā windows bear on the questions above, and why",
}

DEFAULT_FOCUS = ("temperament", "career", "wealth", "timing")

# The three requirements below are not jyotiṣa. They exist because a model
# handed a full chart tends to assert without naming the placement it read,
# to collect only confirming significations (with nine grahas, twelve bhāvas
# and a daśā sequence, something supports any claim), and to speak only about
# the future -- the one part nobody can check.
CITATION = """\
- **Every claim names its evidence**: the bhāva, the graha and rāśi, the dignity, the dṛṣṭi
  or the daśā period it rests on -- and, where a rule is involved, the verse from the
  provenance ledger above (`BJ x.yz`, `BPHS x.yz`).
- Anything drawn from general astrological reading rather than from this chart's data must
  open with **"Inference:"** and must not be listed alongside engine-verified placements.
- Nothing in "What this engine does NOT compute" may be supplied from memory and then used
  as evidence.\
"""

COUNTER_EVIDENCE = """\
- **Every major conclusion carries its strongest counter-indication** from the same chart:
  a contrary dṛṣṭi, a debilitated lord, an unhelpful daśā, a bhāva that argues the other way.
  Then say why you still hold the reading.
- If there genuinely is none, write **"no counter-indication found"** -- do not simply omit
  the step.
- Where the evidence is evenly balanced, say **"undetermined"** rather than forcing a verdict.\
"""

CALIBRATION = """\
- Close with a section titled **"Checkable past windows"**: three to five statements about
  mahādaśā/antardaśā periods that have **already elapsed**, each giving the date range, the
  area of life (education, career, relocation, relationships, finances) and the placement it
  rests on.
- Make them specific enough to be judged true or false. "A period of ups and downs" is not.
- State plainly that this is a calibration: if the past windows do not match the person's
  actual life, predictions made the same way deserve the same discount.
- Nothing about death, longevity or medical outcomes belongs here (see the guardrails).\
"""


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
  months over a multi-decade span.
- **Dignity (ucca/nīca/mūlatrikoṇa/svakṣetra) -- unusually well-attested, with one named
  exception.** The classical seven's exaltation degrees are **triple-sourced**: BJ 1.13's
  word-numerals, independently corroborated digit-for-digit by Iyer's 1885 translation, and
  independently restated in BPHS's own word-numerals at BPHS 3.49-50 -- agreement across three
  independent readings is unusually strong for this domain. Two exceptions are carried through
  rather than smoothed over: **Guru (Jupiter)'s BPHS word is `bphs_confidence: unconfirmed`**
  -- BPHS 3.50's word *akṣāḥ* (expected value 5) more commonly encodes 2 in the bhūta-saṃkhya
  conventions the wiki author knows, so Jupiter's 5° figure rests on BJ 1.13 + Iyer 1885 alone,
  not on this BPHS word; and **Maṅgala (Mars) and Śukra (Venus) are `medium`-confidence**
  multiplicative word-numeral decodings on both the BJ and BPHS side (e.g. *manu-yuk* read as
  14x2=28). Rāhu/Ketu have a narrower, BPHS-46.35-36-only treatment (sign only, no degrees, no
  debilitation at all) and never reach `svakṣetra` even though BPHS records an own-house sign
  for them, because that fact sits in the daśā chapter (not the main dignity chapter), is more
  weakly sourced than the classical seven's BJ 1.06 lordship, and BPHS itself records a
  disputed *kenacit* ("according to some") alternate for it.
- **Mūlatrikoṇa -- a real BJ/BPHS divergence, not a gap.** BJ 1.14 names the mūlatrikoṇa sign
  for each of the seven classical grahas and stops there; BPHS 3.51-54 alone additionally gives
  a degree-arc within that sign. This chart's `mulatrikona_source` setting (below) decides
  which reading is in force -- `"bphs_arc"` (**default**, BPHS's finer degree-arc, distinguishes
  mūlatrikoṇa from svakṣetra within the sign for the five grahas where they coincide) or
  `"bj_sign"` (BJ's coarser whole-sign reading, which assigns the entire sign to mūlatrikoṇa and
  never reaches svakṣetra there for those same five grahas). Treat this as two legitimate,
  disagreeing readings, not a bug in either -- and never silently switch between them mid-reading.
- **Dṛṣṭi (aspect) -- two structurally separate systems, never to be merged.** **Graha-dṛṣṭi**
  (BJ 2.13, `confidence: high`) is corroborated by BPHS 26.03-04, which credits the rule to
  *pūrvācāryaiḥ* ("earlier teachers") rather than claiming it as new -- a rare point of
  agreement between the two texts in a domain where they usually diverge. BPHS's own
  degree-precise *ati-sphuṭā* refinement (26.05b-26.12) is **deliberately not implemented**
  (graded `confidence: low` on the wiki -- a dense, multi-case numeric formula it declined to
  reconstruct rather than risk a wrong digit). **Rāśi-dṛṣṭi** (BPHS ch. 8 only, `confidence:
  medium`, the wiki's own reconstruction from the general principle plus the ch. 8
  *dṛṣṭi-cakra* diagram, not a verse-by-verse enumeration) has **no Bṛhajjātaka counterpart at
  all** and carries a **Jaimini affinity** -- an editorial characterisation on the wiki, *not*
  BPHS ch. 8's own label for itself (BPHS never uses the word "Jaimini" in that chapter).
  Per section 5's Parāśarī/Jaimini caution, treat graha-dṛṣṭi and rāśi-dṛṣṭi below as two
  different traditions' answers to "does X aspect Y" -- **they can disagree outright** -- and
  never average or merge them into one aspected/not-aspected verdict. **Neither system computes
  an aspect for Rāhu/Ketu**: no dṛṣṭi verse in either text names the nodes, and this engine does
  not extend the classical seven's rule to them by inference.
- **Vargas (divisional charts) -- three are refused, not merely unimplemented.** Of the sixteen
  vargas BPHS 6.03-04 names, this engine computes thirteen and **refuses** D3, D27 and D60 with
  an explicit error naming the specific unparsed word in each case (D3: BPHS 6.07-08's
  *carādiṣu* qualifier, unconfirmed whether it extends past movable signs; D27: BPHS 6.26's
  closing phrase, not confidently parseable into a starting-sign formula; D60: BPHS 6.33's
  divisor-word *yama-arka*, not independently decoded) -- these are genuine gaps the source
  recension leaves, not vargas this engine simply never got around to implementing. **D2 (horā)
  and D30 (triṃśāṃśa) report a graha lord, not a rāśi** -- BPHS 6.06/6.27 name which planet
  rules each division, and inventing a lord-to-sign mapping (as some modern software does) would
  be exactly the kind of uncited rule CLAUDE.md forbids; for D30 specifically, each of the five
  lords owns **two** signs, so any such mapping is modern convention, not text. This chart
  computes only the vargas listed under `vargas` in section 2 above -- see section 13 below for
  the results.\
"""

# --------------------------------------------------------------------------
# What the engine does not compute -- chart-calculation-pipeline.md's
# "What this domain still owes a builder", less the three items chart.py now
# computes (dṛṣṭi, dignity, ṣoḍaśavarga -- see sections 10-13 below and the
# provenance ledger above for their scope and grading). This list is
# contractual: it must name exactly yoga/aṣṭakavarga/āyurdāya and nothing the
# engine actually computes -- see tests/test_prompt.py.
# --------------------------------------------------------------------------
NOT_COMPUTED = """\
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

NOW_COMPUTED_NOTE = """\
Dṛṣṭi (both graha- and rāśi-dṛṣṭi), dignity and ṣoḍaśavarga (divisional charts) are now
computed by this engine -- sections 10-13 below -- each with the provenance grade stated in
item 2 above. They are deliberately absent from the "not computed" list in section 14: do not
treat their absence there as a reason to distrust or ignore the data in sections 10-13, and do
not treat their *presence* there as license to compute a dṛṣṭi/dignity/varga rule this engine
does not state (e.g. BPHS's ati-sphuṭā aspect, a D30 lord-to-sign mapping, or D3/D27/D60) --
stay within exactly what sections 10-13 give you.\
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


def _dignity_block(chart: Chart) -> str:
    placements = {d.graha: d for d in chart.dignity}
    lines = []
    for name in GRAHA_ORDER:
        d = placements[name]
        deepest = " (at the exact deepest-point degree)" if d.is_deepest else ""
        basis = f", mūlatrikoṇa basis: {d.mulatrikona_basis}" if d.mulatrikona_basis else ""
        lines.append(
            f"- **{name.value}**: {d.grade.value} ({RASI_NAMES[d.rasi_index]} "
            f"{_dms(d.degrees_in_sign)}){deepest}{basis}"
        )
    return "\n".join(lines)


def _graha_drsti_block(chart: Chart) -> str:
    casts = {c.graha: c for c in chart.graha_drsti}
    lines = []
    for name in GRAHA_ORDER:
        cast = casts[name]
        if not cast.aspects:
            reason = " (Rāhu/Ketu -- not named in any dṛṣṭi verse)" if name in (
                Graha.RAHU, Graha.KETU
            ) else ""
            lines.append(f"- **{name.value}** (in {RASI_NAMES[cast.source_rasi_index]}): none{reason}")
        else:
            targets = "; ".join(
                f"{RASI_NAMES[a.target_rasi]} ({a.strength.value:.2f})" for a in cast.aspects
            )
            lines.append(f"- **{name.value}** (in {RASI_NAMES[cast.source_rasi_index]}): {targets}")
    return "\n".join(lines)


def _rasi_drsti_block(chart: Chart) -> str:
    casts = {c.rasi_index: c for c in chart.rasi_drsti}
    lines = []
    for i in range(12):
        cast = casts[i]
        targets = ", ".join(RASI_NAMES[t] for t in sorted(cast.targets))
        lines.append(f"- **{RASI_NAMES[i]}** sees: {targets}")
    return "\n".join(lines)


def _vargas_block(chart: Chart) -> str:
    if not chart.vargas:
        return "(no vargas requested -- `vargas` in section 2 above is empty)"
    parts = []
    for vc in chart.vargas:
        name = VARGA_NAMES.get(vc.divisor, f"D{vc.divisor}")
        parts.append(f"**D{vc.divisor} ({name})**:")
        if vc.lagna.sign_index is not None:
            parts.append(f"- Lagna: {vc.lagna.sign_name}")
        else:
            parts.append(
                f"- Lagna: lord {vc.lagna.lord.value} (no rāśi reported -- BPHS names a graha "
                "lord for this division; see item 2's provenance ledger)"
            )
        for gvp in vc.grahas:
            p = gvp.placement
            result = p.sign_name if p.sign_index is not None else f"lord {p.lord.value}"
            parts.append(f"- {gvp.graha.value}: {result}")
        parts.append("")
    return "\n".join(parts)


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


def _fragility_block(frag) -> str:
    """The clock-error verdict, plus what the model must do about it.

    Stating the fragility without stating the consequence is useless: a model
    reads "structural" as background colour unless it is told that a reading
    resting on a placement in the changed list has to be marked down.
    """
    lines = _fragility.to_lines(frag)
    if frag.stable:
        lines.append(
            "- How to use this: the placements below hold across the errors tried, so a "
            "half-hour of clock error does not undo them. That is not the same as the birth "
            "time being right -- only that it is not load-bearing at this scale. Daśā dates "
            "are the exception: quote them as approximate windows, never to the day."
        )
    else:
        lines.append(
            "- How to use this: **any reading resting on a placement listed as changed must "
            "be marked down a tier and labelled 'depends on the exact birth time'.** Say "
            "plainly where a conclusion would not survive the other chart. If the birth time "
            "is genuinely uncertain, use the 'Checkable past windows' section below to work "
            "out which of the two charts fits the life actually lived."
        )
    return "\n".join(lines)


def build_prompt(
    chart: Chart,
    birth: BirthInput | None = None,
    focus=None,
    fragility=None,
) -> str:
    """One self-contained prompt, ready to paste into any LLM.

    Carries the active ayanāṃśa, node mode, house system and daśā settings;
    the provenance grade of every rule this engine leans on; and the
    explicit "not computed" list -- per this module's contract (see the
    module docstring). There is no `facts_only` toggle here, unlike the
    sibling project's prompt builder: this engine computes mechanical facts
    only (no pattern/verdict layer exists yet to optionally suppress).

    `focus` narrows the reading to named `FOCUS_AREAS` keys; `fragility` is an
    optional `fragility.Fragility`, and passing it is strongly preferred -- the
    lagna's rāśi turns over in about two hours and the navāṃśa in minutes, so
    for many births the whole reading rests on a clock nobody checked.
    """
    config = chart.config
    chosen = list(focus) if focus else list(DEFAULT_FOCUS)
    unknown = [k for k in chosen if k not in FOCUS_AREAS]
    if unknown:
        raise ValueError(
            f"unknown focus area(s): {unknown}; expected from {sorted(FOCUS_AREAS)}"
        )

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
        *([
            "## 5b. Birth-time fragility (computed, not estimated)",
            "",
            _fragility_block(fragility),
            "",
        ] if fragility is not None else []),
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
        NOW_COMPUTED_NOTE,
        "",
        "## 10. Dignity (ucca / mūlatrikoṇa / svakṣetra / nīca)",
        "",
        _dignity_block(chart),
        "",
        "## 11. Graha-dṛṣṭi (planetary aspect, BJ 2.13 / BPHS 26.03-04)",
        "",
        _graha_drsti_block(chart),
        "",
        "## 12. Rāśi-dṛṣṭi (sign aspect, BPHS ch. 8 only -- Jaimini-affiliated, "
        "do not blend with #11)",
        "",
        _rasi_drsti_block(chart),
        "",
        f"## 13. Vargas requested: {', '.join('D' + str(vc.divisor) for vc in chart.vargas)}",
        "",
        _vargas_block(chart),
        "",
        "## 14. What this engine does NOT compute (do not fill these in)",
        "",
        NOT_COMPUTED,
        "",
        "## What to cover",
        "",
        "\n".join(f"- **{key}**: {FOCUS_AREAS[key]}" for key in chosen),
        "",
        "## How to proceed",
        "",
        METHOD,
        "",
        "## Output format",
        "",
        OUTPUT_RULES,
        "",
        "## Evidence required",
        "",
        CITATION,
        "",
        "## Counter-evidence required",
        "",
        COUNTER_EVIDENCE,
        "",
        "## Checkable past windows (calibration)",
        "",
        CALIBRATION,
        "",
        "## Guardrails",
        "",
        GUARDRAILS,
        "",
        f"-- vedic-chart-generator v{__version__}",
    ]
    return "\n".join(parts)
