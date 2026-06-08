"""B005 pre-step — resolve B004's enumerated players to TM-native identities.

Offline: matches enumeration.json player names against the CC0 dump
(players.csv) using the B003-audited method — NFD fold + parenthetical
strip + DOB verification wherever the enumeration carries a birth date
(fb-template eras do) + the standing age-plausibility gate (a player must
be ≥14 at his movement's season). Never first-of-many; never unique-name
trust without a plausibility check.

Output (data/raw/B005-ars-fees/):
  identity_resolution.json — per distinct player: resolution status,
    tm_id + dob when resolved, movements count, fee-bearing flag
  resolution_report.md — the review artifact

Resolution classes:
  spine        — already in root.players via B003
  dump-dob     — matched with DOB confirmation (enumeration carried DOB)
  dump-unique  — unique name match passing the age gate (no DOB available;
                 flagged for historian attention at staging)
  ambiguous    — multiple candidates, no discriminator: NOT resolved, loud
  absent       — not in dump: ceapi search territory or coverage gap, loud

Nothing is staged here; this drives the ceapi fetch list and the staging
coverage decisions.
"""
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import CONFIG_DIR, RAW_DIR, ROOT_DB, connect

SPIKES = Path(__file__).resolve().parents[2] / ".excn/tmp/spikes"
ENUM = RAW_DIR / "B004-ars-enumeration-wiki" / "enumeration.json"
OUT_DIR = RAW_DIR / "B005-ars-fees"

ALIAS = {"alexander hleb": "aleksandr hleb", "eduardo da silva": "eduardo"}


