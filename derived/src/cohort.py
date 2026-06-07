"""Comparison Cohort membership — project metadata, not root data (PRD-001).

Slugs follow root's club_id vocabulary. Clubs not yet present in root
(European Cohort members before ARS-003) are listed with their expected
slugs; reconcile against root's clubs/club_aliases when ARS-003 batches
land — membership here, identity in root.
"""

ARSENAL = ["arsenal"]

BIG_SIX_RIVALS = [
    "manchester-united",
    "manchester-city",
    "chelsea",
    "liverpool",
    "tottenham-hotspur",
]

ERA_RIVALS = [
    "leicester-city",
    "newcastle-united",
    "aston-villa",
]

EUROPEAN_COHORT = [
    "barcelona",
    "real-madrid",
    "atletico-madrid",
    "bayern-munich",
    "borussia-dortmund",
    "paris-saint-germain",
    "juventus",
    "inter-milan",
    "ac-milan",
]

FULL_COHORT = ARSENAL + BIG_SIX_RIVALS + ERA_RIVALS + EUROPEAN_COHORT  # 18 clubs

# Named build scopes. The tracer scope exists because ARS-001's root slice is
# Arsenal's fixture list: opponents' rows in it are real results but PARTIAL
# series for those clubs — publishing them as drv_performance_running lines
# would invite the exact misreading the era-honest philosophy bans. Full
# cohort scope activates with ARS-003.
SCOPES = {
    "arsenal-tracer": ARSENAL,
    "full-cohort": FULL_COHORT,
}
