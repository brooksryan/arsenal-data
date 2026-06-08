"""Generalized WFN results staging builder (ARS-003 cohort batches).

Evolves build_b006_arsenal.py (kept as the Arsenal run record) to multi-club
batches. New vs B006:
- per-page club resolution (filename te-prefix -> slug + club_id)
- intra-cohort dedup by wfn ma-id ACROSS pages with CROSS-VALIDATION: a
  fixture on two cohort pages must agree after re-orientation, else loud
- awarded marker -> result_type='awarded' (ADR-0001 first live use)
- dnp rows excluded with count; any dnp inside a whitelisted competition
  is listed in the build report for football-historian
- UEFA Cup anachronism note on co132 rows with season <= 2008-09
- derivation count-assert: legs+replays must be > 0 when the staged set
  contains two-legged competitions (the B006 dead-code lesson)

Usage: python build_wfn_results.py <batch_config.json>
config: {batch_id, snapshot_dir, pages: {te: {slug, club_id}}, purpose_ref,
         source_detail}
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.wfn_parser import parse_snapshot
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, match_id, utc_now_iso)

SOURCE_ID = "worldfootball-net"
COMP_MAP = {
    "co91": ("eng-premier-league", None),
    "co20": ("eng-championship", None),
    "co63": ("eng-league-one", None),
    "co1367": ("eng-promotion-playoffs", None),
    "co41": ("eng-fa-cup", None),
    "co61": ("eng-league-cup", None),
    "co39": ("eng-community-shield", None),
    "co19": ("uefa-champions-league", None),
    "co562": ("uefa-champions-league", "Qualifying"),
    "co132": ("uefa-europa-league", None),
    "co563": ("uefa-europa-league", "Qualifying"),
    "co6395": ("uefa-conference-league", None),
    "co6495": ("uefa-conference-league", "Qualifying"),
    "co1181": ("uefa-super-cup", None),
    "co1235": ("fifa-club-world-cup", None),
    "co133": ("uefa-intertoto-cup", None),   # R3 names the 2006 edition
    # --- European Cohort domestic competitions (B010) ---
    "co111": ("ita-serie-a", None), "co113": ("ita-serie-b", None),
    "co27": ("ita-coppa-italia", None), "co118": ("ita-supercoppa", None),
    "co97": ("esp-primera-division", None), "co23": ("esp-copa-del-rey", None),
    "co117": ("esp-supercopa", None),
    "co12": ("ger-bundesliga", None), "co33": ("ger-dfb-pokal", None),
    "co69": ("ger-ligapokal", None), "co1416": ("ger-supercup", None),
    "co71": ("fra-ligue-1", None), "co29": ("fra-coupe-de-france", None),
    "co30": ("fra-coupe-de-la-ligue", None),
    "co1139": ("fra-trophee-des-champions", None),
    "co15236": ("fifa-intercontinental-cup", None),
    "co1494": ("fifa-intercontinental-cup", None),  # WFN dual id, same comp
}
EXCLUDED_COS = {"co4135"}
NEW_COMPETITIONS = {
    "eng-community-shield": {"name": "FA Community Shield", "country": "ENG",
                             "comp_type": "super-cup", "tier": None},
    "uefa-europa-league": {"name": "UEFA Europa League", "country": None,
                           "comp_type": "european", "tier": None},
    "uefa-conference-league": {"name": "UEFA Conference League", "country": None,
                               "comp_type": "european", "tier": None},
    "uefa-super-cup": {"name": "UEFA Super Cup", "country": None,
                       "comp_type": "super-cup", "tier": None},
    "fifa-club-world-cup": {"name": "FIFA Club World Cup", "country": None,
                            "comp_type": "club-world-cup", "tier": None},
    "eng-championship": {"name": "EFL Championship", "country": "ENG",
                         "comp_type": "league", "tier": 2},
    "eng-league-one": {"name": "EFL League One", "country": "ENG",
                       "comp_type": "league", "tier": 3},
    "eng-promotion-playoffs": {"name": "EFL Promotion Play-offs",
                               "country": "ENG",
                               "comp_type": "promotion-playoff", "tier": None},
    "uefa-intertoto-cup": {"name": "UEFA Intertoto Cup", "country": None,
                           "comp_type": "european", "tier": None},
    "ita-serie-a": {"name": "Serie A", "country": "ITA", "comp_type": "league", "tier": 1},
    "ita-serie-b": {"name": "Serie B", "country": "ITA", "comp_type": "league", "tier": 2},
    "ita-coppa-italia": {"name": "Coppa Italia", "country": "ITA", "comp_type": "domestic-cup", "tier": None},
    "ita-supercoppa": {"name": "Supercoppa Italiana", "country": "ITA", "comp_type": "super-cup", "tier": None},
    "esp-primera-division": {"name": "Primera División", "country": "ESP", "comp_type": "league", "tier": 1},
    "esp-copa-del-rey": {"name": "Copa del Rey", "country": "ESP", "comp_type": "domestic-cup", "tier": None},
    "esp-supercopa": {"name": "Supercopa de España", "country": "ESP", "comp_type": "super-cup", "tier": None},
    "ger-bundesliga": {"name": "Bundesliga", "country": "GER", "comp_type": "league", "tier": 1},
    "ger-dfb-pokal": {"name": "DFB-Pokal", "country": "GER", "comp_type": "domestic-cup", "tier": None},
    "ger-ligapokal": {"name": "DFB-Ligapokal", "country": "GER", "comp_type": "league-cup", "tier": None},
    "ger-supercup": {"name": "DFL-Supercup", "country": "GER", "comp_type": "super-cup", "tier": None},
    "fra-ligue-1": {"name": "Ligue 1", "country": "FRA", "comp_type": "league", "tier": 1},
    "fra-coupe-de-france": {"name": "Coupe de France", "country": "FRA", "comp_type": "domestic-cup", "tier": None},
    "fra-coupe-de-la-ligue": {"name": "Coupe de la Ligue", "country": "FRA", "comp_type": "league-cup", "tier": None},
    "fra-trophee-des-champions": {"name": "Trophée des Champions", "country": "FRA", "comp_type": "super-cup", "tier": None},
    "fifa-intercontinental-cup": {"name": "FIFA Intercontinental Cup", "country": None, "comp_type": "super-cup", "tier": None},
}
# Seam check (historian B007 lesson): a club-season league count under the
# published fixture total is the WFN page-boundary-gap symptom (Brighton-Utd
# Round 32 lived in the seam between two season pages).
LEAGUE_EXPECTED = {"eng-premier-league": 38, "eng-championship": 46,
                   "eng-league-one": 46, "ita-serie-a": 38,
                   "esp-primera-division": 38, "ger-bundesliga": 34}
UEFA_CUP_LAST_SEASON = "2008-09"
FA_REPLAY_LAST_SEASON = "2023-24"


def main() -> None:
    cfg = json.loads(Path(sys.argv[1]).read_text())
    batch_id = cfg["batch_id"]
    snap_dir = Path(cfg["snapshot_dir"])
    pages = cfg["pages"]
    rules = json.loads((CONFIG_DIR / "competition_format_rules.json")
                       .read_text())["competitions"]
    wfn_clubs = json.loads((CONFIG_DIR / "wfn_club_map.json")
                           .read_text())["clubs"]
    # per-row confirmed-phantom aet ids (historian rulings): a WFN pso 3-tuple
    # whose third element repeats FT, in a NON-straight-to-pens competition,
    # where the direct source record shows no extra time — stripped by wfn
    # match-id so a rebuild reproduces the ruling (vs a competition-wide rule).
    phantom_aet_ids = set(cfg.get("phantom_aet_wfn_ids", []))

    # ---- parse all pages ----
    fixtures, excl_friendlies, excl_dnp, dnp_whitelisted = [], 0, 0, []
    excl_incomplete, problems = [], []
    for f in sorted(snap_dir.glob("te*_vs*.yaml")):
        te = f.stem.split("_")[0]
        page = pages[te]
        res = parse_snapshot(f.read_text(), page["slug"])
        problems.extend(res["problems"])
        for x in res["fixtures"]:
            co = x["competition"]["wfn_co_id"]
            if co in EXCLUDED_COS:
                excl_friendlies += 1
                continue
            if co not in COMP_MAP:
                raise SystemExit(f"FATAL: unmapped competition {co}"
                                 f" ({x['competition']['name']})")
            if x["score_marker"] == "dnp":
                excl_dnp += 1
                dnp_whitelisted.append(
                    f"{f.stem}: {x['date']} {x['competition']['name'][:40]}"
                    f" vs {x['opponent']['name']} (dnp)")
                continue
            L = x["layers_home_away"]
            if L["ft"] is None and L["aet"] is None:
                # pens-only row: WFN's compact pso format can omit the FT
                # score entirely (Man Utd-Grimsby 2025-26: '11:12 (0:2) pso'
                # — only HT in the tuple). The played-CHECK requires a match
                # score layer; the FT is researchable but NOT on this page —
                # gap stays gap, row excluded LOUDLY for a researched-facts
                # supplement via the historian.
                excl_incomplete.append(
                    f"{f.stem}: {x['date']} {x['competition']['name'][:40]}"
                    f" vs {x['opponent']['name']} ({x['score_raw']!r} — no"
                    f" match-score layer on page)")
                continue
            x["_page_club_id"] = page["club_id"]
            fixtures.append(x)
    if problems:
        raise SystemExit(f"FATAL: unresolved parse problems: {problems[:5]}")

    # ---- seam check: per-club league-season counts vs published totals ----
    season_counts: dict = {}
    for x in fixtures:
        comp_id, _ = COMP_MAP[x["competition"]["wfn_co_id"]]
        if comp_id in LEAGUE_EXPECTED and x["score_marker"] != "dnp":
            k = (x["_page_club_id"], comp_id, x["competition"]["season"])
            season_counts[k] = season_counts.get(k, 0) + 1
    seam_suspects = [
        f"{club} {comp} {season}: {n} rows vs expected"
        f" {LEAGUE_EXPECTED[comp]} — page-seam gap suspected"
        for (club, comp, season), n in sorted(season_counts.items())
        if n != LEAGUE_EXPECTED[comp]]

    # ---- intra-cohort dedup + cross-validation by wfn ma-id ----
    by_ma: dict = {}
    intra_disagreements = []
    deduped = []
    for x in fixtures:
        key = x["wfn_match_id"] or (x["date"], x["opponent"]["wfn_te_id"],
                                    x["_page_club_id"])
        if key in by_ma:
            prev = by_ma[key]
            if prev["layers_home_away"] != x["layers_home_away"]:
                intra_disagreements.append(
                    f"{key}: {prev['_page_club_id']} page says"
                    f" {prev['layers_home_away']} vs {x['_page_club_id']}"
                    f" page {x['layers_home_away']}")
            continue
        by_ma[key] = x
        deduped.append(x)
    cross_page_dupes = len(fixtures) - len(deduped)
    fixtures = deduped
    if intra_disagreements:
        raise SystemExit(f"FATAL: intra-cohort page disagreements:"
                         f" {intra_disagreements[:5]}")

    # ---- root cross-check ----
    root = connect(ROOT_DB)
    root_rows = {(r["match_date"], r["home_club_id"], r["away_club_id"]): r
                 for r in root.execute("SELECT * FROM matches")}

    staged, skipped_crosscheck, disputes = [], 0, []
    for x in fixtures:
        comp_id, forced_stage = COMP_MAP[x["competition"]["wfn_co_id"]]
        season = x["competition"]["season"]
        page_club = x["_page_club_id"]
        te = x["opponent"]["wfn_te_id"]
        opp_id = wfn_clubs[te]["club_id"]
        home, away = ((page_club, opp_id) if x["page_is_home"]
                      else (opp_id, page_club))
        layers = dict(x["layers_home_away"])
        notes = [f"wfn:{x['wfn_match_id']}"] if x["wfn_match_id"] else []
        result_type = "played"
        if x["score_marker"] == "awarded":
            result_type = "awarded"
            if "WO" in x["score_raw"]:
                # D-009: a walkover's scoreline is WFN convention, not
                # record — forfeit awards carry NO official score (EFL:
                # forfeit + bye). Score-less awarded rows are schema-legal
                # and correctly cannot enter the performance score.
                layers = {"ft": None, "aet": None, "pens": None}
                notes.append(f"forfeit/walkover — bye awarded, no scoreline"
                             f" in official record (source printed"
                             f" {x['score_raw']!r}, not staged)")
            else:
                notes.append(f"awarded result per source marker"
                             f" ({x['score_raw']!r}) — officially declared"
                             f" scoreline, R4: scores as awarded")
        crule = rules.get(comp_id, {})
        if crule.get("straight_to_pens") and layers.get("aet"):
            layers["aet"] = None
            notes.append("phantom-aet dropped per format rule (wfn tuple)")
        # era-scoped phantom-aet (D-010): EFL Cup non-final rounds from
        # 2018-19 go straight to pens — an aet layer there is phantom
        stp_from = crule.get("straight_to_pens_from")
        if (stp_from and layers.get("aet") and len(season) == 7
                and season >= stp_from
                and x["round"] not in (crule.get(
                    "straight_to_pens_except_rounds") or [])):
            layers["aet"] = None
            notes.append(f"phantom-aet dropped per era-scoped format rule"
                         f" (no ET in this competition's round from {stp_from})")
        # per-row confirmed-phantom aet (historian ruling, e.g. Q-002 Intertoto
        # 2004-05 leg2): non-straight-to-pens comp, t3==FT padding, no ET in the
        # direct source record (TM spielbericht carries no n.V. marker)
        if x["wfn_match_id"] in phantom_aet_ids and layers.get("aet"):
            layers["aet"] = None
            notes.append("phantom-aet stripped per historian ruling"
                         " (no ET evidenced; WFN t3==FT padding)")
        if comp_id == "uefa-europa-league" and len(season) == 7 \
                and season <= UEFA_CUP_LAST_SEASON:
            notes.append("competition named UEFA Cup at fixture time;"
                         " WFN retro-labels Europa League (anachronism)")

        rk, rk_sw = (x["date"], home, away), (x["date"], away, home)
        if rk in root_rows or rk_sw in root_rows:
            r = root_rows.get(rk) or root_rows[rk_sw]
            swapped = rk not in root_rows
            ours = layers["pens"] or layers["aet"] or layers["ft"]
            theirs = next((v for v in (
                (r["pens_home"], r["pens_away"]) if r["pens_home"] is not None else None,
                (r["aet_home"], r["aet_away"]) if r["aet_home"] is not None else None,
                (r["ft_home"], r["ft_away"]) if r["ft_home"] is not None else None)
                if v is not None), None)
            cmp_theirs = tuple(reversed(theirs)) if (swapped and theirs) else theirs
            if ours != cmp_theirs:
                disputes.append(f"{rk}: WFN {x['score_raw']!r} vs root"
                                f" {r['match_id']} {theirs}"
                                f"{' (designation swapped)' if swapped else ''}")
            elif swapped:
                disputes.append(f"{rk}: NOMINAL-HOME differs from root"
                                f" {r['match_id']}; result identical reversed")
            skipped_crosscheck += 1
            continue

        staged.append({"competition_id": comp_id, "season": season,
                       "round": x["round"], "stage": forced_stage,
                       "date": x["date"], "home": home, "away": away,
                       "layers": layers, "notes": notes, "wfn_te": te,
                       "page_club": page_club, "result_type": result_type})

    # ---- leg / replay derivation (B006-ratified, competition-scoped) ----
    bykey: dict = {}
    for m in staged:
        pairing = tuple(sorted((m["home"], m["away"])))
        bykey.setdefault((m["competition_id"], m["season"],
                          m["round"], pairing), []).append(m)
    n_legs = n_replays = 0
    for (comp_id, season, round_, pairing), group in bykey.items():
        if len(group) == 1:
            continue
        crule = rules.get(comp_id, {})
        group.sort(key=lambda m: m["date"])
        round_l = round_ or ""
        if round_l.startswith("Group") or re.fullmatch(r"Round \d+", round_l):
            continue
        if crule.get("replays"):
            if round_l in ("Semi-finals", "Final"):
                raise SystemExit(f"FATAL: repeated SF/Final pairing {comp_id}")
            if len(season) == 7 and season > FA_REPLAY_LAST_SEASON:
                raise SystemExit(f"FATAL: replay-shape after abolition {season}")
            for i, m in enumerate(group[1:], start=1):
                m["replay_no"] = i
                m["result_type"] = "replay"
                m["notes"].append("replay derived: same cup round + pairing,"
                                  " later date (competition law)")
                n_replays += 1
        elif (round_l in (crule.get("two_legged_rounds") or [])
              or crule.get("two_legged_when_repeated")
              or (crule.get("european")
                  and round_l not in (crule.get("single_leg_rounds") or []))):
            if len(group) != 2:
                raise SystemExit(f"FATAL: {len(group)} fixtures in two-legged"
                                 f" round {comp_id} {season} {round_l}")
            for i, m in enumerate(group, start=1):
                m["leg"] = i
                m["notes"].append("leg derived from date order"
                                  " (two-legged round, competition law)")
                n_legs += 1
        else:
            raise SystemExit(f"FATAL: unexplained repeated pairing"
                             f" {(comp_id, season, round_, pairing)}")
    # count-assert (the B006 dead-code lesson): a multi-season European batch
    # with no derived legs means the derivation is broken, not the data
    if n_legs == 0:
        raise SystemExit("FATAL: zero legs derived in a batch containing"
                         " European competitions — derivation dead?")

    # ---- ids ----
    def _bare(m):
        return match_id(m["competition_id"], m["season"], m["home"],
                        m["away"], m.get("leg"), m.get("replay_no", 0))
    counts = Counter(_bare(m) for m in staged)
    suffixed = 0
    for m in staged:
        b = _bare(m)
        if counts[b] == 1:
            m["mid"] = b
        else:
            m["mid"] = match_id(m["competition_id"], m["season"], m["home"],
                                m["away"], m.get("leg"), m.get("replay_no", 0),
                                0, m["round"])
            suffixed += 1

    # ---- stage ----
    stg = connect(STAGING_DB)
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    with stg:
        clear_staged_batch(stg, batch_id)
        ensure_source(stg, {"source_id": SOURCE_ID, **sources[SOURCE_ID]})
        create_batch(stg, {"batch_id": batch_id, "source_id": SOURCE_ID,
                           "purpose_ref": cfg["purpose_ref"],
                           "source_detail": cfg["source_detail"],
                           "collected_at": utc_now_iso(),
                           "collected_by": "data-curator"})
        for cid, c in NEW_COMPETITIONS.items():
            if root.execute("SELECT 1 FROM competitions WHERE competition_id=?",
                            (cid,)).fetchone():
                r = root.execute("SELECT * FROM competitions WHERE competition_id=?",
                                 (cid,)).fetchone()
                row = {k: r[k] for k in r.keys()}
                row["batch_id"] = batch_id
                ensure_entity(stg, "competitions", "competition_id", row)
            else:
                ensure_entity(stg, "competitions", "competition_id",
                              {"competition_id": cid, **c, "batch_id": batch_id})

        def hydrate(table, pk, value):
            r = root.execute(f"SELECT * FROM {table} WHERE {pk} = ?",
                             (value,)).fetchone()
            if r is None:
                return False
            row = {k: r[k] for k in r.keys()}
            row["batch_id"] = batch_id
            ensure_entity(stg, table, pk, row)
            return True
        for cid, _ in set(COMP_MAP.values()):
            if cid not in NEW_COMPETITIONS:
                hydrate("competitions", "competition_id", cid)
        needed_clubs = ({m["home"] for m in staged} | {m["away"] for m in staged})
        te_by_club = {v["club_id"]: te for te, v in wfn_clubs.items()}
        for cid in sorted(needed_clubs):
            if not hydrate("clubs", "club_id", cid):
                te = te_by_club.get(cid)
                v = wfn_clubs.get(te, {})
                if not v.get("canonical_name"):
                    raise SystemExit(f"FATAL: no entity data for club {cid}")
                ensure_entity(stg, "clubs", "club_id",
                              {"club_id": cid,
                               "canonical_name": v["canonical_name"],
                               "country": v["country"], "batch_id": batch_id})
            te = te_by_club.get(cid)
            if te:
                stg.execute("INSERT OR IGNORE INTO club_source_ids"
                            " (club_id, source_id, id_in_source, batch_id)"
                            " VALUES (?,?,?,?)",
                            (cid, SOURCE_ID, te.lstrip("te"), batch_id))
        for m in staged:
            layers = m["layers"]
            pens = layers.get("pens")
            shootout_winner = (None if not pens else
                               m["home"] if pens[0] > pens[1] else m["away"])
            stg.execute(
                "INSERT INTO matches (match_id, competition_id, season, round,"
                " stage, leg, replay_no, restage_no, match_date, home_club_id,"
                " away_club_id, ft_home, ft_away, aet_home, aet_away,"
                " pens_home, pens_away, shootout_winner_club_id, result_type,"
                " notes, batch_id)"
                " VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (m["mid"], m["competition_id"], m["season"], m["round"],
                 m["stage"], m.get("leg"), m.get("replay_no", 0), m["date"],
                 m["home"], m["away"],
                 *(layers["ft"] or (None, None)),
                 *(layers["aet"] or (None, None)),
                 *(layers["pens"] or (None, None)),
                 shootout_winner, m["result_type"],
                 "; ".join(m["notes"]) or None, batch_id))

    per_club = Counter(m["page_club"] for m in staged)
    report = [f"# {batch_id} build report",
              f"staged={len(staged)} cross-checked-vs-root={skipped_crosscheck}"
              f" disputes={len(disputes)} intra-cohort-dupes-merged={cross_page_dupes}"
              f" friendlies-excluded={excl_friendlies} dnp-excluded={excl_dnp}",
              f"legs={n_legs} replays={n_replays} round-suffixed-ids={suffixed}",
              f"per page club: {dict(per_club)}", ""]
    if seam_suspects:
        report.append("## SEAM SUSPECTS (league counts vs published — "
                      "historian + supplement candidates)")
        report.extend(f"- {s}" for s in seam_suspects)
    if disputes:
        report.append("## DISPUTES (historian)")
        report.extend(f"- {d}" for d in disputes)
    if dnp_whitelisted:
        report.append("\n## dnp rows inside whitelisted comps (historian)")
        report.extend(f"- {d}" for d in dnp_whitelisted)
    if excl_incomplete:
        report.append("\n## EXCLUDED incomplete-source rows (historian:"
                      " researched-facts supplement needed)")
        report.extend(f"- {d}" for d in excl_incomplete)
    report.append(
        "\n## record corrections (historian B007 review)\n"
        "- 30-pen shootout attribution: Liverpool–Middlesbrough LC"
        " 23.09.2014 (14-13); Beşiktaş–Liverpool 26.02.2015 was 5-4"
        " — earlier review-request label was wrong, data always right.\n"
        "- Feyenoord 2006-07 dnp pair: ROUND OF 32 (not R16); UEFA expelled"
        " Feyenoord 19.01.2007, Spurs bye 25.01.2007 — no fixtures ever"
        " existed; exclusion correct.\n"
        "- Known page-boundary gap: Man Utd PL Round 32 (Brighton 0-3,"
        " 30.06.2020) absent from BOTH season pages (2019-20 page ends"
        " R31/24.06, 2020-21 carry-over starts R33/04.07) — supplemented"
        " via researched-facts batch B008.")
    out = snap_dir / "build_report.md"
    out.write_text("\n".join(report))
    print("\n".join(report[:5]))
    print(f"report -> {out}")


if __name__ == "__main__":
    main()
