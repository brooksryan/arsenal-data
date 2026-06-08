"""PRD-001 golden cases (results side), asserted as external behavior:
recomputing from fixed root fixtures must reproduce the HAND-COMPUTED
expected values. No implementation details are asserted."""

import sqlite3

import pandas as pd
import pytest

from derived.src import build


def _build(root_conn, golden):
    derived_conn = sqlite3.connect(":memory:")
    tables = build.build_all(root_conn, derived_conn, golden["cohort_club_ids"])
    return derived_conn, tables


def _norm(value):
    """In-memory pandas renders SQL NULL as NaN; compare both as None."""
    return None if pd.isna(value) else value


def test_scored_matches_hand_computed_expectations(root_conn, golden):
    _, tables = _build(root_conn, golden)
    scored = tables["drv_club_match_scored"]
    got = {
        (r.match_id, r.club_id): r for r in scored.itertuples()
    }

    assert len(got) == len(golden["expected_scored"]), (
        "row count mismatch: every cohort-club perspective on every scoreable "
        "match appears exactly once"
    )
    for exp in golden["expected_scored"]:
        key = (exp["match_id"], exp["club_id"])
        assert key in got, f"missing scored row for {key}"
        row = got[key]
        assert row.result == exp["result"], key
        assert row.score_delta == exp["score_delta"], key
        assert row.decided_by == exp["decided_by"], key
        assert _norm(row.result_flag) == exp["result_flag"], key
        if "shootout_winner_club_id" in exp:
            assert _norm(row.shootout_winner_club_id) == exp["shootout_winner_club_id"], key
        if "kickoff_date" in exp:  # suspended/resumed → kickoff-date attribution
            assert row.kickoff_date == exp["kickoff_date"], key


def test_abandoned_unrestaged_fixture_does_not_score(root_conn, golden):
    _, tables = _build(root_conn, golden)
    scored = tables["drv_club_match_scored"]
    for match_id in golden["expected_unscored_match_ids"]:
        assert scored[scored.match_id == match_id].empty, (
            f"{match_id} is abandoned and must not produce scored rows"
        )


def test_non_cohort_clubs_never_scored(root_conn, golden):
    _, tables = _build(root_conn, golden)
    scored = tables["drv_club_match_scored"]
    leaked = set(scored.club_id) & set(golden["non_cohort_club_ids"])
    assert not leaked, f"non-cohort clubs leaked into derived: {leaked}"


def test_running_matches_hand_computed_expectations(root_conn, golden):
    _, tables = _build(root_conn, golden)
    running = tables["drv_performance_running"]
    exp = golden["expected_running"]

    # Pre-start-season clubs are absent from the running table (R2).
    for club in exp["excluded_from_running"]["club_ids"]:
        assert running[running.club_id == club].empty, (
            f"{club} has only pre-2006-07 fixtures and must not enter the running series"
        )

    got = {(r.club_id, r.match_id): r for r in running.itertuples()}
    assert len(got) == len(exp["rows"])
    for e in exp["rows"]:
        key = (e["club_id"], e["match_id"])
        assert key in got, f"missing running row {key}"
        row = got[key]
        assert row.matches_played == e["matches_played"], key
        assert row.cumulative_score == e["cumulative_score"], key
        assert row.avg_score_per_match == pytest.approx(e["avg_score_per_match"]), key


def test_et_match_with_null_ft_scores_off_aet_layer(root_conn, golden):
    """data-curator confirmation (b) corollary: ft_* may be NULL on ET matches;
    the scorer reads the aet layer. M11 = the real tracer row shape
    (LC semi leg 2, Arsenal 3-1 Tottenham aet, no 90' score in root)."""
    _, tables = _build(root_conn, golden)
    scored = tables["drv_club_match_scored"]
    m11 = scored[scored.match_id == "M11"].set_index("club_id")
    assert m11.loc["ARS", "score_delta"] == 3
    assert m11.loc["TOT", "score_delta"] == -3
    assert set(m11.decided_by) == {"extra_time"}


def test_straight_to_pens_without_extra_time(root_conn, golden):
    """data-curator confirmation (c): pens may exist WITHOUT aet (Community
    Shield goes to pens at 90'). ET must not be inferred from pens-presence:
    decided_by='shootout', NOT 'extra_time'; both clubs +1."""
    _, tables = _build(root_conn, golden)
    scored = tables["drv_club_match_scored"]
    m12 = scored[scored.match_id == "M12"]
    assert set(m12.score_delta) == {1}
    assert set(m12.decided_by) == {"shootout"}
    assert set(m12.shootout_winner_club_id) == {"ARS"}


def test_root_fixture_db_is_never_written(root_conn, golden):
    """Root is read-only (DATA_STANDARDS rule 6): after a full build, the
    root DB contains exactly its original table set and row count."""
    before_tables = {
        r[0] for r in root_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    before_rows = root_conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    _build(root_conn, golden)
    after_tables = {
        r[0] for r in root_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    after_rows = root_conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    assert after_tables == before_tables
    assert after_rows == before_rows


def test_cohort_slug_drift_fails_loudly(root_conn, golden):
    """Zero-row guard: a cohort slug that resolves to NO root matches raises,
    rather than silently publishing a short series (the placeholder-slug catch,
    e.g. 'barcelona' vs root's 'fc-barcelona'). The check is at the matches
    level, so this is slug drift, not an R2 pre-start exclusion."""
    derived_conn = sqlite3.connect(":memory:")
    drifted = golden["cohort_club_ids"] + ["fc-barcelona-typo"]
    with pytest.raises(ValueError, match="ZERO root matches"):
        build.build_all(root_conn, derived_conn, drifted)


def test_derived_tables_land_in_derived_db_only(root_conn, golden):
    derived_conn, _ = _build(root_conn, golden)
    names = {
        r[0] for r in derived_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert {"drv_club_match_scored", "drv_performance_running"} <= names
    df = pd.read_sql("SELECT * FROM drv_performance_running", derived_conn)
    assert not df.empty
