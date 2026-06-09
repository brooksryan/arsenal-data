"""WI-010 — Arsenal 2006-07 match_squads collection from Transfermarkt match sheets.

Committed source (spike-ars-007): Transfermarkt match sheets
(transfermarkt.co.uk/spiel/aufstellung/spielbericht/{id}) — starters + named
bench, AS-SOURCED. One row per (match, club, player), role=starter|bench, EXACTLY
11 starters, variable bench (never padded — gaps stay gaps, loud-over-silent).

Step 1: harvest the 59 Arsenal 2006-07 fixture match-sheet IDs from the season
        fixtures page; map each to its committed root match by date+opponent.
Step 2: fetch each match sheet (throttled), extract Arsenal's XI + bench by TM
        player id; resolve to root player_id via player_source_ids (TM crosswalk),
        else mint from the TM profile (name + dob). Opponent side NOT collected
        this batch (Arsenal-only tracer; chart intents 2-3 are Arsenal XI cost).
Stage into staging.sqlite under batch_id=B021-ars-200607-squads; loud on any
unresolved player or a non-11 starter count.
"""
import json
import re
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, ROOT_DB, STAGING_DB, clear_staged_batch,
                        connect, create_batch, ensure_entity, ensure_source,
                        slugify, utc_now_iso)
from lib.throttle import wait_turn

BATCH_ID = "B021-ars-200607-squads"
ARSENAL = "arsenal"
TM_ARSENAL_ID = 11
SEASON = "2006-07"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
OUT = RAW_DIR / BATCH_ID

NAME2ROOT = {
    'dinamo zagreb': 'dinamo-zagreb', 'gnk dinamo zagreb': 'dinamo-zagreb',
    'aston villa': 'aston-villa', 'man city': 'manchester-city',
    'manchester city': 'manchester-city', 'middlesbrough': 'middlesbrough',
    'hamburger sv': 'hamburger-sv', 'hamburg': 'hamburger-sv',
    'man utd': 'manchester-united', 'manchester united': 'manchester-united',
    'sheff utd': 'sheffield-united', 'sheffield united': 'sheffield-united',
    'fc porto': 'porto', 'porto': 'porto', 'charlton': 'charlton-athletic',
    'charlton athletic': 'charlton-athletic', 'watford': 'watford',
    'cska moscow': 'cska-moscow', 'cska moskva': 'cska-moscow', 'reading': 'reading',
    'west brom': 'west-bromwich-albion', 'west bromwich albion': 'west-bromwich-albion',
    'everton': 'everton', 'west ham': 'west-ham-united',
    'west ham united': 'west-ham-united', 'liverpool': 'liverpool',
    'newcastle': 'newcastle-united', 'newcastle united': 'newcastle-united',
    'bolton': 'bolton-wanderers', 'bolton wanderers': 'bolton-wanderers',
    'fulham': 'fulham', 'tottenham': 'tottenham-hotspur',
    'tottenham hotspur': 'tottenham-hotspur', 'spurs': 'tottenham-hotspur',
    'chelsea': 'chelsea', 'wigan': 'wigan-athletic', 'wigan athletic': 'wigan-athletic',
    'portsmouth': 'portsmouth', 'blackburn': 'blackburn-rovers',
    'blackburn rovers': 'blackburn-rovers', 'psv': 'psv-eindhoven',
    'psv eindhoven': 'psv-eindhoven',
}


def fetch(url):
    wait_turn("transfermarkt")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "ignore")


def opp_of(names):
    for n in names:
        nl = n.lower().strip()
        if "arsenal" in nl or "wenger" in nl:
            continue
        if nl in NAME2ROOT:
            return NAME2ROOT[nl]
    return None