def norm(s: str) -> str:
    s = re.sub(r"\s*\(.*?\)", "", s)
    s = s.replace("Ł", "L").replace("ł", "l")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    enum = json.loads(ENUM.read_text())

    # distinct players across all movements
    players: dict[str, dict] = {}
    for season, data in enum.items():
        year = int(season[:4])
        for direction in ("in", "out"):
            for r in data[direction]:
                name = r["player"]["display"]
                target = r["player"]["target"]
                key = norm(target or name)
                p = players.setdefault(key, {
                    "names": set(), "targets": set(), "dobs": set(),
                    "movements": 0, "fee_bearing": False,
                    "earliest_year": 9999})
                p["names"].add(name)
                if target:
                    p["targets"].add(target)
                if r.get("birth_date"):
                    p["dobs"].add(r["birth_date"])
                p["movements"] += 1
                p["earliest_year"] = min(p["earliest_year"], year)
                if r["fee"]["kind"] == "amount" or r["fee"]["kind"] == "undisclosed":
                    p["fee_bearing"] = True

    # spine lookup from root
    root = connect(ROOT_DB)
    spine = {}  # norm(full_name) -> (player_id, tm_id, birth_date)
    for row in root.execute(
            "SELECT p.player_id, p.full_name, p.birth_date, s.id_in_source"
            " FROM players p JOIN player_source_ids s USING (player_id)"):
        spine[norm(row["full_name"])] = (row["player_id"], row["id_in_source"],
                                         row["birth_date"])

    # dump index
    byname: dict[str, list[dict]] = {}
    with open(SPIKES / "players.csv", encoding="utf-8") as fh:
        for p in csv.DictReader(fh):
            byname.setdefault(norm(p["name"]), []).append(p)

    resolution = {}
    counts = {"spine": 0, "dump-dob": 0, "dump-unique": 0,
              "ambiguous": 0, "absent": 0}
    for key, p in sorted(players.items()):
        wiki_name = sorted(p["names"])[0]
        entry = {"wiki_names": sorted(p["names"]),
                 "wiki_targets": sorted(p["targets"]),
                 "movements": p["movements"], "fee_bearing": p["fee_bearing"],
                 "earliest_year": p["earliest_year"]}
        n = ALIAS.get(key, key)
        if n in spine:
            pid, tm_id, dob = spine[n]
            entry.update(status="spine", player_id=pid, tm_id=tm_id, dob=dob)
        else:
            cands = byname.get(n, [])
            dobs = p["dobs"]
            if dobs:
                cands = [c for c in cands
                         if c["date_of_birth"][:10] in dobs]
            # standing age gate vs earliest movement season
            cands = [c for c in cands if c["date_of_birth"]
                     and p["earliest_year"] - int(c["date_of_birth"][:4]) >= 14]
            if len(cands) == 1:
                c = cands[0]
                entry.update(
                    status="dump-dob" if dobs else "dump-unique",
                    tm_id=c["player_id"], dob=c["date_of_birth"][:10],
                    dump_name=c["name"])
            elif len(cands) > 1:
                entry.update(status="ambiguous",
                             candidates=[(c["player_id"],
                                          c["date_of_birth"][:10]) for c in cands])
            else:
                entry.update(status="absent")
        counts[entry["status"]] += 1
        resolution[wiki_name] = entry

    (OUT_DIR / "identity_resolution.json").write_text(
        json.dumps(resolution, indent=1, ensure_ascii=False))

    fee_unresolved = [k for k, v in resolution.items()
                      if v["fee_bearing"] and v["status"] in ("ambiguous", "absent")]
    report = ["# B005 identity resolution", "",
              f"distinct players: {len(resolution)}",
              f"counts: {counts}", "",
              f"fee-bearing players UNRESOLVED ({len(fee_unresolved)}):"]
    for k in fee_unresolved:
        v = resolution[k]
        report.append(f"- {k} ({v['status']}, earliest {v['earliest_year']},"
                      f" {v['movements']} movement(s))")
    report.append("\nunresolved non-fee players (coverage-gap candidates):")
    for k, v in resolution.items():
        if not v["fee_bearing"] and v["status"] in ("ambiguous", "absent"):
            report.append(f"- {k} ({v['status']}, earliest {v['earliest_year']})")
    (OUT_DIR / "resolution_report.md").write_text("\n".join(report))

    # ---- D-019 LOUD identity-drop guard (root-cause fix) ----
    # The analog of the wiki silent-drop guard, ONE STAGE EARLIER: a
    # wiki-enumerated movement whose player fails identity resolution must be
    # surfaced LOUDLY and — for fee-bearing in-window signings — HARD-GATE,
    # never silently excluded from the fetch/stage population. This is the
    # class that dropped Gabriel Magalhães + 11 other paid arrivals (D-019):
    # CC0-gated resolution returns 'absent', the player is never fetched, and
    # the staging step never sees the movement at all. Before ARS-008 reuses
    # this path cohort-wide, the drop must be impossible to miss.
    WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"
    disp_status = {}
    for wn, v in resolution.items():
        for nm in v.get("wiki_names", [wn]):
            disp_status[nm] = v["status"]

    def _in_window(m) -> bool:
        d = m.get("transfer_date")
        if d and len(d) >= 10:
            return WINDOW_LO <= d[:10] <= WINDOW_HI
        return True  # date-less enumerated movement: its season is in-window

    ov_path = CONFIG_DIR / "b005_overrides.json"
    _ov = json.loads(ov_path.read_text()) if ov_path.exists() else {}
    waivers = set(_ov.get("identity_waivers", []))         # unresolvable (no wiki article)
    oowe = set(_ov.get("out_of_window_excluded", []))      # resolvable but out-of-window (D-013)
    dropped = []
    for season, data in enum.items():
        for direction in ("in", "out"):
            for m in data[direction]:
                if not _in_window(m):
                    continue
                if m["player"]["display"] in oowe:
                    continue   # D-013: agreed in-window, player joins out-of-window — NOT a drop
                if disp_status.get(m["player"]["display"]) in ("absent", "ambiguous"):
                    dropped.append({
                        "season": season, "direction": direction,
                        "player_display": m["player"]["display"],
                        "wiki_target": m["player"].get("target"),
                        "movement_type": m.get("movement_type"),
                        "fee_kind": m["fee"]["kind"], "fee_raw": m["fee"].get("raw"),
                        "counterparty": (m.get("counterparty") or {}).get("display"),
                        "transfer_date": m.get("transfer_date"),
                        "status": disp_status.get(m["player"]["display"])})
    (OUT_DIR / "unresolved_in_window.json").write_text(
        json.dumps(dropped, indent=1, ensure_ascii=False))

    fee_bearing = [d for d in dropped
                   if d["fee_kind"] in ("amount", "undisclosed")
                   and d["player_display"] not in waivers]

    print(f"distinct players: {len(resolution)}; counts: {counts}")
    print(f"fee-bearing unresolved: {len(fee_unresolved)}")
    print(f"D-019 GUARD: {len(dropped)} in-window enumerated movements UNRESOLVED"
          f" -> {OUT_DIR / 'unresolved_in_window.json'};"
          f" {len(fee_bearing)} fee-bearing & unwaived", file=sys.stderr)
    print(f"report -> {OUT_DIR / 'resolution_report.md'}")
    if fee_bearing:
        lines = "\n".join(
            f"  - [{d['season']}] {d['player_display']} -> {d['wiki_target']}"
            f" ({d['fee_kind']}, {d['movement_type']})" for d in fee_bearing)
        raise SystemExit(
            f"FATAL (D-019 identity silent-drop guard): {len(fee_bearing)} fee-bearing"
            f" in-window Arsenal Transfer Events failed identity resolution and would"
            f" be SILENTLY DROPPED from the fetch/stage population. Resolve each via"
            f" direct-TM (name+DOB, not CC0-gated) or add its player_display to"
            f" b005_overrides 'identity_waivers' with a reason. Never drop silently."
            f"\n{lines}")


if __name__ == "__main__":
    main()
