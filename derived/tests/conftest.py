import json
import sqlite3
import sys
from pathlib import Path

import pytest

# Make `derived/` importable as a package root regardless of invocation dir.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "golden_matches.json"

# Mirror of the approved root DDL (pipelines/schema/, data-curator 2026-06-07),
# trimmed to the two tables build.MATCHES_QUERY touches. CHECK constraints are
# kept deliberately: inserting the fixtures validates them against the same
# rules real root rows obey (incl. the ft-OR-aet CHECK and pens-without-aet).
# FK targets (clubs, collection_batches) are absent; SQLite leaves foreign_keys
# OFF by default, and this fixture DB never turns it on.
FIXTURE_DDL = """
CREATE TABLE competitions (
    competition_id TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    country        TEXT,
    comp_type      TEXT NOT NULL CHECK (comp_type IN
                     ('league','domestic-cup','league-cup','european',
                      'super-cup','club-world-cup','promotion-playoff')),
    tier           INTEGER,
    batch_id       TEXT NOT NULL
);
CREATE TABLE matches (
    match_id        TEXT PRIMARY KEY,
    competition_id  TEXT NOT NULL REFERENCES competitions(competition_id),
    season          TEXT NOT NULL,
    round           TEXT,
    leg             INTEGER CHECK (leg IN (1, 2)),
    replay_no       INTEGER NOT NULL DEFAULT 0,
    match_date      TEXT NOT NULL,
    home_club_id    TEXT NOT NULL,
    away_club_id    TEXT NOT NULL,
    ft_home         INTEGER CHECK (ft_home >= 0),
    ft_away         INTEGER CHECK (ft_away >= 0),
    aet_home        INTEGER CHECK (aet_home >= 0),
    aet_away        INTEGER CHECK (aet_away >= 0),
    pens_home       INTEGER CHECK (pens_home >= 0),
    pens_away       INTEGER CHECK (pens_away >= 0),
    shootout_winner_club_id TEXT,
    result_type     TEXT NOT NULL CHECK (result_type IN
                      ('played','awarded','abandoned','suspended_resumed','replay')),
    notes           TEXT,
    batch_id        TEXT NOT NULL,
    CHECK ((aet_home IS NULL)  = (aet_away IS NULL)),
    CHECK ((pens_home IS NULL) = (pens_away IS NULL)),
    CHECK (home_club_id <> away_club_id),
    CHECK (result_type NOT IN ('played','replay')
           OR (ft_home IS NOT NULL AND ft_away IS NOT NULL)
           OR (aet_home IS NOT NULL AND aet_away IS NOT NULL))
);
"""

MATCH_INSERT_COLUMNS = [
    "match_id", "competition_id", "season", "round", "leg", "replay_no",
    "match_date", "home_club_id", "away_club_id",
    "ft_home", "ft_away", "aet_home", "aet_away", "pens_home", "pens_away",
    "shootout_winner_club_id", "result_type", "notes",
]


@pytest.fixture(scope="session")
def golden():
    return json.loads(FIXTURE_PATH.read_text())


@pytest.fixture()
def root_conn(golden):
    """An in-memory stand-in root DB mirroring the approved root DDL.

    This is a FIXTURE database, not the real root. The derivation reads it
    exactly as it will read root — via build.MATCHES_QUERY, never writing —
    so the pinned query (including the competitions JOIN) is itself under test.
    """
    conn = sqlite3.connect(":memory:")
    conn.executescript(FIXTURE_DDL)
    conn.executemany(
        "INSERT INTO competitions (competition_id, name, country, comp_type, tier, batch_id)"
        " VALUES (?, ?, ?, ?, ?, 'TEST-FIXTURE')",
        [
            [c["competition_id"], c["name"], c["country"], c["comp_type"], c["tier"]]
            for c in golden["competitions"]
        ],
    )
    cols = ", ".join(MATCH_INSERT_COLUMNS)
    placeholders = ", ".join("?" for _ in MATCH_INSERT_COLUMNS)
    conn.executemany(
        f"INSERT INTO matches ({cols}, batch_id) VALUES ({placeholders}, 'TEST-FIXTURE')",
        [[m[c] for c in MATCH_INSERT_COLUMNS] for m in golden["matches"]],
    )
    conn.commit()
    yield conn
    conn.close()
