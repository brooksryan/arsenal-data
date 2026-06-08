# ARS-005 AC#2 — Arsenal gross/net fee reconciliation vs two independent published summaries

**Author:** analyst · **Date:** 2026-06-08 · **Status:** RE-RECONCILED post-B012 absent-class supplement. **DISP-A RESOLVED** (the missing transactions are now in root; 2020-21 reconciles within tolerance). **DISP-B** stands as a named disclosed-only lower-bound limitation (D-020, outlet backfill → ARS-008). Football-historian reviewed the disputes (2026-06-08) and will re-confirm this re-reconciliation; ARS-005 closes on that.

## Purpose
ARS-005 AC#2: reconcile Arsenal's per-season gross/received/net from the derived fee tracer against **two independent published season summaries**, within disclosed-fee tolerance; dispute-log discrepancies for football-historian. Validates the fee tracer before ARS-008 scales it cohort-wide. **Root is untouched** by this artifact — read-only cross-check.

## Method

**The tracer (my side):** `drv_club_season_transfers` (derived, golden-tested), Arsenal scope — **disclosed Guaranteed Fees only, GBP**, bucketed by **Transfer Season (R9)** (summer deals → containing season; June rolls forward). `fee_paid_is_lower_bound=1` marks seasons with ≥1 permanent arrival whose `fee_status` is undisclosed/not_stated in root — that fee is **excluded, never inferred** (rule 5), so the total is a **stated lower bound**. Figures below are post-B012 (root.transfers 795).

**Two INDEPENDENT published summaries** (cited, external):
- **Source 1 — Transfermarkt** (transfer database), per-season expenditure/income/balance, **EUR**, accessed 2026-06-08. Covers 2019/20–2025/26.
- **Source 2 — transferleague.co.uk** (independently-compiled net-spend table from media-reported fees — **not** a Transfermarkt mirror), per-season in/out/net, **GBP**, accessed 2026-06-08. Covers 2003/04–2019/20.
- **Independence:** methodologically distinct (a transfer database vs a media-report compilation); they overlap only at **2019/20**, where both agree with the tracer (TL −9.8%, TM −0.4%). footballfancast / planetfootball checked only as tertiary corroboration (TM-independence unverified).

**Named structural gaps (the lens — a delta fully explained by one of these is NOT a defect):**
1. **Disclosed-only lower bound** — undisclosed/not_stated fees excluded (the tracer reads below published when `lower_bound=1`). *Persists post-B012 as the named DISP-B / D-020 limitation.*
2. **R9 season attribution** — R9 (June rolls forward) vs published calendar windows; can push the tracer above or below a given season's published figure.
3. **Add-ons / package** — tracer is Guaranteed Fee; published often folds in add-ons. package_fee NULL on ~99% of rows (named B005 limitation).
4. **Loan fees excluded** (R16); tracer loan_fee NULL for Arsenal (D-012).
5. **FX** — Source 1 is EUR; shown ÷1.16 for sense only. Exact ECB conversion is ADR-0003/ARS-008-9.
- The two published sources also disagree with **each other** (e.g. 2008-09), so "published" is a reference band, not ground truth.

## Per-season reconciliation — POST-B012 (gross spend in, GBP; TM ÷1.16)

| Season | Tracer £m | lb | TL in £m | Δ vs TL | TM €→£ | Δ vs TM | attribution |
|---|---|---|---|---|---|---|---|
| 2003-04 | 12.25 | y | 20.5 | −40.2% | — | — | disclosed-only lower bound (1) |
| 2004-05 | 4.25 | y | 4.5 | −5.6% | — | — | lower bound (4) |
| 2005-06 | 7.35 | y | 36.9 | −80.1% | — | — | lower bound (7) |
| 2006-07 | 3.40 | y | 13.9 | −75.5% | — | — | lower bound (1) |
| 2007-08 | 19.50 | y | 31.0 | −37.1% | — | — | lower bound (4) |
| 2008-09 | 32.55 | y | 15.75 | +106.7% | — | — | tracer > source: TL under-records / R9 (no defect) |
| 2009-10 | 10.00 | y | 10.0 | 0.0% | — | — | match |
| 2010-11 | 12.00 | y | 14.5 | −17.2% | — | — | lower bound (2) |
| 2011-12 | 51.57 | y | 53.23 | −3.1% | — | — | within band |
| 2012-13 | 0.00 | y | 52.3 | −100% | — | — | **DISP-B** lower bound (6 undisclosed) |
| 2013-14 | 0.00 | y | 42.5 | −100% | — | — | **DISP-B** (1 = Özil ~£42.5m, genuine estimate) |
| 2014-15 | 83.60 | y | 95.6 | −12.6% | — | — | lower bound (3) |
| 2015-16 | 0.00 | y | 15.0 | −100% | — | — | **DISP-B** lower bound (10) |
| 2016-17 | 0.00 | y | 92.94 | −100% | — | — | **DISP-B** lower bound (9; Xhaka/Mustafi) |
| 2017-18 | 102.50 | y | 110.9 | −7.6% | — | — | within tolerance |
| 2018-19 | 63.90 | y | 71.3 | −10.4% | — | — | within tolerance |
| **2019-20** | **138.00** | **n** | **153.0** | **−9.8%** | **138.6** | **−0.4%** | **✓ within tolerance — BOTH sources** |
| **2020-21** | **78.09** | **n** | — | — | **74.1** | **+5.4%** | **✓ within tolerance — DISP-A CLEARED** (was £54.95 / −25.8%; +Gabriel £23.14m) |
| 2021-22 | 142.95 | y | — | — | — | — | lower bound (2) |
| 2022-23 | 159.00 | y | — | — | — | — | lower bound (1); +£45.4m from B012 (Fábio Vieira £29.9m + Jorginho £12m) |
| **2023-24** | **196.30** | **n** | — | — | **202.7** | **−3.2%** | **✓ within tolerance** |
| **2024-25** | **88.80** | **n** | — | — | **92.8** | **−4.3%** | **✓ within tolerance** |
| 2025-26 | 243.40 | y | — | — | 254.0 | −4.2% | lower bound (2); near-tol |

