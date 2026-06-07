# Arsenal Data — Domain Context

A pure glossary of this project's domain terms and its team roster. Nothing else — no specs, no scratch, no implementation decisions. The Setup Grill seeds it; scribe adds terms as they resolve; deletions need Team Lead approval.

## Glossary

### Data Domain
One of the four categories of collected data: **Match & League Data**, **Transfers & Squad Composition**, **Player Performance**, and **Club Finances**.

### Match & League Data
All competitive club fixtures — league, domestic cups, European competitions, super cups, Club World Cup — with scorelines, week-by-week league positions, points totals, and cup runs. Friendlies and national-team football are out of scope.

### Transfers & Squad Composition
Player ins/outs, fees, contract lengths, squad age profiles, and academy graduations for a club.

### Player Performance
Per-player, per-season statistics: goals, assists, minutes, and advanced metrics where the historical record supports them.

### Club Finances
Wage bills, revenue, net spend, and debt context for a club.

### Comparison Cohort
The 17 non-Arsenal clubs collected for cross-club analysis: the **Big Six Rivals**, the **Era Rivals**, and the **European Cohort**.

### Big Six Rivals
Manchester United, Manchester City, Chelsea, Liverpool, Tottenham Hotspur.

### Era Rivals
Premier League clubs that contested Arsenal's standing in specific windows: Leicester City, Newcastle United, Aston Villa.

### European Cohort
Barcelona, Real Madrid, Atlético Madrid, Bayern Munich, Borussia Dortmund, PSG, Juventus, Inter Milan, AC Milan.

### Coverage Window
The fixed span of collected data: the start of the 2003–04 season through June 1, 2026 (a closed snapshot, not a living dataset).

### Full Parity
The collection standard for the Comparison Cohort: every Data Domain at the same depth as Arsenal itself — not season summaries.

### Root Data
The base standard tables — match scores, transfers, events, and peers — exactly as sourced. Never contains computed or manipulated values.

### Derived Data
Aggregations, computed metrics, and transformations built from Root Data. Lives separately from Root Data; never mixed into it.

### Transfer Event
A single movement of one player between two clubs — or into the first team via academy promotion — with its dates, type, and fees; the unit of transfer record.

### Fee Paid / Fee Received
The two directional views of a Transfer Event's fee: Fee Paid from the buying club's perspective, Fee Received from the selling club's. _Avoid:_ "incoming/outgoing transfer."

### Guaranteed Fee
The fixed fee committed at agreement, excluding conditional add-ons.

### Package Fee
The Guaranteed Fee plus the maximum value of conditional add-ons. _Avoid:_ "the fee" without qualification.

### Spell
A player's continuous stint at one club, beginning with a permanent arrival or academy promotion.

### Transfer Season
The season a Transfer Event funds: summer-window deals belong to the following season, winter-window deals to the season under way.

### Continuous Performance Score
The running results-based score — +3 a win, +1 a draw, −3 a loss, shootout-decided matches counting as draws — accumulated across all competitive fixtures from 2006–07 onward without reset. _Avoid:_ "points" (league points are a separate concept; deductions never touch this score).

### Cohort-Max Denominator
The largest Guaranteed Fee any cohort club paid in a given Transfer Season; the divisor for season-normalized values.

### Season-Normalized Fee
A fee rescaled linearly so its Transfer Season's Cohort-Max Denominator equals 100 and 0 stays 0; paid and received fees share the same denominator. _Avoid:_ "market-max," "inflation-adjusted."

### Starting XI Cost
The sum of Guaranteed Fees the fielding club paid for its eleven starters, each spell-scoped to the player's most recent permanent move into the club; academy, free, and loan players count zero; undisclosed fees make the total a stated lower bound.

### Matchday Squad Cost
The Starting XI Cost computation extended over the full named matchday squad, starters plus bench.

### Pre-Window Fee
A Transfer Event fee predating the Coverage Window, collected because the player appears in a window lineup.

### Exploratory Notebook
An open-ended analysis artifact interrogating the collected data — the output unit of the analysis phase. Findings stay in notebooks until a distribution decision is made.

## Relationships

- Every club in the **Comparison Cohort** is collected at **Full Parity** across all four **Data Domains**, bounded by the **Coverage Window**.
- Arsenal is the subject; the **Comparison Cohort** exists to contextualize Arsenal's trajectory.
- **Exploratory Notebooks** consume collected **Data Domains**; distribution (sites/infographics) is a deferred, separate decision.
- A **Transfer Event** yields **Fee Paid** for the buying club and **Fee Received** for the selling club.
- **Starting XI Cost** and **Matchday Squad Cost** read each named player's current **Spell**'s Transfer Event — including **Pre-Window Fees**.
- A **Season-Normalized Fee** divides a fee by the **Cohort-Max Denominator** of its **Transfer Season**.
- The **Continuous Performance Score** consumes every competitive fixture in **Match & League Data**, tagged by competition and tier.

## Example dialogue

> **Dev:** "Do I need Dortmund's DFB-Pokal third-round results from 2009?"
> **Domain expert:** "Yes — **Full Parity** means the **European Cohort** gets all competitive fixtures inside the **Coverage Window**, same as Arsenal. Only friendlies and national-team football are excluded."
> **Dev:** "And where does my finding about net spend vs. league finish go?"
> **Domain expert:** "Into an **Exploratory Notebook**. Whether it becomes an infographic is a distribution decision we haven't made yet."

## Flagged ambiguities

- "other premier league teams" — resolved: the fixed set **Big Six Rivals** + **Era Rivals**, not all 20 clubs per season.
- "incoming transfer" — resolved: banned; a **Transfer Event** has **Fee Paid** / **Fee Received** directional views.
- "the fee" — resolved: **Guaranteed Fee** unless **Package Fee** is explicitly named.
- "points" — resolved: the chart metric is the **Continuous Performance Score** (results-based); league points and deductions are separate facts.

## Team roster

_(persistent Teammates and what each owns — written as the team is grilled into existence. Interaction rules live in `.excn/TEAM_DIRECTIVE.md`, not here.)_

| Teammate | Role | Owns |
|---|---|---|
| scribe | structured artifacts | sprint/issue JSON, CONTEXT.md term additions, the Retro Loop |
| data-curator | Root Data gatekeeper | schemas, collection pipelines, provenance, root-table writes |
| analyst | Derived Data & analysis | derived tables, Exploratory Notebooks, era adjustments |
| football-historian | domain accuracy | accuracy review of batches and claims vs. the historical record |
| source-scout | source research | candidate-source evaluation, licensing/access notes, source register |
