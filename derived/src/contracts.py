"""Input contract: the root `matches` interface this derivation consumes.

STATUS: provisional. data-curator owns the root schema (WI-001 / ARS-001);
when the approved schema lands, the mapping from real root columns to this
contract is pinned in ONE place — `build.MATCHES_QUERY`. Until then the test
fixtures instantiate this contract directly.

Column semantics follow ADR-0001 (three as-sourced score layers + result_type)
and PRD-001's root-table sketch. All values as-sourced; nothing computed.
"""

# Required columns of the `matches` relation, as consumed by scoring/build.
MATCH_COLUMNS = [
    "match_id",                 # stable identifier (competition edition + round + leg + replay anchor root-side)
    "kickoff_date",             # ISO date; suspended/resumed matches attribute here per R4
    "season",                   # season edition label, e.g. '2006-07'
    "competition",              # competition name (root keeps id + aliases; name suffices for derivation)
    "competition_type",         # league | domestic_cup | league_cup | european | super_cup | cwc | playoff
    "tier",                     # league tier where applicable (Juventus Serie B 2006-07), else None
    "home_club_id",
    "away_club_id",
    "ft_home", "ft_away",       # full-time score layer (for awarded matches: the awarded official result)
    "aet_home", "aet_away",     # after-extra-time layer, only when ET was played, else None
    "pens_home", "pens_away",   # shootout layer, only when a shootout occurred, else None
    "result_type",              # played | awarded | abandoned | suspended_resumed | replay  (ADR-0001)
    "shootout_winner_club_id",  # stored separately so the alternative scoring stays recomputable
]

RESULT_TYPES = {"played", "awarded", "abandoned", "suspended_resumed", "replay"}
