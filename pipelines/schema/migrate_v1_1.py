"""Migrate existing root + staging DBs from schema v1 to v1.1.

Adds matches.stage (TEXT, NULL) and matches.restage_no (INTEGER NOT NULL
DEFAULT 0), and widens ux_matches_natural to include restage_no.

Content claims on existing rows: restage_no=0 asserts "original scheduling" —
true for all 59 tracer fixtures (football-historian verified each against the
record; none was restaged); stage=NULL is a gap, not a claim.

Idempotent. Run only after alignment PASS + Team Lead approval of v1.1.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import ROOT_DB, STAGING_DB, connect


def migrate(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(matches)")}
        with conn:
            if "stage" not in cols:
                conn.execute("ALTER TABLE matches ADD COLUMN stage TEXT")
            if "restage_no" not in cols:
                conn.execute("ALTER TABLE matches ADD COLUMN restage_no INTEGER"
                             " NOT NULL DEFAULT 0")
            conn.execute("DROP INDEX IF EXISTS ux_matches_natural")
            conn.execute(
                "CREATE UNIQUE INDEX ux_matches_natural ON matches ("
                " competition_id, season, home_club_id, away_club_id,"
                " COALESCE(round, ''), COALESCE(leg, 0), replay_no, restage_no)")
        n = conn.execute("SELECT COUNT(*) n FROM matches").fetchone()["n"]
        ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
        print(f"{db_path}: v1.1 applied ({n} match rows, integrity={ok})")
    finally:
        conn.close()


if __name__ == "__main__":
    for db in (ROOT_DB, STAGING_DB):
        if db.exists():
            migrate(db)
        else:
            print(f"{db}: absent, skipped (fresh DBs get v1.1 from root_schema.sql)")
