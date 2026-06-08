"""ARS-004 golden case (league-trailing side), asserted as external behavior:
recomputing drv_performance_league_trailing from a fixed root fixture must
reproduce the HAND-COMPUTED expected values. No implementation details asserted.

The 9-match TRAILING league-only moving average of the Continuous Performance
Score is distinct from the cumulative avg_score_per_match (cum/n). This file
pins the four named method choices the Team Lead fixed for ARS-004:
  - full-window semantics (min_periods = 9): the leading 8 league rows are NULL;
  - league-only RE-SEQUENCING: cup matches are filtered, never window-shifting;
  - R2 2006-07 start: a pre-window league match is excluded upstream;
  - tier-no-weight (R3): a tier-2 league win enters the mean at a flat +3.
"""

import sqlite3

import pandas as pd
import pytest

from derived.src import build


def _norm(value):
    """In-memory pandas renders SQL NULL as NaN; compare both as None."""
    return None if pd.isna(value) else value


def _build(root_conn, cohort_ids):
    derived_conn = sqlite3.connect(":memory:")
    return build.build_all(root_conn, derived_conn, cohort_ids)


def test_league_trailing_hand_computed_expectations(
    league_trailing_root_conn, golden_league_trailing
):
    tables = _build(
        league_trailing_root_conn, golden_league_trailing["cohort_club_ids"]
    )
    lt = tables["drv_performance_league_trailing"]
    exp = golden_league_trailing["expected_league_trailing"]

    got = {r.match_id: r for r in lt.itertuples()}
    assert len(got) == len(exp["rows"]), (
        "league trailing carries exactly one row per in-window LEAGUE match, "
        "re-sequenced league-only"
    )
    for e in exp["rows"]:
        row = got[e["match_id"]]
        assert row.league_matches_played == e["league_matches_played"], e["match_id"]
        assert _norm(row.tier) == e["tier"], e["match_id"]
        assert row.score_delta == e["score_delta"], e["match_id"]
        got_trailing = _norm(row.trailing9_avg_score)
        if e["trailing9_avg_score"] is None:
            assert got_trailing is None, (
                f"{e['match_id']} is in the leading partial region "
                "(min_periods=9) and must be NULL"
            )
        else:
            assert got_trailing == pytest.approx(e["trailing9_avg_score"]), e["match_id"]


def test_cup_and_pre_window_rows_never_enter_league_series(
    league_trailing_root_conn, golden_league_trailing
):
    """League-only RE-SEQUENCING + R2: cup matches (in all-comps running) and the
    pre-2006-07 league match must be absent from the league trailing series; if
    any leaked in, the 9-match window would shift."""
    tables = _build(
        league_trailing_root_conn, golden_league_trailing["cohort_club_ids"]
    )
    lt = tables["drv_performance_league_trailing"]
    present = set(lt.match_id)
    for mid in golden_league_trailing["expected_league_trailing"]["excluded_match_ids"]:
        assert mid not in present, f"{mid} must not enter the league trailing series"

    # The cup matches DO live in the all-comps running series — proving the
    # exclusion is the league-only filter, not a missing-row bug.
    running = set(tables["drv_performance_running"].match_id)
    assert {"C1", "C2"} <= running


def test_full_window_min_periods_and_contiguous_sequence(
    league_trailing_root_conn, golden_league_trailing
):
    """min_periods == window directly: exactly (window-1) leading NULLs per club,
    and the league re-sequence is contiguous 1..N."""
    tables = _build(
        league_trailing_root_conn, golden_league_trailing["cohort_club_ids"]
    )
    lt = tables["drv_performance_league_trailing"]

    seq = sorted(r.league_matches_played for r in lt.itertuples())
    assert seq == list(range(1, len(seq) + 1)), "league sequence must be contiguous"

    nulls = lt[lt.trailing9_avg_score.isna()]
    assert len(nulls) == build.LEAGUE_TRAILING_WINDOW - 1
    # The NULL region is exactly the leading window-1 league matches.
    assert set(nulls.league_matches_played) == set(
        range(1, build.LEAGUE_TRAILING_WINDOW)
    )


def test_league_trailing_distinct_from_cumulative_average(
    league_trailing_root_conn, golden_league_trailing
):
    """The trailing-9 control is NOT the cumulative cum/n: at the same league
    match, the windowed mean differs from drv_performance_running's running
    average (which also folds in the interspersed cup results)."""
    tables = _build(
        league_trailing_root_conn, golden_league_trailing["cohort_club_ids"]
    )
    lt = tables["drv_performance_league_trailing"]
    running = tables["drv_performance_running"]

    trailing_l10 = lt[lt.match_id == "L10"].iloc[0].trailing9_avg_score
    cumulative_l10 = running[running.match_id == "L10"].iloc[0].avg_score_per_match
    assert trailing_l10 != pytest.approx(cumulative_l10)
