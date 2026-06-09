"""ARS-008 ph1 — per-club completeness reconciliation (the football-historian
completeness gate's evidence). Generalized, shared-event-aware.

Usage:
    python reconcile_club_transfers.py <batch_id>

The team-lead correctness flag, enforced as arithmetic on a PER-MOVEMENT
disposition map (build_club_transfer_batch writes dispositions.json — every
in-window enumerated movement lands in EXACTLY ONE bucket, addressed by a stable
season|direction|index id, so a player's several same-season rows never collide
on a name key). This step INDEPENDENTLY recomputes the in-window census from the
enumeration and asserts the disposition map covers exactly it:

  buckets: staged | shared_root | shared_sibling | within_dupe
           | waived | skipped_no_cpty | unresolved_non_fee | oow_excluded
  census(in-window enumerated) == sum(buckets)   MUST hold (else FAIL, loud)
  every movement id in the census has exactly one disposition (no gap, no extra)

DUAL-CLUB INTEGRITY (never silently drop the second club's tally): a shared
event is ONE row serving BOTH clubs. Every collapse is verified to target a row
that ACTUALLY INVOLVES this club — a collapse against a row not involving this
club would be a real silent drop and is FATAL. PRESENT is expressed as rows
involving this club in root+staging, which the one shared row satisfies for both.

Writes data/raw/<batch_id>/reconcile_report.md + reconcile.json; exits non-zero
on any census gap, bucket mismatch, false collapse, or ledger disagreement.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB, connect

WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"
BUCKETS = ("staged", "shared_root", "shared_sibling", "within_dupe",
           "waived", "skipped_no_cpty", "unresolved_non_fee", "oow_excluded")


def in_window(date):
    if date and len(date) >= 10:
        return WINDOW_LO <= date[:10] <= WINDOW_HI
    return True


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: reconcile_club_transfers.py <batch_id>")
    batch_id = sys.argv[1]
    out = RAW_DIR / batch_id
    cfg = json.loads((CONFIG_DIR / "cohort_clubs.json").read_text())
    this_club = cfg["phase_batches"][batch_id]
    enum = json.loads((out / "enumeration.json").read_text())
    ledger = json.loads((out / "shared_events.json").read_text())
    disp = json.loads((out / "dispositions.json").read_text())

    fails, warns = [], []

    # ---- independent in-window census (the same stable mids the builder used) ----
    census = set()
    for season, data in enum.items():
        for direction in ("in", "out"):
            for i, m in enumerate(data[direction]):
                if in_window(m.get("transfer_date")):
                    census.add(f"{season}|{direction}|{i}")

    disp_ids = set(disp)
    missing = census - disp_ids          # in-window movement with NO disposition
    extra = disp_ids - census            # disposition for a non-census movement
    if missing:
        fails.append(f"{len(missing)} in-window movements have NO disposition"
                     f" (silent gap): {sorted(missing)[:10]}")
    if extra:
        fails.append(f"{len(extra)} dispositions reference non-census movements:"
                     f" {sorted(extra)[:10]}")

    # ---- bucket tally + every disposition is a known bucket ----
    tally = {b: 0 for b in BUCKETS}
    for mid, d in disp.items():
        b = d["d"]
        if b not in tally:
            fails.append(f"unknown disposition bucket {b!r} for {mid}")
        else:
            tally[b] += 1
    E = len(census)
    accounted = sum(tally.values())
    delta = E - accounted
    if delta != 0:
        fails.append(f"COMPLETENESS DELTA {delta}: in-window census {E} !="
                     f" accounted {accounted}")

    # ---- cross-check the disposition tally against the builder ledger ----
    checks = {"staged": ledger["staged"],
              "shared_root": len(ledger["shared_root"]),
              "shared_sibling": len(ledger["shared_sibling"]),
              "within_dupe": len(ledger["within_dupes"]),
              "skipped_no_cpty": len(ledger["skipped_no_counterparty"])}
    for k, v in checks.items():
        if tally[k] != v:
            fails.append(f"ledger mismatch {k}: dispositions {tally[k]} != ledger {v}")

    # ---- DUAL-CLUB INTEGRITY: every collapse must involve this club ----
    root = connect(ROOT_DB)
    stg = connect(STAGING_DB)

    def involves(conn, tid):
        r = conn.execute("SELECT from_club_id, to_club_id FROM transfers"
                         " WHERE transfer_id=?", (tid,)).fetchone()
        return None if r is None else this_club in (r["from_club_id"], r["to_club_id"])

    false_collapse = []
    for sset, conn, label in ((ledger["shared_root"], root, "root"),
                              (ledger["shared_sibling"], stg, "sibling")):
        for sh in sset:
            tid = sh["transfer_id"]
            inv = involves(conn, tid)
            if inv is None:
                fails.append(f"shared collapse {tid}: target not found in {label}")
            elif not inv:
                false_collapse.append(tid)
                fails.append(f"FALSE COLLAPSE {tid}: {label} row does NOT involve"
                             f" {this_club} — a real event would be silently dropped")

    # ---- PRESENT: rows involving this club (the shared row serves both clubs) ----
    present_root = root.execute(
        "SELECT COUNT(*) n FROM transfers WHERE from_club_id=? OR to_club_id=?",
        (this_club, this_club)).fetchone()["n"]
    present_stg = stg.execute(
        "SELECT COUNT(*) n FROM transfers WHERE (from_club_id=? OR to_club_id=?)"
        " AND batch_id=?", (this_club, this_club, batch_id)).fetchone()["n"]
    if present_stg != tally["staged"]:
        warns.append(f"staged rows involving {this_club} ({present_stg})"
                     f" != staged disposition ({tally['staged']})")

    for c in ledger.get("attribute_conflicts", []):
        warns.append(f"shared-event attribute conflict {c['transfer_id']}:"
                     f" {c['conflict']} — historian per ADR-0004")

    verdict = "FAIL" if fails else "PASS"
    report = {"batch_id": batch_id, "club": this_club, "verdict": verdict,
              "enumerated_in_window": E, "accounted": accounted, "delta": delta,
              "buckets": tally, "present_in_root_involving_club": present_root,
              "present_in_staging_involving_club": present_stg,
              "false_collapses": false_collapse, "fails": fails, "warns": warns}
    (out / "reconcile.json").write_text(json.dumps(report, indent=2))

    lines = [f"# {batch_id} reconciliation — {this_club}", "",
             f"VERDICT: {verdict}", "",
             f"enumerated in-window movements (census): {E}",
             f"accounted via dispositions: {accounted}  |  DELTA: {delta} (must be 0)", "",
             "## bucket accounting (every movement in exactly one):",
             f"- staged this batch: {tally['staged']}",
             f"- shared collapsed vs root: {tally['shared_root']}",
             f"- shared collapsed vs sibling: {tally['shared_sibling']}",
             f"- within-batch dupes: {tally['within_dupe']}",
             f"- waived (explicit, loud): {tally['waived']}",
             f"- skipped no-counterparty (release/retire, no to_club): {tally['skipped_no_cpty']}",
             f"- unresolved non-fee (no-article youth, excluded loud): {tally['unresolved_non_fee']}",
             f"- out-of-window excluded (D-013): {tally['oow_excluded']}", "",
             f"dual-club PRESENT (root rows involving {this_club}): {present_root}",
             f"staged rows involving {this_club}: {present_stg}",
             f"false collapses (FATAL if >0): {len(false_collapse)}", ""]
    if fails:
        lines += ["## FAILS:"] + [f"- {f}" for f in fails]
    if warns:
        lines += ["", "## WARNS (historian):"] + [f"- {w}" for w in warns]
    (out / "reconcile_report.md").write_text("\n".join(lines))
    print("\n".join(lines))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
