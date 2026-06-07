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
from lib.common import RAW_DIR, ROOT_DB, connect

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
    print(f"distinct players: {len(resolution)}; counts: {counts}")
    print(f"fee-bearing unresolved: {len(fee_unresolved)}")
    print(f"report -> {OUT_DIR / 'resolution_report.md'}")


if __name__ == "__main__":
    main()
