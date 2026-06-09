"""Deterministic rebuild of results-side derived tables from root.

Root is READ-ONLY here (DATA_STANDARDS rule 6). Every build drops and
recreates its drv_* tables from root state — idempotent by construction
(PRD-001 testing decision: two consecutive rebuilds produce identical tables).

Tables:
  drv_club_match_scored      one row = cohort club × scoreable competitive match
  drv_performance_running    one row = cohort club × match sequence from start season
"""

import pandas as pd

from . import cohort, fx, scoring, transfers

# ARS-005: the transfer fee tracer is Arsenal-only (B005). The cohort fan-out +
# cohort-max EUR normalization are ADR-0003 / ARS-008-9, not these RAW tables.
TRANSFER_CLUB = "arsenal"

# ARS-008: the cohort-max denominator is computed over ALL 18 cohort buyers
# (FULL_COHORT), not the Arsenal-scoped RAW set — its scope label is fixed.
DENOMINATOR_SCOPE = "full-cohort"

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

# ARS-004 (Team Lead): the trailing-window control feeding NB1 is a moving
# average over the trailing 9 LEAGUE matches per club. Fixed at 9 by the
# requirement; the column name bakes the window in for the notebook reader.
LEAGUE_TRAILING_WINDOW = 9

# Named adjustment for the trailing series (DATA_STANDARDS rule 8; mirrored into
# drv_meta by rebuild.py and quoted inline in NB1). Names all four method
# choices the Team Lead fixed for ARS-004.
LEAGUE_TRAILING_ADJUSTMENT = (
    "Trailing-9 league form — a moving average of the Continuous Performance "
    "Score score_delta (+3 win / +1 draw / −3 loss) over the trailing 9 LEAGUE "
    "matches per club, re-sequenced league-only in (kickoff_date, match_id) "
    "order. DISTINCT from drv_performance_running.avg_score_per_match, which is "
    "the cumulative cum/n over ALL competitions. Named method choices: "
    "(1) full-window semantics, min_periods = 9 — the leading 8 league rows are "
    "NULL and the partial region is not plotted; (2) the window runs over the "
    "league-only RE-SEQUENCED series, never an all-competitions series filtered "
    "at render time; (3) the 2006–07 accumulation start (R2) is inherited from "
    "drv_performance_running; (4) tier does NOT weight the score (R3) — a "
    "lower-tier league result enters at a flat +3/+1/−3, tier riding along for "
    "annotation only. Within-club window: no normalization feeds arithmetic "
    "across series, so DATA_STANDARDS rule 9 (one denominator) is not triggered."
)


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


def derive_performance_league_trailing(running: pd.DataFrame) -> pd.DataFrame:
    """LEAGUE-only trailing moving average of the Continuous Performance Score
    score_delta, RE-SEQUENCED league-only per club, built off
    drv_performance_running.

    This is a recent-form / volume-conflation control distinct from the
    cumulative avg_score_per_match (cum/n): a rolling window over the trailing
    LEAGUE_TRAILING_WINDOW LEAGUE fixtures in date sequence, per club. It is the
    DEF-003 structural fix landed as ARS-004 scope — the render-time league-only
    re-accumulation moves out of the NB1 cell into a derived helper with a
    pytest home. See LEAGUE_TRAILING_ADJUSTMENT for the named method choices
    (mirrored into drv_meta and, later, NB1).

    Source is drv_performance_running, so the 2006–07 start (R2) is already
    applied; root stays read-only. The window is taken over the league-only
    RE-SEQUENCED series (competition_type == 'league' rows renumbered 1..N),
    NOT an all-competitions series filtered at render. min_periods == the window,
    so the leading window-1 rows are NULL (full-window semantics). Tier never
    weights the score (R3): score_delta is flat regardless of competitions.tier,
    which rides along for later annotation only.
    """
    league = running[running["competition_type"] == "league"].copy()
    league = league.sort_values(
        ["club_id", "kickoff_date", "match_id"]
    ).reset_index(drop=True)
    league["score_delta"] = pd.to_numeric(league["score_delta"])
    league["league_matches_played"] = league.groupby("club_id").cumcount() + 1
    league["trailing9_avg_score"] = league.groupby("club_id")["score_delta"].transform(
        lambda s: s.rolling(
            window=LEAGUE_TRAILING_WINDOW, min_periods=LEAGUE_TRAILING_WINDOW
        ).mean()
    )
    return league[
        [
            "club_id",
            "match_id",
            "kickoff_date",
            "season",
            "competition",
            "competition_type",
            "tier",
            "score_delta",
            "league_matches_played",
            "trailing9_avg_score",
        ]
    ]