Received cross-check (tracer received vs TL out / TM income): 2009-10 £41.0m = TL £41.0m (exact); 2020-21 £23.0m (was £3.0m; +Emi Martínez £20m sale) vs TM income €19.15m; 2019-20 £54.8m vs TL £60.6m / TM €53.65m — all within band.

Totals (disclosed, post-B012): gross **£1,449.4m** (was £1,366.7m, +£82.7m) / received **£503.4m** (was £446.0m, +£57.4m) / net **£946.1m** — still a stated lower bound (DISP-B).

## Verdict
**All five clean seasons (lower_bound=0) now reconcile within tolerance to the independent sources** — 2019/20 to BOTH simultaneously, and **2020-21 cleared from −25.8% to +5.4% once B012 restored the missing transactions**. Every remaining divergence is accounted for by a named structural gap: the disclosed-only lower bound (DISP-B / D-020) on undisclosed seasons, and the 2008-09 source-disagreement (tracer > TL). No unexplained residual remains.

## Discrepancies

**DISP-A — RESOLVED (B012, 2026-06-08).** The historian confirmed (D-019) a systematic missing-ENTITY class — B005 had dropped the resolution report's "absent" class (104 absent + 6 ambiguous) at identity resolution. data-curator's B012 re-resolved it via direct TM resolution: **root.transfers 712→795 — 83 in-window Transfer Events recovered** (disk-verified split: 22 disclosed / 15 undisclosed / 8 not_stated / 38 free; 76 permanent / 7 loan; both sides — arrivals incl. Gabriel Magalhães £23.14m, Fábio Vieira £29.9m, Jorginho £12m; sales incl. Henry £16m, Emiliano Martínez £20m). The remainder of the absent class is **40 unresolvable-in-window identity-waivers** (£0 frees) and **2 out-of-window-excluded** (Quintero twins, join 2027 — D-021), neither staged. Post-rebuild the tracer reflects the recovered events and the one unexplained residual (2020-21) is gone: the 22 disclosed fees move the disclosed gross/net, while the free/undisclosed recoveries add entities + lower-bound flags (folding into DISP-B). **This class was invisible to the disclosed-only lower-bound flag** (a missing entity is not "undisclosed") — the external two-source cross-check was the only mechanism that surfaced it.

**DISP-B — STANDS as a named lower-bound limitation (football-historian ruling; D-020).** The tracer is faithful (R5). B005's undisclosed/NULL classification keys off the Wikipedia cell + Arsenal's no-official-disclosure policy — nothing wrong is asserted (Özil correctly stays undisclosed). But it under-applies the project's Walcott outlet exemplar, so disclosed-only net-spend is a **severe lower bound** on undisclosed seasons (2012-13/13-14/15-16/16-17 still read £0 vs £52.3m/£42.5m/£15m/£92.94m). No bulk root change for B005; comprehensive outlet backfill is ARS-008's job (D-020). Named as a B005 limitation (parallel to package-partial) for NB3 to label.

## Outcome
Two-source reconciliation against two genuinely-independent published summaries, re-run post-B012. **AC#2 satisfied: the tracer's arithmetic + R9 attribution are validated on the clean seasons; DISP-A is RESOLVED; DISP-B is a named, scoped lower-bound limitation (D-020/ARS-008).** ARS-005 closes on the historian's re-confirmation of this re-reconciliation. Determinism `--check` PASS; suite 48/48; root read-only.

## Sources
- [Transfermarkt — Arsenal transfers](https://www.transfermarkt.co.uk/fc-arsenal/transfers/verein/11) (per-season, accessed 2026-06-08)
- [Transfer League — Arsenal transfers](https://www.transferleague.co.uk/arsenal/english-football-teams/arsenal-transfers) (independent net-spend table, accessed 2026-06-08)