def harvest_fixtures():
    """-> {tm_match_id: root_match_id} for all 59 Arsenal 2006-07 fixtures."""
    url = (f"https://www.transfermarkt.co.uk/fc-arsenal/spielplandatum/verein/"
           f"{TM_ARSENAL_ID}/plus/1?saison_id=2006")
    html = fetch(url)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)
    fixtures = []
    for row in rows:
        sid = re.search(r"/spielbericht/index/spielbericht/(\d+)", row)
        dm = re.search(r"(\d{2})/(\d{2})/(\d{2,4})", row)
        if not sid or not dm:
            continue
        dd, mm, yy = dm.groups()
        yy = "20" + yy if len(yy) == 2 else yy
        names = (re.findall(r">([A-Z][\w .&'-]+?)</a>", row)
                 + re.findall(r'alt="([^"]+)"', row)
                 + re.findall(r'title="([^"]+)"', row))
        fixtures.append((sid.group(1), f"{yy}-{mm}-{dd}", opp_of(names)))

    root = connect(ROOT_DB)
    by_key = {}
    for r in root.execute(
            "SELECT match_id, match_date, home_club_id, away_club_id FROM matches"
            " WHERE season=? AND (home_club_id=? OR away_club_id=?)",
            (SEASON, ARSENAL, ARSENAL)):
        opp = r["away_club_id"] if r["home_club_id"] == ARSENAL else r["home_club_id"]
        by_key.setdefault((r["match_date"], opp), []).append(r["match_id"])

    mapping, unresolved = {}, []
    for sid, d, opp in fixtures:
        cands = by_key.get((d, opp), [])
        if len(cands) == 1:
            mapping[sid] = cands[0]
            continue
        # date off-by-one (TM kickoff vs root official date)
        hit = None
        if opp:
            for delta in (1, -1, 2, -2):
                try:
                    nd = (date.fromisoformat(d) + timedelta(days=delta)).isoformat()
                except ValueError:
                    continue
                c2 = by_key.get((nd, opp), [])
                if len(c2) == 1:
                    hit = c2[0]
                    break
        if hit:
            mapping[sid] = hit
        else:
            unresolved.append((sid, d, opp, cands))
    return mapping, unresolved, root


# Arsenal's XI + bench from a TM match sheet. Structure: a 'Starting Line-up'
# <h2> then the HOME team's player table, then a second 'Starting Line-up' <h2>
# + AWAY team's table; same for 'Substitutes'. Each player link is
# /{name-slug}/profil/spieler/{tm_id} (the name is the URL slug; the link text is
# the portrait img). So we split on the section <h2>s and take Arsenal's half
# (home = the 1st occurrence of each section, away = the 2nd).
_PLAYER_RE = re.compile(r"/([a-z0-9-]+)/profil/spieler/(\d+)")


_HDR_VEREIN_RE = re.compile(r"/verein/(\d+)/saison_id")


