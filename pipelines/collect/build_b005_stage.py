"""B005 step 2 — stage Arsenal window Transfer Events from the merged
preview (merged_events.json) + the completed tm_club_map.

Batch: B005-ars-transfer-events, source transfermarkt-ceapi (the event
skeleton); wiki outlet fees attach per-field via fee_source_id='wikipedia'
+ citation (the ADR-0004 precedence implemented); TM-baseline fees carry
the batch source with the no-cross-check note (harness WARNs).

Scope rules:
- WINDOW events only: agreement_date in [2003-07-01, 2026-06-01], or
  date-less with a window season label. Pre-window events (Henry-class)
  are COUNTED and HELD for ARS-011 (ADR-0005's purpose), not staged.
- internal promotions (Arsenal family <-> family) -> academy-promotion,
  from=to=arsenal per the schema convention, fee_status='academy'.
- new players (non-spine, fetch-confirmed): players + player_source_ids
  rows from the dump identity (DOB-bearing, namesake-gated, ceapi-confirmed).
- wiki-only and unresolved-player movements are NOT staged: counted as
  coverage gaps in the report (the DOB pass shrinks them later).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, slugify, utc_now_iso)

BATCH_ID = "B005-ars-transfer-events"
OUT = RAW_DIR / "B005-ars-fees"
WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"
ARSENAL = "arsenal"


def in_window(e) -> bool | None:
    """True window / False pre-window / None post-or-unknown."""
    if e["date"]:
        if e["date"] < WINDOW_LO:
            return False
        return e["date"] <= WINDOW_HI
    lbl = e.get("season_label") or ""
    if "/" in lbl:
        try:
            start = int("20" + lbl.split("/")[0]) if int(lbl.split("/")[0]) < 50 \
                else int("19" + lbl.split("/")[0])
            return start >= 2003
        except ValueError:
            return None
    return None


def main() -> None:
    events = json.loads((OUT / "merged_events.json").read_text())
    resolution = json.loads((OUT / "identity_resolution.json").read_text())
    tm_clubs = json.loads((CONFIG_DIR / "tm_club_map.json").read_text())["clubs"]
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]

    root = connect(ROOT_DB)
    pid_by_tm = {r["id_in_source"]: r["player_id"] for r in root.execute(
        "SELECT id_in_source, player_id FROM player_source_ids"
        " WHERE source_id='transfermarkt-datasets-cc0'")}
    res_by_tm = {v["tm_id"]: (name, v) for name, v in resolution.items()
                 if v.get("tm_id")}

    staged_t, new_players, held_prewindow, skipped = [], {}, 0, []
    for e in events:
        w = in_window(e)
        if w is False:
            held_prewindow += 1
            continue
        if w is None:
            skipped.append(f"no temporal datum usable: tm:{e['tm_player_id']}"
                           f" {e['date']} {e['season_label']}")
            continue
        tm_pid = e["tm_player_id"]
        player_id = pid_by_tm.get(tm_pid)
        if player_id is None:
            name, v = res_by_tm.get(tm_pid, (None, None))
            if v is None or not v.get("dob"):
                skipped.append(f"player unresolvable: tm:{tm_pid}")
                continue
            full_name = v.get("dump_name") or name
            player_id = f"{slugify(full_name)}-{v['dob'][:4]}"
            new_players[player_id] = {"full_name": full_name,
                                      "birth_date": v["dob"], "tm_id": tm_pid}
            pid_by_tm[tm_pid] = player_id

        if e.get("internal_promotion"):
            from_id, to_id = ARSENAL, ARSENAL
            ttype, fee_status = "academy-promotion", "academy"
            fee_plan = {"status": "academy", "amount": None, "currency": None,
                        "source": None, "citation": None, "revid": None}
        else:
            cpty = (tm_clubs[e["cpty_tm"]]["club_id"] if e["cpty_tm"]
                    else None)
            if e["direction"] == "in":
                from_id, to_id = cpty, ARSENAL
            else:
                from_id, to_id = ARSENAL, cpty
            if to_id is None:
                skipped.append(f"outbound to special/unknown club: tm:{tm_pid}"
                               f" {e['date']}")
                continue
            wiki_mt = (e["wiki"] or {}).get("movement_type") or ""
            ttype = ("swap" if "swap" in wiki_mt
                     else "loan" if e["tm_type"] == "loan"
                     else "end-of-contract" if e["tm_type"] == "end-of-contract"
                     else "permanent")
            fee_plan = e["fee_plan"]
            fee_status = fee_plan["status"]

        notes = list(e["notes"])
        # TM-baseline-only amounts are NOT promoted to charted values
        # (historian D-012; ADR-0004 + R10/R11 — the Walcott discipline):
        # demote to NULL with not_stated status, keep the TM estimate in
        # notes as a recoverable lower-bound reference. This honors my own
        # "TM baselines never promoted" construction claim and auto-corrects
        # the Zubimendi €70m overstatement.
        # Applies to BOTH the guaranteed baseline class AND the parallel
        # loan-fee baseline class (B005 PL-1, historian): a TM-only loan_fee
        # is the same un-attributed estimate as a TM-only guaranteed amount —
        # carrying it as 'disclosed' would promote exactly the baseline the
        # guaranteed path demotes, incoherent and against ADR-0004's
        # mandatory-outlet condition. R16 already bounds loan-fee materiality
        # (non-numerator), so NULL-demotion costs nothing that ships.
        if fee_plan.get("source") == "tm-baseline" and fee_plan.get("amount"):
            notes.append(f"TM baseline estimate {fee_plan['amount']:.0f}"
                         f" {fee_plan['currency']} NOT promoted to guaranteed"
                         f" (no outlet disclosure — lower-bound coverage gap)")
            fee_status = "not_stated"
            fee_plan = {**fee_plan, "amount": None, "currency": None,
                        "source": None}
        elif fee_plan.get("source") == "tm-baseline" and fee_plan.get("loan_fee"):
            notes.append(f"TM baseline loan estimate {fee_plan['loan_fee']:.0f}"
                         f" {fee_plan['loan_fee_currency']} NOT promoted"
                         f" (no outlet disclosure — lower-bound coverage gap)")
            fee_status = "not_stated"
            fee_plan = {**fee_plan, "loan_fee": None,
                        "loan_fee_currency": None, "source": None}
        if fee_plan.get("source") == "wikipedia":
            fee_src, fee_detail = "wikipedia", (
                f"revid {fee_plan['revid']}"
                + (f"; cites {fee_plan['citation']}" if fee_plan["citation"] else ""))
        else:
            fee_src, fee_detail = None, None
        guaranteed = fee_plan["amount"] if fee_status == "disclosed" else None
        gcur = fee_plan["currency"] if guaranteed is not None else None
        loan_fee = fee_plan.get("loan_fee")
        lcur = fee_plan.get("loan_fee_currency") if loan_fee is not None else None

        tid = f"{player_id}~{to_id}~{e['date'] or e['season_label']}~{ttype}"
        staged_t.append({
            "transfer_id": tid, "player_id": player_id,
            "from_club_id": from_id, "to_club_id": to_id,
            "agreement_date": e["date"],
            "source_season_label": e["season_label"],
            "transfer_type": ttype,
            "guaranteed_fee": guaranteed, "guaranteed_fee_currency": gcur,
            "package_fee": None, "package_fee_currency": None,
            "loan_fee": loan_fee, "loan_fee_currency": lcur,
            "fee_status": fee_status,
            "linked_tm": e.get("linked_to"),
            "tm_transfer_id": e.get("tm_transfer_id"),
            "tpo": 0, "payee": None, "accounting_valuation": 0,
            "fee_source_id": fee_src, "fee_source_detail": fee_detail,
            "notes": "; ".join(notes) or None,
        })

    # ---- curated overrides (historian B005 punch list) ----
    ov_path = CONFIG_DIR / "b005_overrides.json"
    n_supplements = n_fee_overrides = 0
    if ov_path.exists():
        ov = json.loads(ov_path.read_text())
        # fee value corrections on existing events
        by_tid = {t["transfer_id"]: t for t in staged_t}
        for tid, fix in ov.get("fee_overrides", {}).items():
            t = by_tid.get(tid)
            if t is None:
                raise SystemExit(f"FATAL: fee_override targets missing event {tid}")
            t["guaranteed_fee"] = fix.get("guaranteed_fee")
            t["guaranteed_fee_currency"] = fix.get("guaranteed_fee_currency")
            t["package_fee"] = fix.get("package_fee")
            t["package_fee_currency"] = fix.get("package_fee_currency")
            # loan-fee overrides (D-012 marquee keeps): an outlet-disclosed
            # loan fee for a widely-reported deal is kept with its outlet
            # fee_source_id, same as a guaranteed override
            t["loan_fee"] = fix.get("loan_fee")
            t["loan_fee_currency"] = fix.get("loan_fee_currency")
            t["fee_status"] = fix["fee_status"]
            t["fee_source_id"] = fix["fee_source_id"]
            t["fee_source_detail"] = fix["fee_source_detail"]
            # strip a prior demotion note — the override supersedes it and a
            # stale "NOT promoted/NULL" line would contradict the new value
            kept = [n for n in (t["notes"] or "").split("; ")
                    if "NOT promoted" not in n and n]
            t["notes"] = "; ".join(filter(None, kept + [fix.get("dispute_note")]))
            n_fee_overrides += 1
        # supplement events the parser dropped — full identity + fee
        for s in ov.get("supplement_events", []):
            new_players[s["player_id"]] = {
                "full_name": s["full_name"], "birth_date": s["birth_date"],
                "tm_id": s["tm_id"]}
            tid = f"{s['player_id']}~{s['to_club_id']}~{s['agreement_date']}~{s['transfer_type']}"
            staged_t.append({
                "transfer_id": tid, "player_id": s["player_id"],
                "from_club_id": s["from_club_id"], "to_club_id": s["to_club_id"],
                "agreement_date": s["agreement_date"],
                "source_season_label": s["season_label"],
                "transfer_type": s["transfer_type"],
                "guaranteed_fee": s["guaranteed_fee"],
                "guaranteed_fee_currency": s["guaranteed_fee_currency"],
                "package_fee": s["package_fee"],
                "package_fee_currency": s["package_fee_currency"],
                "loan_fee": None, "loan_fee_currency": None,
                "fee_status": s["fee_status"],
                "linked_tm": None, "tm_transfer_id": None,
                "tpo": 0, "payee": None, "accounting_valuation": 0,
                "fee_source_id": s["fee_source_id"],
                "fee_source_detail": s["fee_source_detail"],
                "notes": s["notes"]})
            n_supplements += 1

    # linked_transfer_id resolution (tm_transfer_id -> our transfer_id)
    by_tmid = {t["tm_transfer_id"]: t["transfer_id"] for t in staged_t
               if t["tm_transfer_id"]}
    linked = 0
    for t in staged_t:
        t["linked_transfer_id"] = by_tmid.get(t.pop("linked_tm"))
        if t["linked_transfer_id"]:
            linked += 1

    # ---- stage ----
    stg = connect(STAGING_DB)
    with stg:
        clear_staged_batch(stg, BATCH_ID)
        for sid in ("transfermarkt-ceapi", "wikipedia",
                    "transfermarkt-datasets-cc0"):
            ensure_source(stg, {"source_id": sid, **sources[sid]})
        create_batch(stg, {
            "batch_id": BATCH_ID, "source_id": "transfermarkt-ceapi",
            "purpose_ref": "chart-intents-2-4",
            "source_detail": "ceapi transferHistory skeletons (215 confirmed"
                             " players, raw in data/raw/B005-ars-fees/ceapi/)"
                             " merged with the B004 wiki enumeration outlet"
                             " layer per ADR-0004 precedence",
            "collected_at": utc_now_iso(), "collected_by": "data-curator"})

        def hydrate(table, pk, value):
            r = root.execute(f"SELECT * FROM {table} WHERE {pk}=?",
                             (value,)).fetchone()
            if r is None:
                return False
            row = {k: r[k] for k in r.keys()}
            row["batch_id"] = BATCH_ID
            ensure_entity(stg, table, pk, row)
            return True

        # clubs: hydrate reused, create curated-new
        needed = {t["from_club_id"] for t in staged_t if t["from_club_id"]} | \
                 {t["to_club_id"] for t in staged_t}
        ent_by_id = {}
        for tm, v in tm_clubs.items():
            ent_by_id.setdefault(v["club_id"], (tm, v))
        for cid in sorted(needed):
            if hydrate("clubs", "club_id", cid):
                pass
            else:
                tm, v = ent_by_id.get(cid, (None, None))
                if not v or not v.get("canonical_name"):
                    raise SystemExit(f"FATAL: no entity data for {cid}")
                ensure_entity(stg, "clubs", "club_id",
                              {"club_id": cid,
                               "canonical_name": v["canonical_name"],
                               "country": v["country"], "batch_id": BATCH_ID})
            tm, _ = ent_by_id.get(cid, (None, None))
            if tm:
                stg.execute("INSERT OR IGNORE INTO club_source_ids"
                            " (club_id, source_id, id_in_source, batch_id)"
                            " VALUES (?,?,?,?)",
                            (cid, "transfermarkt-ceapi", tm, BATCH_ID))
        # players: hydrate spine, create new
        for t in staged_t:
            hydrate("players", "player_id", t["player_id"])
        for pid, p in new_players.items():
            ensure_entity(stg, "players", "player_id",
                          {"player_id": pid, "full_name": p["full_name"],
                           "birth_date": p["birth_date"], "batch_id": BATCH_ID})
            stg.execute("INSERT OR IGNORE INTO player_source_ids"
                        " (player_id, source_id, id_in_source, batch_id)"
                        " VALUES (?,?,?,?)",
                        (pid, "transfermarkt-datasets-cc0", p["tm_id"], BATCH_ID))
        for t in staged_t:
            t.pop("tm_transfer_id")
            cols = list(t.keys())
            stg.execute(
                f"INSERT INTO transfers ({', '.join(cols)}, batch_id)"
                f" VALUES ({', '.join('?' for _ in cols)}, ?)",
                tuple(t[c] for c in cols) + (BATCH_ID,))

    report = [f"# {BATCH_ID} build report",
              f"staged-transfers={len(staged_t)} new-players={len(new_players)}"
              f" linked-pairs={linked} held-prewindow={held_prewindow}"
              f" skipped={len(skipped)} supplements={n_supplements}"
              f" fee-overrides={n_fee_overrides}"
              f" tm-baselines-demoted-to-null="
              f"{sum(1 for t in staged_t if t['fee_status']=='not_stated' and 'NOT promoted' in (t['notes'] or ''))}",
              "", "## skipped (coverage gaps — DOB pass shrinks these)"]
    report.extend(f"- {s}" for s in skipped[:40])
    (OUT / "stage_report.md").write_text("\n".join(report))
    print(report[1])
    print(f"report -> {OUT / 'stage_report.md'}")


if __name__ == "__main__":
    main()
