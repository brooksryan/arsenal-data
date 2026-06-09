"""B005 absent-class re-resolution — CC0-FREE identity from the wiki_target.

The corrected collection path (D-019 fix; the ARS-008 architecture). The
original resolver gated on the CC0 transfermarkt-datasets dump (~58% coverage)
and silently dropped every wiki-enumerated player absent from it (Gabriel +134
in-window events). This resolves identity straight from the source we already
hold — the Wikipedia wiki_target article — which is the UNAMBIGUOUS identity
(an article title is one person; no namesake risk) and carries the DOB. The
dump becomes optional acceleration, never a gate.

WHY NOT a TM name-search: proven namesake-unsafe — schnellsuche returns
namesakes with no inline DOB to disambiguate (the first "Gabriel Magalhaes"
match is the wrong player, 0 Arsenal events), which would reintroduce exactly
the Vieira/Edu false-positive class the standing DOB-gate rule forbids. With a
DOB from the wiki article in hand, the TM id becomes a SAFE name+DOB lookup —
done downstream, optional, never identity-critical.

Input:  data/raw/B005-ars-fees/unresolved_in_window.json (the guard's output)
Output: data/raw/B005-ars-fees/direct_resolution.json (per player: dob, dob_year,
        player_id, status) + direct_resolution_report.md. Resolves NOTHING into
        a batch; drives the supplement's identity rows.

status: wiki-dob   — DOB (full or year) parsed from the wiki_target article
        no-article — wiki_target is empty/template junk ({{flagg|...}}): a true
                     identity gap -> explicit waiver candidate (loud, not silent)
        no-dob     — article exists but no parseable birth date -> historian
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RAW_DIR, slugify
from lib.throttle import wait_turn

OUT = RAW_DIR / "B005-ars-fees"
UA = "arsenal-data-research/1.0 (collection-window snapshot; brooksryan19@gmail.com)"
# {{birth date and age|1997|12|19}} / {{birth date|df=y|1991|12|20}} /
# {{birth year and age|2003}} — year is sufficient for the player_id suffix.
# {{bda|1997|2|20}} is the widely-used alias for {{birth date and age}}
# (Vanja Milinković-Savić, a real €1.75m signing the no-dob class was hiding).
BIRTH_RE = re.compile(
    r"\{\{\s*(?:[Bb]irth ?(?:date|year)(?: and age)?|[Bb]da)\s*\|"
    r"(?:[a-z]{2}=\w+\|)*\s*(\d{4})(?:\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2}))?")
    # 'birth ?date' optional space -> also matches {{birthdate and age|...}}


def wiki_article_dob(title: str) -> tuple[str | None, int | None]:
    api = ("https://en.wikipedia.org/w/api.php?action=query&prop=revisions"
           "&rvprop=content&rvslots=main&format=json&redirects=1&titles="
           + urllib.parse.quote(title))
    req = urllib.request.Request(api, headers={"User-Agent": UA})
    wait_turn("wikipedia")   # shared cross-process Wikipedia budget
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read().decode("utf-8"))
    page = next(iter(d["query"]["pages"].values()))
    if "revisions" not in page:
        return None, None
    txt = page["revisions"][0]["slots"]["main"]["*"]
    m = BIRTH_RE.search(txt)
    if not m:
        return None, None
    yr = int(m.group(1))
    if m.group(2) and m.group(3):
        return f"{yr:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}", yr
    return None, yr   # year-only: DOB unknown, but year suffices for player_id


def is_real_article(target: str | None) -> bool:
    if not target:
        return False
    return "{{" not in target and "}}" not in target and len(target) > 1


def main() -> None:
    dropped = json.loads((OUT / "unresolved_in_window.json").read_text())
    # distinct players by wiki_target (the identity), keep earliest season year
    players: dict = {}
    for d in dropped:
        tgt = d.get("wiki_target")
        key = tgt or d["player_display"]
        p = players.setdefault(key, {"target": tgt, "display": d["player_display"],
                                     "earliest_year": 9999, "events": 0})
        p["events"] += 1
        p["earliest_year"] = min(p["earliest_year"], int(d["season"][:4]))

    res, counts = {}, {"wiki-dob": 0, "no-article": 0, "no-dob": 0}
    for key, p in sorted(players.items()):
        entry = {"wiki_target": p["target"], "display": p["display"],
                 "events": p["events"], "earliest_year": p["earliest_year"]}
        if not is_real_article(p["target"]):
            entry["status"] = "no-article"
        else:
            try:
                dob, yr = wiki_article_dob(p["target"])
            except Exception as exc:  # noqa: BLE001 — recorded, never silent
                entry["status"] = "no-dob"
                entry["error"] = str(exc)[:120]
                res[key] = entry
                counts["no-dob"] += 1
                time.sleep(0.5)
                continue
            time.sleep(0.5)   # courteous to the Wikipedia API
            if yr is None:
                entry["status"] = "no-dob"
            else:
                # age-plausibility gate (B003 namesake defense): must be >=14
                # at the earliest movement season
                if p["earliest_year"] - yr < 14:
                    entry["status"] = "no-dob"
                    entry["age_gate_fail"] = f"{p['earliest_year']}-{yr}"
                else:
                    name = re.sub(r"\s*\(.*?\)\s*", "", p["target"])  # strip disambig
                    entry.update(status="wiki-dob", dob=dob, dob_year=yr,
                                 player_id=f"{slugify(name)}-{yr}")
        counts[entry["status"]] += 1
        res[key] = entry

    (OUT / "direct_resolution.json").write_text(
        json.dumps(res, indent=1, ensure_ascii=False))
    report = ["# B005 absent-class direct (CC0-free) re-resolution", "",
              f"distinct unresolved players: {len(res)}",
              f"counts: {counts}", "",
              "## resolved via wiki_target article (wiki-dob):"]
    for k, v in sorted(res.items()):
        if v["status"] == "wiki-dob":
            report.append(f"- {v['display']} -> {v['player_id']}"
                          f" (DOB {v.get('dob') or v['dob_year']}, {v['events']} event(s))")
    report.append("\n## UNRESOLVABLE — waiver/historian candidates:")
    for k, v in sorted(res.items()):
        if v["status"] != "wiki-dob":
            report.append(f"- {v['display']} ({v['status']};"
                          f" target={v['wiki_target']!r}; {v['events']} event(s))")
    (OUT / "direct_resolution_report.md").write_text("\n".join(report))
    print(f"distinct players: {len(res)}; counts: {counts}")
    print(f"report -> {OUT / 'direct_resolution_report.md'}")


if __name__ == "__main__":
    main()
