"""Shared helpers for the arsenal-data collection pipelines.

Stdlib only. Root layer rules: .excn/DATA_STANDARDS.md.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import sys
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
ROOT_DB = DATA_DIR / "root.sqlite"
DERIVED_DB = DATA_DIR / "derived.sqlite"
# Staging is env-overridable so a fan-out collector can self-verify in an
# ISOLATED per-club staging DB (no parallel-write contention). The gatekeeper
# (data-curator) always commits from the canonical main staging.
STAGING_DB = Path(os.environ.get("ARS_STAGING_DB",
                                 str(DATA_DIR / "staging" / "staging.sqlite")))
RAW_DIR = DATA_DIR / "raw"
SCHEMA_SQL = PROJECT_ROOT / "pipelines" / "schema" / "root_schema.sql"
CONFIG_DIR = PROJECT_ROOT / "pipelines" / "config"

ROOT_TABLES_FK_ORDER = [
    "sources",
    "collection_batches",
    "clubs",
    "club_aliases",
    "competitions",
    "matches",
]


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def apply_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL.read_text())


# Non-decomposable letters NFKD cannot fold — encode-ignore would DROP them
# ('Łukasz' -> 'ukasz', caught by football-historian in B003 review).
_SLUG_PREFOLD = str.maketrans({
    "Ł": "L", "ł": "l", "Ø": "O", "ø": "o", "Đ": "D", "đ": "d",
    "Ð": "D", "ð": "d", "Þ": "Th", "þ": "th", "ß": "ss",
    "Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe",
})


def slugify(name: str) -> str:
    """ASCII slug for ids. Diacritics folded (incl. the non-decomposable
    class via _SLUG_PREFOLD); this is an id-construction convenience only —
    identity mapping itself goes through alias/crosswalk tables."""
    norm = unicodedata.normalize("NFKD", name.translate(_SLUG_PREFOLD))
    ascii_ = norm.encode("ascii", "ignore").decode("ascii").lower()
    out = []
    prev_dash = False
    for ch in ascii_:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-")


def match_id(competition_id: str, season: str, home: str, away: str,
             leg: int | None = None, replay_no: int = 0,
             restage_no: int = 0, round_: str | None = None) -> str:
    """Opaque PK, deterministic from the natural key. round_ is a key
    component (ux_matches_natural includes it) and MUST be passed when the
    source provides it — a 2024-25-format European season can pair the same
    clubs at the same venue in league phase AND a knockout round (Arsenal
    vs PSG 2024-25: league phase home + semi-final home leg), colliding
    without it. Earlier batches staged round-less ids (their sources gave
    no round); id formats are opaque and may differ across batches — the
    natural-key index is the actual guard."""
    mid = f"{competition_id}~{season}~{home}~{away}"
    if round_:
        mid += f"~{slugify(round_)}"
    if leg:
        mid += f"~leg{leg}"
    if replay_no:
        mid += f"~r{replay_no}"
    if restage_no:
        mid += f"~rs{restage_no}"
    return mid


def utc_now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_club_map() -> dict:
    """Club registry + per-source alias map (pipelines/config/club_map.json).
    Project metadata, not root data; becomes root rows (clubs, club_aliases)
    only via a collection batch."""
    return json.loads((CONFIG_DIR / "club_map.json").read_text())


def resolve_club(club_map: dict, source_id: str, name: str) -> str:
    """Source spelling -> club_id. Fails loudly on unmapped names: a silent
    fallback (e.g. slugify the unknown) would be exactly the silent-mismatch
    failure the alias layer exists to prevent."""
    aliases = club_map["aliases"].get(source_id, {})
    if name in aliases:
        return aliases[name]
    raise KeyError(
        f"Unmapped club name {name!r} for source {source_id!r}: "
        f"add it to pipelines/config/club_map.json"
    )


def ensure_source(conn: sqlite3.Connection, source: dict) -> None:
    """Insert a source row if absent; if present, verify it is identical."""
    existing = conn.execute(
        "SELECT * FROM sources WHERE source_id = ?", (source["source_id"],)
    ).fetchone()
    if existing is None:
        conn.execute(
            "INSERT INTO sources (source_id, name, url, license, access_method, notes)"
            " VALUES (:source_id, :name, :url, :license, :access_method, :notes)",
            {"notes": None, **source},
        )
    else:
        for k, v in source.items():
            if existing[k] != v:
                raise ValueError(
                    f"sources.{k} mismatch for {source['source_id']}: "
                    f"{existing[k]!r} != {v!r}"
                )


def clear_staged_batch(conn: sqlite3.Connection, batch_id: str) -> None:
    """Remove an UNCOMMITTED batch from staging so a collector can re-stage
    (parser iteration). Root is never touched; committed batches are gone
    from staging anyway. REFERENCE-AWARE: when multiple batches are staged
    at once they may share entity rows (an opponent club used by two
    clubs' batches) — entity rows still referenced by ANOTHER staged
    batch's facts are retained, only their own batch_id's facts and
    unreferenced entities are removed. Same lifecycle as the committer's
    staging cleanup."""
    existing = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    # facts + crosswalks: always this batch's own
    for table in ("transfers", "matches", "player_source_ids",
                  "club_source_ids", "club_aliases"):
        if table in existing:
            conn.execute(f"DELETE FROM {table} WHERE batch_id = ?", (batch_id,))
    # players: drop only if no remaining fact/crosswalk references them
    if "players" in existing:
        conn.execute(
            "DELETE FROM players WHERE batch_id = ? AND player_id NOT IN ("
            " SELECT player_id FROM transfers"
            " UNION SELECT player_id FROM player_source_ids)", (batch_id,))
    # clubs: drop only if unreferenced by any remaining match/crosswalk/transfer
    conn.execute(
        "DELETE FROM clubs WHERE batch_id = ? AND club_id NOT IN ("
        " SELECT home_club_id FROM matches UNION SELECT away_club_id FROM matches"
        " UNION SELECT shootout_winner_club_id FROM matches"
        "   WHERE shootout_winner_club_id IS NOT NULL"
        " UNION SELECT club_id FROM club_aliases"
        " UNION SELECT club_id FROM club_source_ids"
        + (" UNION SELECT to_club_id FROM transfers"
           " UNION SELECT from_club_id FROM transfers"
           "   WHERE from_club_id IS NOT NULL" if "transfers" in existing else "")
        + ")", (batch_id,))
    conn.execute(
        "DELETE FROM competitions WHERE batch_id = ?"
        " AND competition_id NOT IN (SELECT competition_id FROM matches)",
        (batch_id,))
    # Retained entities still carry this batch_id but are referenced only by
    # OTHER staged batches (shared opponents). Their "introducing batch"
    # provenance transfers to a referencing batch so this batch's registry
    # row can be cleanly dropped and re-created on re-stage.
    others = [r["batch_id"] for r in conn.execute(
        "SELECT batch_id FROM collection_batches WHERE batch_id <> ?",
        (batch_id,))]
    for ent, pk, ref_sql in (
        ("clubs", "club_id",
         "SELECT home_club_id AS club_id FROM matches WHERE batch_id=:b"
         " UNION SELECT away_club_id AS club_id FROM matches WHERE batch_id=:b"),
        ("competitions", "competition_id",
         "SELECT competition_id FROM matches WHERE batch_id=:b"),
    ):
        for row in conn.execute(
                f"SELECT {pk} FROM {ent} WHERE batch_id = ?", (batch_id,)).fetchall():
            for ob in others:
                if conn.execute(
                        f"SELECT 1 FROM ({ref_sql}) WHERE {pk}=:v LIMIT 1",
                        {"b": ob, "v": row[pk]}).fetchone():
                    conn.execute(f"UPDATE {ent} SET batch_id=? WHERE {pk}=?",
                                 (ob, row[pk]))
                    break
    leftover = any(
        conn.execute(f"SELECT 1 FROM {t} WHERE batch_id = ? LIMIT 1",
                     (batch_id,)).fetchone()
        for t in ("transfers", "matches", "players", "club_source_ids",
                  "club_aliases", "clubs", "competitions")
        if t in existing)
    if not leftover:
        conn.execute("DELETE FROM collection_batches WHERE batch_id = ?",
                     (batch_id,))


def create_batch(conn: sqlite3.Connection, batch: dict) -> None:
    conn.execute(
        "INSERT INTO collection_batches"
        " (batch_id, source_id, purpose_ref, source_detail, collected_at, collected_by, notes)"
        " VALUES (:batch_id, :source_id, :purpose_ref, :source_detail, :collected_at, :collected_by, :notes)",
        {"notes": None, **batch},
    )


def ensure_entity(conn: sqlite3.Connection, table: str, pk: str, row: dict) -> None:
    """Insert an entity row (clubs/competitions) if absent; verify identical if
    present — entity rows are shared across batches, never silently overwritten.
    batch_id is excluded from the identity comparison (first batch to introduce
    the entity owns its provenance)."""
    existing = conn.execute(
        f"SELECT * FROM {table} WHERE {pk} = ?", (row[pk],)
    ).fetchone()
    if existing is None:
        cols = ", ".join(row)
        params = ", ".join(":" + c for c in row)
        conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({params})", row)
    else:
        for k, v in row.items():
            if k == "batch_id":
                continue
            if existing[k] != v:
                raise ValueError(
                    f"{table}.{k} mismatch for {row[pk]}: {existing[k]!r} != {v!r}"
                )


def die(msg: str) -> None:
    print(f"FATAL: {msg}", file=sys.stderr)
    raise SystemExit(1)
