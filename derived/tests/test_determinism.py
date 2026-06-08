"""PRD-001 testing decision #4: full derived rebuild from root is
deterministic and idempotent — two consecutive rebuilds produce identical
tables. This file is the rebuild-harness skeleton; later drv_* builders
join build.build_all and inherit these checks unchanged."""

import sqlite3

import pandas as pd

from derived.src import build

TABLES = [
    "drv_club_match_scored",
    "drv_performance_running",
    "drv_performance_league_trailing",
]


def _dump(conn, table):
    return pd.read_sql(f"SELECT * FROM {table}", conn)


def test_two_fresh_builds_identical(root_conn, golden):
    frames = []
    for _ in range(2):
        derived_conn = sqlite3.connect(":memory:")
        build.build_all(root_conn, derived_conn, golden["cohort_club_ids"])
        frames.append({t: _dump(derived_conn, t) for t in TABLES})
    for t in TABLES:
        pd.testing.assert_frame_equal(frames[0][t], frames[1][t])


def test_rebuild_into_same_db_is_idempotent(root_conn, golden):
    derived_conn = sqlite3.connect(":memory:")
    build.build_all(root_conn, derived_conn, golden["cohort_club_ids"])
    first = {t: _dump(derived_conn, t) for t in TABLES}
    build.build_all(root_conn, derived_conn, golden["cohort_club_ids"])
    second = {t: _dump(derived_conn, t) for t in TABLES}
    for t in TABLES:
        pd.testing.assert_frame_equal(first[t], second[t])
        # And no duplicate accumulation: row counts identical, not doubled.
        assert len(second[t]) == len(first[t])
