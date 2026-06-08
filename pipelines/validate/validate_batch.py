"""Validation harness — runs against a staged batch BEFORE the QA gates.

Usage:
    python validate_batch.py <batch_id> [--expect-total N] [--expect-comp ID]
                             [--season-start YYYY-MM-DD] [--season-end YYYY-MM-DD]

FAIL = hard violation, batch cannot proceed to gates.
WARN = flagged for football-historian's accuracy review (e.g. aet-only rows —
       the alignment agent's flag: confirm extra time genuinely occurred).

Writes data/raw/<batch_id>/validation_report.json and exits non-zero on FAIL.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB, connect

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def format_rules() -> dict:
    p = CONFIG_DIR / "competition_format_rules.json"
    return json.loads(p.read_text())["competitions"] if p.exists() else {}


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit("usage: validate_batch.py <batch_id> [options]")
    batch_id = args[0]
    opts = dict(zip(args[1::2], args[2::2]))
    fails, warns = [], []

    conn = connect(STAGING_DB)
    root = connect(ROOT_DB) if ROOT_DB.exists() else None

    # 1. provenance: batch exists, has named source + named purpose
    batch = conn.execute(
        "SELECT b.*, s.source_id AS src FROM collection_batches b"
        " JOIN sources s USING (source_id) WHERE b.batch_id = ?", (batch_id,)).fetchone()
    if batch is None:
        fails.append("R2/R4: batch row missing or source unregistered")
    elif not (batch["purpose_ref"] or "").strip():
        fails.append("R4: purpose_ref empty")

    # 2. referential integrity
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        fails.append(f"FK violations: {[tuple(r) for r in fk]}")

    matches = conn.execute(
        "SELECT m.*, c.comp_type FROM matches m"
        " JOIN competitions c USING (competition_id)"
        " WHERE m.batch_id = ?", (batch_id,)).fetchall()
    rules = format_rules()

    for m in matches:
        mid = m["match_id"]
        # 3. score-layer coherence
        if m["ft_home"] is not None and m["aet_home"] is not None:
            if m["aet_home"] < m["ft_home"] or m["aet_away"] < m["ft_away"]:
                fails.append(f"{mid}: aet score below ft score")
        # 4. shootout requires level teams at end of play — OR a level
        # AGGREGATE across a two-legged tie (Roma 2009 / Porto 2024 class:
        # the deciding leg ends 1-0, the tie is level, pens follow).
        if m["pens_home"] is not None:
            level = (m["aet_home"] == m["aet_away"]) if m["aet_home"] is not None \
                else (m["ft_home"] == m["ft_away"]) if m["ft_home"] is not None else None
            if level is False:
                other = None
                for db in (conn, root):
                    if db is None:
                        continue
                    other = db.execute(
                        "SELECT * FROM matches WHERE competition_id=? AND season=?"
                        " AND COALESCE(round,'')=? AND home_club_id=? AND away_club_id=?",
                        (m["competition_id"], m["season"], m["round"] or "",
                         m["away_club_id"], m["home_club_id"])).fetchone()
                    if other:
                        break
                if other:
                    def decisive(r, h, a):
                        # MATCH score for aggregates: aet else ft — pens
                        # never enter aggregate arithmetic
                        for hh, aa in ((r[f"aet_{h}"], r[f"aet_{a}"]),
                                       (r[f"ft_{h}"], r[f"ft_{a}"])):
                            if hh is not None:
                                return hh, aa
                        return 0, 0
                    this_h, this_a = decisive(m, "home", "away")
                    # other leg: this match's home was away there
                    o_h, o_a = decisive(other, "home", "away")
                    agg_this = this_h + o_a
                    agg_opp = this_a + o_h
                    if agg_this != agg_opp:
                        fails.append(f"{mid}: shootout but aggregate"
                                     f" {agg_this}-{agg_opp} not level")
                    else:
                        warns.append(f"{mid}: shootout after level aggregate"
                                     " (two-legged tie) — historian: confirm")
                else:
                    fails.append(f"{mid}: shootout on a non-level match,"
                                 " no reverse leg found")
            if m["pens_home"] == m["pens_away"]:
                fails.append(f"{mid}: tied shootout score")
            # 5. shootout winner consistency
            expect = m["home_club_id"] if m["pens_home"] > m["pens_away"] else m["away_club_id"]
            if m["shootout_winner_club_id"] != expect:
                fails.append(f"{mid}: shootout_winner inconsistent with pens score")
        elif m["shootout_winner_club_id"] is not None:
            fails.append(f"{mid}: shootout_winner without pens scores")
        # 6. aet-only rows -> historian attention (alignment agent's flag)
        if m["ft_home"] is None and m["aet_home"] is not None:
            warns.append(f"{mid}: aet-only (no 90' score) — historian: confirm ET occurred")
        # 6b. phantom-ET guard (spike ARS-002 rule 1): an aet layer on a
        # competition whose format goes straight to pens at 90' is a source
        # artifact (WFN tuple class), never a real 120' score. Hard FAIL.
        if m["aet_home"] is not None:
            rule = rules.get(m["competition_id"], {})
            if rule.get("straight_to_pens"):
                fails.append(f"{mid}: aet layer on straight-to-pens competition"
                             f" {m['competition_id']} — phantom-ET class")
        # 7. replay coherence
        if (m["replay_no"] > 0) != (m["result_type"] == "replay"):
            fails.append(f"{mid}: replay_no/result_type disagree")
        if m["replay_no"] > 0 and m["comp_type"] != "domestic-cup":
            fails.append(f"{mid}: replay outside a domestic cup")
        # 7b. restage coherence: a restaged fixture should have an abandoned
        # predecessor (same key, lower restage_no) in staging or root. WARN,
        # not FAIL — the predecessor may arrive in a separate batch.
        if m["restage_no"] > 0:
            pred_sql = ("SELECT 1 FROM matches WHERE competition_id=? AND season=?"
                        " AND home_club_id=? AND away_club_id=?"
                        " AND COALESCE(round,'')=? AND COALESCE(leg,0)=?"
                        " AND replay_no=? AND restage_no<? AND result_type='abandoned'")
            key = (m["competition_id"], m["season"], m["home_club_id"], m["away_club_id"],
                   m["round"] or "", m["leg"] or 0, m["replay_no"], m["restage_no"])
            found = conn.execute(pred_sql, key).fetchone() or (
                root.execute(pred_sql, key).fetchone() if root is not None else None)
            if not found:
                warns.append(f"{mid}: restage_no={m['restage_no']} with no abandoned"
                             " predecessor in staging or root — historian: verify")
        # 8. dates
        if not ISO_DATE.match(m["match_date"] or ""):
            fails.append(f"{mid}: bad date {m['match_date']!r}")
        else:
            lo, hi = opts.get("--season-start", "2006-07-01"), opts.get("--season-end", "2007-06-30")
            if not (lo <= m["match_date"] <= hi):
                fails.append(f"{mid}: date {m['match_date']} outside [{lo}, {hi}]")

    # 9. expected counts
    if "--expect-total" in opts and len(matches) != int(opts["--expect-total"]):
        fails.append(f"count: staged {len(matches)}, expected {opts['--expect-total']}")
    if "--expect-comp" in opts:
        bad = [m["match_id"] for m in matches if m["competition_id"] != opts["--expect-comp"]]
        if bad:
            fails.append(f"competition: rows outside {opts['--expect-comp']}: {bad}")

    # 10. natural-key duplicates inside staging
    dupes = conn.execute(
        "SELECT competition_id, season, home_club_id, away_club_id,"
        " COALESCE(round,''), COALESCE(leg,0), replay_no, restage_no, COUNT(*) n"
        " FROM matches GROUP BY 1,2,3,4,5,6,7,8 HAVING n > 1").fetchall()
    if dupes:
        fails.append(f"natural-key duplicates in staging: {[tuple(d) for d in dupes]}")

    # 11. duplicates vs root
    if root is not None:
        root_ids = {r["match_id"] for r in root.execute("SELECT match_id FROM matches")}
        clash = [m["match_id"] for m in matches if m["match_id"] in root_ids]
        if clash:
            fails.append(f"already in root: {clash}")

    # 12. every staged row belongs to a registered batch
    for table in ("clubs", "club_aliases", "competitions", "matches"):
        orphan = conn.execute(
            f"SELECT COUNT(*) n FROM {table} t LEFT JOIN collection_batches b"
            " USING (batch_id) WHERE b.batch_id IS NULL").fetchone()["n"]
        if orphan:
            fails.append(f"{table}: {orphan} rows with unregistered batch_id")

    verdict = "FAIL" if fails else "PASS"
    report = {"batch_id": batch_id, "verdict": verdict,
              "match_rows": len(matches), "fails": fails, "warns": warns}
    out = RAW_DIR / batch_id / "validation_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
