"""ARS-008 ph1 — window-transfer ENUMERATION from Wikipedia season articles,
generalized to any cohort club (the B004 Arsenal enumerator, parameterized).

Usage:
    python collect_club_transfers.py <batch_id>     # e.g. B013-manutd-transfer-events

Resolves <batch_id> -> club_id via pipelines/config/cohort_clubs.json, builds
each '<season> <wiki_infix> season' title, fetches revision-pinned wikitext
(cached; resumable), and parses transfer tables with the proven club-agnostic
parser (pipelines/collect/wiki_transfers.parse_season_transfers).

Produces a RAW-LAYER ENUMERATION ARTIFACT, not root rows (same posture as B004):
data/raw/<batch_id>/
    <season>.wikitext + fetch_meta.json   (revision-pinned snapshots)
    enumeration.json                      (all parsed movements, per season)
    parse_report.md                       (per-season counts + every problem)

This artifact is the COMPLETENESS ANCHOR: its in/out counts are the per-club
expected tally the reconciliation step (reconcile_club_transfers.py) and the
football-historian completeness gate check the staged batch against. Every
template/row the parser cannot fully read lands in `problems` and forces a
non-zero exit — never silently dropped (Loud-over-silent; the B005 lesson).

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
from lib.common import CONFIG_DIR, RAW_DIR
from lib.throttle import wait_turn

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
    wait_turn("wikipedia")   # shared cross-process Wikipedia budget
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
    if len(sys.argv) < 2:
        raise SystemExit("usage: collect_club_transfers.py <batch_id>")
    batch_id = sys.argv[1]
    cfg = json.loads((CONFIG_DIR / "cohort_clubs.json").read_text())
    club_id = cfg["phase_batches"].get(batch_id)
    if club_id is None:
        raise SystemExit(f"FATAL: {batch_id} not in cohort_clubs.json phase_batches")
    club = cfg["clubs"][club_id]
    infix = club["wiki_infix"]

    raw_dir = RAW_DIR / batch_id
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta_path = raw_dir / "fetch_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    enumeration, report = {}, [f"# {batch_id} enumeration report — {club_id}",
                              f"wiki_infix: {infix!r}", ""]
    total_in = total_out = total_prob = 0
    missing_pages = []
    for season in SEASONS:
        key = season.replace("–", "-")
        wt_path = raw_dir / f"{key}.wikitext"
        if wt_path.exists() and key in meta:
            wikitext = wt_path.read_text()
        else:
            title = f"{season} {infix} season"
            try:
                wikitext, m = fetch_article(title)
            except FileNotFoundError:
                # A genuinely missing season article is a LOUD coverage gap,
                # not a silent zero — recorded and surfaced for review.
                missing_pages.append((key, title))
                report.append(f"- {key}: MISSING PAGE ({title!r}) — coverage gap")
                continue
            wt_path.write_text(wikitext)
            meta[key] = m
            meta_path.write_text(json.dumps(meta, indent=2))
            print(f"fetched {title} (revid {m['revid']})")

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

    report.append(f"\nTOTAL in={total_in} out={total_out} problems={total_prob}"
                  f" missing_pages={len(missing_pages)}")
    (raw_dir / "enumeration.json").write_text(json.dumps(enumeration, indent=1,
                                                         ensure_ascii=False))
    (raw_dir / "parse_report.md").write_text("\n".join(report))
    print(f"enumeration: in={total_in} out={total_out} problems={total_prob}"
          f" missing_pages={len(missing_pages)}")
    print(f"artifacts -> {raw_dir}")
    # Loud exit: any unparsed template/row OR missing season article blocks the
    # stage until reviewed. Completeness is gated, not assumed.
    raise SystemExit(1 if (total_prob or missing_pages) else 0)


if __name__ == "__main__":
    main()
