# Chart intents (Team Lead, 2026-06-07)

Named purposes driving collection. Captured during setup; the Work Grill turns these into PRD material. Not a spec.

## 1. Continuous Performance chart (2006 →)
All teams plotted as a running trend over time using a simple scoring algorithm: **+3 for a win, +1 for a draw, −3 for a loss**, accumulated continuously.

Open questions for the Work Grill:
- "All teams" — the full Comparison Cohort, or PL clubs only?
- Continuous across seasons (one unbroken line 2006–26) or reset per season?
- League fixtures only, or all competitive fixtures?

## 2. Starting XI cost per game (over time)
Per match: the sum of transfer fees paid for the 11 starting players. Plotted over time.

## 3. Named squad cost (2006–26)
Same as #2 but for the full named matchday squad, over time.

## 4. Raw + normalized by-season transfer values
Charts 2–3 (and net-spend views) rendered two ways:
- **Raw** — actual fees.
- **Season-normalized** — per season, the highest fee anyone paid is set to 100 and 0 stays 0 (pure linear scale). Shows spending relative to the market of that season, not just absolute amounts. This is a named era adjustment per the era-honest philosophy.
- Transfer income (player sales) is scaled by the **same per-season denominator** so normalized net spend stays mathematically valid.

Terminology to resolve in the Work Grill: "incoming transfer" is ambiguous — player coming in (money spent) vs. money coming in (player sold). Root tables need an unambiguous pair, e.g. **Fee Paid** / **Fee Received**.

## Root data these intents demand
- Per-match starting XI and named matchday squad (bench included) — for every club being charted
- Per-player transfer fees with dates (paid and received)
- All competitive results with dates (for the running-score series)
