"""Input contract: the root interface this derivation consumes.

STATUS: pinned against data-curator's approved root schema (2026-06-07,
`pipelines/schema/`, ratified layout `data/root.sqlite` + `data/derived.sqlite`).
The single mapping point from real root columns to these contract names is
`build.MATCHES_QUERY` — real root: `matches JOIN competitions USING
(competition_id)`, with `match_date` aliased to `kickoff_date` and
`comp_type`/`tier`/`name` taken from the competitions row.

Result semantics consumed here (ADR-0001 + data-curator confirmations):
  - result_type='awarded' → the awarded official result sits in ft_*.
  - aet_* populated ONLY when extra time was played; ET is detected by
    aet-presence. COROLLARY: ft_* may be NULL on ET matches (sources state
    the 120' score without the 90' score; root keeps the gap). The scorer
    reads aet when present, else ft.
  - pens_* may exist WITHOUT aet_* (Community Shield goes straight to a
    shootout at 90'). Never infer extra time from pens-presence.

All values as-sourced; nothing computed root-side.
"""

# Contract columns as produced by build.MATCHES_QUERY.
MATCH_COLUMNS = [
    "match_id",
    "kickoff_date",             # root: matches.match_date; suspended/resumed attribute here (R4)
    "season",                   # as-sourced edition label, e.g. '2006-07'
    "competition",              # root: competitions.name
    "competition_type",         # root: competitions.comp_type — 'league', 'domestic-cup',
                                #   'league-cup', 'european', 'super-cup',
                                #   'club-world-cup', 'promotion-playoff' (R3 whitelist)
    "tier",                     # root: competitions.tier; NULL for non-league comps
    "home_club_id",
    "away_club_id",
    "ft_home", "ft_away",       # 90' layer (awarded matches: the awarded result); may be
                                #   NULL on ET matches per the corollary above
    "aet_home", "aet_away",     # 120' layer; NULL = no extra time
    "pens_home", "pens_away",   # shootout layer; NULL = no shootout; no aet precondition
    "result_type",              # played | awarded | abandoned | suspended_resumed | replay
    "shootout_winner_club_id",  # as-sourced own field (ADR-0001)
]

RESULT_TYPES = {"played", "awarded", "abandoned", "suspended_resumed", "replay"}
