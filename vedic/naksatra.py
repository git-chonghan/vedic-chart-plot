"""Step ⑦: longitude -> nakṣatra + pāda.

27 nakṣatras of 13°20', each of 4 pādas of 3°20'.

**Provenance -- do not cite a verse for "13°20'".** Per [[naksatra]], that
arithmetic is **derived/standard, not stated** in the Bṛhajjātaka: the word
*trayodaśa* ("thirteen") appears 0 times in a nakṣatra context in either
Bṛhajjātaka source or BPHS. What BJ 1.04 actually states is a *pāda-count*,
not a degree figure: each 30-degree rāśi comprises *nava-ṛkṣa-caraṇāḥ*
("nine asterism-quarters"), so 12 signs x 9 pādas = 108 pādas tile the 360
degree ecliptic, matching 27 nakṣatras x 4 pādas = 108. 360/27 = 13°20' and
13°20'/4 = 3°20' follow as elementary arithmetic from that count, not from any
degree-value the text itself gives -- [[naksatra]] marks this
`confidence: medium` for exactly that reason (the counting relationship is
`high` confidence; translating it into degrees is this page's own arithmetic).

**No 28th nakṣatra.** [[naksatra]] records a direct search for *abhijit*
(अभिजित्, the intercalary 28th nakṣatra some other texts use) in both
Bṛhajjātaka sources and BPHS: zero occurrences. BJ ch. 16 names exactly 27 and
stops. Do not add an abhijit branch here.

**Naming trap -- not this module's problem, but recorded per instructions.**
BJ ch. 16 names eight nakṣatras only by epithet (*mṛga*, *raudra*,
*bhaujaṅga*, *pitrya*, *bhāgya*, *jala-daiva*, *vaiśva*, *pauṣṇa*) and two only
as "the second" (of Phalgunī / Bhādrapadā) -- a lookup table keyed on modern
names alone would miss these when matching BJ's own words. This module keys
nakṣatras by zodiacal *index* (arithmetic on a longitude), never by
name-matching text, so the trap does not bite the computation here. The
epithets are carried in `NAKSATRA_BJ_EPITHET` below purely for provenance and
for any later module (markdown/prompt) that wants to cite BJ ch. 16 in its own
words.
"""

from .types import NaksatraPlacement

__all__ = [
    "NAKSATRA_NAMES",
    "NAKSATRA_SPAN",
    "PADA_SPAN",
    "NAKSATRA_BJ_EPITHET",
    "naksatra_of",
]

NAKSATRA_SPAN = 360.0 / 27.0  # 13 deg 20', derived -- see module docstring
PADA_SPAN = NAKSATRA_SPAN / 4.0  # 3 deg 20'

# BJ ch. 16's own walking order (Asvini -> Revati), IAST, per [[naksatra]]'s table.
NAKSATRA_NAMES = (
    "Aśvinī",
    "Bharaṇī",
    "Kṛttikā",
    "Rohiṇī",
    "Mṛgaśiras",
    "Ārdrā",
    "Punarvasu",
    "Puṣya",
    "Āśleṣā",
    "Maghā",
    "Pūrva Phalgunī",
    "Uttara Phalgunī",
    "Hasta",
    "Citrā",
    "Svātī",
    "Viśākhā",
    "Anurādhā",
    "Jyeṣṭhā",
    "Mūla",
    "Pūrvāṣāḍhā",
    "Uttarāṣāḍhā",
    "Śravaṇā",
    "Dhaniṣṭhā",
    "Śatabhiṣā",
    "Pūrva Bhādrapadā",
    "Uttara Bhādrapadā",
    "Revatī",
)

# The word BJ ch. 16 actually uses for each nakshatra, where it differs from
# the plain IAST name above -- None means BJ uses the plain name itself.
# Source: [[naksatra]], "The 27, in BJ ch. 16's own order, with name-variants".
NAKSATRA_BJ_EPITHET: dict[str, str] = {
    "Mṛgaśiras": "mṛga (\"deer\") -- short for mṛga-śiras, BJ 16.03",
    "Ārdrā": "raudra ṛkṣe (\"asterism of Rudra\") -- by presiding deity, BJ 16.03",
    "Āśleṣā": "bhaujaṅge (\"serpent\") -- descriptive, BJ 16.05",
    "Maghā": "pitrye (\"of the Pitṛs/ancestors\") -- by presiding deity, BJ 16.06",
    "Pūrva Phalgunī": "bhāgye (\"of Bhaga\") -- by presiding deity, BJ 16.06; "
    "\"pūrva\" only implicit, by contrast with the next verse's \"second\"",
    "Uttara Phalgunī": "dvitīya phālgunyām (\"the second Phalgunī\") -- ordinal, BJ 16.07",
    "Pūrvāṣāḍhā": "jala-daive (\"of the water deity\", Āpas) -- by presiding deity, BJ 16.11",
    "Uttarāṣāḍhā": "vaiśve (\"of the Viśvedevas\") -- by presiding deity, BJ 16.11",
    "Uttara Bhādrapadā": "dvitīyāsu (\"in the second [ones]\") -- ordinal, BJ 16.14",
    "Revatī": "pauṣṇe (\"of Pūṣan\") -- by presiding deity, BJ 16.14",
}


def naksatra_of(longitude: float) -> NaksatraPlacement:
    """The nakṣatra and pāda a sidereal `longitude` (degrees) falls in."""
    lon = longitude % 360.0
    index = int(lon // NAKSATRA_SPAN)
    if index == 27:  # pragma: no cover -- guards float rounding at 360.0
        index = 0
    offset_in_naksatra = lon - index * NAKSATRA_SPAN
    pada = int(offset_in_naksatra // PADA_SPAN) + 1
    if pada == 5:  # pragma: no cover -- guards float rounding at the nakshatra end
        pada = 4
    return NaksatraPlacement(index=index, name=NAKSATRA_NAMES[index], pada=pada)
