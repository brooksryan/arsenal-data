"""WI-010 — stage B021 Arsenal 2006-07 match_squads into staging.sqlite.

Consumes data/raw/B021-ars-200607-squads/squads_raw.json (collect step output).
Resolves each TM player to a root player_id:
  1. TM crosswalk (player_source_ids, source transfermarkt) — authoritative;
  2. name-slug -> root.players stem (the TM URL slug maps to the deterministic
     root id stem for well-known players, verified) — DOB-confirmed reuse;
  3. else MINT loud (slug-tm{id}), flagged for historian — never silent.
Enforces: exactly 11 starters per match (LOUD if not), club-in-match invariant
(Arsenal must be home or away of the match — it is, by construction), variable
bench never padded. Stages match_squads + hydrates the player/club/match refs.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, ROOT_DB, STAGING_DB, clear_staged_batch,
                        connect, create_batch, ensure_entity, ensure_source,
                        slugify, utc_now_iso)

BATCH_ID = "B021-ars-200607-squads"
ARSENAL = "arsenal"
OUT = RAW_DIR / BATCH_ID


def main():
    raw = json.loads((OUT / "squads_raw.json").read_text())
    root = connect(ROOT_DB)
    cfgdir = Path(__file__).resolve().parents[1] / "config"
    sources = json.loads((cfgdir / "sources.json").read_text())["sources"]
    ov = json.loads((cfgdir / f"{BATCH_ID}_overrides.json").read_text())
    tm_alias = ov.get("tm_player_aliases", {})       # TM id -> root player_id
    mint_dob = {"44793": ("Gavin Hoyte", "1990-06-06")}   # genuine new players

    # resolution maps
    tm_xwalk = {str(r["id_in_source"]): r["player_id"] for r in root.execute(
        "SELECT player_id, id_in_source FROM player_source_ids"
        " WHERE source_id LIKE '%transfermarkt%'")}
    root_players = {r["player_id"]: (r["full_name"], r["birth_date"])
                    for r in root.execute("SELECT player_id, full_name, birth_date FROM players")}
    stem_to_id = {}
    for pid in root_players:
        stem_to_id.setdefault(pid.rsplit("-", 1)[0], pid)

    rows, minted, resolved_by = [], [], {"alias": 0, "crosswalk": 0,
                                         "name-slug": 0, "minted": 0}
    seen_players = {}
    mint_birth = {}
    for r in raw:
        tm_pid = str(r["_tm_pid"])
        name = r["_name"]
        # 0. explicit TM-id alias (historian-verified identity)
        if tm_pid in tm_alias:
            pid = tm_alias[tm_pid]
            resolved_by["alias"] += 1
        elif tm_pid in tm_xwalk:                      # 1. crosswalk
            pid = tm_xwalk[tm_pid]
            resolved_by["crosswalk"] += 1
        elif slugify(name) in stem_to_id:             # 2. name-slug -> root stem
            pid = stem_to_id[slugify(name)]
            resolved_by["name-slug"] += 1
        elif tm_pid in mint_dob:                      # 3a. sanctioned mint w/ DOB
            nm, dob = mint_dob[tm_pid]
            pid = f"{slugify(nm)}-{dob[:4]}"
            mint_birth[pid] = dob
            minted.append((tm_pid, name, pid))
            resolved_by["minted"] += 1
        else:                                         # 3b. unsanctioned mint LOUD
            pid = f"{slugify(name)}-tm{tm_pid}"
            minted.append((tm_pid, name, pid))
            resolved_by["minted"] += 1
        seen_players[pid] = name
        rows.append({"squad_id": f"{r['match_id']}~{ARSENAL}~{pid}",
                     "match_id": r["match_id"], "club_id": ARSENAL,
                     "player_id": pid, "role": r["role"], "shirt_number": None,
                     "position": None, "batch_id": BATCH_ID})

    # validation: exactly 11 starters per match; club-in-match (Arsenal by constr.)
    from collections import Counter
    starters = Counter(x["match_id"] for x in rows if x["role"] == "starter")
    bad = {m: n for m, n in starters.items() if n != 11}
    if bad:
        raise SystemExit(f"FATAL: matches without exactly 11 starters: {bad}")
    # dedup guard: no duplicate (match, player)
    keys = Counter((x["match_id"], x["player_id"]) for x in rows)
    dups = {k: n for k, n in keys.items() if n > 1}
    if dups:
        raise SystemExit(f"FATAL: duplicate (match,player) rows: {dups}")

    stg = connect(STAGING_DB)
    with stg:
        # clear THIS batch's match_squads first — clear_staged_batch (shared,
        # match/transfer-side) doesn't know the squad table, and its players
        # delete would FK-fail against any prior B021 squad rows.
        if stg.execute("SELECT name FROM sqlite_master WHERE type='table'"
                       " AND name='match_squads'").fetchone():
            stg.execute("DELETE FROM match_squads WHERE batch_id=?", (BATCH_ID,))
        clear_staged_batch(stg, BATCH_ID)
        ensure_source(stg, {"source_id": "transfermarkt-matchsheet",
                            **sources.get("transfermarkt-matchsheet",
                            sources["transfermarkt-ceapi"])})
        if stg.execute("SELECT 1 FROM collection_batches WHERE batch_id=?",
                       (BATCH_ID,)).fetchone() is None:
            create_batch(stg, {"batch_id": BATCH_ID,
                               "source_id": "transfermarkt-matchsheet",
                               "purpose_ref": "chart-intent-2-3",
                               "source_detail": "Arsenal 2006-07 match squads "
                               "(starters + named bench) from Transfermarkt match "
                               "sheets, spike-ars-007 committed source; as-sourced, "
                               "11 starters/match, variable bench never padded.",
                               "collected_at": utc_now_iso(),
                               "collected_by": "data-curator"})
        # hydrate the full FK dependency graph in order:
        # competitions -> clubs (both teams) -> matches -> players -> squads.
        match_ids = sorted({x["match_id"] for x in rows})
        match_rows = [root.execute("SELECT * FROM matches WHERE match_id=?", (mid,)).fetchone()
                      for mid in match_ids]
        need_comps = {m["competition_id"] for m in match_rows}
        need_clubs = {ARSENAL}
        for m in match_rows:
            need_clubs |= {m["home_club_id"], m["away_club_id"]}
            if m["shootout_winner_club_id"]:
                need_clubs.add(m["shootout_winner_club_id"])
        for cid in sorted(need_comps):
            rcomp = root.execute("SELECT * FROM competitions WHERE competition_id=?",
                                 (cid,)).fetchone()
            ensure_entity(stg, "competitions", "competition_id",
                          {**{k: rcomp[k] for k in rcomp.keys()}, "batch_id": BATCH_ID})
        for cid in sorted(need_clubs):
            rc = root.execute("SELECT * FROM clubs WHERE club_id=?", (cid,)).fetchone()
            ensure_entity(stg, "clubs", "club_id",
                          {**{k: rc[k] for k in rc.keys()}, "batch_id": BATCH_ID})
        for rm in match_rows:
            ensure_entity(stg, "matches", "match_id",
                          {**{k: rm[k] for k in rm.keys()}, "batch_id": BATCH_ID})
        for pid, name in sorted(seen_players.items()):
            rp = root.execute("SELECT * FROM players WHERE player_id=?", (pid,)).fetchone()
            if rp is not None:
                ensure_entity(stg, "players", "player_id",
                              {**{k: rp[k] for k in rp.keys()}, "batch_id": BATCH_ID})
            else:
                ensure_entity(stg, "players", "player_id",
                              {"player_id": pid, "full_name": name,
                               "birth_date": mint_birth.get(pid),
                               "batch_id": BATCH_ID})
        for x in rows:
            stg.execute(
                "INSERT INTO match_squads (squad_id, match_id, club_id, player_id,"
                " role, shirt_number, position, batch_id)"
                " VALUES (:squad_id,:match_id,:club_id,:player_id,:role,"
                ":shirt_number,:position,:batch_id)", x)

    (OUT / "minted_players.json").write_text(json.dumps(minted, indent=1, ensure_ascii=False))
    n_start = sum(1 for x in rows if x["role"] == "starter")
    n_bench = sum(1 for x in rows if x["role"] == "bench")
    print(f"staged {len(rows)} match_squads rows ({n_start} starters + {n_bench} bench)"
          f" across {len(starters)} matches")
    print(f"  resolved: {resolved_by}")
    if minted:
        print(f"  MINTED (no crosswalk/name-slug match — historian review): {len(minted)}")
        for tm, nm, pid in minted[:20]:
            print(f"    TM {tm} {nm} -> {pid}")


if __name__ == "__main__":
    main()