def _write_table(derived_conn, name: str, df: pd.DataFrame) -> None:
    derived_conn.execute(f"DROP TABLE IF EXISTS {name}")
    df.to_sql(name, derived_conn, index=False)
    derived_conn.commit()


def _assert_cohort_resolves(matches: pd.DataFrame, cohort_ids) -> None:
    """Loud guard against club_id slug drift: every cohort slug MUST appear in
    root matches (home or away). A slug that resolves to zero matches would
    silently publish a short series (the placeholder-slug catch: `barcelona` vs
    `fc-barcelona`, `inter-milan` vs `inter`). We refuse to build instead of
    dropping a club without a sound — mirrors the harness wiki silent-drop guard.

    The check is at the MATCHES level, not the running level: a club present only
    before the R2 2006-07 start legitimately has zero running rows and is NOT an
    error (that exclusion is by design)."""
    present = set(matches["home_club_id"]) | set(matches["away_club_id"])
    missing = [c for c in cohort_ids if c not in present]
    if missing:
        raise ValueError(
            f"Cohort slug(s) resolve to ZERO root matches: {missing}. "
            "Likely club_id slug drift between cohort.py and root — reconcile "
            "against root's clubs table. Refusing to build a silently short "
            "series."
        )


def build_all(root_conn, derived_conn, cohort_ids, start_season=DEFAULT_START_SEASON):
    """Full deterministic rebuild: root conn (read-only) → derived conn."""
    matches = pd.read_sql(MATCHES_QUERY, root_conn)
    _assert_cohort_resolves(matches, cohort_ids)
    scored = derive_club_match_scored(matches, cohort_ids)
    running = derive_performance_running(scored, start_season)
    league_trailing = derive_performance_league_trailing(running)
    _write_table(derived_conn, "drv_club_match_scored", scored)
    _write_table(derived_conn, "drv_performance_running", running)
    _write_table(derived_conn, "drv_performance_league_trailing", league_trailing)
    return {
        "drv_club_match_scored": scored,
        "drv_performance_running": running,
        "drv_performance_league_trailing": league_trailing,
    }


def build_fx_reference(derived_conn):
    """(Re)build drv_fx_ecb_daily — the ADR-0006 ECB EUR/GBP reference series.
    Pure derived reference from the pinned snapshot; reads NO root (the rate
    series is a derivation input, not a cohort fact). Built ahead of the
    denominator + EUR-normalized layers so those builds are instant once
    B018 setters + Big-Six commits land. data-discipline-gated."""
    return fx.build_fx_reference(derived_conn)


# §2 scope: the 6 collected clubs (Arsenal + the 5 Big Six Rivals). Same code
# fans to all 18 when European roots land. drv_player_spell_fee stays Arsenal-
# scoped (the ARS-005 tracer); drv_club_season_transfers is the §2 multi-club
# EUR-normalized table.
CLUB_SEASON_CLUBS = cohort.ARSENAL + cohort.BIG_SIX_RIVALS


