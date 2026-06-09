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

from derived.src import build, cohort, fx, scoring, transfers  # noqa: E402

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
            # drv_player_spell_fee stays the Arsenal ARS-005 tracer; the §2
            # club-season table fans to the 6 collected clubs.
            {
                "table_name": "drv_player_spell_fee",
                "grain": "one row = permanent spell-start Transfer Event into the club",
                "adjustment": transfers.SPELL_FEE_ADJUSTMENT,
                "scope": build.TRANSFER_CLUB,
            },
            {
                "table_name": "drv_club_season_transfers",
                "grain": (
                    "one row = club x Transfer Season (§2 directional summary: "
                    "RAW + EUR + cohort-max normalized)"
                ),
                "adjustment": transfers.CLUB_SEASON_ADJUSTMENT,
                "scope": "collected-six",
            },
            # Derived-layer FX reference (ADR-0006): not cohort-scoped, a
            # derivation input feeding every EUR/normalized fee column.
            {
                "table_name": "drv_fx_ecb_daily",
                "grain": "one row = ECB-published TARGET business day (EUR/GBP reference rate)",
                "adjustment": fx.FX_ADJUSTMENT,
                "scope": "reference",
            },
            # ARS-008 cohort-max EUR denominator (ADR-0003 + ADR-0006): cohort-
            # WIDE (all 18 buyers), one row per Transfer Season. Named adjustment
            # (DATA_STANDARDS rule 8), mirrored here and quoted in NB3.
            {
                "table_name": "drv_season_denominator",
                "grain": "one row = Transfer Season (cohort-max Guaranteed Fee, EUR)",
                "adjustment": transfers.SEASON_DENOMINATOR_ADJUSTMENT,
                "scope": build.DENOMINATOR_SCOPE,
            },
            # ARS-010 §3 lineup-cost: Arsenal-scoped, money-over-time (NOT
            # normalized). Detail (per squad row) + aggregate (per match-club).
            {
                "table_name": "drv_match_squad_cost",
                "grain": "one row = match_squads row (match x club x player), governing-spell purchase fee in EUR",
                "adjustment": transfers.LINEUP_COST_ADJUSTMENT,
                "scope": build.TRANSFER_CLUB,
            },
            {
                "table_name": "drv_match_lineup_cost",
                "grain": "one row = (match, club): Starting XI cost + matchday squad cost in EUR",
                "adjustment": transfers.LINEUP_COST_ADJUSTMENT,
                "scope": build.TRANSFER_CLUB,
            },
        ]
    )


def rebuild(root_path, derived_path, scope_name, check=False):
    root_conn = sqlite3.connect(f"file:{root_path}?mode=ro", uri=True)
    cohort_ids = cohort.SCOPES[scope_name]

    derived_conn = sqlite3.connect(derived_path)
    tables = build.build_all(root_conn, derived_conn, cohort_ids)
    # FX reference is pure derived (no root). The denominator (§1) normalizes the
    # §2 club-season table, so BOTH must be built BEFORE build_transfer_tables,
    # which reads drv_season_denominator for its per-season D.
    fx_tables = {"drv_fx_ecb_daily": build.build_fx_reference(derived_conn)}
    denominator_tables = build.build_season_denominator(root_conn, derived_conn)
    transfer_tables = build.build_transfer_tables(root_conn, derived_conn)
    # §3 lineup-cost tables (ARS-010): money-over-time, Arsenal-scoped, on the
    # outlet-inclusive resolve_spell_fee + FX. No dependency on the denominator
    # (NOT season-normalized).
    lineup_tables = build.build_lineup_cost_tables(root_conn, derived_conn)
    all_tables = {**tables, **transfer_tables, **fx_tables, **denominator_tables,
                  **lineup_tables}
    build._write_table(derived_conn, "drv_meta", _meta_rows(scope_name))

    print(f"scope={scope_name} root={root_path} -> derived={derived_path}")
    for name, df in tables.items():
        print(f"  {name}: {len(df)} rows, {df['club_id'].nunique()} clubs")
    for name, df in fx_tables.items():
        print(f"  {name}: {len(df)} rows (reference)")
    for name, df in denominator_tables.items():
        print(f"  {name}: {len(df)} rows ({build.DENOMINATOR_SCOPE})")
    for name, df in transfer_tables.items():
        scope = build.TRANSFER_CLUB if name == "drv_player_spell_fee" else (
            f"{df['club_id'].nunique()} clubs"
        )
        print(f"  {name}: {len(df)} rows ({scope})")
    for name, df in lineup_tables.items():
        print(f"  {name}: {len(df)} rows ({build.TRANSFER_CLUB})")

    if check:
        check_conn = sqlite3.connect(":memory:")
        build.build_all(root_conn, check_conn, cohort_ids)
        build.build_fx_reference(check_conn)
        build.build_season_denominator(root_conn, check_conn)
        build.build_transfer_tables(root_conn, check_conn)
        build.build_lineup_cost_tables(root_conn, check_conn)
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
