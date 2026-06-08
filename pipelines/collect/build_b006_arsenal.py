"""B006 — stage Arsenal all-competitive results 2003-26 from WFN snapshots.

Source: worldfootball-net (committed, ADR-0004 conditions). Named purpose:
chart-intent-1 (+ coverage-window-full-parity for the 2003-06 span, R14).

Builder rules (derived from the parse-all review, all surfaced to gates):
- competition whitelist by WFN co-id; friendlies (co4135) excluded with count
- aggregate by the competition's OWN season label across pages (WFN files
  the COVID-completed 2019-20 remainder on the vs2020-2021 page)
- dnp/unplayed rows excluded with count
- co562 (UCL qualifying) maps to uefa-champions-league with as-sourced
  stage='Qualifying' (from WFN's own competition split)
- phantom-aet kill: straight_to_pens competitions get their pso tuple's
  third element dropped, noted per row
- repeated pairings inside one (comp, season, round): replays competitions
  -> later fixture(s) are replays (result_type='replay', replay_no=n);
  two-legged rounds -> legs numbered by date order. Both are definitional
  derivations from competition law + as-sourced dates, not inference.
- CROSS-CHECK vs root: fixtures matching a committed root row on
  (match_date, home, away) are NOT staged; layers compared, disagreements
  recorded in dispute_report.md for football-historian.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.wfn_parser import parse_snapshot
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, match_id, utc_now_iso)

BATCH_ID = "B006-wfn-arsenal-results"
SOURCE_ID = "worldfootball-net"
SNAP_DIR = RAW_DIR / "B006-wfn-arsenal-seasons"
ARSENAL = "arsenal"

COMP_MAP = {
    "co91": ("eng-premier-league", None),
    "co41": ("eng-fa-cup", None),
    "co61": ("eng-league-cup", None),
    "co19": ("uefa-champions-league", None),
    "co562": ("uefa-champions-league", "Qualifying"),
    "co39": ("eng-community-shield", None),
    "co132": ("uefa-europa-league", None),
}
EXCLUDED_COS = {"co4135"}  # friendlies — out of scope (CONTEXT.md)
NEW_COMPETITIONS = {
    "eng-community-shield": {"name": "FA Community Shield", "country": "ENG",
                             "comp_type": "super-cup", "tier": None},
    "uefa-europa-league": {"name": "UEFA Europa League", "country": None,
                           "comp_type": "european", "tier": None},
}


def season_label(comp: dict) -> str:
    s = comp["season"]            # '2019-20' style already, or '2003' one-off
    return s


def main() -> None:
    rules = json.loads((CONFIG_DIR / "competition_format_rules.json")
                       .read_text())["competitions"]
    wfn_clubs = json.loads((CONFIG_DIR / "wfn_club_map.json")
                           .read_text())["clubs"]
    club_map = json.loads((CONFIG_DIR / "club_map.json").read_text())

    # ---- gather fixtures across all pages, keyed by competition-season ----
    fixtures, excluded_friendlies, excluded_dnp = [], 0, 0
    parse_problems = []
    for f in sorted(SNAP_DIR.glob("vs*.yaml")):
        res = parse_snapshot(f.read_text(), "arsenal-fc")
        for p in res["problems"]:
            if "dnp" in p.get("row", ""):
                excluded_dnp += 1
            else:
                parse_problems.append(p)
        for x in res["fixtures"]:
            co = x["competition"]["wfn_co_id"]
            if co in EXCLUDED_COS:
                excluded_friendlies += 1
                continue
            if co not in COMP_MAP:
                raise SystemExit(f"FATAL: unmapped competition {co}"
                                 f" ({x['competition']['name']})")
            fixtures.append(x)
    if parse_problems:
        raise SystemExit(f"FATAL: unresolved parse problems: {parse_problems}")

    # ---- dedupe: identical fixture may appear on two adjacent pages ----
    seen_wfn = {}
    deduped = []
    for x in fixtures:
        key = x["wfn_match_id"] or (x["date"], x["opponent"]["wfn_te_id"])
        if key in seen_wfn:
            continue
        seen_wfn[key] = True
        deduped.append(x)
    cross_page_dupes = len(fixtures) - len(deduped)
    fixtures = deduped

    # ---- root cross-check (B001/B002 overlap) ----
    root = connect(ROOT_DB)
    root_rows = {(r["match_date"], r["home_club_id"], r["away_club_id"]): r
                 for r in root.execute("SELECT * FROM matches")}

    # ---- build match candidates ----
    staged, skipped_crosscheck, disputes = [], 0, []
    for x in fixtures:
        comp_id, forced_stage = COMP_MAP[x["competition"]["wfn_co_id"]]
        season = season_label(x["competition"])
        te = x["opponent"]["wfn_te_id"]
        opp = wfn_clubs[te]
        opp_id = opp["club_id"]
        home, away = ((ARSENAL, opp_id) if x["page_is_home"]
                      else (opp_id, ARSENAL))
        layers = dict(x["layers_home_away"])
        notes = [f"wfn:{x['wfn_match_id']}"] if x["wfn_match_id"] else []

        crule = rules.get(comp_id, {})
        if crule.get("straight_to_pens") and layers.get("aet"):
            layers["aet"] = None
            notes.append("phantom-aet dropped per format rule (wfn tuple)")

        rk = (x["date"], home, away)
        rk_swapped = (x["date"], away, home)
        if rk not in root_rows and rk_swapped in root_rows:
            # same fixture, opposite nominal-home designation (neutral-venue
            # final class — historian's B002 advisory): compare reversed,
            # record the designation dispute, never silently re-stage
            r = root_rows[rk_swapped]
            ours_decisive = (layers["pens"] or layers["aet"] or layers["ft"])
            theirs_decisive = next(
                (v for v in (
                    (r["pens_home"], r["pens_away"]) if r["pens_home"] is not None else None,
                    (r["aet_home"], r["aet_away"]) if r["aet_home"] is not None else None,
                    (r["ft_home"], r["ft_away"]) if r["ft_home"] is not None else None)
                 if v is not None), None)
            agree = (ours_decisive == tuple(reversed(theirs_decisive))
                     if theirs_decisive else False)
            disputes.append(
                f"{rk}: NOMINAL-HOME designation differs from root"
                f" {r['match_id']} (root has {rk_swapped[1]} home);"
                f" result {'IDENTICAL reversed' if agree else 'DISAGREES'}"
                f" — WFN {x['score_raw']!r}")
            skipped_crosscheck += 1
            continue
        if rk in root_rows:
            r = root_rows[rk]
            ours = (layers["ft"], layers["aet"], layers["pens"])
            theirs = ((r["ft_home"], r["ft_away"]) if r["ft_home"] is not None else None,
                      (r["aet_home"], r["aet_away"]) if r["aet_home"] is not None else None,
                      (r["pens_home"], r["pens_away"]) if r["pens_home"] is not None else None)
            # ft may be NULL in root for ET matches (aet-only rows): compare
            # the decisive layer
            decisive_ours = ours[2] or ours[1] or ours[0]
            decisive_theirs = theirs[2] or theirs[1] or theirs[0]
            if decisive_ours != decisive_theirs:
                disputes.append(
                    f"{rk}: WFN {x['score_raw']!r} vs root"
                    f" ft={theirs[0]} aet={theirs[1]} pens={theirs[2]}"
                    f" (root match {r['match_id']})")
            skipped_crosscheck += 1
            continue

        staged.append({
            "competition_id": comp_id, "season": season,
            "round": x["round"], "stage": forced_stage,
            "date": x["date"], "home": home, "away": away,
            "layers": layers, "marker": x["score_marker"],
            "notes": notes, "wfn_te": te,
        })

    # ---- leg / replay derivation (historian-ratified WITH guards) ----
    # Two-legged ties and FA Cup replays both SWAP VENUES, so grouping uses
    # the UNORDERED pairing (the ordered-pairing version was dead code —
    # historian's B006 punch list item 1). Scope strictly by competition_id,
    # never by round label: WFN labels FA Cup R5 'Round of 16', identical
    # to the UEFA knockout label (the Hull 2015-16 replay-pair hazard).
    import re as _re
    FA_REPLAY_LAST_SEASON = "2023-24"   # replays abolished from 2024-25
    bykey: dict = {}
    for m in staged:
        pairing = tuple(sorted((m["home"], m["away"])))
        bykey.setdefault((m["competition_id"], m["season"],
                          m["round"], pairing), []).append(m)
    for (comp_id, season, round_, pairing), group in bykey.items():
        if len(group) == 1:
            continue
        crule = rules.get(comp_id, {})
        group.sort(key=lambda m: m["date"])
        round_l = round_ or ""
        is_group_or_league_phase = (round_l.startswith("Group")
                                    or _re.fullmatch(r"Round \d+", round_l))
        if is_group_or_league_phase:
            continue   # H+A group/league meetings: distinct fixtures, no derivation
        if crule.get("replays"):
            if round_l in ("Semi-finals", "Final"):
                raise SystemExit(f"FATAL: repeated SF/Final pairing in {comp_id}"
                                 f" {season} — replays never apply there")
            if len(season) == 7 and season > FA_REPLAY_LAST_SEASON:
                raise SystemExit(f"FATAL: replay-shaped repeat in {comp_id}"
                                 f" {season} — after replay abolition")
            for i, m in enumerate(group[1:], start=1):
                m["replay_no"] = i
                m["result_type"] = "replay"
                m["notes"].append("replay derived: same cup round + pairing,"
                                  " later date (competition law)")
        elif (round_l in (crule.get("two_legged_rounds") or [])
              or (crule.get("european")
                  and round_l not in (crule.get("single_leg_rounds") or []))):
            if len(group) != 2:
                raise SystemExit(f"FATAL: {len(group)} fixtures in two-legged"
                                 f" round {comp_id} {season} {round_l} {pairing}")
            for i, m in enumerate(group, start=1):
                m["leg"] = i
                m["notes"].append("leg derived from date order"
                                  " (two-legged round, competition law)")
        else:
            raise SystemExit(f"FATAL: repeated pairing not covered by rules:"
                             f" {(comp_id, season, round_, pairing)}")

    # ---- match_id grammar (aligned with B001/B002 per historian) ----
    # Bare grammar (no round component) wherever unique after derivations;
    # rows colliding on the bare id (cup-rematch class: same pairing, same
    # venue, different rounds, no leg/replay) BOTH get the round suffix.
    # Deterministic from the full batch, not insertion order.
    from collections import Counter
    def _bare(m):
        return match_id(m["competition_id"], m["season"], m["home"],
                        m["away"], m.get("leg"), m.get("replay_no", 0))
    bare_counts = Counter(_bare(m) for m in staged)
    for m in staged:
        b = _bare(m)
        m["mid"] = b if bare_counts[b] == 1 else match_id(
            m["competition_id"], m["season"], m["home"], m["away"],
            m.get("leg"), m.get("replay_no", 0), 0, m["round"])

    # ---- per-opponent annotations (historian punch list item 4b) ----
    TE_ANNOTATIONS = {
        "te1821": "opponent named Steaua București at fixture time; WFN"
                  " retro-applies the FCSB brand (identity contested — see"
                  " dispute record)",
    }
    for m in staged:
        if m["wfn_te"] in TE_ANNOTATIONS:
            m["notes"].append(TE_ANNOTATIONS[m["wfn_te"]])

    # ---- stage ----
    stg = connect(STAGING_DB)
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    with stg:
        clear_staged_batch(stg, BATCH_ID)
        ensure_source(stg, {"source_id": SOURCE_ID, **sources[SOURCE_ID]})
        create_batch(stg, {
            "batch_id": BATCH_ID, "source_id": SOURCE_ID,
            "purpose_ref": "chart-intent-1;coverage-window-full-parity",
            "source_detail": "club-season all-matches pages, 23 snapshots in"
                             " data/raw/B006-wfn-arsenal-seasons/",
            "collected_at": utc_now_iso(), "collected_by": "data-curator"})
        for cid, c in NEW_COMPETITIONS.items():
            ensure_entity(stg, "competitions", "competition_id",
                          {"competition_id": cid, **c, "batch_id": BATCH_ID})
        # hydrate pre-existing parents from root (FK integrity in staging):
        # arsenal itself + the already-committed competitions
        def hydrate(table, pk, value):
            r = root.execute(f"SELECT * FROM {table} WHERE {pk} = ?",
                             (value,)).fetchone()
            if r is None:
                raise SystemExit(f"FATAL: {table}.{value} absent from root")
            row = {k: r[k] for k in r.keys()}
            row["batch_id"] = BATCH_ID
            ensure_entity(stg, table, pk, row)

        hydrate("clubs", "club_id", ARSENAL)
        for cid, _ in set(COMP_MAP.values()):
            if cid not in NEW_COMPETITIONS:
                hydrate("competitions", "competition_id", cid)
        # club entities + crosswalks. Entities reused from root (the
        # canonical_name=None map entries) must ALSO exist in staging for
        # FK integrity — hydrated verbatim from root; the committer's
        # verify-identical merge makes the round-trip safe.
        staged_tes = {m["wfn_te"] for m in staged}
        for te in sorted(staged_tes):
            opp = wfn_clubs[te]
            if opp["canonical_name"] is not None:   # new entity
                ensure_entity(stg, "clubs", "club_id",
                              {"club_id": opp["club_id"],
                               "canonical_name": opp["canonical_name"],
                               "country": opp["country"], "batch_id": BATCH_ID})
            else:                                    # reuse: hydrate from root
                r = root.execute("SELECT * FROM clubs WHERE club_id = ?",
                                 (opp["club_id"],)).fetchone()
                if r is None:
                    raise SystemExit(f"FATAL: reused club {opp['club_id']}"
                                     " absent from root")
                hydrated = {k: r[k] for k in r.keys()}
                hydrated["batch_id"] = BATCH_ID  # staging-side FK; identity
                ensure_entity(stg, "clubs", "club_id", hydrated)  # cmp skips batch_id
            stg.execute("INSERT OR IGNORE INTO club_source_ids"
                        " (club_id, source_id, id_in_source, batch_id)"
                        " VALUES (?,?,?,?)",
                        (opp["club_id"], SOURCE_ID, te.lstrip("te"), BATCH_ID))
        for m in staged:
            layers = m["layers"]
            pens = layers.get("pens")
            shootout_winner = None
            if pens:
                shootout_winner = m["home"] if pens[0] > pens[1] else m["away"]
            mid = m["mid"]
            stg.execute(
                "INSERT INTO matches (match_id, competition_id, season, round,"
                " stage, leg, replay_no, restage_no, match_date, home_club_id,"
                " away_club_id, ft_home, ft_away, aet_home, aet_away,"
                " pens_home, pens_away, shootout_winner_club_id, result_type,"
                " notes, batch_id)"
                " VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mid, m["competition_id"], m["season"], m["round"], m["stage"],
                 m.get("leg"), m.get("replay_no", 0), m["date"],
                 m["home"], m["away"],
                 *(layers["ft"] or (None, None)),
                 *(layers["aet"] or (None, None)),
                 *(layers["pens"] or (None, None)),
                 shootout_winner, m.get("result_type", "played"),
                 "; ".join(m["notes"]) or None, BATCH_ID))

    report = [f"# B006 build report",
              f"staged={len(staged)} cross-checked-vs-root={skipped_crosscheck}"
              f" disputes={len(disputes)} friendlies-excluded={excluded_friendlies}"
              f" dnp-excluded={excluded_dnp} cross-page-dupes={cross_page_dupes}", ""]
    if disputes:
        report.append("## DISPUTES (historian)")
        report.extend(f"- {d}" for d in disputes)
    out = RAW_DIR / "B006-wfn-arsenal-seasons" / "build_report.md"
    out.write_text("\n".join(report))
    print(report[1])
    print(f"report -> {out}")


if __name__ == "__main__":
    main()