def parse_lineup(html, arsenal_is_home):
    """Extract Arsenal's XI + bench. Arsenal's block is identified by the team
    HEADER that precedes each 'Starting Line-up'/'Substitutes' section carrying
    /verein/11/ — NOT by home/away position. (Neutral-venue finals, e.g. the
    2006-07 League Cup final at the Millennium Stadium, order the boxes
    opposite to root's nominal home/away — D-008 class — so a position-based
    pick leaks the opponent's XI. The verein-11 header is venue-independent.)
    arsenal_is_home is retained only as a fallback when no header carries 11."""
    out = {"starters": [], "bench": []}
    for header, key in ((r"Starting Line-?up", "starters"),
                        (r"Substitutes", "bench")):
        # split into (preceding-text, block) pairs at each section header
        positions = [m.end() for m in re.finditer(header + r"\s*</h2>", html, re.I)]
        if not positions:
            continue
        blocks = []
        for i, start in enumerate(positions):
            end = positions[i + 1] if i + 1 < len(positions) else len(html)
            block = re.split(r"Starting Line-?up|Substitutes|Manager",
                             html[start:end], flags=re.I)[0]
            if "/profil/spieler/" not in block:
                continue
            # the team header is the LAST /verein/{id}/ before this section start
            pre = html[max(0, start - 600):start]
            vereine = _HDR_VEREIN_RE.findall(pre)
            team = vereine[-1] if vereine else None
            blocks.append((team, block))
        if not blocks:
            continue
        # pick Arsenal's block by verein 11; fall back to home/away position
        ars = [b for t, b in blocks if t == str(TM_ARSENAL_ID)]
        if ars:
            chosen = ars[0]
        else:
            idx = 0 if arsenal_is_home else (len(blocks) - 1)
            chosen = blocks[idx][1]
        seen = set()
        for slug, tm_id in _PLAYER_RE.findall(chosen):
            if tm_id in seen:
                continue
            seen.add(tm_id)
            out[key].append((tm_id, slug.replace("-", " ")))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mapping, unresolved, root = harvest_fixtures()
    print(f"fixtures mapped: {len(mapping)}/59  unresolved: {len(unresolved)}")
    if unresolved:
        for u in unresolved:
            print(f"  UNRESOLVED FIXTURE: TM {u[0]} {u[1]} opp={u[2]} root={u[3]}")
        raise SystemExit("FATAL: unresolved fixtures — resolve before staging")
    (OUT / "fixture_mapping.json").write_text(json.dumps(mapping, indent=1))

    # TM player-id crosswalk from root
    tm_xwalk = {}
    for r in root.execute(
            "SELECT player_id, id_in_source FROM player_source_ids"
            " WHERE source_id LIKE '%transfermarkt%'"):
        tm_xwalk[str(r["id_in_source"])] = r["player_id"]

    arsenal_home = {}
    for r in root.execute(
            "SELECT match_id, home_club_id FROM matches WHERE season=?"
            " AND (home_club_id=? OR away_club_id=?)", (SEASON, ARSENAL, ARSENAL)):
        arsenal_home[r["match_id"]] = (r["home_club_id"] == ARSENAL)

    squads, problems, unresolved_players = [], [], set()
    cache = OUT / "sheets"
    cache.mkdir(exist_ok=True)
    for tm_id, match_id in sorted(mapping.items()):
        cf = cache / f"{tm_id}.html"
        if cf.exists():
            html = cf.read_text()
        else:
            html = fetch(f"https://www.transfermarkt.co.uk/spiel/aufstellung/"
                         f"spielbericht/{tm_id}")
            cf.write_text(html)
        lu = parse_lineup(html, arsenal_home[match_id])
        n_start = len(lu["starters"])
        if n_start != 11:
            problems.append(f"{match_id} (TM {tm_id}): {n_start} starters parsed,"
                            " expected 11 — LOUD (not staged)")
            continue
        for role, players in (("starter", lu["starters"]), ("bench", lu["bench"])):
            for tm_pid, name in players:
                pid = tm_xwalk.get(str(tm_pid))
                if pid is None:
                    # mint a deterministic id from name; flag for resolution
                    pid = slugify(name) + f"-tm{tm_pid}"
                    unresolved_players.add((tm_pid, name, pid))
                squads.append({
                    "squad_id": f"{match_id}~{ARSENAL}~{pid}",
                    "match_id": match_id, "club_id": ARSENAL, "player_id": pid,
                    "role": role, "shirt_number": None, "position": None,
                    "batch_id": BATCH_ID, "_tm_pid": tm_pid, "_name": name})

    (OUT / "unresolved_players.json").write_text(json.dumps(
        sorted(unresolved_players), indent=1, ensure_ascii=False))
    (OUT / "problems.json").write_text(json.dumps(problems, indent=1))
    print(f"parsed squad rows: {len(squads)}  problems: {len(problems)}"
          f"  unresolved players: {len(unresolved_players)}")
    if problems:
        for p in problems:
            print("  PROBLEM:", p)
    (OUT / "squads_raw.json").write_text(json.dumps(squads, indent=1, ensure_ascii=False))
    print(f"raw squads -> {OUT / 'squads_raw.json'}  (resolve players, then stage)")


if __name__ == "__main__":
    main()
