# Spike ARS-002 — WorldFootball.net results spot-check (source-scout, 2026-06-07)

5-match spot-check per ADR-0004 before any commitment: all-competition coverage at 2003 depth
across the six cohort countries, schema consistency, access viability. football-historian
verified the five matches against independent sources (verdicts below, citations theirs).

## Access method & sustainable rate

- **Cloudflare interactive challenge blocks curl AND headless browsers.** Headed Chrome with a persistent profile passes immediately and the clearance holds for the session.
- ~30 page loads at 1 page / 3–5 s over ~20 min: zero blocks after the initial pass.
- **Collection shape:** one per-club-season "all-matches" page carries every competition with dates, rounds, H/A, layered scores → need A is ~18 clubs × 23 seasons ≈ **414 pages**, not 20k. Browser-paced, that's hours, not weeks.
- Site was redesigned: new URL scheme (`/teams/te127/arsenal-fc/vs2003-2004/all-matches/`, `/match-report/co91/...`). Old `/report/...` paths are dead — any tooling built on the old scheme needs rewriting.

## Per-country coverage verdicts (2003-04 probes)

| Country | League | Domestic cup at 2003-04 | Verdict |
|---|---|---|---|
| England | PL ✓ | FA Cup, League Cup, Community Shield all sectioned on club season page ✓ | ✅ full |
| Italy | Serie A ✓ (2020-21 probed too) | Coppa Italia 2003-04: full structure, 8 groups → two-legged final; archive ≥1998-99 | ✅ full |
| France | Ligue 1 ✓ | Coupe de France 2003-04 incl. regional rounds 9–10; archive reaches 1962-63 | ✅ full |
| Germany | (not probed; archive evidence) | DFB-Pokal 2003-04: 1. Round → Final complete | ✅ full |
| Spain | (not probed; archive evidence) | Copa del Rey 2003-04 present, archive ≥1985-86; round list rendered compressed (1.R, 2.R, R16…) — **flag for ARS-003 count reconciliation** | ✅ with flag |
| UEFA | UCL 2003-04: groups + knockouts, both legs per tie ✓ | — | ✅ full |

## The five adversarial matches — football-historian verdicts

1. **2003 Community Shield (shootout/super cup)** — WFN "L 3:4 (1:1, 1:1, 1:1) pso". **CORRECTED (structural):** scores right, but the Community Shield goes straight to pens at 90' — **no extra time exists**; WFN's third tuple element implies a 120' score that never happened. Pens 4–3 Utd (Howard saved Pirès) correct. *Cites: en.wikipedia.org/wiki/2003_FA_Community_Shield; ESPN gameId 107317.*
2. **FA Cup R5 + replay 2004-05** — **VERIFIED.** 19.02 Arsenal 1–1 Sheff Utd; replay 01.03 Bramall Lane 0–0 aet, Arsenal 4–2 pens; separate fixtures, exactly as WFN encodes. *Cite: rsssf.org/tablese/eng05.html.*
3. **UCL QF 2003-04 two legs** — **VERIFIED.** Chelsea 1–1 Arsenal (24.03, Gudjohnsen/Pirès); Arsenal 1–2 Chelsea (06.04, Reyes; Lampard, Bridge); agg 3–2. Legs stored as separate matches; progression never conflated. *Cite: rsssf.org/ec/ec200304det.html.*
4. **Juventus–Napoli 2020-21 (awarded, then annulled)** — **VERIFIED** chronology: no-show Oct 2020 → 3–0 award + 1-pt deduction → CONI annuls 22.12.2020 → played 07.04.2021, Juventus 2–1. WFN shows **only the final adjudicated state** — which historian confirms is the honest match-row encoding here (`result_type=played`); the annulled award belongs in the sanctions/annotation stream WFN cannot populate. Contrast class to watch: awards that STOOD (Inter–Milan 2005) — WFN won't mark those either. *Cites: ilsole24ore.com 22.12.2020; ESPN gameId 583135.*
5. **Coppa Italia 2003-04 two-legged final** — **VERIFIED.** Lazio 2–0 / 2–2, agg 4–2, two final fixtures as WFN shows. *Cites: en.wikipedia.org/wiki/2004_Coppa_Italia_final; sslaziomuseum.com.*

## Known limitations (parser/protocol rules these become)

1. **Phantom-ET tuple:** WFN's layered score `(a, b, c)` cannot be mapped to (HT, FT, AET) blindly — straight-to-pens competitions (Community Shield class) emit a third tuple with no 120' behind it. Parser needs per-competition format rules; historian gate catches strays.
2. **Award invisibility:** awarded/annulled results carry no marker — `result_type=awarded` rows and sanction annotations must come from historian-researched events (R4 anticipated this).
3. **Shootout W/L:** WFN classifies pso matches as W/L; our R4 scores them as draws — recompute from layers, never from WFN's letter.
4. **Neutral venues:** finals get an H/A flag anyway (2005 FA Cup final "H") — venue semantics need care.
5. **Name variants** ("Lauren Etame Mayer"): join on source-native IDs via player_source_ids, never names.

## Licensing/access (constraint: named on every recommendation)

Data © HEIM:SPIEL / worldfootball.net; no reuse grant, no API. Collection rides ADR-0004's
personal-use, non-redistribution posture; headed-browser access only; licensing re-review is a
mandatory gate if distribution is ever decided.

## RECOMMENDATION (to data-curator — commitment is yours)

**COMMIT WorldFootball.net as primary for need A (all-competition results, full window)**, under:
(a) the five parser/protocol rules above written into the collection pipeline; (b) cross-checks
per ADR-0004 — football-data.co.uk CSVs for league rows, Wikipedia for cup rows; (c) per-batch
football-historian gate. Fallback on no-commit remains Wikipedia season articles (issue note),
but nothing in this spike triggers it.
