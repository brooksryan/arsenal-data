import json
import sqlite3
import sys
from pathlib import Path

import pytest

# Make `derived/` importable as a package root regardless of invocation dir.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from derived.src import contracts  # noqa: E402

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "golden_matches.json"


@pytest.fixture(scope="session")
def golden():
    return json.loads(FIXTURE_PATH.read_text())


@pytest.fixture()
def root_conn(golden):
    """An in-memory stand-in root DB instantiating the matches contract.

    This is a FIXTURE database, not the real root; the real root schema is
    data-curator's. The derivation reads it exactly as it will read root:
    via SQL, never writing.
    """
    conn = sqlite3.connect(":memory:")
    cols = ", ".join(contracts.MATCH_COLUMNS)
    placeholders = ", ".join("?" for _ in contracts.MATCH_COLUMNS)
    conn.execute(f"CREATE TABLE matches ({cols})")
    conn.executemany(
        f"INSERT INTO matches ({cols}) VALUES ({placeholders})",
        [[m[c] for c in contracts.MATCH_COLUMNS] for m in golden["matches"]],
    )
    conn.commit()
    yield conn
    conn.close()
