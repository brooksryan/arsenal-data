# ARS-008 — Cohort-Max Denominator Candidate Register (source-scout, 2026-06-08)

The Cohort-Max Denominator candidate set for every **Transfer Season** 2003-04 → 2025-26
(23 seasons). For each season, the cohort-max **Guaranteed Fee** among the **18 named cohort
clubs as the BUYING club only**. Evaluation + citation only — **commitment is data-curator's**
(uncollected-club setting transfers land in root by ADR), and **football-historian gates
completeness** ("is this truly the season's cohort max, or did a bigger cohort-club guaranteed
fee get missed?"). My candidate list is the thing under that gate, so it is built to be
exhaustive, not top-of-mind.

**Status (2026-06-08):** **PASSED the football-historian completeness gate** — all 23 seasons,
zero disputes, nothing routed back. The refinements requested at the gate (2024-25 runner-up
band; the as-sourced/actual dual-record on Pastore; the Suárez Football-Leaks caveat; upgraded
pre-2010 cites; and the standing guaranteed⟶package dual-record rule below) are folded in.
data-curator lands B018 from **this** version.

## Method & rules

- **Cohort buyers only (18):** Arsenal, Manchester United, Manchester City, Chelsea, Liverpool,
  Tottenham Hotspur, Leicester City, Newcastle United, Aston Villa, Barcelona, Real Madrid,
  Atlético Madrid, Bayern Munich, Borussia Dortmund, PSG, Juventus, Inter Milan, AC Milan.
  A deal counts **only if the BUYER is one of these 18**; the seller can be anyone.
  *Excluded by rule:* the Hulk→Zenit class (Zenit 2012, €55m) — non-cohort buyer never sets our
  denominator even when it is the world's biggest deal of the season.
- **Metric = Guaranteed Fee** (fixed fee committed at signing), **never the Package Fee**.
  "€X rising to €Y with add-ons" → guaranteed is €X. Add-ons are excluded from the metric.
- **As-sourced currency (R8):** GBP deals stay GBP, EUR deals stay EUR. **No FX conversion** —
  that is analyst's derived step. Instalment payment schedules count as guaranteed; only
  performance/appearance/qualification add-ons are excluded.
- **Transfer Season (R9):** summer-window deal funds the **following** season (summer 2016 →
  2016-17); winter (January) deal funds the **current** season (Jan 2023 → 2022-23). A permanent
  transfer dated 1 July funds that-year→next-year (Mbappé permanent dated 01.07.2018 → 2018-19).
- **Citation precedence (ADR-0004):** official filing/club statement > reputable outlet
  (BBC/Sky/Guardian/UEFA) > Transfermarkt. Guaranteed-vs-package distinction is made explicit in
  every citation. *(BBC is blocked to web crawlers in this environment; where only a secondary
  (Wikipedia/PA-wire) was reachable it is flagged for football-historian to firm up.)*
- **Tag:** **COLLECTED** = buyer ∈ {Arsenal, Man Utd, Man City, Chelsea, Liverpool, Tottenham}
  (row already in root — data-curator cross-references). **UNCOLLECTED** = buyer ∈ the other 12
  (data-curator lands a new provenance row).

### Why some seasons list 2+ candidates (for analyst's post-FX MAX)

The denominator is computed by analyst **after** FX conversion. To make that MAX **provably
correct and stable against a later single-fee revision**, I record more than one candidate when:

1. **Guaranteed-vs-package dispute** — the headline figure may be package, not guaranteed.
2. **Cross-currency near-tie you can't rank without FX** — a GBP deal vs a EUR deal at the top.
   Note the trap: in several seasons the runner-up's **nominal** figure is *larger* than the
   #1's (e.g. Di María €63m vs De Bruyne £54.5m in 2015-16; Bellingham €103m vs Rice/Caicedo
   £100m in 2023-24). A naive max-of-as-sourced-numbers would pick the wrong one — so the other
   candidate is landed even when post-FX it loses, to prove the FX-based MAX is right.

"Expected setter" below is my best single pick **after** a notional FX sanity-check; for
contested seasons the analyst must MAX over all listed candidates, not trust this column.

### Guaranteed ⟶ package: dual-record standing rule

For **every** candidate whose Guaranteed Fee was *stripped from* a larger Package Fee, this
register records **both** numbers — the guaranteed figure (the metric) **and** the package it
was stripped from — with one citation covering the split. The historian's strippings become the
**standing record** here, so the European-cohort collection phase cannot re-introduce a package
number as if it were the fee. The consolidated list is the **Guaranteed⟶package strippings**
table below; the figures also appear inline in each season's detail. A row with no package line
means the deal was a flat/clean fee (release-clause-in-full, buy-out clause, or instalment-only)
with no add-on layer to strip.

## Master table

