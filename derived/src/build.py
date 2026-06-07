"""Deterministic rebuild of results-side derived tables from root.

Root is READ-ONLY here (DATA_STANDARDS rule 6). Every build drops and
recreates its drv_* tables from root state — idempotent by construction
(PRD-001 testing decision: two consecutive rebuilds produce identical tables).

Tables:
  drv_club_match_scored      one row = cohort club × scoreable competitive match
  drv_performance_running    one row = cohort club × match sequence from start season
"""

import pandas as pd

from . import scoring

# THE single mapping point from the approved root schema to the derivation
# contract (contracts.MATCH_COLUMNS). Pinned to data-curator's ratified DDL:
# matches JOIN competitions, match_date → kickoff_date, comp_type/tier/name
# from the competitions row.
MATCHES_QUERY = """
SELECT m.match_id,
       m.match_date            AS kickoff_date,
       m.season,
       c.name                  AS competition,
       c.comp_type             AS competition_type,
       c.tier,
       m.home_club_id, m.away_club_id,
       m.ft_home, m.ft_away,
       m.aet_home, m.aet_away,
       m.pens_home, m.pens_away,
       m.result_type,
       m.shootout_winner_club_id
FROM matches m
JOIN competitions c USING (competition_id)
"""

DEFAULT_START_SEASON = "2006-07"  # R2: accumulation starts at the opening 2006-07 fixtures


def derive_club_match_scored(matches: pd.DataFrame, cohort_ids) -> pd.DataFrame:
    """Score every scoreable match from each cohort club's perspective."""
    cohort = set(cohort_ids)
    matches = matches.astype(object).where(pd.notnull(matches), None)
    rows = []
    for m in matches.sort_values(["kickoff_date", "match_id"]).to_dict("records"):
        scored = scoring.score_match(m)
        if scored is None:
            continue
        home_result, away_result, decided_by = scored
        flag = m["result_type"] if m["result_type"] != "played" else None
        for club_id, result in (
            (m["home_club_id"], home_result),
            (m["away_club_id"], away_result),
        ):
            if club_id not in cohort:
                continue
            rows.append(
                {
                    "club_id": club_id,
                    "match_id": m["match_id"],
                    "kickoff_date": m["kickoff_date"],
                    "season": m["season"],
                    "competition": m["competition"],
                    "competition_type": m["competition_type"],
                    "tier": m["tier"],
                    "result": result,
                    "score_delta": scoring.DELTA[result],
                    "decided_by": decided_by,
                    "result_flag": flag,
                    "shootout_winner_club_id": m["shootout_winner_club_id"],
                }
            )
    return pd.DataFrame(rows)


def derive_performance_running(
    scored: pd.DataFrame, start_season: str = DEFAULT_START_SEASON
) -> pd.DataFrame:
    """Cumulative score + per-match rolling average per club, ordered by
    (kickoff_date, match_id), from start_season onward (R2)."""
    start = scoring.season_start_year(start_season)
    df = scored[scored["season"].map(scoring.season_start_year) >= start].copy()
    df = df.sort_values(["club_id", "kickoff_date", "match_id"]).reset_index(drop=True)
    df["matches_played"] = df.groupby("club_id").cumcount() + 1
    df["cumulative_score"] = df.groupby("club_id")["score_delta"].cumsum()
    # The named volume-conflation control (R2): per-match average to date.
    df["avg_score_per_match"] = df["cumulative_score"] / df["matches_played"]
    return df


def _write_table(derived_conn, name: str, df: pd.DataFrame) -> None:
    derived_conn.execute(f"DROP TABLE IF EXISTS {name}")
    df.to_sql(name, derived_conn, index=False)
    derived_conn.commit()


def build_all(root_conn, derived_conn, cohort_ids, start_season=DEFAULT_START_SEASON):
    """Full deterministic rebuild: root conn (read-only) → derived conn."""
    matches = pd.read_sql(MATCHES_QUERY, root_conn)
    scored = derive_club_match_scored(matches, cohort_ids)
    running = derive_performance_running(scored, start_season)
    _write_table(derived_conn, "drv_club_match_scored", scored)
    _write_table(derived_conn, "drv_performance_running", running)
    return {"drv_club_match_scored": scored, "drv_performance_running": running}
