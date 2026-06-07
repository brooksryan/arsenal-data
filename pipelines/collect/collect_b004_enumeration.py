"""B004 — Arsenal window-transfer ENUMERATION from Wikipedia season articles.

Fetches all 23 '<season> Arsenal F.C. season' articles (2003-04 .. 2025-26)
via the MediaWiki API, revision-pinned, and parses their transfer tables
(pipelines/collect/wiki_transfers.py — proven offline on 5 seasons).

This batch produces a RAW-LAYER ENUMERATION ARTIFACT, not root rows:
data/raw/B004-ars-enumeration-wiki/
    <season>.wikitext + fetch_meta.json   (revision-pinned snapshots)
    enumeration.json                      (all parsed movements)
    parse_report.md                       (per-season counts + problems)

Why no staging here: transfers rows need player_id PKs, and PKs are
write-once (B003 lesson) — wikitable-era rows carry no birth dates, so
constructing player_ids now would mint defective keys. Identity resolves in
B005 (ceapi fetch keyed by the spine + name matching with DOBs from TM),
where events are staged with the wiki outlet layer attached via
fee_source_id/fee_source_detail per-field provenance. Root sees nothing
until then; gates run on the staged batch.

Pace: 23 API requests at ~1.5 s spacing — well inside polite use.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.wiki_transfers import parse_season_transfers
from lib.common import RAW_DIR

BATCH_ID = "B004-ars-enumeration-wiki"   # raw-layer id; reused by B005 provenance
API = "https://en.wikipedia.org/w/api.php"
SEASONS = [f"{y}–{str(y + 1)[2:].zfill(2)}" for y in range(2003, 2026)]
UA = "arsenal-data-pipeline (personal research; brooksryan19@gmail.com)"


def fetch_article(title: str) -> tuple[str, dict]:
    params = urllib.parse.urlencode({
        "action": "query", "titles": title, "prop": "revisions",
        "rvprop": "content|ids|timestamp", "rvslots": "main",
        "format": "json", "formatversion": "2", "redirects": "1",
    })
    req = urllib.request.Request(f"{API}?{params}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    page = payload["query"]["pages"][0]
    if page.get("missing"):
        raise FileNotFoundError(title)
    rev = page["revisions"][0]
    return rev["slots"]["main"]["content"], {
        "title": page["title"], "revid": rev["revid"],
        "rev_timestamp": rev["timestamp"]}


def main() -> None:
    raw_dir = RAW_DIR / BATCH_ID
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta_path = raw_dir / "fetch_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    enumeration, report = {}, ["# B004 enumeration report", ""]
    total_in = total_out = total_prob = 0
    for season in SEASONS:
        key = season.replace("–", "-")
        wt_path = raw_dir / f"{key}.wikitext"
        if wt_path.exists() and key in meta:
            wikitext = wt_path.read_text()
        else:
            title = f"{season} Arsenal F.C. season"
            wikitext, m = fetch_article(title)
            wt_path.write_text(wikitext)
            meta[key] = m
            meta_path.write_text(json.dumps(meta, indent=2))
            print(f"fetched {title} (revid {m['revid']})")
            time.sleep(1.5)

        res = parse_season_transfers(wikitext)
        enumeration[key] = {"revid": meta[key]["revid"], **res}
        n_in, n_out, n_p = len(res["in"]), len(res["out"]), len(res["problems"])
        total_in += n_in; total_out += n_out; total_prob += n_p
        undated = sum(1 for r in res["in"] + res["out"] if not r["transfer_date"])
        report.append(f"- {key} (revid {meta[key]['revid']}): in={n_in}"
                      f" out={n_out} problems={n_p} undated={undated}")
        for p in res["problems"]:
            report.append(f"    PROBLEM [{p['direction']}] {p['error']}:"
                          f" {p['snippet'][:160]}")

    report.append(f"\nTOTAL in={total_in} out={total_out} problems={total_prob}")
    (raw_dir / "enumeration.json").write_text(json.dumps(enumeration, indent=1))
    (raw_dir / "parse_report.md").write_text("\n".join(report))
    print(f"enumeration: in={total_in} out={total_out} problems={total_prob}")
    print(f"artifacts -> {raw_dir}")
    raise SystemExit(1 if total_prob else 0)


if __name__ == "__main__":
    main()
