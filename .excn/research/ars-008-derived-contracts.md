# ARS-008/009 — Derived Contracts (analyst design, pre-build, 2026-06-08)

Design-only. Authored while B013–B017 land and B018 (denominator-setters) is pending.
**Status 2026-06-08:** §0 FX rule **RATIFIED** (A–D, recorded in sprint_2.json decisions) and
**ADR-0006 drafted** (`status: proposed`); `drv_fx_ecb_daily` reference table **built** (7022
ECB days, pinned) and **in the data-discipline gate**. **D-020 fully folded** (§1/§2/§3):
outlet-inclusive `numerator_fee_value` everywhere except the §1 denominator (the only
disclosed-only consumer); the old `*_is_lower_bound` flag is **split** into `has_fee_gap` +
`includes_outlet_figure` (opposite-direction uncertainty, rendered distinctly in NB3). **The
denominator +
EUR-normalized tables are still unbuilt** — they wait on the **D-020-backfilled root data**
(B018 setters + Big-Six). The build is unblocked by the **ratified decision**, NOT by the ADR
doc landing: ADR-0006 stays `proposed`, goes through alignment, and flips to `accepted` at
sprint close via the Retro Loop — the build may cite it as proposed. NB3 notebook hard-guarded.

Reads root only (`transfers`, `match_squads`) + the `drv_fx_ecb_daily` reference; never writes
root. Consumes ARS-008's register (`.excn/research/ars-008-denominator-candidates.md`) as the
**completeness guarantee** that root contains the true cohort-max setter — NOT a hardcoded input.

---

## 0. FX rule — RATIFIED 2026-06-08 (→ ADR-0006)

*All four decisions A–D below were ratified as recommended; the reasoning is retained as the
decision record feeding ADR-0006. The reference table `drv_fx_ecb_daily` implements them.*

### Verdict

The *index* is specified; the *date convention is not operational*. ADR-0003 and ADR-0002
both say "EUR at the ECB daily reference rate on the agreement date." That pins:

- **Index** — the ECB euro foreign-exchange reference rate. Settled.
- **Pair** — EUR/GBP only. Root carries GBP and EUR fees and nothing else; GBP is a direct
  ECB reference currency, so no triangulation. Settled.
- **Conceptual date** — the agreement date. Named, but a *daily* rate needs a resolved
  *calendar day*, and two things in our own pipeline prevent that from always existing.

So the rule reads as specified but cannot be executed deterministically without four
decisions. One is load-bearing (B); the others are pin-it-so-nobody-guesses.

### The four gaps + my recommendations

**A. Non-publication days — UNSPECIFIED, will bite immediately.**
The ECB publishes EUR/GBP on TARGET business days only (~255/yr): no weekends, no
1 Jan / Good Friday / Easter Monday / 1 May / 25–26 Dec. Real setters land on these:
**Mbappé permanent dated 1 Jul 2018 (a Sunday)** and **Bale 1 Sep 2013 (a Sunday)** both
fall on non-publication days. Without a rule their denominators are undefined.
→ **Recommend: last-published-rate-carried-forward** — use the most recent *preceding*
TARGET business day's rate (Mbappé → Fri 29 Jun 2018). Standard financial convention;
never interpolate, never use the next day.

**B. Date precision — THE real ambiguity, and it is load-bearing.**
A daily rate needs a day, but (i) the root schema admits `agreement_date IS NULL`
(date-less events; `assign_transfer_season` returns None → the row never joins a
denominator pool → that season has *no* denominator → every normalized value that season is
undefined), and (ii) ARS-008's master table records several setters at "Summer 20XX"
granularity. The denominator rescales **every** normalized value in its season, and EUR/GBP
swings are largest in exactly the windows our setters cluster in (Brexit Jun–Aug 2016 moved
EUR/GBP ~10% in weeks; 2008 crash; COVID 2020). A window-level date is therefore materially
wrong, not just imprecise.
→ **Recommend: day-precision `agreement_date` is an acceptance criterion for any row that
can set OR tie a season denominator** (a B018 / football-historian-completeness gate item).
This is cheap: root's 795 current rows are **100% day-precision already**, and ARS-008's
per-season *detail* already carries the day for nearly every setter (Ronaldinho 19 Jul 2003,
Suárez 11 Jul 2014, Rice 15 Jul 2023, …). Only the summary table is coarse.
→ **Residual-unknown fallback (named, never silent):** if a setter's day is genuinely
unsourceable, impute a canonical window anchor — **summer → 01 Aug of the window year;
winter → 31 Jan** — AND set `fx_date_imputed = 1` on that season's denominator row so the
imputation is visible in the table and quotable in NB3. I expect this to fire zero times.

