"""Apply GATED field-level fee corrections to COMMITTED root transfer rows.

A root correction is NOT an in-place patch: it is a named, gated, audited batch.
The football-historian's ruling is the accuracy verdict; this tool mechanizes it
ONLY after data-discipline PASS, Team-Lead-routed (both gate refs required, same
posture as commit_batch.py).

Usage:
    python apply_root_corrections.py <corrections.json> \
        --historian-pass <ref> --data-discipline-pass <ref> [--dry-run]

Safety:
  - each correction names the EXPECTED current values; if root has drifted from
    them the whole batch ABORTS (no blind overwrite);
  - all corrections apply in ONE transaction — all or nothing;
  - a B019 correction batch row is recorded in collection_batches for audit, with
    the gate refs and per-row ruling in its notes;
  - after applying, the root-wide type<->fee invariant, integrity_check and
    foreign_key_check are re-verified; any failure rolls back.
  - --dry-run reports exactly what WOULD change and runs every check, but commits
    nothing.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import ROOT_DB, connect, create_batch, utc_now_iso

_SETTABLE = {
    "guaranteed_fee", "guaranteed_fee_currency", "package_fee",
    "package_fee_currency", "loan_fee", "loan_fee_currency", "fee_status",
}


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    spec_path = Path(args[0])
    opts = dict(zip(args[1::2], args[2::2]))
    dry = "--dry-run" in args
    historian = opts.get("--historian-pass")
    discipline = opts.get("--data-discipline-pass")
    if not dry and (not historian or not discipline):
        raise SystemExit("FATAL: both gate refs required (or --dry-run)")

    spec = json.loads(spec_path.read_text())
    batch_id = spec["batch_id"]
    corrections = spec["corrections"]
    root = connect(ROOT_DB)
    try:
        # 1. pre-check: every target exists and matches its EXPECTED current values
        planned = []
        for c in corrections:
            tid = c["transfer_id"]
            row = root.execute("SELECT * FROM transfers WHERE transfer_id = ?",
                               (tid,)).fetchone()
            if row is None:
                raise SystemExit(f"FATAL: target not in root: {tid}")
            for k, v in c.get("expect", {}).items():
                if row[k] != v:
                    raise SystemExit(
                        f"FATAL: root drifted for {tid}.{k}: have {row[k]!r}, "
                        f"correction expected {v!r} — refusing to overwrite")
            bad = set(c["set"]) - _SETTABLE
            if bad:
                raise SystemExit(f"FATAL: non-correctable fields {bad} for {tid}")
            planned.append((tid, c["set"], c.get("ruling", "")))
            print(f"PLAN {tid}")
            for k, v in c["set"].items():
                print(f"     {k}: {row[k]!r} -> {v!r}")

        if dry:
            print(f"\n[dry-run] {len(planned)} corrections validated; nothing written")
            _verify(root, dry=True)
            return

        # 2. apply all in one transaction + record the audit batch
        with root:
            if root.execute("SELECT 1 FROM collection_batches WHERE batch_id=?",
                            (batch_id,)).fetchone() is None:
                note = (f"GATED ROOT FEE CORRECTION batch; gates: historian="
                        f"{historian}; data-discipline={discipline}. Rulings: "
                        + " | ".join(f"{t.split('~')[0]}: {r}"
                                     for t, _, r in planned))
                create_batch(root, {
                    "batch_id": batch_id, "source_id": spec["source_id"],
                    "purpose_ref": spec["purpose_ref"],
                    "source_detail": "football-historian accuracy verdicts on "
                    "committed shared-event rows (apply_root_corrections).",
                    "collected_at": utc_now_iso(),
                    "collected_by": "data-curator", "notes": note})
            for tid, setvals, _ in planned:
                cols = ", ".join(f"{k} = ?" for k in setvals)
                root.execute(f"UPDATE transfers SET {cols} WHERE transfer_id = ?",
                             tuple(setvals.values()) + (tid,))
            _verify(root, dry=False)   # raises -> transaction rolls back

        print(f"\napplied {len(planned)} corrections to root ({batch_id})")
    finally:
        root.close()


def _verify(conn, dry):
    """Re-check the root-wide invariants the corrections must not break."""
    c1 = conn.execute(
        "SELECT COUNT(*) FROM transfers WHERE transfer_type='loan'"
        " AND (guaranteed_fee IS NOT NULL OR package_fee IS NOT NULL)").fetchone()[0]
    c2 = conn.execute(
        "SELECT COUNT(*) FROM transfers WHERE transfer_type='permanent'"
        " AND loan_fee IS NOT NULL").fetchone()[0]
    c3 = conn.execute(
        "SELECT COUNT(*) FROM transfers WHERE package_fee IS NOT NULL"
        " AND guaranteed_fee IS NOT NULL AND package_fee < guaranteed_fee").fetchone()[0]
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    integ = conn.execute("PRAGMA integrity_check").fetchone()[0]
    print(f"  invariants: loan+permfee={c1} perm+loanfee={c2} pkg<guar={c3}"
          f" | integrity={integ} fk={'clean' if not fk else fk}")
    if c1 or c2 or c3 or fk or integ != "ok":
        raise SystemExit("FATAL: root invariant broken by corrections — rolled back")


if __name__ == "__main__":
    main()
