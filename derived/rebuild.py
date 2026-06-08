#!/usr/bin/env python3
"""Deterministic rebuild of the Derived Data layer from root.

Root is opened READ-ONLY at the SQLite driver level (uri mode=ro) — writing
to root from this process is impossible, not merely avoided.

Usage:
  .venv/bin/python derived/rebuild.py --scope arsenal-tracer [--check]
  .venv/bin/python derived/rebuild.py --scope full-cohort    [--check]

--check runs the determinism proof: builds a second, independent in-memory
copy from the same root state and asserts every drv_* table is identical to
what was just written. Exits non-zero on any mismatch.
"""

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from derived.src import build, cohort, scoring, transfers  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = REPO / "data" / "root.sqlite"
DEFAULT_DERIVED = REPO / "data" / "derived.sqlite"

# Static documentation rows (DATA_STANDARDS rule 8: adjustments are named in
# the table's documentation). Deliberately timestamp-free so rebuilds stay
# byte-deterministic.
def _meta_rows(scope_name):
    return pd.DataFrame(
        [
            {
                "table_name": "drv_club_match_scored",
                "grain": "one row = cohort club x scoreable competitive match",
                "adjustment": scoring.ADJUSTMENT_NAME,
                "scope": scope_name,
            },
            {
                "table_name": "drv_performance_running",
                "grain": "one row = cohort club x match in sequence from 2006-07",
                "adjustment": scoring.ADJUSTMENT_NAME,
                "scope": scope_name,
            },
            {
                "table_name": "drv_performance_league_trailing",
                "grain": (
                    "one row = cohort club x LEAGUE match in league-only "
                    "sequence from 2006-07"
                ),
                "adjustment": build.LEAGUE_TRAILING_ADJUSTMENT,
                "scope": scope_name,
            },
            # Transfer tables are Arsenal-scoped (ARS-005, B005) regardless of the
            # match-side cohort scope — their scope label is fixed.
            {
                "table_name": "drv_player_spell_fee",
                "grain": "one row = permanent spell-start Transfer Event into the club",
                "adjustment": transfers.SPELL_FEE_ADJUSTMENT,
                "scope": build.TRANSFER_CLUB,
            },
            {
                "table_name": "drv_club_season_transfers",
                "grain": "one row = club x Transfer Season (RAW directional summary)",
                "adjustment": transfers.CLUB_SEASON_ADJUSTMENT,
                "scope": build.TRANSFER_CLUB,
            },
        ]
    )


def rebuild(root_path, derived_path, scope_name, check=False):
    root_conn = sqlite3.connect(f"file:{root_path}?mode=ro", uri=True)
    cohort_ids = cohort.SCOPES[scope_name]

    derived_conn = sqlite3.connect(derived_path)
    tables = build.build_all(root_conn, derived_conn, cohort_ids)
    transfer_tables = build.build_transfer_tables(root_conn, derived_conn)
    all_tables = {**tables, **transfer_tables}
    build._write_table(derived_conn, "drv_meta", _meta_rows(scope_name))

    print(f"scope={scope_name} root={root_path} -> derived={derived_path}")
    for name, df in tables.items():
        print(f"  {name}: {len(df)} rows, {df['club_id'].nunique()} clubs")
    for name, df in transfer_tables.items():
        print(f"  {name}: {len(df)} rows ({build.TRANSFER_CLUB})")

    if check:
        check_conn = sqlite3.connect(":memory:")
        build.build_all(root_conn, check_conn, cohort_ids)
        build.build_transfer_tables(root_conn, check_conn)
        for name in all_tables:
            written = pd.read_sql(f"SELECT * FROM {name}", derived_conn)
            recomputed = pd.read_sql(f"SELECT * FROM {name}", check_conn)
            pd.testing.assert_frame_equal(written, recomputed)
        print("  determinism check: PASS (independent rebuild identical)")

    derived_conn.close()
    root_conn.close()
    return all_tables


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--derived", default=str(DEFAULT_DERIVED))
    ap.add_argument("--scope", choices=list(cohort.SCOPES), required=True)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    rebuild(args.root, args.derived, args.scope, check=args.check)
