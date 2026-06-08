"""B012 — supplement the B005 absent class as wiki-sourced Transfer Events.

The D-019 re-collection (corrected, CC0-free path). Inputs already produced:
  - unresolved_in_window.json : the 135 dropped in-window movements (guard)
  - direct_resolution.json    : wiki_target -> DOB -> player_id (CC0-free resolver)
  - B004 enumeration.json     : fee/counterparty/date/type per movement (wikipedia)

Builds ONE batch B012-ars-transfer-events-supplement, source 'wikipedia':
identity + DOB from the wiki_target article, fee/counterparty/date/type from the
B004 wiki enumeration, per-row wiki citation. Only wiki-dob-resolved players are
staged; no-article players are NOT here (explicit b005_overrides 'identity_waivers',
loud). Counterparty clubs are resolved to existing root/club_map ids; genuinely
new clubs are created with a researched country (ADR-0005 class, historian-verified)
and listed in the build report. Nothing computed; fees as-sourced (R8 no convert).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, slugify, utc_now_iso)

BATCH_ID = "B012-ars-transfer-events-supplement"
OUT = RAW_DIR / "B005-ars-fees"
ARSENAL = "arsenal"
WINDOW_LO, WINDOW_HI = "2003-07-01", "2026-06-01"

# Countries for genuinely-new counterparty clubs (ADR-0005 researched-facts;
# historian-verified at the gate). English clubs default to ENG below.
COUNTRY = {
    "Associação Académica de Coimbra – O.A.F.": "POR",
    "Clube Atlético Paranaense": "BRA", "Clube de Regatas do Flamengo": "BRA",
    "Cruzeiro Esporte Clube": "BRA", "Sport Club Corinthians Paulista": "BRA",
    "FC Lausanne-Sport": "SUI", "Fenerbahçe S.K. (football)": "TUR",
    "IF Fram Larvik": "NOR", "Independiente del Valle": "ECU",
    "K.V. Oostende": "BEL", "Kilmarnock F.C.": "SCO", "Panathinaikos F.C.": "GRE",
    "Portland Timbers": "USA", "RC Celta de Vigo": "ESP", "SV Werder Bremen": "GER",
    "AS Monaco FC": "FRA",
}


def main() -> None:
    res = json.loads((OUT / "direct_resolution.json").read_text())
    dropped = json.loads((OUT / "unresolved_in_window.json").read_text())
    enum = json.loads((RAW_DIR / "B004-ars-enumeration-wiki" / "enumeration.json").read_text())
    cm = json.loads((CONFIG_DIR / "club_map.json").read_text())
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    wiki_alias = cm["aliases"].get("wikipedia", {})
    deferred = set(json.loads((CONFIG_DIR / "b005_overrides.json").read_text())
                   .get("out_of_window_excluded", []))   # D-013: resolvable but out-of-window

    root = connect(ROOT_DB)
    root_by_name = {r["canonical_name"]: r["club_id"]
                    for r in root.execute("SELECT canonical_name, club_id FROM clubs")}

    def _suffix_strip(s):
        return re.sub(r"\s+", " ",
                      re.sub(r"\s*\b(F\.?C\.?|A\.?F\.?C\.?|S\.?K\.?|C\.?F\.?)\b\.?\s*$",
                             "", s or "")).strip()
    root_by_norm = {_suffix_strip(r["canonical_name"]): r["club_id"]
                    for r in root.execute("SELECT canonical_name, club_id FROM clubs")}

    new_clubs = {}   # club_id -> (canonical_name, country)

    def resolve_club(target):
        if not target:
            return None
        if target in wiki_alias:
            return wiki_alias[target]
        if target in root_by_name:
            return root_by_name[target]
        st = _suffix_strip(target)
        if st in root_by_norm:
            return root_by_norm[st]
        # genuinely new club: parenthetical-stripped canonical + slug (B003
        # slug-hygiene; "Fenerbahçe S.K. (football)" -> "Fenerbahçe S.K." /
        # fenerbahce-s-k), ENG default for English lower-league youth
        # destinations, country flagged for historian (ADR-0005)
        name_np = re.sub(r"\s*\(.*?\)\s*", " ", target).strip()
        cid = slugify(name_np)
        new_clubs[cid] = (name_np, COUNTRY.get(target, "ENG"))
        return cid

    st_by_key = {k: v["status"] for k, v in res.items()}
    pid_by_key = {k: v for k, v in res.items()}

    def keyof(d):
        return d.get("wiki_target") or d["player_display"]

    emap = {}
    for season, data in enum.items():
        for direction in ("in", "out"):
            for m in data[direction]:
                emap[(season, direction, m["player"]["display"])] = m

    players, transfers, skipped, deferred_evs = {}, [], [], []
    for d in dropped:
        key = keyof(d)
        if st_by_key.get(key) != "wiki-dob":
            continue   # no-article waivers handled separately
        rv = pid_by_key[key]
        m = emap.get((d["season"], d["direction"], d["player_display"]), {})
        pid = rv["player_id"]
        if d["player_display"] in deferred:   # D-013: out-of-window-excluded (resolvable)
            deferred_evs.append(f"{d['player_display']} {d['season']}/{d['direction']}")
            continue
        full_name = re.sub(r"\s*\(.*?\)\s*", "", rv["wiki_target"]).strip()
        players[pid] = {"full_name": full_name, "birth_date": rv.get("dob")}

        cpty = (m.get("counterparty") or {}).get("target")
        cpty_id = resolve_club(cpty)
        if cpty_id is None:
            skipped.append(f"{pid} {d['season']}/{d['direction']}: no counterparty")
            continue
        from_id, to_id = ((cpty_id, ARSENAL) if d["direction"] == "in"
                          else (ARSENAL, cpty_id))
        mt = (m.get("movement_type") or "").lower()
        ttype = ("loan" if "loan" in mt else "permanent")
        fee = m.get("fee", {})
        kind = fee.get("kind")
        revid = enum[d["season"]].get("revid")
        cite = (m.get("citations") or [None])[0]
        g = gc = None
        fee_status = "not_stated"
        if kind == "amount":
            g, gc, fee_status = fee.get("amount"), fee.get("currency"), "disclosed"
        elif kind == "undisclosed":
            fee_status = "undisclosed"
        elif kind in ("free", "swap_free", "end_of_contract"):
            fee_status = "free"
        date = m.get("transfer_date")
        tid = f"{pid}~{to_id}~{date or d['season']}~{ttype}"
        transfers.append({
            "transfer_id": tid, "player_id": pid, "from_club_id": from_id,
            "to_club_id": to_id, "agreement_date": date,
            "source_season_label": d["season"], "transfer_type": ttype,
            "guaranteed_fee": g, "guaranteed_fee_currency": gc,
            "package_fee": None, "package_fee_currency": None,
            "loan_fee": None, "loan_fee_currency": None, "fee_status": fee_status,
            "linked_transfer_id": None, "tpo": 0, "payee": None,
            "accounting_valuation": 0,
            "fee_source_id": "wikipedia" if kind in ("amount", "undisclosed", "free", "end_of_contract", "swap_free") else None,
            "fee_source_detail": (f"B004 wiki enumeration revid {revid}"
                                  + (f"; cites {cite}" if cite else "")
                                  + f"; D-019 absent-class supplement (wiki_target identity)"),
            "notes": f"D-019 supplement: wiki-enumerated event, identity+DOB from wiki_target article ({rv['wiki_target']}); fee as-sourced from B004 ({fee.get('raw')})"})

    # dedup by the ux_transfers_natural key: the wiki enumeration lists some
    # events twice (same departure in two season articles; a row repeated in
    # one article) — one Transfer Event = one row. Keep first, count loud.
    seen, deduped, dupes = set(), [], []
    for t in transfers:
        nk = (t["player_id"], t["to_club_id"], t["agreement_date"] or "",
              t["source_season_label"] if t["agreement_date"] is None else "",
              t["transfer_type"])
        if nk in seen:
            dupes.append(t["transfer_id"])
            continue
        seen.add(nk)
        deduped.append(t)
    transfers = deduped

    stg = connect(STAGING_DB)
    with stg:
        clear_staged_batch(stg, BATCH_ID)
        ensure_source(stg, {"source_id": "wikipedia", **sources["wikipedia"]})
        create_batch(stg, {"batch_id": BATCH_ID, "source_id": "wikipedia",
                           "purpose_ref": "chart-intents-2-4",
                           "source_detail": "D-019 absent-class re-collection: Arsenal"
                           " in-window Transfer Events the CC0-gated resolver dropped,"
                           " re-resolved CC0-free via the wiki_target article (identity+DOB)"
                           " + B004 wiki enumeration (fee/date/counterparty/type).",
                           "collected_at": utc_now_iso(), "collected_by": "data-curator"})

        def hydrate(table, pk, value):
            r = root.execute(f"SELECT * FROM {table} WHERE {pk}=?", (value,)).fetchone()
            if r is None:
                return False
            ensure_entity(stg, table, pk, {**{k: r[k] for k in r.keys()},
                                           "batch_id": BATCH_ID})
            return True

        for cid, (name, country) in new_clubs.items():
            if not hydrate("clubs", "club_id", cid):
                ensure_entity(stg, "clubs", "club_id",
                              {"club_id": cid, "canonical_name": name,
                               "country": country, "batch_id": BATCH_ID})
        needed = ({t["from_club_id"] for t in transfers if t["from_club_id"]}
                  | {t["to_club_id"] for t in transfers})
        for cid in sorted(needed):
            hydrate("clubs", "club_id", cid)
        for pid, p in players.items():
            if not hydrate("players", "player_id", pid):
                ensure_entity(stg, "players", "player_id",
                              {"player_id": pid, "full_name": p["full_name"],
                               "birth_date": p["birth_date"], "batch_id": BATCH_ID})
        for t in transfers:
            cols = list(t.keys())
            stg.execute(f"INSERT INTO transfers ({', '.join(cols)}, batch_id)"
                        f" VALUES ({', '.join('?' for _ in cols)}, ?)",
                        tuple(t[c] for c in cols) + (BATCH_ID,))

    report = [f"# {BATCH_ID} build report (D-019 absent-class re-collection)", "",
              f"transfers={len(transfers)} players={len(players)}"
              f" new-clubs-created={len(new_clubs)} skipped={len(skipped)}"
              f" cross-season-dupes-merged={len(dupes)} window-deferred={len(deferred_evs)}",
              f"source=wikipedia (identity+DOB from wiki_target article; fee/date/"
              f"counterparty/type from B004 enumeration)", "",
              "## new counterparty clubs created (historian: verify country):"]
    report += [f"- {cid}: {name} ({country})" for cid, (name, country) in sorted(new_clubs.items())]
    report.append("\n## transfers (per-row, for historian accuracy review):")
    for t in sorted(transfers, key=lambda x: (x["agreement_date"] or x["source_season_label"])):
        report.append(f"- [{t['agreement_date'] or t['source_season_label']}]"
                      f" {t['player_id']} {t['from_club_id']}->{t['to_club_id']}"
                      f" {t['transfer_type']} {t['fee_status']}"
                      f" {t['guaranteed_fee'] or ''}{t['guaranteed_fee_currency'] or ''}"
                      f" | {t['notes']}")
    (RAW_DIR / BATCH_ID).mkdir(parents=True, exist_ok=True)
    (RAW_DIR / BATCH_ID / "build_report.md").write_text("\n".join(report))
    print("\n".join(report[:6]))
    print(f"report -> {RAW_DIR / BATCH_ID / 'build_report.md'}")


if __name__ == "__main__":
    main()
