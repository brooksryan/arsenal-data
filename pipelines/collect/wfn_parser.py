"""Parser for WorldFootball.net club-season all-matches pages (ARS-003).

Input: a playwright accessibility-snapshot YAML of
/teams/te{ID}/{club}/vs{season}/all-matches/ (the page format the spike
verified; .excn/tmp/spikes/wfn_ars_0304.yaml is the offline fixture).

Spike ARS-002 protocol rules implemented here:
  rule 1 (phantom ET): the parser emits ALL score layers + markers raw;
         deciding which aet layer is genuine is the builder's job under
         competition_format_rules.json, and the harness hard-FAILs an aet
         layer on straight-to-pens competitions.
  rule 3 (pso letters): W/D/L letters are recorded as wfn_letter and NEVER
         drive results — but they power the orientation consistency check.
  rule 5 (ids not names): opponent identity = the /teams/te{ID}/ native id
         (club_source_ids), match-report slugs give home/away order.

Orientation: scores display as the page club's perspective OR home:away —
resolved per row from the match-report URL slug (home club first) and
cross-checked against the W/D/L letter; any disagreement is a loud problem,
never a guess.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROW_RE = re.compile(r'^(\s*)- row "(.*)" \[ref=')
CELL_RE = re.compile(r'^\s*- (cell|columnheader)(?: "(.*?)")? \[ref=')
URL_RE = re.compile(r"^\s*- /url: (\S+)")
COMP_URL_RE = re.compile(r"/competition/(co\d+)/([a-z0-9-]+)/")
TEAM_URL_RE = re.compile(r"/teams/(te\d+)/([a-z0-9-]+)/")
REPORT_URL_RE = re.compile(
    r"/match-report/(co\d+)/[a-z0-9-]+/(ma\d+)/([a-z0-9-]+)_([a-z0-9-]+)/")
DATE_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
SEASON_RE = re.compile(r"(\d{4})/(\d{4})\s*$")
YEAR_RE = re.compile(r"(\d{4})\s*$")   # one-off editions ('FA Community Shield 2003')

SCORE_RE = re.compile(
    r"^(?P<a>\d+):(?P<b>\d+)\s*"
    r"(?:\((?P<tuple>[\d:,\s]+)\))?\s*"
    r"(?P<marker>pso|aet|annull\.?|dnp|abor\.?|WO|dec\.?)?\s*$")
UNPLAYED_RE = re.compile(r"^-:-\s*(?P<marker>dnp|annull\.?|abor\.?)?\s*$")


def parse_score(raw: str) -> dict | None:
    """'0:3 (0:3)' / '3:4 (1:1, 1:1, 1:1) pso' -> layers, page orientation.
    final pair semantics: plain -> FT; 'aet' -> AET; 'pso' -> penalties.
    tuple elements (when present): [HT, FT, maybe-AET] — the third element's
    authenticity is decided downstream by format rules (phantom-ET class)."""
    u = UNPLAYED_RE.match(raw.strip())
    if u:
        # '-:- dnp' (did not play) — no score exists; builder excludes
        # with count, or flags for historian when inside a whitelisted comp
        return {"final": None, "tuple": [], "marker": u.group("marker") or "dnp",
                "raw": raw}
    m = SCORE_RE.match(raw.strip())
    if not m:
        return None
    final = (int(m.group("a")), int(m.group("b")))
    tup = [tuple(int(x) for x in part.strip().split(":"))
           for part in (m.group("tuple") or "").split(",") if ":" in part]
    marker = m.group("marker")
    if marker:
        # normalize awarded-class markers: 'WO' (walkover) and 'dec.'
        # (decision) are awarded results per ADR-0001 result_type='awarded'
        marker = {"WO": "awarded", "dec.": "awarded", "dec": "awarded"}.get(
            marker, marker)
    return {"final": final, "tuple": tup, "marker": marker, "raw": raw}


def _layers_from(score: dict) -> dict:
    """Map WFN score shapes onto root layers (page orientation; caller
    re-orients). HT is parsed but not emitted — no named purpose."""
    marker, tup, final = score["marker"], score["tuple"], score["final"]
    layers = {"ft": None, "aet": None, "pens": None}
    if marker == "pso":
        layers["pens"] = final
        if len(tup) >= 2:
            layers["ft"] = tup[1]
        if len(tup) >= 3:
            layers["aet"] = tup[2]   # candidate — format rules may kill it
    elif marker == "aet":
        layers["aet"] = final
        if len(tup) >= 2:
            layers["ft"] = tup[1]
    else:
        layers["ft"] = final
    return layers


def parse_snapshot(yaml_text: str, page_club_slug: str) -> dict:
    """-> {'competitions': [...], 'fixtures': [...], 'problems': [...]}"""
    fixtures, competitions, problems = [], [], []
    current_comp = None

    # split into row blocks: a row line + its indented children
    lines = yaml_text.splitlines()
    blocks, cur = [], None
    for ln in lines:
        m = ROW_RE.match(ln)
        if m:
            if cur:
                blocks.append(cur)
            cur = {"text": m.group(2), "indent": len(m.group(1)), "lines": []}
        elif cur is not None:
            # child lines are more indented than the row line
            if ln.strip() and (len(ln) - len(ln.lstrip())) > cur["indent"]:
                cur["lines"].append(ln)
            elif ln.strip():
                blocks.append(cur)
                cur = None
    if cur:
        blocks.append(cur)

    for blk in blocks:
        body = "\n".join(blk["lines"])
        comp_m = COMP_URL_RE.search(body)
        cells = [c.group(2) or "" for ln in blk["lines"]
                 if (c := CELL_RE.match(ln))]
        # competition header row: one columnheader + competition link
        if comp_m and not DATE_RE.match(cells[0] if cells else ""):
            # season label may sit mid-string ('England Playoffs 2012/2013
            # Championship') — try trailing first, then anywhere
            season_m = (SEASON_RE.search(blk["text"])
                        or re.search(r"(\d{4})/(\d{4})", blk["text"]))
            year_m = YEAR_RE.search(blk["text"])
            current_comp = {
                "name": blk["text"],
                "wfn_co_id": comp_m.group(1),
                "wfn_slug": comp_m.group(2),
                "season": (f"{season_m.group(1)}-{season_m.group(2)[2:]}"
                           if season_m else
                           year_m.group(1) if year_m else None)}
            competitions.append(current_comp)
            continue
        if not cells or not DATE_RE.match(cells[0]):
            continue  # column-header rows, nav rows
        if current_comp is None:
            problems.append({"error": "match row before any competition header",
                             "row": blk["text"][:160]})
            continue
        try:
            d = DATE_RE.match(cells[0])
            date = f"{d.group(3)}-{d.group(2)}-{d.group(1)}"
            round_txt = cells[1] or None
            h_a = cells[2]
            opp_m = TEAM_URL_RE.search(body)
            rep_m = REPORT_URL_RE.search(body)
            wdl = next((c for c in cells[5:6] if c in ("W", "D", "L")), None)
            score = parse_score(cells[-1]) if cells else None
            if score is None:
                raise ValueError(f"unparsed score {cells[-1]!r}")
            if h_a not in ("H", "A", "N"):
                raise ValueError(f"unexpected H/A {h_a!r}")
            if not opp_m:
                raise ValueError("no opponent team URL")

            # orientation: match-report slug puts the home club first
            if rep_m:
                home_slug, away_slug = rep_m.group(3), rep_m.group(4)
                page_is_home = home_slug == page_club_slug
            else:
                page_is_home = h_a == "H"   # fall back to the letter
                home_slug = away_slug = None

            layers = _layers_from(score)
            # page-orientation check: does the slug agree with H/A?
            if rep_m and h_a in ("H", "A") and page_is_home != (h_a == "H"):
                raise ValueError(
                    f"orientation conflict: slug says home={home_slug},"
                    f" H/A says {h_a}")
            # W/D/L consistency. Display orientation is PAGE-CLUB-first —
            # proven empirically: under a home:away assumption every away
            # win in the 2003-04 fixture file 'disagreed' unanimously
            # (19/19), under page-club-first all agree. The letter check
            # stays as the per-row guard against silent format drift.
            decisive = layers["pens"] or layers["aet"] or layers["ft"]
            if wdl and decisive:   # dnp rows carry no score to check
                expect = ("W" if decisive[0] > decisive[1]
                          else "L" if decisive[0] < decisive[1] else "D")
                if expect != wdl:
                    raise ValueError(
                        f"W/D/L disagrees: letter={wdl} computed={expect}"
                        f" (score {score['raw']!r} read page-club-first)")

            # re-orient page-club-first layers to home:away for root
            def _ha(pair):
                if pair is None:
                    return None
                return pair if page_is_home else (pair[1], pair[0])

            fixtures.append({
                "competition": current_comp,
                "date": date, "round": round_txt, "h_a": h_a,
                "page_is_home": page_is_home,
                "opponent": {"wfn_te_id": opp_m.group(1),
                             "wfn_slug": opp_m.group(2),
                             "name": cells[3] or cells[4]},
                "score_raw": score["raw"], "score_marker": score["marker"],
                "layers_home_away": {k: _ha(v) for k, v in layers.items()},
                "wfn_letter": wdl,
                "wfn_match_id": rep_m.group(2) if rep_m else None,
                "home_slug": home_slug, "away_slug": away_slug,
            })
        except Exception as exc:  # noqa: BLE001 — loud, never dropped
            problems.append({"error": str(exc), "row": blk["text"][:200],
                             "competition": current_comp["name"]})

    return {"competitions": competitions, "fixtures": fixtures,
            "problems": problems}


if __name__ == "__main__":
    fixture = (Path(__file__).resolve().parents[2]
               / ".excn/tmp/spikes/wfn_ars_0304.yaml")
    res = parse_snapshot(fixture.read_text(), "arsenal-fc")
    by_comp: dict[str, int] = {}
    for f in res["fixtures"]:
        by_comp[f["competition"]["name"]] = by_comp.get(
            f["competition"]["name"], 0) + 1
    print(f"competitions: {len(res['competitions'])}")
    for name, n in by_comp.items():
        print(f"  {n:3d}  {name}")
    print(f"fixtures: {len(res['fixtures'])}  problems: {len(res['problems'])}")
    for p in res["problems"]:
        print(f"  PROBLEM [{p.get('competition')}] {p['error']}: {p['row']}")
    # structural assertions for the 2003-04 fixture file
    pl = [f for f in res["fixtures"]
          if "Premier League" in f["competition"]["name"]]
    losses = [f for f in pl if f["wfn_letter"] == "L"]
    ok = len(pl) == 38 and not losses and not res["problems"]
    print("ASSERT 38 PL matches, 0 losses (Invincibles), 0 problems:",
          "OK" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)