| # | Transfer Season | Expected setter | Buyer | Seller | Guaranteed fee (as-sourced) | Window / date | Tag | Contested? |
|---|---|---|---|---|---|---|---|---|
| 1 | 2003-04 | David Beckham **= ** Ronaldinho (tie) | Real Madrid / Barcelona | Man Utd / PSG | **€25m** each | Summer 2003 | UNCOLLECTED | ⚑ guaranteed tie (both EUR) |
| 2 | 2004-05 | Didier Drogba | Chelsea | Marseille | **£24m** | Summer 2004 | COLLECTED | ⚑ pkg (Rooney) + x-cur (Eto'o €24m) |
| 3 | 2005-06 | Michael Essien | Chelsea | Lyon | **£24.4m** | Summer 2005 (19 Aug) | COLLECTED | ⚑ x-cur (Ramos €27m) |
| 4 | 2006-07 | Andriy Shevchenko | Chelsea | AC Milan | **£30.8m** (€43.875m) | Summer 2006 (28 May) | COLLECTED | clear |
| 5 | 2007-08 | Arjen Robben | Real Madrid | Chelsea | **€36m** (£24m) | Summer 2007 (22 Aug) | UNCOLLECTED | ⚑ x-cur + Torres fee dispute |
| 6 | 2008-09 | Robinho | Man City | Real Madrid | **£32.5m** (€41-42m) | Summer 2008 (1 Sep) | COLLECTED | clear |
| 7 | 2009-10 | Cristiano Ronaldo | Real Madrid | Man Utd | **€94m** (£80m) | Summer 2009 (1 Jul) | UNCOLLECTED | clear (world record) |
| 8 | 2010-11 | Fernando Torres | Chelsea | Liverpool | **£50m** | Winter (31 Jan 2011) | COLLECTED | clear (British record) |
| 9 | 2011-12 | Javier Pastore | PSG | Palermo | **€42m** hdl / €39.8m actual | Summer 2011 (6 Aug) | UNCOLLECTED | ⚑ x-cur cluster + TPO |
| 10 | 2012-13 | Thiago Silva | PSG | AC Milan | **€42m** | Summer 2012 (14 Jul) | UNCOLLECTED | ⚑ EUR cluster (€40-42m) |
| 11 | 2013-14 | Gareth Bale | Real Madrid | Tottenham | **€100m** (£85.3m) | Summer 2013 (1 Sep) | UNCOLLECTED | clear (world record) |
| 12 | 2014-15 | Luis Suárez **/** James Rodríguez | Barcelona / Real Madrid | Liverpool / Monaco | **£75m / ~€80m** | Summer 2014 | UNCOLLECTED | ⚑ x-cur tie |
| 13 | 2015-16 | Kevin De Bruyne | Man City | Wolfsburg | **£54.5m** | Summer 2015 (30 Aug) | COLLECTED | ⚑ x-cur (Di María €63m) |
| 14 | 2016-17 | Paul Pogba | Man Utd | Juventus | **€105m** (£89.3m) | Summer 2016 (9 Aug) | COLLECTED | clear (world record) |
| 15 | 2017-18 | Neymar | PSG | Barcelona | **€222m** | Summer 2017 (3 Aug) | UNCOLLECTED | clear (world record) |
| 16 | 2018-19 | Kylian Mbappé | PSG | Monaco | **€145m** guaranteed (€180m pkg) | Permanent dated 1 Jul 2018 | UNCOLLECTED | ⚑ guaranteed-vs-package |
| 17 | 2019-20 | João Félix | Atlético | Benfica | **€126m** | Summer 2019 (3 Jul) | UNCOLLECTED | ⚑ near-pair (Griezmann €120m) |
| 18 | 2020-21 | Kai Havertz | Chelsea | Bayer Leverkusen | **€80m** guaranteed | Summer 2020 (4 Sep) | COLLECTED | ⚑ guaranteed ambig + swap |
| 19 | 2021-22 | Jack Grealish | Man City | Aston Villa | **£100m** | Summer 2021 (5 Aug) | COLLECTED | ⚑ near-tie (Lukaku £97.5m, both GBP) |
| 20 | 2022-23 | Enzo Fernández | Chelsea | Benfica | **£106.8m** (€121m) | Winter (31 Jan 2023) | COLLECTED | clear (British record) |
| 21 | 2023-24 | Declan Rice **=** Moisés Caicedo (tie) | Arsenal / Chelsea | West Ham / Brighton | **£100m** each | Summer 2023 | COLLECTED | ⚑ guaranteed tie + x-cur (Bellingham €103m) |
| 22 | 2024-25 | Julián Álvarez | Atlético | Man City | **€75m** guaranteed (€95m pkg) | Summer 2024 | UNCOLLECTED | ⚑ near-pair (Kvaratskhelia €70m, Marmoush £59m) |
| 23 | 2025-26 | Alexander Isak | Liverpool | Newcastle | **£125m** | Summer 2025 (1 Sep) | COLLECTED | clear (British record) |

Tally: **9 COLLECTED-set, 14 UNCOLLECTED-set** (counting a tie/pair by its expected setter's tag;
both 2003-04 candidates are UNCOLLECTED, both 2023-24 candidates COLLECTED, 2014-15 pair both
UNCOLLECTED). **13 of 23 seasons carry an ambiguity flag** (⚑) and list 2+ candidates below.

---

## Per-season detail & citations

Each candidate: player | buyer ← seller | **guaranteed fee (as-sourced)** | package | window | citation.

### 1 · 2003-04 — ⚑ Guaranteed tie at €25m (both EUR, both UNCOLLECTED)

- **David Beckham** | Real Madrid ← Man Utd | **€25m guaranteed** | €35m package (€10m conditional on CL qualification/QF progression) | summer 2003 (agreed 17 Jun, completed Jul) | UNCOLLECTED. *Cite:* PA wire (BBC blocked) — "for a fee of 35 million euros (approx £25m)", €10m CL-conditional split — https://aleagues.com.au/news/on-this-day-in-2003-man-utd-accept-25m-bid-from-real-madrid-for-david-beckham/ . *Also reported £25m in British press; recorded EUR as the structured-split source.*
- **Ronaldinho** | Barcelona ← PSG | **€25m guaranteed** | €30m package (€5m variables) | summer 2003 (19 Jul) | UNCOLLECTED. *Cite:* UEFA "Barça break bank for Ronaldinho" + FC Barcelona official "19 July 2003: Ronaldinho arrives" — "€25 million plus €5 million in variables" — https://www.fcbarcelona.com/en/news/1096193/19-july-2003-ronaldinho-arrives
- **Resolution:** both €25m guaranteed, same currency → genuine guaranteed-fee tie; analyst MAXes both (identical → either is the denominator, robust to one being revised down).
- *Exhaustiveness:* top COLLECTED/GBP deal = Damien Duff → Chelsea **£17m** (release clause); Crespo £16.8m, Makélélé £16.6m, Verón £15m — all below €25m on any FX.

### 2 · 2004-05 — ⚑ Guaranteed-vs-package (Rooney) + cross-currency (Eto'o)

- **Didier Drogba** | Chelsea ← Marseille | **£24m guaranteed** (Chelsea club record; no add-on split reported → treated flat) | — | summer 2004 (19 Jul) | COLLECTED. *Cite:* multi-outlet corroborated, **football-historian verified live** — All Football / GiveMeSport "On this day 2004: Chelsea agree £24m fee with Marseille for Drogba" — https://m.allfootballapp.com/news/EPL/On-this-day-in-2004-Chelsea-agree-%C2%A324m-fee-with-Marseille-for-Drogba/2649314 . *(Upgraded from believed-undisclosed at the gate; £24m now stands as the corroborated guaranteed figure.)*
- **Samuel Eto'o** | Barcelona ← Mallorca | **€24m guaranteed** | — | summer 2004 | UNCOLLECTED. *Cite:* Wikipedia / UEFA "Barça announce Eto'o unveiling" — "€24 million… three-way (Mallorca/Real Madrid co-ownership)" — https://en.wikipedia.org/wiki/Samuel_Eto%27o . **Cross-currency co-candidate: €24m nominal = £24m nominal; £24m ≈ €35m post-FX → Drogba expected top, but land both.**
- **Wayne Rooney** | Man Utd ← Everton | **£20m guaranteed** | £25.6m–£27m package (£20m + £7m contingencies) | summer 2004 (deadline day 31 Aug) | COLLECTED. *Cite:* Wikipedia — "Initial fee: £20m; contingency: £7m; total £25.6m" — https://en.wikipedia.org/wiki/Wayne_Rooney . **Guaranteed-vs-package: the £25.6m/£27m headline is package; guaranteed is £20m, below Drogba.**

### 3 · 2005-06 — ⚑ Cross-currency (Essien £24.4m vs Ramos €27m)

- **Michael Essien** | Chelsea ← Lyon | **£24.4m** (flat agreed fee, no add-on split reported) | — | summer 2005 (agreed 14 Aug, completed 19 Aug) | COLLECTED. *Cite:* Wikipedia — "Lyon and Chelsea agreed a £24.4 million fee" — https://en.wikipedia.org/wiki/Michael_Essien
- **Sergio Ramos** | Real Madrid ← Sevilla | **€27m** ("record for a Spanish defender", buyout-level) | — | summer 2005 | UNCOLLECTED. *Cite:* Wikipedia — "purchased by Real Madrid for €27 million" — https://en.wikipedia.org/wiki/Sergio_Ramos . **Cross-currency: €27m vs £24.4m; £24.4m ≈ €35m post-FX → Essien expected top, land both.**
- *Exhaustiveness:* Robinho → Real Madrid **€24m guaranteed** (Real comms: "we will pay €24m, 60% of the buyout"); Júlio Baptista €20m; Vieira → Juventus €20m. All below the top pair.

### 4 · 2006-07 — Clear

- **Andriy Shevchenko** | Chelsea ← AC Milan | **£30.8m** (€43.875m; British record) | — | summer 2006 (28 May) | COLLECTED. *Cite:* Sky Sports — "£30.8 million (€43.875 million), topping Essien… record for a player signed by an English club" — https://www.skysports.com/football/news/11661/12950536/
- *Exhaustiveness:* top EUR = Mahamadou Diarra → Real Madrid €26m; Ibrahimović → Inter €24.8m. Both well below £30.8m (≈€45m) — no cross-currency contest.

### 5 · 2007-08 — ⚑ Cross-currency + Torres fee dispute

- **Arjen Robben** | Real Madrid ← Chelsea | **€36m** (£24m; some 2007 listings €35m) | — | summer 2007 (22 Aug) | UNCOLLECTED. *Cite:* Sportslens summer-2007 list + Wikipedia "£24 million (€35 million)" — https://en.wikipedia.org/wiki/Arjen_Robben
- **Fernando Torres** | Liverpool ← Atlético | **disputed: ~£20m net / €30m gross / up to £26.5m** | could rise | summer 2007 (3 Jul) | COLLECTED. *Cite:* Wikipedia — Benítez "around £20 million… takes into account [Luis] García's move to Atlético"; UEFA headline "€30m" — https://en.wikipedia.org/wiki/Fernando_Torres . **Land both: at the £26.5m gross reading, £26.5m ≈ €39m > Robben €36m post-FX — so Torres's fee resolution can flip the season. The base reading (£20m net / €30m gross) puts Robben top.**
- *Exhaustiveness:* Pepe → Real €30m; Sneijder → Real €27m; Ribéry → Bayern €25m. Below Robben.

### 6 · 2008-09 — Clear

- **Robinho** | Man City ← Real Madrid | **£32.5m** (€41-42m; British record at the time) | — | summer 2008 (deadline day 1 Sep) | COLLECTED. *Cite:* CNN "Robinho joins Manchester City for British record fee" — https://edition.cnn.com/2008/SPORT/football/09/01/mancity.robinho/
- *Exhaustiveness:* Berbatov → Man Utd £30.75m (same deadline day); Dani Alves → Barça €29.5m; Ronaldinho → AC Milan €21m. All below.

### 7 · 2009-10 — Clear (world record)

- **Cristiano Ronaldo** | Real Madrid ← Man Utd | **€94m / £80m** (world record; flat, no add-on caveat) | — | summer 2009 (registered 1 Jul) | UNCOLLECTED. *Cite:* France24 "Real Madrid to pay 94 million euros for Ronaldo" — https://www.france24.com/en/20090611-real-madrid-pay-94-million-euros-ronaldo-
- *Exhaustiveness:* Kaká → Real €65m; Tevez/Adebayor → Man City ~£25m each. Far below.

### 8 · 2010-11 — Clear (British record)

- **Fernando Torres** | Chelsea ← Liverpool | **£50m** (British record; single reported fee) | — | winter deadline day (31 Jan 2011) | COLLECTED. *Cite:* Wikipedia — "£50 million, which set a new record for a British transfer" (UEFA corroborates, 403'd on fetch) — https://en.wikipedia.org/wiki/Fernando_Torres
- *Exhaustiveness:* Andy Carroll → Liverpool £35m (same window); David Villa → Barça €40m; Džeko → Man City £27m. Below £50m on any FX.

### 9 · 2011-12 — ⚑ Cross-currency cluster + TPO

- **Javier Pastore** | PSG ← Palermo | **as-sourced headline €42m / actual €39.8m** (French record; QSI's first marquee buy) | — | summer 2011 (announced 6 Aug) | UNCOLLECTED. *Cite:* France24 "PSG confirm €43 million deal for Pastore" + UEFA record-transfer note — https://www.france24.com/en/20110730-paris-saint-germain-sign-pastore-record-43-million-euros-transfer-deal . **TPO dual-record (carry BOTH):** the widely-reported **as-sourced headline is €42m**; the **actual transfer fee was €39.8m**, of which agent Marcelo Simonian's company took €12.5m via third-party ownership, so Palermo banked only €22.8m. data-curator lands the row with both figures; €39.8m is the value most likely to survive a historian recount, €42m is the as-published number.
- **Radamel Falcao** | Atlético ← Porto | **€40m guaranteed** | €50m package | summer 2011 (18 Aug) | UNCOLLECTED. *Cite:* Wikipedia — "€40 million transfer fee; could rise to €50 million" — https://en.wikipedia.org/wiki/Radamel_Falcao
- **Sergio Agüero** | Man City ← Atlético | **£35m** ("in the region of £35m"; £38m incl. add-ons) | ~£38m | summer 2011 (28 Jul) | COLLECTED. *Cite:* Wikipedia — "fee… in the region of £35 million" — https://en.wikipedia.org/wiki/Sergio_Ag%C3%BCero . **£35m ≈ €40m post-FX — dead-level with Falcao, just under Pastore. Genuine 3-way cross-currency cluster: analyst must MAX Pastore €42m / Falcao €40m / Agüero £35m.**
- **Corrections (drop OUT — package mistaken for guaranteed):** Alexis Sánchez → Barça **€26m guaranteed** (pkg ~€37.5m); Cesc Fàbregas → Barça **€29m guaranteed** (pkg ~€34-39m). Both below the cluster on the guaranteed metric.

### 10 · 2012-13 — ⚑ EUR cluster (€40-42m)

- **Thiago Silva** | PSG ← AC Milan | **€42m** (most expensive defender at the time; no clean base/add-on split) | — | summer 2012 (14 Jul) | UNCOLLECTED. *Cite:* HuffPost "Thiago Silva To PSG… For €42 Million" + Wikipedia — https://en.wikipedia.org/wiki/Thiago_Silva
- **Lucas Moura** | PSG ← São Paulo | **€40m guaranteed** | ~€45m package | agreed Aug 2012, registered Jan 2013 (→ 2012-13 either way) | UNCOLLECTED. *Cite:* UEFA "PSG land Lucas from São Paulo" (€40m) — https://www.uefa.com/uefachampionsleague/news/0200-0e7ea1605a4f-d7ff3d19969f-1000--psg-land-lucas-from-sao-paulo/
- **Javi Martínez** | Bayern ← Athletic Bilbao | **€40m** (buy-out clause = fully guaranteed; Bundesliga record) | — | summer 2012 | UNCOLLECTED. *Cite:* UEFA "Javi Martínez leaves Bilbao for Bayern" — https://www.uefa.com/uefachampionsleague/news/0200-0e7edde34580-7c4d949a529f-1000--javi-martinez-leaves-bilbao-for-bayern/
- **Eden Hazard** | Chelsea ← Lille | **~£32m** (≈€39m; top COLLECTED/GBP deal) | — | summer 2012 (4 Jun) | COLLECTED. *Cite:* Wikipedia — https://en.wikipedia.org/wiki/Eden_Hazard . **Cross-currency co-candidate just below the €40-42m cluster.**
- **Hulk → Zenit €55m EXCLUDED** (Zenit non-cohort). Analyst MAXes Thiago Silva / Lucas / Javi Martínez (+ Hazard FX-check).

### 11 · 2013-14 — Clear (world record)

- **Gareth Bale** | Real Madrid ← Tottenham | **€100m** (£85.3m; world record; instalment schedule €99.74m) | — | summer 2013 (1 Sep) | UNCOLLECTED. *Cite:* UEFA "Bale completes Madrid move" + CNBC "record 100 million euro fee" — https://www.cnbc.com/2013/09/02/bale-transfer-sealed-with-record-100-million-euro-fee.html . *Spanish-press/RM-TV cited a lower €91m; British press + the instalment schedule confirm the ~€100m level.*
- *Exhaustiveness — Neymar addressed:* Neymar → Barça **guaranteed transfer fee €57.1m** (the €86.2m figure is total cost incl. €40m to N&N family company, signing-on, agent — not transfer fee). Cavani → PSG €64.5m; Özil → Arsenal £42.4m (top collected). All below Bale.

### 12 · 2014-15 — ⚑ Cross-currency tie (Suárez £75m vs James €80m)

- **Luis Suárez** | Barcelona ← Liverpool | **£75m headline** (officially undisclosed; ~€81.7m at the time) | — | summer 2014 (11 Jul) | UNCOLLECTED. *Cite:* FourFourTwo/PA "Liverpool accept Barcelona's £75m offer" — https://www.fourfourtwo.com/news/on-this-day-in-2014-liverpool-accept-barcelonas-pound75m-offer-for-luis-suarez-1625914809000 . *Football Leaks later put actual at £64.98m — flag for historian; as-sourced 2014 headline = £75m.*
- **James Rodríguez** | Real Madrid ← Monaco | **~€80m** (£63m; officially undisclosed, Monaco asking €75m, agreed ≈€80m) | up to €88m w/ variables | summer 2014 (22 Jul) | UNCOLLECTED. *Cite:* France24 "Rodríguez signs '€80m' contract with Real Madrid" — https://www.france24.com/en/20140722-colombia-rodriguez-signs-contract-real-madrid
- **Resolution:** £75m vs €80m — cannot rank without FX (at 2014 rates £75m ≈ €94m would put Suárez above; the no-FX rule keeps them co-leaders). Analyst MAXes both. **Landed floor:** Suárez's £75m is the as-sourced 2014 headline, but Football Leaks later restated the *actual* paid fee to **£64.98m** — so if Suárez is revised down toward that, **James €80m is the landed floor** and the denominator never drops below it. That is exactly why James is recorded, not just noted.
- *Exhaustiveness:* Di María → Man Utd **£59.7m** (British record, top COLLECTED deal) — clearly third.

### 13 · 2015-16 — ⚑ Cross-currency (De Bruyne £54.5m vs Di María €63m)

- **Kevin De Bruyne** | Man City ← Wolfsburg | **£54.5m** (Sky; second-highest British fee at the time) | rising to ~£58m | summer 2015 (30 Aug) | COLLECTED. *Cite:* Sky Sports — "a fee of £54.5m, the second highest transfer fee ever paid by a British club" — https://www.skysports.com/football/news/11679/9972617/
- **Ángel Di María** | PSG ← Man Utd | **€63m** (£44.3m) | — | summer 2015 | UNCOLLECTED. *Cite:* Sky Sports (Man Utd sale confirmation) — https://www.skysports.com/football/news/11667/9938521/ . **Nominal trap: €63m > £54.5m, but £54.5m ≈ €76m post-FX → De Bruyne expected top. Land both so the MAX is provably correct.**
- *Exhaustiveness:* Sterling → Man City ~£44-49m; Martial → Man Utd £36m base (big add-ons, guaranteed only £36m). Below.

### 14 · 2016-17 — Clear (world record)

- **Paul Pogba** | Man Utd ← Juventus | **€105m** (£89.3m; world record) | +€5m on conditions | summer 2016 (9 Aug) | COLLECTED. *Cite:* Sky Sports "world-record £89m" + Al Jazeera (Juventus filing: "€105 million… may increase by €5 million on achieving given conditions") — https://www.aljazeera.com/sports/2016/8/9/paul-pogba-signs-with-manchester-united-for-89-million
- *Exhaustiveness:* Higuaín → Juventus **€90m** (release clause; record for Italian football) — the EUR runner-up, clearly below €105m. Stones → Man City £47.5m.

### 15 · 2017-18 — Clear (world record)

- **Neymar** | PSG ← Barcelona | **€222m** (release clause paid in full — fully guaranteed, no add-ons) | — | summer 2017 (3 Aug) | UNCOLLECTED. *Cite:* Al Jazeera "Neymar signs PSG deal… triggered his 222 million euros release clause" + ESPN — https://www.aljazeera.com/sports/2017/8/3/neymar-signs-psg-deal-to-complete-world-record-transfer
- *Date-rule confirmation:* Mbappé joined PSG on **loan** in summer 2017; permanent obligation dated July 2018 → belongs to **2018-19**, not here.
- *Exhaustiveness:* Coutinho → Barça €120m (Jan 2018); Dembélé → Barça €105m. Below Neymar.

### 16 · 2018-19 — ⚑ Guaranteed-vs-package (Mbappé)

- **Kylian Mbappé** | PSG ← Monaco | **€145m guaranteed** + €35m add-ons = **€180m package** | permanent dated 1 Jul 2018 | UNCOLLECTED. *Cite:* **ARS-006 spike (football-historian-verified): "€145m guaranteed + €35m = €180m package; TM's two-row structure maps 1:1 onto R7's two linked events"** — `.excn/research/spike-ars-006-transfermarkt-fees.md`. Outlet layer: Sky reports the €180m as a single mandatory-purchase obligation (£166m) without isolating the guaranteed sub-figure — https://www.skysports.com/football/news/11820/11014378/ . **Resolution: record €145m guaranteed (€180m package). Mbappé is cohort max on either reading** (next is CR7 €100m).
- *Exhaustiveness:* Cristiano Ronaldo → Juventus **€100m guaranteed** (+~€12m costs); Kepa → Chelsea **€80m/£71.6m** (release clause, world-record GK, top COLLECTED deal). Both below €145m.

### 17 · 2019-20 — ⚑ Near-pair (Félix €126m vs Griezmann €120m)

- **João Félix** | Atlético ← Benfica | **€126m** (€30m up front + €96m instalments + €12m mediation; instalment schedule = guaranteed) | — | summer 2019 (3 Jul) | UNCOLLECTED. *Cite:* SI "Félix joins Atlético in €126m deal" + Sky — https://www.si.com/soccer/2019/07/03/joao-felix-joins-atletico-madrid-eu126m-deal-benfica . *One outlet (Squawka) framed €126m as add-on-inclusive — flag for historian.*
- **Antoine Griezmann** | Barcelona ← Atlético | **€120m** (release clause paid in full — clean guaranteed) | — | summer 2019 | UNCOLLECTED. *Cite:* Sky — "Barcelona paid his €120m release clause" — https://www.skysports.com/football/news/11833/11761753/
- **Resolution:** both EUR, ~5% gap → Félix expected top, but land Griezmann (a clean €120m release clause) so a Félix downward revision can't silently move the denominator.
- *Exhaustiveness:* Hazard → Real €100m; Maguire → Man Utd £80m (world-record defender, top COLLECTED). Below.

### 18 · 2020-21 — ⚑ Guaranteed ambiguity (Havertz) + swap flag (Arthur)

- **Kai Havertz** | Chelsea ← Bayer Leverkusen | **€80m guaranteed** (+€20m add-ons; some outlets cite a blended £75.8m, or £62m rising to £71m) | ~€100m / £89m package | summer 2020 (4 Sep) | COLLECTED. *Cite:* Sky negotiation report "€80m fee plus €20m add-ons" — https://www.skysports.com/football/news/11668/12060588/ . **Guaranteed figure flagged: best-supported = €80m (≈£71-72m).**
- **Arthur Melo** | Juventus ← Barcelona | **€72m guaranteed** (+€10m variables) | — | summer 2020 (29 Jun) | UNCOLLECTED. *Cite:* FC Barcelona official — https://www.fcbarcelona.com/en/news/1700293/agreement-with-juventus-for-the-transfer-of-arthur . **Swap flag: a Pjanić-swap structure (Pjanić → Barça €60m+€5m) engineered for capital-gains accounting — €72m may not be a true market price. Domain judgment for historian/analyst on whether a swap-inflated fee can set a denominator.**
- **Rúben Dias** | Man City ← Benfica | **€68m / £62m guaranteed** (rising to €71.6m; Otamendi went the other way) | — | summer 2020 (29 Sep) | COLLECTED. *Cite:* Sky / Wikipedia — https://en.wikipedia.org/wiki/R%C3%BAben_Dias
- **Resolution:** COVID-depressed market. Havertz €80m expected top; land Arthur €72m (with swap caveat) and Dias €68m/£62m (cross-currency) for stability.

### 19 · 2021-22 — ⚑ Near-tie, both GBP (rankable)

- **Jack Grealish** | Man City ← Aston Villa | **£100m** (release clause, straight-cash activation — fully guaranteed; British record) | — | summer 2021 (5 Aug) | COLLECTED. *Cite:* Sky "smashed the British transfer record… £100m" — https://www.skysports.com/football/news/11095/12371665/
- **Romelu Lukaku** | Chelsea ← Inter | **£97.5m** (~€115m; club record; instalments = guaranteed) | — | summer 2021 | COLLECTED. *Cite:* Sky "club-record £97.5m from Inter Milan" — https://www.skysports.com/football/news/11668/12375524/
- **Resolution:** both GBP, £2.5m apart → **rankable without FX**: Grealish £100m tops. Land both (both COLLECTED; tag robust) so a Grealish revision below £97.5m can't silently move it.

### 20 · 2022-23 — Clear (British record)

- **Enzo Fernández** | Chelsea ← Benfica | **£106.8m** (€121m; British record; £30m + five instalments = guaranteed, no add-ons noted) | — | winter deadline day (31 Jan 2023) | COLLECTED. *Cite:* Sky "Chelsea agreed a deal of €121m… first instalment of £30m… five further instalments" — https://www.skysports.com/football/news/11668/12799395/
- *Exhaustiveness:* Antony → Man Utd **£80.75m guaranteed** (€95m base; +£4.25m = £85m package — note the headline £85m is package); Tchouaméni → Real €80m; Núñez → Liverpool £64m guaranteed. All below Enzo.

### 21 · 2023-24 — ⚑ Guaranteed tie at £100m + cross-currency (Bellingham)

- **Declan Rice** | Arsenal ← West Ham | **£100m guaranteed** | £105m package (+£5m, £1m per CL qualification when starting ≥60%) | summer 2023 (15 Jul) | COLLECTED. *Cite:* Goal "Guaranteed fee: £100m upfront; Add-ons: £5m; Total: £105m" — https://www.goal.com/en/news/explained-declan-rice-west-ham-arsenal-payment-structure/blt9e6dbe2b75e0a400
- **Moisés Caicedo** | Chelsea ← Brighton | **£100m guaranteed** | £115m package (+£15m; British record) | summer 2023 (14 Aug) | COLLECTED. *Cite:* Sky "Initial Fee: £100m; Add-ons: £15m; Total: £115m… eclipses the £106.8m for Enzo" — https://www.skysports.com/football/news/11741/12939945/
- **Jude Bellingham** | Real Madrid ← Dortmund | **€103m guaranteed** (+variables to €133.9m) | — | summer 2023 | UNCOLLECTED. *Cite:* CBS Sports "€103 million deal" — https://www.cbssports.com/soccer/news/jude-bellingham-to-real-madrid-transfer-borussia-dortmund-england-star-heads-to-spain-in-eur103-million-deal/ . **Nominal trap: €103m > £100m, but ≈£88m post-FX → the GBP pair tops; land Bellingham to prove it.**
- **Resolution:** Rice and Caicedo both **exactly £100m guaranteed** → guaranteed-fee tie (both COLLECTED; Caicedo holds the package/British-record headline at £115m vs Rice £105m). Analyst MAXes Rice £100m = Caicedo £100m, with Bellingham €103m landed as the cross-currency check.
- *Exhaustiveness:* Harry Kane → Bayern — base **deliberately kept sub-€100m** (~€95-98m + two charity friendlies vs Spurs to stay under €100m), package ~€114m. Below the GBP pair.

### 22 · 2024-25 — ⚑ Near-pair, EUR; quiet market for the giants

- **Julián Álvarez** | Atlético ← Man City | **€75m guaranteed** (£64m up front) | €95m / £82m package (+€20m add-ons) | summer 2024 | UNCOLLECTED. *Cite:* Sky "Atletico will pay £64m (€75m) up front with the remainder coming in add-ons" — https://www.skysports.com/football/news/11679/13191744/
- **Khvicha Kvaratskhelia** | PSG ← Napoli | **~€70m guaranteed** (pkg ~€80m) | winter (17 Jan 2025) | UNCOLLECTED. *Cite:* CBS Sports — https://www.cbssports.com/soccer/news/psg-announce-khvicha-kvaratskhelia-transfer-for-over-72-million/ . **EUR runner-up ~7% below Álvarez — land for stability.**
- **Omar Marmoush** | Man City ← Eintracht Frankfurt | **£59m guaranteed** (≈€70m) | £63.2m package (+£4.2m / €5m bonuses; ~€80m all-in) | winter (23 Jan 2025) | COLLECTED. *Cite:* Sky "completes January move for initial £59m" — https://www.skysports.com/football/news/11095/13291223/omar-marmoush-transfer-to-man-city-eintracht-frankfurt-forward-completes-january-move-for-initial-lb59m . **Runner-up band, FX-stability only — does NOT change the setter (Álvarez €75m clears both Marmoush and Kvaratskhelia). Added because it is the top GBP figure near the band: if FX moves, a £59m/≈€70m GBP deal must already be landed so the post-FX MAX is provable.**
- **Correction:** Dominic Solanke → Tottenham widely cited "£65m" is the **package**; guaranteed is **£55m** — below Álvarez's €75m, not a near-tie. *(Sky — https://www.skysports.com/football/news/11675/13194546/.)*
- *Resolution:* Real Madrid signed Mbappé on a **free**, so the giants' market was quiet. Álvarez €75m expected top; the runner-up band (Kvaratskhelia €70m, Marmoush £59m/≈€70m) is FX-stability only. Leny Yoro → Man Utd €62m guaranteed is the top COLLECTED deal above Marmoush.

### 23 · 2025-26 — Clear (British record)

- **Alexander Isak** | Liverpool ← Newcastle | **£125m guaranteed** (British record; fixed) | ~£130m (~£5m add-ons) | summer deadline day (1 Sep 2025) | COLLECTED. *Cite:* Liverpool FC official "British transfer record fee of £125m" + Sky — https://www.liverpoolfc.com/news/liverpool-agree-british-record-ps125m-fee-isak
- *Exhaustiveness:* Florian Wirtz → Liverpool **£100m guaranteed** (+£16m = £116m package) — below Isak. **Jan 2026 window checked** (Sky/ESPN window round-ups): largest cohort buy ≈ Man City's Semenyo ~£64m — nothing near £125m. Coverage Window closes 1 Jun 2026, so 2025-26 is final and complete.

---

## Ambiguity flags — seasons where analyst must MAX over 2+ candidates

| Season | Type | Candidates analyst must MAX |
|---|---|---|
| 2003-04 | Guaranteed tie | Beckham €25m **=** Ronaldinho €25m (both EUR) |
| 2004-05 | Package + cross-currency | Drogba £24m / Eto'o €24m / Rooney £20m-guaranteed |
| 2005-06 | Cross-currency | Essien £24.4m / Ramos €27m |
| 2007-08 | Cross-currency + fee dispute | Robben €36m / Torres £20m-net–£26.5m-gross |
| 2011-12 | Cross-currency cluster | Pastore €42m (TPO: €39.8m actual) / Falcao €40m / Agüero £35m |
| 2012-13 | EUR cluster | Thiago Silva €42m / Lucas €40m / Javi Martínez €40m (+ Hazard £32m FX-check) |
| 2014-15 | Cross-currency tie | Suárez £75m / James €80m |
| 2015-16 | Cross-currency | De Bruyne £54.5m / Di María €63m |
| 2016-17 | (clear) EUR runner-up | Pogba €105m (Higuaín €90m landed for margin) |
| 2018-19 | Guaranteed-vs-package | Mbappé €145m guaranteed (€180m package) |
| 2019-20 | EUR near-pair | Félix €126m / Griezmann €120m |
| 2020-21 | Guaranteed ambig + swap | Havertz €80m / Arthur €72m (swap) / Dias €68m-£62m |
| 2021-22 | GBP near-tie (rankable) | Grealish £100m / Lukaku £97.5m |
| 2023-24 | Guaranteed tie + cross-currency | Rice £100m **=** Caicedo £100m / Bellingham €103m |
| 2024-25 | EUR near-pair + GBP band | Álvarez €75m / Kvaratskhelia €70m / Marmoush £59m (≈€70m) |

## Guaranteed ⟶ package strippings (standing record)

Every cohort-buyer candidate in this register whose **Guaranteed Fee (the metric)** was stripped
from a larger **Package Fee** — recorded here with both numbers and the delta, so the historian's
stripping is the durable record. **The European-cohort collection phase must not re-introduce any
"package" column below as if it were the fee.** Flat/clean deals (release-clause-in-full, buy-out
clause, pure instalment) are excluded — they had no add-on layer to strip; the notable ones are
listed under "no-strip" beneath. As-sourced currency throughout.

| Season | Player | Buyer | **Guaranteed (metric)** | Package (stripped from) | Delta = excluded add-ons | Citation |
|---|---|---|---|---|---|---|
| 2003-04 | David Beckham | Real Madrid | **€25m** | €35m | €10m (CL qualification/QF-conditional) | PA wire (aleagues.com.au) |
| 2003-04 | Ronaldinho | Barcelona | **€25m** | €30m | €5m (variables) | FC Barcelona official |
| 2004-05 | Wayne Rooney | Man Utd | **£20m** | £25.6m–£27m | £7m (contingencies) | Wikipedia (Rooney) |
| 2011-12 | Radamel Falcao | Atlético | **€40m** | €50m | €10m (performance clauses) | Wikipedia (Falcao) |
| 2012-13 | Lucas Moura | PSG | **€40m** | ~€45m | ~€5m | UEFA |
| 2016-17 | Paul Pogba | Man Utd | **€105m** | €110m | €5m (on given conditions) | Al Jazeera (Juventus filing) |
| 2018-19 | Kylian Mbappé | PSG | **€145m** | €180m | €35m (add-ons) | ARS-006 spike (historian-verified) + Sky |
| 2018-19 | Cristiano Ronaldo | Juventus | **€100m** | ~€112m | ~€12m (additional costs/solidarity) | Managing Madrid |
| 2020-21 | Kai Havertz | Chelsea | **€80m** | ~€100m | €20m (add-ons) | Sky |
| 2020-21 | Arthur Melo | Juventus | **€72m** | €82m | €10m (variables — swap-structured) | FC Barcelona official |
| 2020-21 | Rúben Dias | Man City | **€68m / £62m** | €71.6m | ~€3.6m | Sky / Wikipedia |
| 2022-23 | Antony | Man Utd | **~€90m (£80.75m)** | ~€95m (£85m) | ~€5m / £4.25m *(split approximate — confirm at collection)* | FootballTransfers |
| 2023-24 | Declan Rice | Arsenal | **£100m** | £105m | £5m (£1m per CL qualification, ≥60% starts) | Goal |
| 2023-24 | Moisés Caicedo | Chelsea | **£100m** | £115m | £15m (add-ons) | Sky |
| 2023-24 | Jude Bellingham | Real Madrid | **€103m** | €133.9m | €30.9m (variables) | CBS Sports |
| 2024-25 | Julián Álvarez | Atlético | **€75m** | €95m | €20m (add-ons) | Sky |
| 2024-25 | Khvicha Kvaratskhelia | PSG | **~€70m** | ~€80m | ~€10m | CBS Sports |
| 2024-25 | Omar Marmoush | Man City | **£59m** | £63.2m | £4.2m / €5m (bonuses) | Sky |
| 2024-25 | Dominic Solanke | Tottenham | **£55m** | £65m | £10m (add-ons) | Sky |
| 2025-26 | Alexander Isak | Liverpool | **£125m** | ~£130m | ~£5m (add-ons) | Liverpool FC official |
| 2025-26 | Florian Wirtz | Liverpool | **£100m** | £116m | £16m (add-ons) | Sky |

**Special — non-add-on strippings (carry both, distinct from add-ons):**

| Season | Player | Buyer | **As-sourced fee (metric)** | Larger figure to NOT use | Why the larger figure is wrong | Citation |
|---|---|---|---|---|---|---|
| 2013-14 | Neymar | Barcelona | **€57.1m** (transfer fee) | €86.2m (total cost) | €86.2m bundles €40m to the N&N family company, signing-on and agent fees — **not** transfer fee or add-ons | Barça official breakdown (Bleacher Report) |
| 2011-12 | Javier Pastore | PSG | **€42m hdl / €39.8m actual** | — | €42m is the published headline; €39.8m the actual fee (€12.5m TPO to agent's company) — neither is an add-on package | France24 / UEFA |
| 2014-15 | Luis Suárez | Barcelona | **£75m** (2014 headline) | — | Football Leaks restated *actual* to £64.98m; James €80m is the landed floor regardless | FourFourTwo/PA |

**No-strip (flat/clean — recorded so the phase knows there is nothing to strip):** Cristiano
Ronaldo 2009 €94m, Fernando Torres 2011 £50m, Gareth Bale €100m, Neymar 2017 €222m (release clause
in full), Javi Martínez 2012 €40m (buy-out clause), Griezmann 2019 €120m (release clause), João
Félix 2019 €126m (instalment, no add-ons), Grealish 2021 £100m, Lukaku 2021 £97.5m, Enzo 2023
£106.8m. These are guaranteed = package; no add-on layer exists.

## Notes for the football-historian completeness gate

Where I'd most want an independent eye, ranked by load-bearing risk:

1. **2011-12 — Pastore.** A deal absent from my first-pass hypotheses; it's the EUR leader and may
   be the season max over Falcao. Two open questions: (a) is the as-sourced figure €42m or €39.8m
   (TPO to the agent's company)? (b) flat vs structured? My read: record €42m headline with the
   €39.8m-actual note. **This is the candidate most likely to move under scrutiny.**
2. **2004-05 — Drogba over Rooney.** Flips my Rooney hypothesis. Turns on Drogba's £24m being
   guaranteed and Rooney's headline being package (£20m guaranteed + £7m). **Resolved at the gate:**
   Drogba's £24m is now multi-outlet corroborated and football-historian-verified live — no large
   undisclosed add-on layer; £24m stands as guaranteed.
3. **2003-04 & 2023-24 — the two genuine ties.** Beckham=Ronaldinho (€25m) and Rice=Caicedo
   (£100m). Confirm neither pair has a hidden tiebreaker in the guaranteed line.
4. **2018-19 — Mbappé €145m vs €180m.** I lean on our own ARS-006 spike (historian-verified
   €145m guaranteed) over tier-1 outlets that quote €180m as one obligation. Confirm that
   precedent still governs.
5. **2020-21 — Arthur swap.** Whether a capital-gains swap fee (€72m nominal) is admissible as a
   denominator-setter is a domain-judgment call, not a sourcing one. Below Havertz regardless, so
   it only matters if Havertz's guaranteed figure resolves lower than €72m.
6. **Citation quality (strongest reachable outlet):** BBC is blocked to crawlers here, so the
   pre-2010 deals (Beckham, Essien, Robben) lean on PA-wire/Wikipedia secondaries — data-curator's
   provenance rows should record the **strongest reachable outlet**, not the secondary, where a
   better one exists. **Drogba £24m is now resolved** — multi-outlet corroborated and
   historian-verified live, no longer a believed-undisclosed flag. Several modern deals carry
   officially-undisclosed-but-reported fees (Torres-2007, Suárez, James); those keep the as-sourced
   headline with the restated-actual carried alongside (see the strippings/actuals records).

## Licensing / access posture (constraint: named on every recommendation)

All figures are **publicly reported transfer facts** drawn from outlet reporting (Sky, UEFA,
France24, CNN, CBS, club statements) plus Wikipedia/PA-wire cross-checks — not from a
ToS-restricted bulk scrape. No licensing constraint attaches to citing a reported fee. When
data-curator lands the **uncollected-club setting transfers** into root, those rows ride
ADR-0004's personal-use, non-redistribution posture like the rest of the fee layer; licensing
re-review is mandatory only if a distribution decision is ever made. The CC0 transfermarkt
identity spine remains available for `player_source_ids` on these players (per ARS-006).

---

*Evaluation + candidates only. Source commitment and root-row creation are data-curator's;
completeness adjudication is football-historian's. — source-scout, 2026-06-08*
