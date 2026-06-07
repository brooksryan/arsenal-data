"""B002 — Arsenal 2006-07 cup + European results from Wikipedia.

Source: en.wikipedia.org article "2006-07 Arsenal F.C. season" (CC BY-SA),
pinned to the exact revision id fetched (stable provenance).
Named purpose: chart-intent-1.
Scope: FA Cup, League Cup, UEFA Champions League (incl. qualifier).
Premier League fixtures come from B001; friendlies are out of scope.

Two phases:
  fetch  — pull wikitext via the MediaWiki API, save raw + revision id.
  parse  — extract footballbox fixtures, write a human-readable parse report
           (each fixture next to its source snippet), stage into staging.sqlite.
The parse report exists so the curator and football-historian review extraction
against the raw source — nothing ambiguous is silently guessed; a fixture that
fails to parse cleanly is listed in the report and NOT staged (gaps stay gaps,
loudly).
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, STAGING_DB, clear_staged_batch, connect,
                        create_batch, ensure_entity, ensure_source, load_club_map,
                        match_id, resolve_club, utc_now_iso)

BATCH_ID = "B002-ars-200607-cups-europe"
SOURCE_ID = "wikipedia"
ARTICLE = "2006–07 Arsenal F.C. season"
SEASON = "2006-07"
API = "https://en.wikipedia.org/w/api.php"

SOURCE_ROW = {
    "source_id": SOURCE_ID,
    "name": "English Wikipedia",
    "url": "https://en.wikipedia.org/",
    "license": "CC-BY-SA-4.0",
    "access_method": "api",
}

# Section name (lowercased substring) -> competition_id. Anything else is skipped.
SECTION_COMPETITIONS = [
    ("fa cup", "eng-fa-cup"),
    ("league cup", "eng-league-cup"),
    ("champions league", "uefa-champions-league"),
]

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november", "december"])}


def fetch() -> dict:
    raw_dir = RAW_DIR / BATCH_ID
    raw_dir.mkdir(parents=True, exist_ok=True)
    wikitext_path = raw_dir / "article.wikitext"
    meta_path = raw_dir / "fetch_meta.json"
    if wikitext_path.exists() and meta_path.exists():
        print(f"raw snapshot already present: {wikitext_path}")
        return json.loads(meta_path.read_text())

    params = urllib.parse.urlencode({
        "action": "query", "titles": ARTICLE, "prop": "revisions",
        "rvprop": "content|ids|timestamp", "rvslots": "main",
        "format": "json", "formatversion": "2",
    })
    req = urllib.request.Request(f"{API}?{params}", headers={
        "User-Agent": "arsenal-data-pipeline (personal research; brooksryan19@gmail.com)"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    page = payload["query"]["pages"][0]
    rev = page["revisions"][0]
    wikitext = rev["slots"]["main"]["content"]
    meta = {"title": page["title"], "revid": rev["revid"], "rev_timestamp": rev["timestamp"]}
    wikitext_path.write_text(wikitext)
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"fetched revid {meta['revid']} -> {wikitext_path}")
    return meta


# ---------- wikitext helpers ----------

def split_templates(wikitext: str, name_re: str) -> list[tuple[int, str]]:
    """Return (offset, template_text) for each top-level template whose name
    matches name_re, using brace counting (templates nest)."""
    out = []
    for m in re.finditer(r"\{\{\s*(" + name_re + r")", wikitext, re.IGNORECASE):
        start = m.start()
        depth = 0
        i = start
        while i < len(wikitext) - 1:
            two = wikitext[i:i + 2]
            if two == "{{":
                depth += 1
                i += 2
            elif two == "}}":
                depth -= 1
                i += 2
                if depth == 0:
                    out.append((start, wikitext[start:i]))
                    break
            else:
                i += 1
    return out


def template_params(tpl: str) -> dict:
    """Split a template body into named params at depth 1 (ignores nested
    templates/links when splitting on '|')."""
    body = tpl.strip()
    assert body.startswith("{{") and body.endswith("}}")
    body = body[2:-2]
    parts, depth_t, depth_l, cur = [], 0, 0, []
    for i, ch in enumerate(body):
        pair = body[i:i + 2]
        if pair == "{{":
            depth_t += 1
        elif pair == "}}":
            depth_t -= 1
        elif pair == "[[":
            depth_l += 1
        elif pair == "]]":
            depth_l -= 1
        if ch == "|" and depth_t == 0 and depth_l == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    params = {}
    for p in parts[1:]:
        if "=" in p:
            k, _, v = p.partition("=")
            params[k.strip().lower()] = v.strip()
    return params


def strip_wiki(text: str) -> str:
    """Plain text from a wikitext fragment: resolve [[target|display]] -> display,
    drop refs/templates/quotes."""
    text = re.sub(r"<ref[^>]*/>", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.DOTALL)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    return text.replace("'''", "").replace("''", "").strip()


def link_target(text: str) -> str | None:
    m = re.search(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", text)
    return m.group(1).strip() if m else None


def parse_date(raw: str) -> str | None:
    raw = strip_wiki(raw)
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", raw)
    if m:
        day, mon, year = int(m.group(1)), MONTHS.get(m.group(2).lower()), int(m.group(3))
        if mon:
            return f"{year:04d}-{mon:02d}-{day:02d}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    return m.group(0) if m else None


def parse_score(raw: str) -> dict | None:
    """Score fragment -> layers. '1-1' / '2-1 (a.e.t.)' (dash variants)."""
    txt = strip_wiki(raw)
    aet = bool(re.search(r"a\.?e\.?t", txt, re.IGNORECASE))
    m = re.search(r"(\d+)\s*[–—-]\s*(\d+)", txt)
    if not m:
        return None
    h, a = int(m.group(1)), int(m.group(2))
    if aet:
        return {"ft": (None, None), "aet": (h, a)}
    return {"ft": (h, a), "aet": (None, None)}


def resolve_club_loose(club_map: dict, raw_team: str) -> str:
    """Try display text, link target, and ' F.C.'-stripped variants."""
    candidates = []
    display = strip_wiki(raw_team)
    target = link_target(raw_team)
    for c in (display, target):
        if c:
            candidates.append(c)
            candidates.append(re.sub(r"\s+[AF]\.?F?\.?C\.?$", "", c).strip())
            candidates.append(re.sub(r"^(A\.?F\.?C\.?|F\.?C\.?)\s+", "", c).strip())
    for c in candidates:
        try:
            return resolve_club(club_map, SOURCE_ID, c)
        except KeyError:
            continue
    raise KeyError(f"Unmapped club {candidates!r} — add alias to club_map.json")


def section_of(wikitext: str, offset: int) -> str:
    """Nearest preceding section heading."""
    headings = [(m.start(), m.group(1).strip())
                for m in re.finditer(r"^=+\s*(.*?)\s*=+\s*$", wikitext[:offset], re.MULTILINE)]
    return headings[-1][1] if headings else ""


def heading_chain(wikitext: str, offset: int) -> list[str]:
    """All section headings (h2..hN) on the path to this offset."""
    chain = {}
    for m in re.finditer(r"^(=+)\s*(.*?)\s*\1\s*$", wikitext[:offset], re.MULTILINE):
        level = len(m.group(1))
        chain[level] = m.group(2).strip()
        for deeper in [k for k in chain if k > level]:
            del chain[deeper]
    return [chain[k] for k in sorted(chain)]


def parse(meta: dict) -> None:
    raw_dir = RAW_DIR / BATCH_ID
    wikitext = (raw_dir / "article.wikitext").read_text()
    club_map = load_club_map()

    fixtures, problems = [], []
    for offset, tpl in split_templates(wikitext, r"football\s?box(?:\s+collapsible)?"):
        chain = heading_chain(wikitext, offset)
        chain_l = " / ".join(chain).lower()
        comp_id = next((cid for key, cid in SECTION_COMPETITIONS if key in chain_l), None)
        if comp_id is None:
            continue  # Premier League (B001's), friendlies, statistics sections

        params = template_params(tpl)
        snippet = " | ".join(f"{k}={v[:60]}" for k, v in params.items()
                             if k in ("date", "round", "team1", "team2", "score",
                                      "penalties", "penaltyscore", "aet"))
        try:
            date = parse_date(params.get("date", ""))
            score = parse_score(params.get("score", ""))
            home = resolve_club_loose(club_map, params.get("team1", ""))
            away = resolve_club_loose(club_map, params.get("team2", ""))
            if not date or not score:
                raise ValueError(f"unparsed date/score (date={params.get('date')!r},"
                                 f" score={params.get('score')!r})")
            round_txt = strip_wiki(params.get("round", "")) or (chain[-1] if len(chain) > 1 else None)
            if params.get("aet", "").strip().lower() in ("y", "yes", "true") and score["aet"][0] is None:
                score = {"ft": (None, None), "aet": score["ft"]}

            pens = None
            pen_raw = params.get("penalties") or params.get("penaltyscore") or ""
            pm = re.search(r"(\d+)\s*[–—-]\s*(\d+)", strip_wiki(pen_raw))
            if pm:
                pens = (int(pm.group(1)), int(pm.group(2)))

            is_replay = bool(round_txt and re.search(r"replay", round_txt, re.IGNORECASE))
            fixtures.append({
                "competition_id": comp_id, "date": date, "round": round_txt,
                "home": home, "away": away,
                "ft": score["ft"], "aet": score["aet"], "pens": pens,
                "replay_no": 1 if is_replay else 0,
                "result_type": "replay" if is_replay else "played",
                "snippet": snippet,
            })
        except Exception as exc:  # noqa: BLE001 — reported, never silently dropped
            problems.append({"section": " / ".join(chain), "error": str(exc), "snippet": snippet})

    # legs: same comp + round + pairing appearing twice gets leg numbers only if
    # the SOURCE labels legs; we look for 'first leg'/'second leg' in round text.
    for f in fixtures:
        leg = None
        if f["round"]:
            if re.search(r"first leg|1st leg", f["round"], re.IGNORECASE):
                leg = 1
            elif re.search(r"second leg|2nd leg", f["round"], re.IGNORECASE):
                leg = 2
        f["leg"] = leg

    report = [f"# B002 parse report — revid {meta['revid']}", ""]
    report.append(f"parsed fixtures: {len(fixtures)}   problems: {len(problems)}")
    report.append("")
    for f in fixtures:
        report.append(f"- {f['date']} [{f['competition_id']}] round={f['round']!r} "
                      f"{f['home']} vs {f['away']} ft={f['ft']} aet={f['aet']} "
                      f"pens={f['pens']} leg={f['leg']} replay_no={f['replay_no']}")
        report.append(f"    src: {f['snippet']}")
    if problems:
        report.append("\n## PROBLEMS (not staged)")
        for p in problems:
            report.append(f"- [{p['section']}] {p['error']}\n    src: {p['snippet']}")
    (raw_dir / "parse_report.md").write_text("\n".join(report))
    print(f"parse report -> {raw_dir / 'parse_report.md'}")
    if problems:
        print(f"WARNING: {len(problems)} unparsed fixtures — review report before staging")

    # ---------- stage ----------
    conn = connect(STAGING_DB)
    try:
        with conn:
            clear_staged_batch(conn, BATCH_ID)
            ensure_source(conn, SOURCE_ROW)
            create_batch(conn, {
                "batch_id": BATCH_ID,
                "source_id": SOURCE_ID,
                "purpose_ref": "chart-intent-1",
                "source_detail": f"{ARTICLE} (revid {meta['revid']})",
                "collected_at": utc_now_iso(),
                "collected_by": "data-curator",
            })
            for comp_id in {f["competition_id"] for f in fixtures}:
                comp = club_map["competitions"][comp_id]
                ensure_entity(conn, "competitions", "competition_id",
                              {"competition_id": comp_id, **comp, "batch_id": BATCH_ID})
            for f in fixtures:
                for cid in (f["home"], f["away"]):
                    cinfo = club_map["clubs"][cid]
                    ensure_entity(conn, "clubs", "club_id",
                                  {"club_id": cid, "canonical_name": cinfo["canonical_name"],
                                   "country": cinfo["country"], "batch_id": BATCH_ID})
                shootout_winner = None
                if f["pens"]:
                    if f["pens"][0] == f["pens"][1]:
                        raise SystemExit(f"FATAL: tied shootout parsed for {f}")
                    shootout_winner = f["home"] if f["pens"][0] > f["pens"][1] else f["away"]
                conn.execute(
                    "INSERT INTO matches (match_id, competition_id, season, round, leg,"
                    " replay_no, match_date, home_club_id, away_club_id, ft_home, ft_away,"
                    " aet_home, aet_away, pens_home, pens_away, shootout_winner_club_id,"
                    " result_type, notes, batch_id)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                    (match_id(f["competition_id"], SEASON, f["home"], f["away"],
                              f["leg"], f["replay_no"]),
                     f["competition_id"], SEASON, f["round"], f["leg"], f["replay_no"],
                     f["date"], f["home"], f["away"],
                     f["ft"][0], f["ft"][1], f["aet"][0], f["aet"][1],
                     f["pens"][0] if f["pens"] else None,
                     f["pens"][1] if f["pens"] else None,
                     shootout_winner, f["result_type"], BATCH_ID))
        print(f"staged {len(fixtures)} matches under {BATCH_ID}")
    finally:
        conn.close()


if __name__ == "__main__":
    meta = fetch()
    if "--fetch-only" not in sys.argv:
        parse(meta)
