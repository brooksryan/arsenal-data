# Source evaluation — first data visualizations (source-scout, 2026-06-07)

Durable evaluation of candidate sources for the three Root Data needs the chart intents demand
(see `chart-intents.md`). Evaluation only — source **commitment** is data-curator's decision and
is recorded in an ADR, not here. Scope: full Comparison Cohort (18 clubs), Coverage Window
2003-04 → 2026-06-01, all competitive fixtures.

## Data needs

- **A — Results:** all competitive match results with dates (league, domestic cups, Europe, super cups, Club World Cup).
- **B — Lineups:** per-match starting XI **and** named bench (incl. unused substitutes) for every match.
- **C — Fees:** per-player transfer fees with dates — Fee Paid / Fee Received, plus free/academy/loan status.

## Source × need matrix

| Source | A results | B lineups+bench | C fees | Access | Licensing/ToS |
|---|---|---|---|---|---|
| **Transfermarkt (site)** | ✅ all comps, pre-2003 depth | ✅ best available: XI + full named bench on match sheets; bench completeness degrades pre-~2006 (unverified, see below) | ✅ canonical: per-player history with dates, loan/free/academy flags; fees are TM estimates where undisclosed | Scrape only; Cloudflare bot protection (verified — standard fetchers 403) | ToS prohibits automated extraction; no licensed bulk channel |
| **transfermarkt-datasets / Kaggle "player-scores"** | ❌ games start ~2012 | ❌ lineups start ~2012 | ⚠️ 87k+ transfers, but only for players active post-2012 → holes for 2003–08 squads (pre-2012 retirees absent) | CSV/DuckDB/Kaggle/data.world dumps; trivial bulk; weekly refresh | **CC0-1.0** (verified) — cleanest license in the field |
| **WorldFootball.net / weltfussball** | ✅ deepest: league + domestic cups + Europe + super cups, pre-2003, one consistent schema | ⚠️ XI + subs used at full depth; unused bench often missing on older matches (unverified) | ❌ | Scrape only; 403s standard fetchers (verified); no API | © HEIM:SPIEL; no reuse grant |
| **FBref** | ⚠️ Big-5 leagues + UCL reach 2003 (season pages verified to exist); domestic-cup depth pre-~2014 doubtful (unverified) | ⚠️ reliable XI+bench only ~2014→; thin before | ❌ | Scrape at ≤10 req/min or up-to-a-day ban (verified policy) | Personal use; redistribution prohibited |
| **football-data.co.uk** | ⚠️ league only, 1993→ (verified) — no cups/Europe | ❌ | ❌ | Free CSV, trivial bulk | Free; acknowledgement requested |
| **Wikipedia season articles** | ⚠️ per-club season articles cover all comps 2003→; quality patchy for continental clubs pre-2006; parsing is semi-structured | ❌ finals only | ⚠️ in/out tables with fees, often "undisclosed"; citation quality varies | API bulk, easy; revision IDs give stable provenance | CC BY-SA — clean |
| **api.football-data.org** | ❌ free tier = current season; paid history doesn't reach 2003 (verified) | ❌ lineups are a paid add-on, recent seasons only | ❌ | REST API | Free tier forever, but coverage fails the Window |
| **openfootball** | ❌ spotty depth, league-centric; nowhere near 2003 across 6 countries | ❌ | ❌ | GitHub dumps | Public domain — license great, coverage fails |
| **ESPN** | ⚠️ hidden JSON API, shallow history | ❌ ~2013→ only | ❌ | Unofficial API, unstable | ToS forbids automated access |
| **Club official sites** | ❌ archives die in redesigns; 18 bespoke scrapers | ❌ | ⚠️ fees frequently "undisclosed" officially | Not bulk-feasible | Varies per club |
| **RSSSF** | ⚠️ deep league/cup results, irregular plain-text — heavy parsing | ❌ | ❌ | Text files | Author copyright; non-commercial with permission |

## Recommendations (evaluation, not commitment)

- **A results — primary:** WorldFootball.net (only single-schema source covering all comps × all 6 countries × full Window). **Cross-check:** football-data.co.uk CSVs (league rows), Wikipedia (cups). **Fallback:** FBref.
- **B lineups+bench — primary:** Transfermarkt match sheets (only source naming unused bench at depth). **Fallback/cross-check:** WorldFootball.net (XI + subs used). **Seed:** CC0 transfermarkt-datasets for 2012→ to cut scrape volume.
- **C fees — primary:** Transfermarkt per-player transfer histories (≈3–5k player pages, far cheaper than per-match scraping). **Seed:** CC0 dump where it overlaps. **Cross-check:** Wikipedia/BBC for football-historian's accuracy review.

## Biggest sourcing risk

B and C both ride on Transfermarkt: ToS-hostile, Cloudflare-protected, no licensed bulk channel at
2003 depth — and ~20k+ match sheets is exactly the access pattern that gets blocked. Sharpest
sub-risk inside that: **pre-~2006 named-bench data may not exist in any public source**, which
threatens Chart 3 (named squad cost) across the early Coverage Window. The project is a
non-commercial closed snapshot, which lowers practical exposure, but committing to a ToS-violating
source is data-curator's decision, recorded by ADR.

## Unverified — needs 5-match spot-check spike

Live verification was blocked (TM/WFN/FBref all 403 standard fetchers). Each claim below needs a
spike (≈5 matches sampled per claim) before any commitment; Team Lead is turning these into
Sprint 1 issues.

1. **TM bench depth pre-2006** — do Transfermarkt match sheets list the full named bench (incl. unused subs) for cohort matches 2003-04 → 2005-06, across all six countries' comps?
2. **WFN unused-bench presence** — do WorldFootball.net match reports for older matches name unused substitutes, or only subs used?
3. **FBref cup depth** — do FBref match reports exist with lineups for domestic cups (FA Cup, Copa del Rey, DFB-Pokal, Coppa Italia, Coupe de France) pre-2014?

## Verified live (2026-06-07)

- transfermarkt-datasets license is CC0-1.0; distributed via Kaggle/data.world/DuckDB; actively maintained, weekly refresh.
- football-data.co.uk is league-only CSVs, 1993→.
- api.football-data.org free tier = current season; lineups paid, history paid and shallow.
- Sports Reference scraping policy: ≤10 req/min on FBref, violators jailed up to a day.
- Transfermarkt, WorldFootball.net, and FBref all block standard programmatic fetchers (403).
