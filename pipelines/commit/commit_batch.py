"""Commit a staged batch to root — ONLY after all gates pass.

Usage:
    python commit_batch.py <batch_id> --historian-pass <ref> --data-discipline-pass <ref>

Preconditions enforced:
  1. validation_report.json for the batch exists with verdict PASS;
  2. both gate refs are supplied (recorded into the batch's notes column —
     metadata about the batch, not match data).
Entity rows (sources, clubs, club_aliases, competitions) merge with
verify-identical semantics; match rows must be new. The batch's rows are
removed from staging after commit (root is the record; raw/ keeps evidence).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, ROOT_DB, STAGING_DB, connect, create_batch,
                        ensure_entity, ensure_source)


def main() -> None:
    args = sys.argv[1:]
    if len(args) < 5:
        raise SystemExit(__doc__)
    batch_id = args[0]
    opts = dict(zip(args[1::2], args[2::2]))
    historian = opts.get("--historian-pass")
    discipline = opts.get("--data-discipline-pass")
    if not historian or not discipline:
        raise SystemExit("FATAL: both gate refs required — no commit without both PASSes")

    report_path = RAW_DIR / batch_id / "validation_report.json"
    if not report_path.exists():
        raise SystemExit("FATAL: no validation report — run the harness first")
    report = json.loads(report_path.read_text())
    if report["verdict"] != "PASS" or report["batch_id"] != batch_id:
        raise SystemExit(f"FATAL: validation verdict is {report['verdict']!r}")

    stg = connect(STAGING_DB)
    root = connect(ROOT_DB)
    try:
        batch = stg.execute("SELECT * FROM collection_batches WHERE batch_id = ?",
                            (batch_id,)).fetchone()
        if batch is None:
            raise SystemExit(f"FATAL: batch {batch_id} not in staging")
        source = stg.execute("SELECT * FROM sources WHERE source_id = ?",
                             (batch["source_id"],)).fetchone()

        gates_note = f"gates: historian={historian}; data-discipline={discipline}"
        already = root.execute("SELECT 1 FROM collection_batches WHERE batch_id = ?",
                               (batch_id,)).fetchone()
        if already:
            # Idempotent re-run (e.g. cleanup failed after a successful root
            # transaction): verify root holds the staged rows, skip inserts.
            stg_n = stg.execute("SELECT COUNT(*) n FROM matches WHERE batch_id = ?",
                                (batch_id,)).fetchone()["n"]
            root_n = root.execute("SELECT COUNT(*) n FROM matches WHERE batch_id = ?",
                                  (batch_id,)).fetchone()["n"]
            if root_n != stg_n:
                raise SystemExit(f"FATAL: {batch_id} partially in root"
                                 f" ({root_n} vs staged {stg_n}) — manual review")
            n = root_n
            print(f"{batch_id} already in root ({n} match rows); cleaning staging only")
        else:
            with root:
                ensure_source(root, {k: source[k] for k in source.keys()})
                notes = (batch["notes"] + " | " if batch["notes"] else "") + gates_note
                create_batch(root, {**{k: batch[k] for k in batch.keys()}, "notes": notes})

                # entities: merge with verify-identical semantics. A squad batch
                # (match_squads facts) re-hydrates already-committed matches into
                # staging only to satisfy the FK — those match rows are NOT new
                # facts, so they merge here as entities (verify-identical), never
                # re-inserted in the facts loop below.
                squad_table_exists = root.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table'"
                    " AND name='match_squads'").fetchone() is not None
                entity_specs = [("clubs", "club_id"),
                                ("competitions", "competition_id"),
                                ("players", "player_id")]
                if squad_table_exists and stg.execute(
                        "SELECT 1 FROM match_squads WHERE batch_id=? LIMIT 1",
                        (batch_id,)).fetchone():
                    entity_specs.append(("matches", "match_id"))
                for table, pk in entity_specs:
                    for row in stg.execute(f"SELECT * FROM {table} WHERE batch_id = ?", (batch_id,)):
                        ensure_entity(root, table, pk, {k: row[k] for k in row.keys()})
                # crosswalks: idempotent inserts (PKs enforce one-id-one-entity)
                for row in stg.execute("SELECT * FROM club_aliases WHERE batch_id = ?", (batch_id,)):
                    root.execute("INSERT OR IGNORE INTO club_aliases"
                                 " (club_id, alias, source_id, batch_id) VALUES (?,?,?,?)",
                                 (row["club_id"], row["alias"], row["source_id"], row["batch_id"]))
                for table, ent in (("player_source_ids", "player_id"),
                                   ("club_source_ids", "club_id")):
                    for row in stg.execute(f"SELECT * FROM {table} WHERE batch_id = ?", (batch_id,)):
                        existing = root.execute(
                            f"SELECT id_in_source FROM {table}"
                            f" WHERE {ent} = ? AND source_id = ?",
                            (row[ent], row["source_id"])).fetchone()
                        if existing:
                            # crosswalks recur across batches (overlapping
                            # opponent sets): verify identical, never dupe
                            if existing["id_in_source"] != row["id_in_source"]:
                                raise SystemExit(
                                    f"FATAL: {table} conflict for {row[ent]}"
                                    f"/{row['source_id']}:"
                                    f" {existing['id_in_source']!r} !="
                                    f" {row['id_in_source']!r}")
                            continue
                        cols = row.keys()
                        root.execute(
                            f"INSERT INTO {table} ({', '.join(cols)})"
                            f" VALUES ({', '.join('?' for _ in cols)})",
                            tuple(row[c] for c in cols))
                # facts: must be new rows. For a squad batch, matches were merged
                # as entities above (already committed), so the new facts are the
                # match_squads rows; for a results/transfer batch they are matches/
                # transfers. A batch is one or the other, never both.
                if squad_table_exists and stg.execute(
                        "SELECT 1 FROM match_squads WHERE batch_id=? LIMIT 1",
                        (batch_id,)).fetchone():
                    fact_tables = ("match_squads",)
                else:
                    fact_tables = ("matches", "transfers")
                n = 0
                for table in fact_tables:
                    for row in stg.execute(f"SELECT * FROM {table} WHERE batch_id = ?", (batch_id,)):
                        cols = row.keys()
                        root.execute(
                            f"INSERT INTO {table} ({', '.join(cols)})"
                            f" VALUES ({', '.join('?' for _ in cols)})",
                            tuple(row[c] for c in cols))
                        n += 1

        # Staging cleanup: entity rows introduced by this batch may still be
        # referenced by OTHER staged batches' rows (entities keep the first
        # introducing batch's provenance). Delete only the unreferenced; a
        # still-referenced entity (and then this batch's registry row) stays
        # in staging until the last referencing batch commits.
        with stg:
            # match_squads first — it FK-references matches/players/clubs, so it
            # must clear before them (a squad batch's facts).
            if stg.execute("SELECT name FROM sqlite_master WHERE type='table'"
                           " AND name='match_squads'").fetchone():
                stg.execute("DELETE FROM match_squads WHERE batch_id = ?", (batch_id,))
            for t in ("transfers", "matches", "club_aliases",
                      "player_source_ids", "club_source_ids"):
                stg.execute(f"DELETE FROM {t} WHERE batch_id = ?", (batch_id,))
            stg.execute(
                "DELETE FROM players WHERE batch_id = ? AND player_id NOT IN ("
                " SELECT player_id FROM transfers"
                " UNION SELECT player_id FROM player_source_ids)", (batch_id,))
            stg.execute(
                "DELETE FROM clubs WHERE batch_id = ? AND club_id NOT IN ("
                " SELECT home_club_id FROM matches UNION SELECT away_club_id FROM matches"
                " UNION SELECT shootout_winner_club_id FROM matches"
                "   WHERE shootout_winner_club_id IS NOT NULL"
                " UNION SELECT club_id FROM club_aliases"
                " UNION SELECT club_id FROM club_source_ids"
                " UNION SELECT to_club_id FROM transfers"
                " UNION SELECT from_club_id FROM transfers"
                "   WHERE from_club_id IS NOT NULL)", (batch_id,))
            stg.execute(
                "DELETE FROM competitions WHERE batch_id = ?"
                " AND competition_id NOT IN (SELECT competition_id FROM matches)",
                (batch_id,))
            still_referenced = any(
                stg.execute(f"SELECT 1 FROM {t} WHERE batch_id = ? LIMIT 1",
                            (batch_id,)).fetchone()
                for t in ("clubs", "competitions", "club_aliases", "matches",
                          "players", "player_source_ids", "club_source_ids",
                          "transfers"))
            if still_referenced:
                print(f"  staging: {batch_id} registry row retained"
                      " (entities still referenced by another staged batch)")
            else:
                stg.execute("DELETE FROM collection_batches WHERE batch_id = ?", (batch_id,))

        # Final sweep: earlier commits may have left entity rows in staging
        # because THIS batch still referenced them. Re-run cleanup for every
        # staged batch that root already holds, now that references are gone.
        committed_ids = {r["batch_id"] for r in
                         root.execute("SELECT batch_id FROM collection_batches")}
        with stg:
            for r in stg.execute("SELECT batch_id FROM collection_batches").fetchall():
                bid = r["batch_id"]
                if bid not in committed_ids:
                    continue
                stg.execute(
                    "DELETE FROM clubs WHERE batch_id = ? AND club_id NOT IN ("
                    " SELECT home_club_id FROM matches UNION SELECT away_club_id FROM matches"
                    " UNION SELECT shootout_winner_club_id FROM matches"
                    "   WHERE shootout_winner_club_id IS NOT NULL"
                    " UNION SELECT club_id FROM club_aliases"
                    " UNION SELECT club_id FROM club_source_ids"
                    " UNION SELECT to_club_id FROM transfers"
                    " UNION SELECT from_club_id FROM transfers"
                    "   WHERE from_club_id IS NOT NULL)", (bid,))
                stg.execute(
                    "DELETE FROM competitions WHERE batch_id = ?"
                    " AND competition_id NOT IN (SELECT competition_id FROM matches)", (bid,))
                stg.execute(
                    "DELETE FROM players WHERE batch_id = ? AND player_id NOT IN ("
                    " SELECT player_id FROM transfers"
                    " UNION SELECT player_id FROM player_source_ids)", (bid,))
                leftover = any(
                    stg.execute(f"SELECT 1 FROM {t} WHERE batch_id = ? LIMIT 1",
                                (bid,)).fetchone()
                    for t in ("clubs", "competitions", "club_aliases", "matches",
                              "players", "player_source_ids", "club_source_ids",
                              "transfers"))
                if not leftover:
                    stg.execute("DELETE FROM collection_batches WHERE batch_id = ?", (bid,))
                    print(f"  staging: swept committed leftovers of {bid}")

        print(f"committed {batch_id}: {n} match rows -> {ROOT_DB}")
        print(f"  {gates_note}")
    finally:
        stg.close()
        root.close()


if __name__ == "__main__":
    main()
