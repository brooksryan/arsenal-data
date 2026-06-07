# Work Grill 001 — Chart-intent rulings (Team Lead, 2026-06-07)

Grill participants: Team Lead (primary information provider), analyst, data-curator, football-historian, source-scout. Inputs: `.excn/research/chart-intents.md`, four teammate grill responses. These rulings feed PRD-001; hard-to-reverse decisions are recorded as ADR-0001…0005.

## Rulings

**R1 — Cohort scope.** "All teams" = the full 18-club Comparison Cohort. One dataset; chart-level filtering is a render decision. (All four teammates concurred; Full Parity already mandates the collection.)

**R2 — Accumulation.** The Continuous Performance Score accumulates from the opening 2006–07 fixtures with no per-season reset — one unbroken line per club through June 1, 2026. The notebook publishes a per-match rolling-average companion series as the named control for volume conflation, and labels the start at 2006–07 as a chart choice, not a data boundary. The chart is labeled results-based, never "points."

**R3 — Fixture scope.** All competitive fixtures, from an enumerated competition whitelist: league (including lower tiers during relegation seasons — Juventus Serie B 2006–07, Leicester League One 2008–09), domestic cups and league cups, European competitions including qualifying rounds and the 2006 Intertoto Cup, domestic and UEFA super cups, the Club World Cup (including the 2025 expanded edition), and promotion play-offs. Competition and tier are tagged per match in root; league-only is a render-time filter. No tier weighting in v1 — the tier field makes weighting an analyst decision later.

**R4 — Result semantics.** The after-extra-time result is the match result (ET win = win). Shootout-decided matches are draws (+1/+1) with the shootout winner stored separately — the alternative scoring stays recomputable. Root stores FT, AET, and penalty scores as separate as-sourced fields plus `result_type` ∈ {played, awarded, abandoned, suspended_resumed, replay}. Abandoned-unrestaged fixtures do not score; awarded matches score as the awarded result, flagged; suspended/resumed matches attribute to kickoff date; FA Cup replays are separate fixtures; two-legged tie progression is stored apart from match results and never enters the score. Points deductions and sanctions are stored as separate events and annotated — they never touch the score. (ADR-0001)

**R5 — Transfer grain.** Root stores one row per Transfer Event (player, from-club, to-club, dates, type, fees). Fee Paid / Fee Received are directional derived views per club. "Incoming/outgoing transfer" is banned from schemas. (ADR-0002; data-curator's refinement accepted.)

**R6 — Fee semantics.** Two as-sourced fee fields: Guaranteed Fee and Package Fee (guaranteed + maximum add-ons); charts default to Guaranteed, named as such. `fee_status` ∈ {disclosed, undisclosed, free, academy, not_stated} distinguishes "source says undisclosed" from "source silent." `transfer_type` covers permanent / loan / loan-with-obligation / end-of-contract / academy promotion / swap; swap, third-party-ownership, and accounting-driven valuations are flagged with annotation. (ADR-0002)

**R7 — Date attribution.** Transfer Events are dated by agreement. Loan-with-obligation structures are two linked events, with the permanent fee dated at conversion (Mbappé→PSG: loan 2017–18, permanent 2018–19). Structure is always flagged. (ADR-0002)

**R8 — Currency.** Root stores as-sourced amount + ISO currency, never converted at ingest. Derived converts to EUR at the ECB daily reference rate on the agreement date; the FX rule is named next to every converted metric. (ADR-0002/0003)

**R9 — Transfer Season.** A derived classification with one named rule: summer-window transfers fund the following season (a June 2025 CWC-window signing is 2025–26); winter-window transfers fund the season under way; out-of-window dates fall to the July 1–June 30 containing season. This rule defines the normalization denominator pool, so it is singular and immutable per the one-denominator standard.

**R10 — Normalization.** Per Transfer Season: the cohort-max Guaranteed Fee (EUR-converted) = 100, 0 stays 0, pure linear. Fee Received is scaled by the same denominator — algebra confirmed: N̂ = 100·(P−R)/D, a pure rescale, so normalized net spend stays valid. Normalized values are within-season only, never accumulated across seasons. The denominator lives in its own derived table with provenance and the setting transfer named. The scale is named "cohort-max," never "market max" (Hulk→Zenit 2012–13 likely out-paid the cohort). (ADR-0003)

**R11 — XI / squad cost.** Spell-scoped: each named player contributes the Guaranteed Fee of his most recent permanent Transfer Event into the fielding club before the match date (re-signings use the new fee; prior clubs' fees are irrelevant by definition). Academy and free = a sourced 0; loanees = 0, flagged, loan fees excluded — the metric is named "permanent-fee cost"; undisclosed = null, making totals stated lower bounds with an n-known coverage flag. Named squad size is published alongside (bench drift 5→7→9 named subs).

**R12 — Pre-Window Fees.** The Transfer Event is collected for every player appearing in any window lineup, regardless of transfer date — without this, charts 2–3 are systematically understated for roughly a decade (Henry 1999, Zidane 2001, Ferdinand 2002). Pre-window Cohort-Max Denominators are sourced directly as researched per-season facts with provenance — never derived from our survivor-biased partial pre-window fee set. (ADR-0005)

**R13 — Normalized XI cost.** Each player's fee is normalized by its own purchase Transfer Season's denominator, then summed — era-honest: each fee is measured against its own market. The match-season variant is rejected as the default (it reprices history by the wrong market) but remains computable.

**R14 — Purpose of 2003–06 batches.** The Coverage Window + Full Parity clause of the mission is itself the named purpose for baseline batches predating chart 1's 2006 start; batches cite it as such.

**R15 — Sourcing posture.** Open-licensed seeds first (CC0 transfermarkt-datasets 2012→, football-data.co.uk league CSVs, Wikipedia CC BY-SA for cups and fee cross-checks); targeted, rate-limited scraping of WorldFootball.net and Transfermarkt fills the gaps under a personal-use, non-redistribution posture — viable only because distribution is an explicitly deferred decision; licensing re-review is a mandatory gate if distribution is ever decided. Disputed fees resolve by fixed precedence: official filing > reputable outlet > Transfermarkt estimate. No scraped source is committed before a 5-match spot-check spike passes. (ADR-0004; surfaced to Brooks for veto — Team Lead recommendation stands absent objection.)

## Disclosure set the notebooks must carry (analyst's risk list, accepted in full)

Volume conflation (fixture-count rewards); asymmetric-drift (+2 injected per draw); league-structure mismatch (34/38/46-game seasons, curtailed 2019–20 Ligue 1); level-vs-slope misreading on a 20-year line; outlier-driven denominators (Neymar €222m compresses 2017–18); June-window season assignment; FX rule; nominal-fee rawness; bench-size drift; null propagation as lower bounds.
