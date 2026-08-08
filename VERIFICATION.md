# Verification record

Evidence trail for the verification checklists in the project wiki
(`my-llm-wiki/domains/vedic-astrology/`). Each wiki `engine` page ends with a checklist
saying what must be cross-checked against an independent implementation before the page is
relied on. This file records what was actually done, so the claims are auditable rather than
asserted.

Last updated 2026-08-08, engine v0.1.0.

## Automated: `parity_check.py` vs `pyjhora` — PASS

2500 charts, two node modes, ten places, striding the full date range. **0 bug diffs.**

`pyjhora` is a Python port of JHora, written from P.V.R. Narasimha Rao's book rather than
from this project's wiki, so it is independent at the **rule** layer. It wraps Swiss
Ephemeris, so it is *not* independent at the astronomy layer — see the manual check below
for why that distinction matters.

This settled two questions the wiki explicitly deferred to an independent implementation:

| Question | Wiki status | Result |
|---|---|---|
| Vimśottarī Mercury = 17 years (BPHS 46.15) | Emended on internal evidence; "verify against another edition before a generator relies on it" | **AGREES.** All nine lords match, sum 120 |
| ÷ 9 count-from-Kṛttikā → starting lord (BPHS 46.13) | "check the ÷9 remainder convention against an independent implementation" | **AGREES 27/27**, verified by driving both engines across every nakṣatra |

Two residual items, adjudicated individually rather than waved through:

- **High latitude.** pyjhora's `ascendant()` hardcodes Placidus internally, which is undefined
  under a circumpolar sun; it raises for most Tromsø (69.65°N) samples. Our whole-sign houses
  need no cusp trigonometry and succeed at the same moments. Skipped and counted, not silenced.
- **One cusp coin-flip.** Auckland 2085-07-17: both engines put the Sun 0.78″ apart, on
  opposite sides of the Mithuna/Karkaṭa boundary. Classified by checking the underlying
  continuous longitude before trusting a categorical diff — a genuine rule bug would not
  vanish under that check.

## Manual: two-calculator cross-check — PARTIAL

`chart-calculation-pipeline.md` checklist item 1 asks for a complete chart cross-checked
against **two** independent public calculators at the same ayanāṃśa and whole-sign houses.
**One** was reachable (drikpanchang.com); the others (Prokerala, AstroSage) require
JavaScript form submission, and astro.com's terms prohibit automated access so it was not
attempted. **Treat item 1 as partially satisfied.**

Two charts, deliberately including a southern-hemisphere / negative-longitude case, since
coordinate sign conventions are a classic error source:

| Chart | Result |
|---|---|
| New Delhi, 1990-05-17 06:45 IST, 28.6139N 77.2090E | Lagna + all 9 graha signs **match**; degrees within 9–25″ |
| Santiago, 1985-11-23 14:20, 33.4489S 70.6693W | Lagna + all 9 graha signs **match**; degrees within 24–36″ |

Retrograde flags and the Moon's nakṣatra/pāda agreed in both. **No defect found.**

Every degree difference is explained, not tolerated:

- **A uniform per-chart offset across all seven non-node bodies** is the signature of an
  ayanāṃśa-formula difference, not a per-planet ephemeris error. drikpanchang states
  23.729306° where we compute 23.725884° — a 12.3″ delta that matches the observed graha
  offset almost exactly. Checked against **all 17** relevant `SE_SIDM_*` modes: none matches
  their value, and our plain `SE_SIDM_LAHIRI` is the **closest of all of them**. So this is
  two implementations of the same named ayanāṃśa differing slightly, not us being on a wrong
  variant. The delta is larger for 1985 than 1990, consistent with a rate-based formula
  difference growing with distance from the reference epoch.
- **A further ~24″ on Rāhu/Ketu** beyond that: mean-node polynomials vary slightly between
  implementations. Far below the ~1.15° mean-vs-true node gap that would indicate a real
  configuration mismatch.

**A third-party display bug worth knowing about:** drikpanchang's page *labelled* Santiago
1985-11-23 as "Timezone Offset: −04:00 (NOT observing DST)". Chile did observe DST on that
date. Its computed positions match ours to under an arcminute, which proves its backend
correctly used −03:00 and only the label is wrong — had it actually computed at −04:00, the
Moon would be ~0.5° out and the ascendant possibly a different sign entirely. Our engine
resolves that moment to 17:19:59 UT via `zoneinfo`/`tzdata`, which is the historical offset
actually in force.

## The gap that remains

Neither check gives **rule** corroboration on a demonstrably non-Swiss-Ephemeris astronomical
base. `pyjhora` wraps Swiss Ephemeris; drikpanchang does not document its backend. A shared
upstream assumption would therefore not surface in either check. This is a known, stated
limitation rather than an oversight.

Closing it would need either a second reachable public calculator (one manual web-UI lookup
is enough) or an engine built on an independent ephemeris.