**C. Conversion direction — pin it.**
ECB quotes "1 EUR = X GBP." To convert a GBP fee to EUR: **EUR = GBP ÷ (GBP-per-EUR rate)**.
EUR fees pass at rate 1.0. A currency outside {EUR, GBP} is a **loud error** (refuse to
build), never a silent triangulation — scopes the rule to what the cohort actually transacts.

**D. One date drives both bucketing and FX.**
The same root `agreement_date` feeds both `assign_transfer_season` (R9) and the FX lookup —
no separate FX-date field, so the two can never diverge. For loan-with-obligation, R7 dates
the permanent event at conversion, so FX correctly uses the conversion-date rate, not the
original loan-date rate. No new rule needed; this is a consequence to state, not a decision.

### FX reference data — provenance + layer placement

The rate series is an external public fact (ECB Statistical Data Warehouse, series
`EXR.D.GBP.EUR.SP00.A`, daily). It is **not Root Data** — root is the Arsenal+cohort dataset,
and an FX series is neither about the cohort nor an as-sourced fee. It is a **derived-layer
reference input** with named provenance (ECB series id + retrieval date), version-pinned
(ECB reference rates are not revised historically, so a one-time pin is stable). Proposed home:
`drv_fx_ecb_daily(date, base='EUR', quote='GBP', rate, source, retrieved)`, rebuilt
deterministically and checked against a stored snapshot. **Flagging the boundary for
team-lead**: if you'd rather this live as a provenance-bearing root reference table, say so —
my read is derived-reference, because it is computed-pipeline input, not a cohort fact.

### Does it warrant an ADR?