def build_transfer_tables(root_conn, derived_conn, club_id=TRANSFER_CLUB):
    """Transfer derived tables from root's transfers. Root is READ-ONLY (rule 6).

    drv_player_spell_fee  — ARS-005 Arsenal tracer (one row per Arsenal spell-
                            start), now on the D-020 outlet-inclusive classifier.
    drv_club_season_transfers — §2: the 6 collected clubs, EUR + normalized,
                            scaled by the cohort-max denominator (built first,
                            read back here so both tables share one D source)."""
    tdf = pd.read_sql(transfers.TRANSFERS_QUERY, root_conn)
    spell = transfers.derive_player_spell_fee(tdf, club_id)

    # The §2 club-season table normalizes by drv_season_denominator. Build it on
    # the same FX snapshot and read its season -> D map (it must already be
    # written by build_season_denominator; the rebuild orders it first).
    rates = fx.FxRates.from_snapshot()
    denominator = _denominator_map(derived_conn)
    season_frames = [
        transfers.derive_club_season_transfers(tdf, c, rates, denominator)
        for c in CLUB_SEASON_CLUBS
    ]
    season = pd.concat(season_frames, ignore_index=True)

    _write_table(derived_conn, "drv_player_spell_fee", spell)
    _write_table(derived_conn, "drv_club_season_transfers", season)
    return {"drv_player_spell_fee": spell, "drv_club_season_transfers": season}


def build_lineup_cost_tables(root_conn, derived_conn, club_id=TRANSFER_CLUB):
    """§3 lineup-cost tables (ARS-010) from root's match_squads + transfers.
    Root is READ-ONLY (rule 6).

    drv_match_squad_cost  — detail, one row per match_squads row, each player's
                            governing-spell purchase fee in EUR (R11, outlet-
                            inclusive; pre-euro fees a counted gap).
    drv_match_lineup_cost — aggregate, one row per (match, club): Starting XI
                            cost + matchday squad cost, gap/outlet flags, gap
                            counts, and the never-padded squad_size.
    Money-over-time (charts 2-3); NOT season-normalized."""
    tdf = pd.read_sql(transfers.TRANSFERS_QUERY, root_conn)
    squads = pd.read_sql(transfers.MATCH_SQUADS_QUERY, root_conn)
    rates = fx.FxRates.from_snapshot()
    detail = transfers.derive_match_squad_cost(squads, tdf, rates, club_id)
    agg = transfers.derive_match_lineup_cost(detail)
    _write_table(derived_conn, "drv_match_squad_cost", detail)
    _write_table(derived_conn, "drv_match_lineup_cost", agg)
    return {"drv_match_squad_cost": detail, "drv_match_lineup_cost": agg}


def _denominator_map(derived_conn):
    """season -> D(EUR) from the already-built drv_season_denominator. Loud if
    the table is missing (the rebuild must build the denominator BEFORE the §2
    club-season table — a missing denominator must never silently un-normalize)."""
    try:
        den = pd.read_sql(
            "SELECT transfer_season, denominator_eur FROM drv_season_denominator",
            derived_conn,
        )
    except Exception as exc:  # table absent
        raise RuntimeError(
            "drv_season_denominator must be built before drv_club_season_transfers "
            "(§2 normalizes by it). Check the rebuild order."
        ) from exc
    return dict(zip(den["transfer_season"], den["denominator_eur"]))


def build_season_denominator(root_conn, derived_conn, cohort_ids=cohort.FULL_COHORT):
    """drv_season_denominator (ARS-008, derived-contract §1): cohort-max EUR
    Guaranteed-Fee denominator per Transfer Season over ALL 18 cohort buyers.

    Root is READ-ONLY (rule 6). The FX rates come from the pinned ADR-0006
    snapshot (the same series materialized into drv_fx_ecb_daily), so the
    denominator and the reference table share one source and stay consistent.
    The pool is the §1 disclosed-only, cohort-buyer, permanent, guaranteed-non-
    null set — pre-filtered in SQL, the only disclosed-only consumer."""
    q = transfers.SEASON_DENOMINATOR_QUERY.format(
        placeholders=",".join("?" * len(cohort_ids))
    )
    tdf = pd.read_sql(q, root_conn, params=list(cohort_ids))
    rates = fx.FxRates.from_snapshot()
    den = transfers.derive_season_denominator(tdf, rates)
    _write_table(derived_conn, "drv_season_denominator", den)
    return {"drv_season_denominator": den}
