import json
import sqlite3
import sys
from pathlib import Path

import pytest

# Make `derived/` importable as a package root regardless of invocation dir.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "golden_matches.json"

# Mirror of the approved root DDL v1.1 (pipelines/schema/root_schema.sql,
# ratified 2026-06-07: restage_no + stage added; restage_no in the natural key),
# trimmed to the two tables build.MATCHES_QUERY touches. CHECK constraints AND
# ux_matches_natural are kept deliberately: inserting the fixtures validates
# them against the same rules real root rows obey (incl. the ft-OR-aet CHECK,
# pens-without-aet, and the restaged-fixture disambiguation M06/M07 exists to
# prove). FK targets (clubs, collection_batches) are absent; SQLite leaves
# foreign_keys OFF by default, and this fixture DB never turns it on.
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
    stage           TEXT,
    leg             INTEGER CHECK (leg IN (1, 2)),
    replay_no       INTEGER NOT NULL DEFAULT 0,
    restage_no      INTEGER NOT NULL DEFAULT 0,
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
CREATE UNIQUE INDEX ux_matches_natural ON matches (
    competition_id, season, home_club_id, away_club_id,
    COALESCE(round, ''), COALESCE(leg, 0), replay_no, restage_no
);
"""

# Inserts are BY NAME, never by position (migrated real DBs append stage after
# batch_id; the mirror keeps canonical order — name-binding makes both work).
MATCH_INSERT_COLUMNS = [
    "match_id", "competition_id", "season", "round", "stage", "leg",
    "replay_no", "restage_no",
    "match_date", "home_club_id", "away_club_id",
    "ft_home", "ft_away", "aet_home", "aet_away", "pens_home", "pens_away",
    "shootout_winner_club_id", "result_type", "notes",
]

MATCH_INSERT_DEFAULTS = {"stage": None, "replay_no": 0, "restage_no": 0}


# Mirror of the ratified transfer DDL (pipelines/schema/transfer_schema.sql,
# 2026-06-07), trimmed to the table transfers.TRANSFERS_QUERY touches. CHECKs
# and ux_transfers_natural kept deliberately — the conditional date-less key
# and the free/academy sourced-0 rule are exercised by every insert. FK
# targets absent; foreign_keys stays OFF in fixture DBs.
TRANSFER_FIXTURE_DDL = """
CREATE TABLE transfers (
    transfer_id     TEXT PRIMARY KEY,
    player_id       TEXT NOT NULL,
    from_club_id    TEXT,
    to_club_id      TEXT NOT NULL,
    agreement_date  TEXT,
    source_season_label TEXT,
    transfer_type   TEXT NOT NULL CHECK (transfer_type IN
                      ('permanent','loan','loan-with-obligation',
                       'end-of-contract','academy-promotion','swap')),
    guaranteed_fee          NUMERIC CHECK (guaranteed_fee >= 0),
    guaranteed_fee_currency TEXT,
    package_fee             NUMERIC CHECK (package_fee >= 0),
    package_fee_currency    TEXT,
    loan_fee                NUMERIC CHECK (loan_fee >= 0),
    loan_fee_currency       TEXT,
    fee_status      TEXT NOT NULL CHECK (fee_status IN
                      ('disclosed','undisclosed','free','academy','not_stated')),
    linked_transfer_id TEXT,
    tpo             INTEGER NOT NULL DEFAULT 0 CHECK (tpo IN (0,1)),
    payee           TEXT,
    accounting_valuation INTEGER NOT NULL DEFAULT 0 CHECK (accounting_valuation IN (0,1)),
    fee_source_id     TEXT,
    fee_source_detail TEXT,
    notes           TEXT,
    batch_id        TEXT NOT NULL,
    CHECK (from_club_id IS NULL OR from_club_id <> to_club_id
           OR transfer_type = 'academy-promotion'),
    CHECK ((guaranteed_fee IS NULL) = (guaranteed_fee_currency IS NULL)),
    CHECK ((package_fee IS NULL) = (package_fee_currency IS NULL)),
    CHECK ((loan_fee IS NULL) = (loan_fee_currency IS NULL)),
    CHECK (package_fee IS NULL OR guaranteed_fee IS NULL
           OR package_fee >= guaranteed_fee),
    CHECK (fee_status NOT IN ('free','academy')
           OR COALESCE(guaranteed_fee, 0) = 0)
);
CREATE UNIQUE INDEX ux_transfers_natural ON transfers (
    player_id, to_club_id, COALESCE(agreement_date, ''),
    CASE WHEN agreement_date IS NULL THEN COALESCE(source_season_label, '')
         ELSE '' END,
    transfer_type
);
"""

TRANSFER_INSERT_COLUMNS = [
    "transfer_id", "player_id", "from_club_id", "to_club_id",
    "agreement_date", "source_season_label", "transfer_type",
    "guaranteed_fee", "guaranteed_fee_currency",
    "package_fee", "package_fee_currency",
    "loan_fee", "loan_fee_currency",
    "fee_status", "linked_transfer_id", "tpo", "accounting_valuation", "notes",
]

TRANSFER_INSERT_DEFAULTS = {"tpo": 0, "accounting_valuation": 0}

TRANSFER_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "golden_transfers.json"

# Dedicated fixture for the league-only TRAILING average (ARS-004). Lives in its
# own file so the existing golden_matches.json exact-count assertions stay
# undisturbed; mirrors the transfer-golden precedent of one fixture per concern.
LEAGUE_TRAILING_FIXTURE_PATH = (
    Path(__file__).parent / "fixtures" / "golden_league_trailing.json"
)


def _make_match_root_conn(golden):
    """Build an in-memory stand-in root DB (matches + competitions) from a
    golden dict, mirroring the approved root DDL. The derivation reads it
    exactly as it reads real root — via build.MATCHES_QUERY, never writing —
    so the pinned query (incl. the competitions JOIN) is itself under test."""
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
        [
            [m.get(c, MATCH_INSERT_DEFAULTS.get(c)) for c in MATCH_INSERT_COLUMNS]
            for m in golden["matches"]
        ],
    )
    conn.commit()
    return conn


@pytest.fixture(scope="session")
def golden():
    return json.loads(FIXTURE_PATH.read_text())


@pytest.fixture(scope="session")
def golden_league_trailing():
    return json.loads(LEAGUE_TRAILING_FIXTURE_PATH.read_text())


@pytest.fixture(scope="session")
def golden_transfers():
    return json.loads(TRANSFER_FIXTURE_PATH.read_text())


@pytest.fixture()
def transfers_root_conn(golden_transfers):
    """An in-memory stand-in root DB mirroring the ratified transfer DDL.
    Reads happen via transfers.TRANSFERS_QUERY, exactly as against real root."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(TRANSFER_FIXTURE_DDL)
    cols = ", ".join(TRANSFER_INSERT_COLUMNS)
    placeholders = ", ".join("?" for _ in TRANSFER_INSERT_COLUMNS)
    conn.executemany(
        f"INSERT INTO transfers ({cols}, batch_id) VALUES ({placeholders}, 'TEST-FIXTURE')",
        [
            [e.get(c, TRANSFER_INSERT_DEFAULTS.get(c)) for c in TRANSFER_INSERT_COLUMNS]
            for e in golden_transfers["events"]
        ],
    )
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture()
def root_conn(golden):
    """An in-memory stand-in root DB mirroring the approved root DDL."""
    conn = _make_match_root_conn(golden)
    yield conn
    conn.close()


@pytest.fixture()
def league_trailing_root_conn(golden_league_trailing):
    """In-memory stand-in root DB for the ARS-004 league-trailing golden case,
    built the same way as root_conn from its dedicated fixture."""
    conn = _make_match_root_conn(golden_league_trailing)
    yield conn
    conn.close()
