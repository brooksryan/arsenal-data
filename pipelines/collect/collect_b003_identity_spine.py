"""B003 — Arsenal 2003-08 player-identity spine from the CC0 dump (ARS-005).

Source: transfermarkt-datasets CC0 dump (players.csv), matched against the
72-player Arsenal 2003-08 squad union from Wikipedia squad tables (spike
ARS-006 working files). The dump is committed as IDENTITY SPINE ONLY —
its transfers asset is struck (1/44 arrivals; upstream bug #349).

Stages: players + player_source_ids (source transfermarkt-datasets-cc0,
id_in_source = the dump's player_id, which IS the TM-native id — verified
identical for Walcott 33713 against the captured ceapi response). The ceapi
fetcher will re-confirm each id at fetch time from the response URL.

Name matching reproduces the spike's audited method (arrivals.py): NFD
diacritic fold + parenthetical strip + the two audited aliases + the
Eduardo DOB disambiguation. Unmatched players are REPORTED, not guessed —
they get identity rows later from sources that actually carry them.
"""
import csv
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, STAGING_DB, clear_staged_batch, connect,
                        create_batch, ensure_source, slugify, utc_now_iso)

BATCH_ID = "B003-ars-identity-spine-cc0"
SOURCE_ID = "transfermarkt-datasets-cc0"
SPIKES = Path(__file__).resolve().parents[2] / ".excn/tmp/spikes"

# audited alias resolutions from the spike (arrivals.py)
ALIAS = {"alexander hleb": "aleksandr hleb", "eduardo da silva": "eduardo"}
EDUARDO_DOB = "1983-02-25"


def norm(s: str) -> str:
    s = re.sub(r"\s*\(.*?\)", "", s)
    s = s.replace("Ł", "L").replace("ł", "l")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def main() -> None:
    raw_dir = RAW_DIR / BATCH_ID
    raw_dir.mkdir(parents=True, exist_ok=True)
    # provenance evidence: the dump snapshot + the union list used to match
    if not (raw_dir / "players.csv.gz").exists():
        shutil.copy(SPIKES / "players.csv.gz", raw_dir / "players.csv.gz")
    shutil.copy(SPIKES / "arsenal_union_2003_08.json", raw_dir / "union.json")

    union = json.loads((SPIKES / "arsenal_union_2003_08.json").read_text())
    byname: dict[str, list[dict]] = {}
    with open(SPIKES / "players.csv", encoding="utf-8") as fh:
        for p in csv.DictReader(fh):
            byname.setdefault(norm(p["name"]), []).append(p)

    matched, unmatched = {}, []
    for w in union:
        n = ALIAS.get(norm(w), norm(w))
        cands = byname.get(n, [])
        if n == "eduardo":
            cands = [p for p in cands if p["date_of_birth"].startswith(EDUARDO_DOB)]
        # Wikipedia title parentheticals carry an as-sourced birth-year
        # disambiguator ('Edu (footballer, born 1978)') — apply it whenever
        # present; never pick first-of-many (the silent-mismatch class).
        born = re.search(r"born (\d{4})", w)
        if born and len(cands) > 1:
            cands = [p for p in cands
                     if p["date_of_birth"].startswith(born.group(1))]
        if len(cands) == 1:
            matched[w] = cands[0]
        elif len(cands) > 1:
            unmatched.append((w, f"AMBIGUOUS x{len(cands)} — needs DOB rule"))
        else:
            unmatched.append((w, "absent from dump (pre-2012 retiree class)"))

    # Age-plausibility gate: a unique name match can still be the WRONG
    # PERSON when the real player is absent from the dump and a namesake is
    # present (caught live: 'Patrick Vieira' uniquely matched tm:224852,
    # born 1991 — the NYCFC-era namesake; Arsenal's Vieira, born 1976, is in
    # the absent retiree class). A matched player must be plausibly old
    # enough for his EARLIEST squad season: age >= 14 at season start.
    squads = json.loads((SPIKES / "arsenal_squads_2003_08.json").read_text())
    earliest = {}
    for season, names in squads.items():
        y = int(season[:4])
        for nm in names:
            earliest[nm] = min(earliest.get(nm, 9999), y)
    for w in list(matched):
        p = matched[w]
        dob, e = p["date_of_birth"], earliest.get(w)
        if dob and e and e != 9999:
            age = e - int(dob[:4])
            if age < 14:
                del matched[w]
                unmatched.append(
                    (w, f"NAMESAKE REJECTED: unique match tm:{p['player_id']}"
                        f" born {dob[:10]} would be {age} in earliest squad"
                        f" season {e} — wrong person; real player absent"))

    report = [f"# B003 match report — {len(matched)}/{len(union)} matched", ""]
    for w, p in sorted(matched.items()):
        dob = p["date_of_birth"][:10] if p["date_of_birth"] else None
        report.append(f"- {w} -> tm:{p['player_id']} {p['name']} dob={dob}")
    report.append("\n## UNMATCHED (identity arrives later from richer sources)")
    for w, why in unmatched:
        report.append(f"- {w}: {why}")
    (raw_dir / "match_report.md").write_text("\n".join(report))
    print(f"matched {len(matched)}/{len(union)}; report -> {raw_dir/'match_report.md'}")
    if any("AMBIGUOUS" in why for _, why in unmatched):
        raise SystemExit("FATAL: ambiguous matches present — resolve before staging")

    conn = connect(STAGING_DB)
    try:
        with conn:
            clear_staged_batch(conn, BATCH_ID)
            src = json.loads((Path(__file__).resolve().parents[1] / "config"
                              / "sources.json").read_text())["sources"][SOURCE_ID]
            ensure_source(conn, {"source_id": SOURCE_ID, **src})
            create_batch(conn, {
                "batch_id": BATCH_ID,
                "source_id": SOURCE_ID,
                "purpose_ref": "chart-intents-2-4",
                "source_detail": "players.csv, current weekly build (snapshot in raw/);"
                                 " matched against Wikipedia 2003-08 squad union",
                "collected_at": utc_now_iso(),
                "collected_by": "data-curator",
            })
            for w, p in sorted(matched.items()):
                dob = p["date_of_birth"][:10] if p["date_of_birth"] else None
                year = dob[:4] if dob else "x"
                # strip Wikipedia-title disambiguators BEFORE slugging —
                # '(footballer)' must never leak into an immutable PK
                # (historian B003 flag; the original used a double-escaped
                # regex inside an f-string and never matched)
                base = re.sub(r"\s*\(.*?\)", "", w).strip()
                pid = f"{slugify(base)}-{year}"
                conn.execute(
                    "INSERT INTO players (player_id, full_name, birth_date, batch_id)"
                    " VALUES (?,?,?,?)", (pid, p["name"], dob, BATCH_ID))
                conn.execute(
                    "INSERT INTO player_source_ids (player_id, source_id,"
                    " id_in_source, batch_id) VALUES (?,?,?,?)",
                    (pid, SOURCE_ID, p["player_id"], BATCH_ID))
        print(f"staged {len(matched)} players + {len(matched)} source-id rows"
              f" under {BATCH_ID}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
