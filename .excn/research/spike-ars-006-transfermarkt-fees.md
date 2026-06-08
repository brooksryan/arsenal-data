# Spike ARS-006 — Transfermarkt fee histories + dispute precedence (source-scout, 2026-06-07)

Spot-check per ADR-0004 on TM per-player transfer histories and the fee dispute-precedence order
(official filing > reputable outlet > TM estimate), worked on five adversarial cases, plus the
CC0 transfermarkt-datasets coverage boundary. football-historian verified the outlet/official
layer (verdicts below, citations theirs). Working files: `.excn/tmp/spikes/`.

## Access method & sustainable rate

- **`/ceapi/transferHistory/list/{player_id}`** returns structured JSON: per-transfer date, season, from/to clubs, fee string, market value. Plain HTTP with a browser UA — no challenge, all 200s.
- ~15 requests at 4–5 s spacing, zero blocks. Recommend ≤10 req/min with jitter for batches.
- **Collection shape:** per-player histories, not per-deal pages → cohort window squads ≈ 3–5k player fetches. Feasible in days at polite pace.
- Fee strings need a small parser grammar: `€116.00m`, `free transfer`, `loan transfer`, `End of loan`, `-`, `?`, and embedded HTML (`Loan fee:<br /><i>€12.70m</i>`).

## CC0 transfermarkt-datasets boundary (sub-task; reported to data-curator 2026-06-07)

Arsenal 2003–08 squad sample: 72 distinct players from Wikipedia squad-statistics tables
(reconciles with stated totals, e.g. 34 used in 2003-04).

- **players table: 42/72 = 58% present** (2003-04: 35%, 2004-05: 53%, 2005-06: 62%, 2006-07: 66%, 2007-08: 79%). Absences = pre-2012 retirees (Henry, Bergkamp, Vieira, Campbell, Pires, Lehmann, Edu, Lauren…).
- **transfers table: unusable. 1/42 Arsenal arrivals present** (Mannone 2005) — and the asset fails even modern Arsenal: Özil, Aubameyang, Havertz, Rice, Saliba, Ødegaard, Gyökeres all absent. 40k rows global; upstream open bug "Massive data loss for the 2024/25 season" (dcaribou/transfermarkt-datasets#349).
- Consequence (adopted by data-curator): CC0 dump struck as Transfer Event seed; survives as player-identity spine only (player_ids for the 58% present, into player_source_ids per ADR-0002).

**Correction log (2026-06-07, surfaced by data-curator's B003 spine build; my recount confirms):**
initially reported 44/72 = 61%. Two false positives in my matching: (1) "Patrick Vieira" matched
the dump's only row of that name — tm:224852, born 1991, the NYCFC-era namesake; Arsenal's Vieira
(b. 1976) is absent. (2) "Edu" matched a dump row by name, but no dump "Edu" is born 1978;
Arsenal's Edu is absent. Lesson, stronger than my original mononym caveat: **a unique name match
is still wrong when the real player is absent and a namesake is present — DOB verification is
required on every match, not just ambiguous ones.** data-curator's collector now rejects
matches with DOB implying age <14 at earliest squad season; full per-mapping audit at
`data/raw/B003-ars-identity-spine-cc0/match_report.md`. football-historian is verifying the 42
under B003's gate; further movement routes back here.

## The five fee cases — precedence resolutions + historian verdicts

| Case | TM (ceapi) | Resolution under precedence | Verdict |
|---|---|---|---|
| **Caicedo→Chelsea 14.08.2023** | €116m | Outlets: £100m guaranteed + £15m add-ons = £115m package (British record). TM's number ≈ the **guaranteed** converted. | **VERIFIED** *(skysports 12939945; beinsports)* |
| **Mbappé→PSG 2017/18** | loan 31.08.2017; permanent €180m dated 01.07.2018 (18/19) | Outlets: loan w/ obligation; €145m guaranteed + €35m = €180m package. TM's number = the **package**. TM's two-row structure maps 1:1 onto R7's two linked events. | **VERIFIED** *(skysports 11014378; goal.com; SI)* |
| **Tevez→Man Utd 10.08.2007** | 2-yr loan from West Ham, "Loan fee €12.70m" | TPO: Utd paid ~£10m to the MSI-linked rights holders, **not West Ham** — West Ham received no fee (MSI paid WHU £2m for registration release). TM wrong on payee AND figure (€12.7m matches nothing disclosed). Encode: payee=third_party annotation, fee_status=undisclosed, outlet-reported £10m. | **CORRECTED** *(Wikipedia Tevez; stefanborson.substack arbitration detail; danielgeey.com)* |
| **Walcott→Arsenal 20.01.2006** | €10.5m flat | Officially undisclosed; outlets: £5m initial rising to £12m on milestones. TM's flat number matches **neither layer** (£5m≈€7.3m, £12m≈€17.5m at Jan-06 FX) — a TM blend. Guaranteed=£5m (outlet), Package=£12m (outlet), fee_status=undisclosed. | **VERIFIED** as the undisclosed exemplar *(Wikipedia Walcott; beinsports)* |
| **Pépé→Arsenal 01.08.2019** | €80m | Dual-reported €80m/£72m, instalments, club record at the time. As-sourced currency per R8: EUR headline consistent; GBP cross-noted. | **VERIFIED** *(itv.com 01.08.2019; Wikipedia Pépé)* |

## Workability verdict on the precedence order

The order works — every case resolved deterministically. But the spike sharpens what TM **is**:

- **TM's single fee figure is structurally inconsistent**: guaranteed for Caicedo, package for Mbappé, an unattributable blend for Walcott, wrong payee for Tevez. It is a baseline estimate, never a structure source.
- **TM's transfer-row structure is reliable**: loan / end-of-loan / free / permanent rows and dates checked out in all five cases (incl. the R7 two-event Mbappé shape). Use TM for event skeleton + dates + fee baseline; the **outlet layer is mandatory** for structured, undisclosed, record, or TPO deals.
- Official filings are rarely public; in practice the order operates as outlet > TM, with filings as occasional trump (club accounts).
- Historian's cross-cutting note (mirrors ARS-002's A1): WFN fabricates a structural layer, TM flattens one — both pass for dates/headline values, neither is trustworthy for structure without the layer above it. ADR-0004's precedence earning its keep.
- Schema note for data-curator: B3 suggests the annotation stream should carry **payee identity** for TPO cases, not just a TPO flag (R6 already mandates the flag).

## Licensing/access (constraint: named on every recommendation)

TM ToS prohibits automated extraction; no licensed bulk channel. Collection rides ADR-0004's
personal-use, non-redistribution posture; licensing re-review mandatory before any distribution
decision. CC0 dump (identity spine) is CC0-1.0 — clean.

## RECOMMENDATION (to data-curator — commitment is yours)

**COMMIT Transfermarkt per-player transfer histories (ceapi) as fee primary for need C, full
window**, under: (a) TM as event-skeleton + baseline only — outlet cross-check mandatory for
structured/undisclosed/record/TPO deals, per-batch historian gate; (b) the fee-string parser
grammar above; (c) CC0 dump demoted to player-identity spine (already adopted). Wikipedia/BBC
remain the standing cross-check layer per ADR-0004.
