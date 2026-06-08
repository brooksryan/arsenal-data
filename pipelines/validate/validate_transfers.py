"""Validation harness — transfer-side batches (players, player_source_ids,
club_source_ids where adopted, transfers) staged BEFORE the QA gates.

Usage:
    python validate_transfers.py <batch_id> [--expect-players N]
                                 [--expect-transfers N]

FAIL = hard violation; WARN = routed to football-historian. Includes the two
alignment residuals from the transfer-key review: (a) date-less rows sharing
(player, to_club, type) with different season-label conventions can
double-insert — WARN; (b) a dated and a date-less row for one event can
coexist — WARN. Writes data/raw/<batch_id>/validation_report.json; exits
non-zero on FAIL.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RAW_DIR, ROOT_DB, STAGING_DB, connect

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit("usage: validate_transfers.py <batch_id> [options]")
    batch_id = args[0]
    opts = dict(zip(args[1::2], args[2::2]))
    fails, warns = [], []

    conn = connect(STAGING_DB)
    root = connect(ROOT_DB) if ROOT_DB.exists() else None

    # 1. provenance
    batch = conn.execute(
        "SELECT b.* FROM collection_batches b JOIN sources s USING (source_id)"
        " WHERE b.batch_id = ?", (batch_id,)).fetchone()
    if batch is None:
        fails.append("R2/R4: batch row missing or source unregistered")
    elif not (batch["purpose_ref"] or "").strip():
        fails.append("R4: purpose_ref empty")

    # 2. referential integrity
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        fails.append(f"FK violations: {[tuple(r) for r in fk]}")

    players = conn.execute("SELECT * FROM players WHERE batch_id = ?",
                           (batch_id,)).fetchall()
    psids = conn.execute("SELECT * FROM player_source_ids WHERE batch_id = ?",
                         (batch_id,)).fetchall()
    transfers = conn.execute("SELECT * FROM transfers WHERE batch_id = ?",
                             (batch_id,)).fetchall()

    # 3. players. Rows whose player_id exists in root are HYDRATED FK
    # parents (builders copy them for staging FK integrity): verify
    # identical, never flag as duplicates; content mismatch is the FAIL.
    for p in players:
        if p["birth_date"] is not None and not ISO_DATE.match(p["birth_date"]):
            fails.append(f"players.{p['player_id']}: bad birth_date {p['birth_date']!r}")
        if root is not None:
            r = root.execute("SELECT full_name, birth_date FROM players"
                             " WHERE player_id = ?", (p["player_id"],)).fetchone()
            if r and (r["full_name"] != p["full_name"]
                      or r["birth_date"] != p["birth_date"]):
                fails.append(f"players.{p['player_id']}: hydration mismatch"
                             f" vs root ({r['full_name']!r}/{r['birth_date']!r}"
                             f" != {p['full_name']!r}/{p['birth_date']!r})")
        if p["birth_date"] is None:
            warns.append(f"players.{p['player_id']}: birth_date NULL — weak"
                         " disambiguator, historian attention")

    # 4. player_source_ids — same hydration semantics
    for r in psids:
        if not (r["id_in_source"] or "").strip():
            fails.append(f"player_source_ids {r['player_id']}/{r['source_id']}:"
                         " empty id_in_source")
        if root is not None:
            ex = root.execute(
                "SELECT player_id FROM player_source_ids"
                " WHERE source_id=? AND id_in_source=?",
                (r["source_id"], r["id_in_source"])).fetchone()
            if ex and ex["player_id"] != r["player_id"]:
                fails.append(f"player_source_ids {r['source_id']}:"
                             f"{r['id_in_source']}: maps to {ex['player_id']}"
                             f" in root but {r['player_id']} in staging")

    # 5. transfers
    for t in transfers:
        tid = t["transfer_id"]
        if t["agreement_date"] is not None and not ISO_DATE.match(t["agreement_date"]):
            fails.append(f"{tid}: bad agreement_date {t['agreement_date']!r}")
        if t["linked_transfer_id"] is not None:
            if t["linked_transfer_id"] == tid:
                fails.append(f"{tid}: self-linked")
            else:
                target = conn.execute(
                    "SELECT 1 FROM transfers WHERE transfer_id = ?",
                    (t["linked_transfer_id"],)).fetchone() or (
                    root.execute("SELECT 1 FROM transfers WHERE transfer_id = ?",
                                 (t["linked_transfer_id"],)).fetchone()
                    if root is not None else None)
                if not target:
                    fails.append(f"{tid}: linked_transfer_id resolves nowhere")
        if t["fee_status"] == "disclosed" and t["guaranteed_fee"] is None \
                and t["package_fee"] is None and t["loan_fee"] is None:
            # a disclosed loan's amount legitimately lives in loan_fee
            warns.append(f"{tid}: disclosed but no fee amount — historian: verify")
        if t["fee_status"] in ("free", "academy") and t["transfer_type"] == "loan":
            warns.append(f"{tid}: loan with fee_status={t['fee_status']} — verify")
        if t["tpo"] and not (t["payee"] or t["notes"]):
            warns.append(f"{tid}: TPO flagged without payee/annotation (spike B3)")
        if t["agreement_date"] is None and t["source_season_label"] is None:
            fails.append(f"{tid}: no temporal datum at all (date AND label NULL)")

    # 6. alignment residual (a): date-less label-convention drift
    drift = conn.execute(
        "SELECT player_id, to_club_id, transfer_type,"
        " COUNT(DISTINCT source_season_label) n FROM transfers"
        " WHERE agreement_date IS NULL GROUP BY 1,2,3 HAVING n > 1").fetchall()
    for d in drift:
        warns.append(f"date-less label variants for {d['player_id']}->"
                     f"{d['to_club_id']} ({d['transfer_type']}): possible"
                     " double-insert via label-convention drift — historian")

    # 7. alignment residual (b): dated + date-less coexistence for one pairing
    coex = conn.execute(
        "SELECT t1.transfer_id a, t2.transfer_id b FROM transfers t1"
        " JOIN transfers t2 ON t1.player_id=t2.player_id"
        "  AND t1.to_club_id=t2.to_club_id AND t1.transfer_type=t2.transfer_type"
        "  AND t1.agreement_date IS NOT NULL AND t2.agreement_date IS NULL").fetchall()
    for c in coex:
        warns.append(f"dated {c['a']} and date-less {c['b']} share"
                     " (player,to_club,type): same-event suspect — historian")

    # 8. expected counts
    if "--expect-players" in opts and len(players) != int(opts["--expect-players"]):
        fails.append(f"players: staged {len(players)},"
                     f" expected {opts['--expect-players']}")
    if "--expect-transfers" in opts and len(transfers) != int(opts["--expect-transfers"]):
        fails.append(f"transfers: staged {len(transfers)},"
                     f" expected {opts['--expect-transfers']}")

    verdict = "FAIL" if fails else "PASS"
    report = {"batch_id": batch_id, "verdict": verdict,
              "players": len(players), "player_source_ids": len(psids),
              "transfers": len(transfers), "fails": fails, "warns": warns}
    out = RAW_DIR / batch_id / "validation_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
