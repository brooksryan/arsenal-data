"""Comparison Cohort membership — project metadata, not root data (PRD-001).

Slugs follow root's club_id vocabulary. Reconciled against root's clubs table
once the full cohort landed (post-B010/B011): two European slugs are not the
obvious guess — Barcelona is `fc-barcelona` and Inter Milan is `inter` (root
canonical "Inter"/ITA; distinct from `internacional`/BRA and `inter-miami-cf`).
All 18 now resolve to real club_ids carrying matches — membership here,
identity in root.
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
    "fc-barcelona",  # root canonical "FC Barcelona" (not "barcelona")
    "real-madrid",
    "atletico-madrid",
    "bayern-munich",
    "borussia-dortmund",
    "paris-saint-germain",
    "juventus",
    "inter",  # root canonical "Inter" / Inter Milan (not "inter-milan")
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
    "arsenal-plus-big-six": ARSENAL + BIG_SIX_RIVALS,  # B007/B008: six clubs complete
    "pl-cohort": ARSENAL + BIG_SIX_RIVALS + ERA_RIVALS,  # B009: nine clubs complete
    "full-cohort": FULL_COHORT,
}