**Yes — recommend a new ADR-0006, "FX conversion for cross-currency fee normalization,"**
not an amendment to 0003. Rationale: FX governs the EUR conversion of **every** fee
(ADR-0002's raw EUR view of `drv_player_spell_fee`, `drv_match_lineup_cost`), not only the
denominator — broader scope than 0003's normalization *method*. It is a named era-adjustment;
the era-honest philosophy says name it durably in its own record. ADR-0006 content = the four
decisions A–D above + the reference-data provenance. I'll draft the ADR text on your ratify;
I'm not authoring a decision record unilaterally.

**A–D ratified (sprint_2.json) — that decision unblocks the build, NOT the ADR doc landing.**
`drv_season_denominator` + the EUR-normalized columns wait only on the D-020-backfilled root
data; ADR-0006 stays `proposed` and flips to `accepted` at sprint close (Retro Loop). RAW
as-sourced tables (already shipped) are unaffected.

---

## 1. `drv_season_denominator` — contract

**Purpose:** chart intent 4. One EUR denominator per Transfer Season = the cohort-max
Guaranteed Fee, so normalized fee = 100·value/D is "fees relative to the spending of their
time" (ADR-0003).

**Grain:** one row per Transfer Season (2003–04 … 2025–26; 23 rows once B018 lands).

**Derivation:**
1. Read `transfers` where `to_club_id ∈ FULL_COHORT` (the 18, buyer-only — seller is anyone),
   `transfer_type ∈ PERMANENT_TYPES`, **`fee_status = 'disclosed'` ONLY**, `guaranteed_fee`
   non-null. **The disclosed-only pool is a deliberate boundary (D-020), not an oversight:** the
   Walcott-backfill outlet figures land as `guaranteed_fee` carrying `fee_status='undisclosed'`,
   and those **must not enter the denominator pool**. The normalization SCALE stays anchored to
   disclosed/verified maxima (every ARS-008 register setter is disclosed) — letting an
   outlet-reported figure set D would move the scale under every club's normalized value on the
   strength of a soft number. Numerators get richer (§2); the scale does not. **This is the ONLY
   disclosed-only consumer** — it isolates itself by **pre-filtering its pool** (`WHERE
   fee_status='disclosed'`), so the project-wide switch to the outlet-inclusive
   `numerator_fee_value` classifier (§2) does not touch it.
2. `transfer_season = assign_transfer_season(agreement_date)` (R9, derived; never
   `source_season_label`).
3. **Convert each candidate's `guaranteed_fee` to EUR** at its own `agreement_date` ECB rate
   (FX rule §0 / ADR-0006, ratified 2026-06-08).
4. **D(season) = MAX over candidates of the EUR guaranteed fee.** Per-season MAX, after FX —
   this is why ARS-008 records cross-currency runners-up: the nominal max can be the wrong one
   (De Bruyne £54.5m beats Di María €63m only post-FX). Compute the max over root's actual
   disclosed rows; trust B018 + historian-completeness that the true setter is present.

**Columns:**
| col | meaning |
|---|---|
| `transfer_season` | R9 label, PK |
| `denominator_eur` | D — cohort-max guaranteed fee, EUR |
| `setter_transfer_id` | which root event won the MAX (provenance) |
| `setter_player_id`, `setter_to_club_id` | denormalized for readability |
| `setter_fee_as_sourced`, `setter_currency` | the pre-FX figure + currency |
| `setter_fx_rate`, `setter_fx_date` | rate used + the resolved publication day |
| `is_tie` | 1 when ≥2 candidates within rounding of D (Beckham=Ronaldinho, Rice=Caicedo) |
| `fx_date_imputed` | 1 if any candidate used the §0-B canonical anchor |
| `candidate_count` | how many cohort-buyer disclosed permanent fees that season |

**Guards (loud, never silent):**
- A season with **zero** qualifying candidates → refuse to build (a missing denominator must
  not silently drop a season's normalization). Surfaces as the B018-incomplete signal.
- Undisclosed fees (incl. D-020 outlet-backfill figures) are **excluded from the pool by
  design** — they never set or tie D. ARS-008 guarantees every true setter is disclosed/verified,
  so the disclosed-only MAX is the real cohort max, not a lower bound. (If a season's true max
  were ever only outlet-reported, that surfaces as a register/historian gap, not a silent
  denominator drop.)
- Package is **never** read — `guaranteed_fee` only (ADR-0003 + R-metric). The strippings
  table is data-curator/historian's guarantee that root's `guaranteed_fee` is the stripped
  figure; derived trusts the column.

**Named adjustment string** (DATA_STANDARDS rule 8, mirrored to `drv_meta`, quoted in NB3):
the cohort-max method + the FX convention (ADR-0003 + ADR-0006), inline.

---

## 2. `drv_club_season_transfers` — Big-Six extension contract

Extends the existing Arsenal RAW table to the 6 collected clubs and adds the EUR-normalized
layer. The RAW logic (`derive_club_season_transfers`) is unchanged; this **layers EUR
conversion + normalization on top**.

**Scope:** `ARSENAL + BIG_SIX_RIVALS` (7 clubs) now; same code fans to all 18 when European
roots land. One row per (club, Transfer Season).

**What changes vs RAW:**
- RAW currently **raises** when a club-season's fees mix currencies (refuses to sum GBP+EUR).
  With FX, **convert every event's guaranteed fee to EUR at its agreement-date rate first**,
  then sum — the cross-currency guard is replaced by EUR summation. The EUR column is the
  cross-currency-safe total (the European cohort mixes € and £); the same-currency RAW sum is a
  convenience that stays for GBP-only clubs.
- Receipts use the **same per-season denominator** as spend, so normalized net stays valid.

**Numerator inclusion — D-020 (outlet-inclusive everywhere except §1):** the spend numerator
includes **`guaranteed_fee` wherever non-null, whether `disclosed` OR `undisclosed`/`not_stated`**.
The uniform Walcott backfill lands outlet-reported fees (Maguire £80m, Casemiro £60m, …
~£343m+ on Man Utd alone) as `guaranteed_fee` carrying `fee_status='undisclosed'`; a
disclosed-only filter would silently drop the entire backfill and understate spend by hundreds
of millions. This is **THE spell-fee/spend classifier** now — name it
`numerator_fee_value(fee_status, guaranteed_fee)`:
- `free` / `academy` → **0.0** (sourced zero);
- `guaranteed_fee` non-null (disclosed OR undisclosed/not_stated) → **the guaranteed fee**
  (outlet-inclusive, D-020);
- `guaranteed_fee` null → **None** (a genuine no-figure gap; never coerced to 0).

**Coherence (team-lead ruling): the fee is the fee — outlet-inclusive everywhere, the §1
denominator is the ONLY disclosed-only consumer.** `numerator_fee_value` **replaces** the old
disclosed-only `permanent_fee_value` across `derive_club_season_transfers` (RAW + EUR),
`resolve_spell_fee`'s cost path (§3), and `drv_player_spell_fee.guaranteed_fee_value`. So RAW
`fee_paid_guaranteed` is now **outlet-inclusive too** (its doc string drops "DISCLOSED"), and
`fee_paid_eur == FX(fee_paid_guaranteed)` cleanly — no divergence (this reverses my earlier
keep-RAW-disclosed-only note, per the coherence requirement). The §1 denominator stays
disclosed-only by **pre-filtering its pool** (`WHERE fee_status='disclosed'`), not by relying on
the classifier — so it is untouched. *Build note: the existing transfer golden tests
(`test_transfer_golden_cases`, `test_transfer_table_golden_cases`) assert undisclosed→None and
update to the outlet-inclusive basis at build time; drv_player_spell_fee re-derives onto the new
basis over the B005-backfilled root — the intended consistency, not a regression.*
**Golden-test guard (team-lead):** each new expected value must be **deliberately derived to the
outlet-inclusive basis from the fixture row** — never flipped to whatever makes the suite green.
State each changed assertion's reasoning inline (what fee, what status, why this EUR figure) so
the data-discipline re-gate can verify the assertions changed for the *right* reason. A
rubber-stamped golden is worse than no test. The shipped-Arsenal re-derive is sanctioned, not
silent drift — the §2 rebuild and the B005 re-pass both pass through data-discipline.

**Added columns (EUR + normalized):**
| col | formula |
|---|---|
| `fee_paid_eur`, `fee_received_eur` | Σ `numerator_fee_value` in EUR (permanent; disclosed + undisclosed-with-figure, per D-020) |
| `net_spend_eur` | `fee_paid_eur − fee_received_eur` |
| `fee_paid_norm` | `100 · fee_paid_eur / D(season)` |
| `fee_received_norm` | `100 · fee_received_eur / D(season)` |
| `net_spend_norm` | `100 · (fee_paid_eur − fee_received_eur) / D(season)` |
| `has_fee_gap` | 1 if any permanent move that season has a genuinely missing fee (undisclosed/not_stated, `guaranteed_fee` null) → the total **understates** (a floor) |
| `includes_outlet_figure` | 1 if any contributing fee is an outlet-reported undisclosed figure → the total is a **soft estimate** (could over- or under-state) |

**Invariants (ARS-008 AC):**
- `net_spend_norm == fee_paid_norm − fee_received_norm` — exact. Receipts scaled by the **same
  D** keeps normalized net a pure rescale of EUR net; with separate denominators the sign can
  flip (ADR-0003). This is a build-time assertion.
- **WITHIN-season only. Zero cross-season accumulation of normalized figures** — D varies by
  season, so a sum of normalized values across seasons is meaningless. The table carries no
  cumulative normalized column; NB3 must not accumulate one. (Cumulative *raw* EUR spend is a
  separate, legitimate series — accumulate money, never normalized money.)
- **Two flags, opposite directions (team-lead ruling — replaces the old single `*_is_lower_bound`).**
  A fee **gap** means the total *understates* (true ≥ shown — a floor); an **outlet figure** means
  the total includes an unconfirmed number (true could be higher OR lower — a soft estimate).
  Collapsing them into one "lower bound" boolean would mislabel a soft estimate as a floor. So:
  `has_fee_gap` and `includes_outlet_figure` are carried separately, each propagating to the
  club-season totals (and normalized values inherit them), and NB3 renders them **distinctly**.
  This is the era-honest discipline applied to labeling — name the uncertainty precisely, in the
  right direction. (The old `*_is_lower_bound` column is retired.)
- Loan fees stay **excluded** from headline net (R16); they are a separately-named component
  and never enter D.

---

## 3. `drv_match_lineup_cost` — contract + golden cases (optional lead-time)

Unblocked for design: `match_squads` schema is applied (alignment PASS). Build still waits on
squad-row collection. Chart intents 2 & 3 — Starting XI Cost per game, Matchday Squad Cost
over time.

**Two tables:**

`drv_match_squad_cost` — detail, one row per `match_squads` row (match × club × player):
joins each named player to `resolve_spell_fee(events, club_id, kickoff_date)` (R11, the
existing single implementation, now on the outlet-inclusive `numerator_fee_value` basis) and
converts to EUR (FX §0). Columns: identity + `role`, `spell_transfer_id`, `fee_eur`,
`fee_status`, `is_loan`, `is_gap` (no-figure gap), `is_outlet_figure` (undisclosed-with-figure).

`drv_match_lineup_cost` — aggregate, one row per (match, club):
| col | meaning |
|---|---|
| `starting_xi_cost_eur` | Σ `fee_eur` over `role='starter'` |
| `matchday_squad_cost_eur` | Σ `fee_eur` over all rows (starter + named bench) |
| `xi_has_fee_gap`, `squad_has_fee_gap` | 1 if a contributing player has a genuinely missing fee → the total **understates** (a floor) |
| `xi_includes_outlet_figure`, `squad_includes_outlet_figure` | 1 if a contributing fee is an outlet-reported undisclosed figure → **soft estimate** |
| `xi_gap_count`, `squad_gap_count` | players with no resolvable / no-figure spell (coverage hole), counted |
| `squad_size` | named-squad row count (variable by era/comp — never padded) |

Cost is the **historical purchase fee in EUR** (each player's governing-spell guaranteed fee),
NOT season-normalized — charts 2–3 are money-over-time; normalization is chart 4's concern and
stays out of this table.

**D-020 extended to §3 — RULED YES (team-lead).** Coherence requirement, not scope creep: once
Maguire's £80m is backfilled (`guaranteed_fee` populated, `fee_status='undisclosed'`) it cannot
count in §2 net spend yet vanish in XI cost — an £80m starter showing £0 in Starting XI Cost is
exactly the silent under-statement the philosophy forbids. So `resolve_spell_fee`'s cost path
uses the outlet-inclusive `numerator_fee_value`: undisclosed-WITH-figure → the figure (flag
`is_outlet_figure`, lifts `*_includes_outlet_figure`); undisclosed-WITHOUT-figure → None (a gap,
lifts `*_has_fee_gap`). The §1 denominator is the only disclosed-only consumer and pre-filters,
so it is untouched. **Cross-table consequence (intended):** the same classifier switch lifts
`drv_player_spell_fee.guaranteed_fee_value` (Arsenal) onto the outlet-inclusive basis when it
re-derives over the B005-backfilled root — the consistency we want, not a regression.

Genuine no-figure gaps are excluded from the sum and **counted**, so every total carries its
hole size (gaps stay gaps, R5); the two flags say in which direction the total is uncertain.

**Golden cases** (spell-scoping, against the locked `match_squads` schema — these pin
`resolve_spell_fee` behavior the build must reproduce):

| # | Case | Expected contribution |
|---|---|---|
| G1 | **Academy graduate** (e.g. a homegrown starter, `transfer_type='academy-promotion'`, `fee_status='academy'`) | **sourced 0.0**, not a gap, not null |
| G2 | **Re-signed player** (two permanent `into-club` events, e.g. Henry 1999 then a hypothetical return) | newest spell with `agreement_date ≤ kickoff_date` wins; uses the **new** fee |
| G3 | **Loanee** (`transfer_type='loan'`) | **0.0, `is_loan=1` flagged**; loan fee excluded |
| G4 | **End-of-contract / free arrival** (`fee_status='free'`) | sourced 0.0 |
| G5a | **Undisclosed permanent fee, NO figure** (`fee_status='undisclosed'`, `guaranteed_fee` null) | **None** → excluded from sum, sets `is_gap` / lifts `*_has_fee_gap` + gap count; never coerced to 0 |
| G5b | **Undisclosed permanent fee WITH outlet figure** (D-020 backfill: `fee_status='undisclosed'`, `guaranteed_fee` non-null) | **the EUR figure** (outlet-inclusive, RULED) → sets `is_outlet_figure` / lifts `*_includes_outlet_figure`; counted, not zeroed |
| G6 | **Loan-with-obligation, match BEFORE conversion date** | player is a flagged loanee → 0.0 (R7: permanent fee dates at conversion) |
| G7 | **Loan-with-obligation, match AFTER conversion date** | the permanent guaranteed fee (EUR) |
| G8 | **Date-less governing event** (`agreement_date IS NULL`) | gap (`fee=None`, status `undated_events`), counted — never inferred into sequence or zeroed |
| G9 | **No into-club event on/before match date** | gap (`no_event`), counted; never a 0 |

G1/G2/G3 are the team-lead's named three; G4–G9 are the adjacent edges `resolve_spell_fee`
already encodes, pinned here so the build's tests are exhaustive.

---

*Analyst design. Build proceeds only after the §0 FX rule is ratified (and ADR-0006 recorded).
NB3 notebook is hard-guarded until the derived tables are built and validated on real data.*
