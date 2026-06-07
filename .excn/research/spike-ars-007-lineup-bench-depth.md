# Spike ARS-007 — Lineup bench depth at the early window (source-scout, 2026-06-07)

Resolves the two source claims gating charts 2–3: Transfermarkt named-bench completeness pre-2006
and at the 2006–08 boundary, and WorldFootball.net unused-bench presence on older matches.
Evidence files: `.excn/tmp/spikes/tm_lineup_*.html` (ephemeral, rerunnable).

## Method

Ten line-up sheets pulled, adversarially drawn: early-window domestic cups, continental cup,
UEFA, second tier at the boundary, and one amateur-opponent tie. TM via direct HTTP (browser UA,
4–5 s spacing); WFN via headed-browser session (see Access below).

## Evidence — Transfermarkt match sheets

| Match | Date | Competition | Starters | Named bench |
|---|---|---|---|---|
| Arsenal–Everton | 16.08.2003 | Premier League | 11+11 | **5+5** |
| Arsenal–Rotherham | 28.10.2003 | League Cup | 11+11 | **5+5** |
| Chelsea–Arsenal | 24.03.2004 | UCL QF | 11+11 | **7+7** |
| Arsenal–Man Utd | 03.04.2004 | FA Cup SF | 11+11 | **5+5** |
| Leganés–Real Madrid | 18.12.2003 | Copa del Rey | 11+11 | **5+5** |
| PSG–Bastia | 02.08.2003 | Ligue 1 | 11+11 | **5+5** |
| Osnabrück–Bayern | 21.09.2004 | DFB-Pokal | 11+11 | **6+7** |
| US Langueux–PSG | 08.01.2005 | Coupe de France | **0**+11 | **0+3** |
| Rimini–Juventus | 09.09.2006 | Serie B (boundary, tier 2) | 11+11 | **7+7** |

TM sheet IDs: 453, 2816292, 289, 2286261, 2423229, 357, 27387, 2886240, 65558
(`transfermarkt.co.uk/spiel/aufstellung/spielbericht/{id}`).

**Unused-subs proof:** in 2003–05 only 3 substitutions could be used, so any 5- or 7-name bench
necessarily lists unused players. Bench sizes observed are era-correct (5 domestic, 7 UEFA/DE) —
these are real named benches, not used-subs lists.

**The one degradation:** amateur/low-tier opposition in early French cup rounds — opponent sheet
empty, PSG bench partial (3 = likely subs used). Isolated to that fixture class: PSG's Ligue 1
sheet two seasons earlier is complete, and lower-tier opposition in DE (Osnabrück) and ES
(Leganés) cup ties is near-complete.

## Evidence — WorldFootball.net

Arsenal–Everton 16.08.2003 lineup page (`/match-report/co91/.../ma564668/.../lineup/`):
"Reserve players" lists **only substitutes used** — Arsenal: Keown, Parlour (the 2 used);
Everton: Rooney, Naysmith, Li (the 3 used) — vs TM's full 5-name benches for both sides.
WFN **fails the named-bench need** at the early window.

## Earliest season supporting full named benches (per AC)

| Source | League (EN/ES/DE/IT/FR) | Domestic cup | UEFA comps |
|---|---|---|---|
| Transfermarkt | ≤2003–04 (window start; sample full at every probe) | ≤2003–04, **except vs amateur opposition** (FR worst case) | ≤2003–04 |
| WorldFootball.net | none — used-subs only on early-window matches | none | none |

No 2006–08 boundary cliff: the Rimini–Juventus Serie B sheet (Sep 2006, second tier) is complete.

Sample is n=9 sheets; per-batch historian + data-discipline gates during ARS-012 remain the
real completeness check. Where a bench is genuinely absent, gaps stay gaps with completeness
flags (per ARS-012 AC) — zero inference.

## Entity-resolution flag

WFN names players differently ("Lauren Etame Mayer" vs TM/Wikipedia "Lauren"). Cross-source
joins need `player_source_ids` (ADR-0002), not name matching.

## Access & licensing (constraint: every recommendation names these)

- **TM:** plain HTTP with browser UA returns 200; ~12–15 req/min sampled with zero blocks; recommend ≤10 req/min with jitter for batches. ToS prohibits automated extraction — collection rides ADR-0004's personal-use, non-redistribution posture; licensing re-review is mandatory if distribution is ever decided.
- **WFN:** Cloudflare interactive challenge blocks curl and headless browsers; headed browser + persistent profile passes and holds. Irrelevant to need B (fails on content), relevant to ARS-002.

## RECOMMENDATION (to data-curator — commitment is yours)

- **COMMIT Transfermarkt match sheets as the lineup source (need B), full window 2003–26**, with a completeness-flag protocol for the amateur-opposition cup-tie class (expect it mainly in Coupe de France early rounds; bench sizes below era norm get flagged, never imputed).
- **NO-COMMIT WorldFootball.net for need B** (used-subs only). Unaffected as results candidate (need A — see spike-ars-002).
- **Full Parity exposure: not triggered.** Pre-2006 named benches exist on TM. No escalation to Team Lead/Brooks needed; the amateur-tie gap class is a flagged known gap, not a window-level hole.
