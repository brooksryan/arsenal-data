---
status: accepted
---
# Season normalization divides by the cohort-max Guaranteed Fee, one denominator per season

Chart intent 4 wants fees shown relative to the spending of their time. We normalize per Transfer Season: the largest Guaranteed Fee paid by any of the 18 cohort clubs that season = 100, 0 stays 0, pure linear; Fee Received divides by the same denominator, which keeps normalized net spend a pure rescale of raw net spend (N̂ = 100·(P−R)/D — with separate denominators the sign can flip). Denominators are computed in EUR at the ECB daily reference rate on the agreement date, normalized values are within-season only (never accumulated across seasons, since D varies), and the scale is named "cohort-max" — not "market max": Hulk→Zenit (2012) likely out-paid every cohort club that season.

## Considered options

- World-record fee as denominator — rejected: requires sourcing transfers outside the named cohort (purpose-before-collection) for marginal gain; the cohort contains the actual market max in nearly every window season.
- Inflation index — rejected for intent 4: answers a different question; remains available as a separately-named adjustment.
- Per-series denominators — rejected: breaks net-spend algebra (one-denominator standard).
