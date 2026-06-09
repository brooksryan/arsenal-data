"""B018 — cohort-max DENOMINATOR-SETTER supplement (ARS-008).

Stages the genuinely-MISSING cohort-BUYER setting transfers: the uncollected
European-buyer deals (PSG/Barça/Real/Atlético as BUYER) that set or co-set a
season's Cohort-Max denominator and that NO collected-club enumeration could
ever produce (neither club is in the Big-Six collection phase). The setter is
present in root for every other season already; this batch closes the pure-
European gaps so derived-contract §1's MAX-over-collected is provably the true
cohort max (the register is the completeness guarantee, NOT the value).

RULES (Team-Lead ruling 2026-06-08):
  - to_club ∈ FULL_COHORT (the 18); seller = anyone.
  - as-sourced EUR guaranteed fee (R8 — NO conversion in root); the package is
    dual-recorded where the register strips one (guaranteed != package).
  - fee_status=disclosed, transfer_type=permanent.
  - DAY-PRECISION agreement_date (FX rule B acceptance criterion). Where the
    register gives only a window, the canonical anchor (summer->08-01 / winter->
    01-31) is used WITH fx_date_imputed=1 in notes. (None needed here — all 10
    carry a sourced day.)
  - ONLY events NOT already in root (verified pre-stage; abort if any present).
  - provenance: fee_source_id='ars-008-register' (the historian-passed register
    is the proximate carrier), fee_source_detail names the specific outlet.

Existing-player reuse: Thiago Silva (thiago-silva-1984) and João Félix
(joao-felix-1999) are already in root via OTHER moves — their ids are REUSED and
their existing rows untouched; only the new PSG/Atlético setting event is added.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, ROOT_DB, STAGING_DB, clear_staged_batch,
                        connect, create_batch, ensure_entity, ensure_source,
                        utc_now_iso)

BATCH_ID = "B018-denominator-setters"

# Each setter: player_id, full_name, birth_date, from_club_id, to_club_id,
# agreement_date (day-precision), source_season_label, guaranteed_fee (EUR),
# package_fee (EUR|None), outlet (the register's cited source for this row).
SETTERS = [
    {"player_id": "ronaldinho-1980", "full_name": "Ronaldinho",
     "birth_date": "1980-03-21", "from_club_id": "paris-saint-germain",
     "to_club_id": "fc-barcelona", "agreement_date": "2003-07-19",
     "season": "2003-04", "guaranteed_fee": 25_000_000, "package_fee": 30_000_000,
     "outlet": "FC Barcelona official '19 July 2003: Ronaldinho arrives' — "
     "'€25 million plus €5 million in variables'; UEFA corroboration.",
     "note": "2003-04 guaranteed tie partner (Beckham €25m, present-as-GBP-sale "
     "in root). Package €30m (€5m variables stripped per register)."},
    {"player_id": "samuel-eto-o-1981", "full_name": "Samuel Eto'o",
     "birth_date": "1981-03-10", "from_club_id": "rcd-mallorca",
     "to_club_id": "fc-barcelona", "agreement_date": "2004-08-13",
     "season": "2004-05", "guaranteed_fee": 24_000_000, "package_fee": None,
     "outlet": "Wikipedia / UEFA 'Barça announce Eto'o unveiling' — €24m, "
     "Mallorca/Real Madrid co-ownership three-way.",
     "note": "2004-05 cross-currency co-candidate (€24m vs Drogba £24.2m, "
     "present in root). Day 13 Aug 2004 (unveiling/announcement)."},
    {"player_id": "javier-pastore-1989", "full_name": "Javier Pastore",
     "birth_date": "1989-06-20", "from_club_id": "palermo-fc",
     "to_club_id": "paris-saint-germain", "agreement_date": "2011-08-06",
     "season": "2011-12", "guaranteed_fee": 42_000_000, "package_fee": None,
     "outlet": "France24 'PSG confirm €43 million deal for Pastore' + UEFA "
     "record-transfer note. As-sourced headline €42m.",
     "note": "2011-12 cross-currency cluster leader. TPO dual-record: as-sourced "
     "headline €42m; actual fee €39.8m (€12.5m TPO to agent's company, Palermo "
     "banked €22.8m) — recorded €42m headline per register; €39.8m-actual noted, "
     "ARS-016 TPO. NOT an add-on package — a TPO split."},
    {"player_id": "thiago-silva-1984", "full_name": "Thiago Silva",
     "birth_date": "1984-09-22", "from_club_id": "ac-milan",
     "to_club_id": "paris-saint-germain", "agreement_date": "2012-07-14",
     "season": "2012-13", "guaranteed_fee": 42_000_000, "package_fee": None,
     "outlet": "HuffPost 'Thiago Silva To PSG For €42 Million' + Wikipedia.",
     "note": "2012-13 EUR cluster (€40-42m). REUSES existing root id "
     "thiago-silva-1984 (his 2020s Chelsea move stays untouched); this is the "
     "distinct 2012 PSG BUY setting event."},
    {"player_id": "james-rodriguez-1991", "full_name": "James Rodríguez",
     "birth_date": "1991-07-12", "from_club_id": "as-monaco",
     "to_club_id": "real-madrid", "agreement_date": "2014-07-22",
     "season": "2014-15", "guaranteed_fee": 80_000_000, "package_fee": 88_000_000,
     "outlet": "France24 'Rodríguez signs €80m contract with Real Madrid'.",
     "note": "2014-15 cross-currency TIE FLOOR (vs Suárez £75m present in root). "
     "The register's landed floor: if Suárez revises toward Football Leaks' "
     "£64.98m, James €80m holds the denominator. Package €88m (variables)."},
    {"player_id": "neymar-1992", "full_name": "Neymar",
     "birth_date": "1992-02-05", "from_club_id": "fc-barcelona",
     "to_club_id": "paris-saint-germain", "agreement_date": "2017-08-03",
     "season": "2017-18", "guaranteed_fee": 222_000_000, "package_fee": None,
     "outlet": "Al Jazeera + ESPN 'Neymar signs PSG deal… triggered his €222m "
     "release clause'. Release clause paid in full — fully guaranteed, no add-ons.",
     "note": "2017-18 world record. Flat/clean (release clause in full); no "
     "package layer to strip."},
    {"player_id": "kylian-mbappe-1998", "full_name": "Kylian Mbappé",
     "birth_date": "1998-12-20", "from_club_id": "as-monaco",
     "to_club_id": "paris-saint-germain", "agreement_date": "2018-07-01",
     "season": "2018-19", "guaranteed_fee": 145_000_000, "package_fee": 180_000_000,
     "outlet": "ARS-006 spike (football-historian-verified): '€145m guaranteed + "
     "€35m = €180m package'; Sky reports €180m single obligation.",
     "note": "2018-19 setter. Permanent dated 1 Jul 2018 (a Sunday) — root stores "
     "the true day; FX rule A carries forward to Fri 29 Jun 2018, date NOT shifted "
     "in root. Cohort max on either reading (next CR9 €100m). Package €180m."},
    {"player_id": "joao-felix-1999", "full_name": "João Félix",
     "birth_date": "1999-11-10", "from_club_id": "sl-benfica",
     "to_club_id": "atletico-madrid", "agreement_date": "2019-07-03",
     "season": "2019-20", "guaranteed_fee": 126_000_000, "package_fee": None,
     "outlet": "SI 'Félix joins Atlético in €126m deal' + Sky. €30m up front + "
     "€96m instalments + €12m mediation; instalment schedule = guaranteed.",
     "note": "2019-20 near-pair leader (vs Griezmann €120m, uncollected — NOT a "
     "co-candidate to collect, it's a Barça buy also missing but the register "
     "lands Félix as setter; Griezmann is the stability floor, see MAX table). "
     "REUSES root id joao-felix-1999 (Chelsea/Milan loans untouched); the 2019 "
     "Atlético BUY setting event. Instalment-not-add-on, no package strip."},
    {"player_id": "jude-bellingham-2003", "full_name": "Jude Bellingham",
     "birth_date": "2003-06-29", "from_club_id": "borussia-dortmund",
     "to_club_id": "real-madrid", "agreement_date": "2023-06-14",
     "season": "2023-24", "guaranteed_fee": 103_000_000, "package_fee": 133_900_000,
     "outlet": "CBS Sports '€103 million deal' (announced 14 June 2023).",
     "note": "2023-24 cross-currency co-candidate (€103m vs the GBP tie Rice="
     "Caicedo £100m, both present in root). Nominal trap: €103m > £100m but "
     "~£88m post-FX — landed to prove the GBP pair tops. Package €133.9m."},
    {"player_id": "khvicha-kvaratskhelia-2001", "full_name": "Khvicha Kvaratskhelia",
     "birth_date": "2001-02-12", "from_club_id": "ssc-napoli",
     "to_club_id": "paris-saint-germain", "agreement_date": "2025-01-17",
     "season": "2024-25", "guaranteed_fee": 70_000_000, "package_fee": 80_000_000,
     "outlet": "CBS Sports 'PSG announce Khvicha Kvaratskhelia transfer for over "
     "€72 million' (winter, 17 Jan 2025).",
     "note": "2024-25 EUR runner-up (~€70m vs Álvarez €75m present-as-GBP-sale "
     "£64.4m in root). FX-stability co-candidate. Package ~€80m."},
]


def main():
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    root = connect(ROOT_DB)
    stg = connect(STAGING_DB)

    # ---- pre-stage verification: the SETTING event must be absent from root ----
    cohort = {r["club_id"] for r in root.execute("SELECT club_id FROM clubs")}
    problems = []
    for s in SETTERS:
        ev = root.execute(
            "SELECT transfer_id FROM transfers WHERE player_id=? AND to_club_id=?",
            (s["player_id"], s["to_club_id"])).fetchone()
        if ev is not None:
            problems.append(f"DUPLICATE: {s['player_id']}->{s['to_club_id']} "
                            f"already in root as {ev['transfer_id']}")
        if s["to_club_id"] not in cohort:
            problems.append(f"BUYER CLUB MISSING from root.clubs: {s['to_club_id']}")
        if s["from_club_id"] not in cohort:
            problems.append(f"SELLER CLUB MISSING from root.clubs: {s['from_club_id']}")
    if problems:
        raise SystemExit("FATAL: pre-stage check failed:\n  " + "\n  ".join(problems))

    rows = []
    for s in SETTERS:
        tid = f"{s['player_id']}~{s['to_club_id']}~{s['agreement_date']}~permanent"
        rows.append({
            "transfer_id": tid, "player_id": s["player_id"],
            "from_club_id": s["from_club_id"], "to_club_id": s["to_club_id"],
            "agreement_date": s["agreement_date"],
            "source_season_label": s["season"], "transfer_type": "permanent",
            "guaranteed_fee": s["guaranteed_fee"], "guaranteed_fee_currency": "EUR",
            "package_fee": s["package_fee"],
            "package_fee_currency": "EUR" if s["package_fee"] else None,
            "loan_fee": None, "loan_fee_currency": None, "fee_status": "disclosed",
            "linked_transfer_id": None, "tpo": 0, "payee": None,
            "accounting_valuation": 0, "fee_source_id": "ars-008-register",
            "fee_source_detail": s["outlet"],
            "notes": f"{BATCH_ID}: cohort-max denominator setter (ARS-008 register, "
            f"historian completeness-gate PASSED); EUR as-sourced (R8, no convert); "
            f"{s['note']}",
            "batch_id": BATCH_ID})

    with stg:
        clear_staged_batch(stg, BATCH_ID)
        ensure_source(stg, {"source_id": "ars-008-register",
                            **sources["ars-008-register"]})
        if stg.execute("SELECT 1 FROM collection_batches WHERE batch_id=?",
                       (BATCH_ID,)).fetchone() is None:
            create_batch(stg, {
                "batch_id": BATCH_ID, "source_id": "ars-008-register",
                "purpose_ref": "chart-intent-4",
                "source_detail": "ARS-008 cohort-max denominator setters — the "
                "genuinely-missing uncollected-European-buyer setting transfers "
                "(PSG/Barça/Real/Atlético buys) that close the pure-European "
                "denominator gaps; as-sourced EUR guaranteed, day-precision dates.",
                "collected_at": utc_now_iso(), "collected_by": "data-curator"})

        # hydrate clubs from root (all exist — verified above)
        for cid in sorted({r["from_club_id"] for r in rows}
                          | {r["to_club_id"] for r in rows}):
            rc = root.execute("SELECT * FROM clubs WHERE club_id=?", (cid,)).fetchone()
            ensure_entity(stg, "clubs", "club_id",
                          {**{k: rc[k] for k in rc.keys()}, "batch_id": BATCH_ID})

        # players: reuse existing root row identically, else mint from the setter
        existing_pids = set()
        for s in SETTERS:
            rp = root.execute("SELECT * FROM players WHERE player_id=?",
                              (s["player_id"],)).fetchone()
            if rp is not None:
                ensure_entity(stg, "players", "player_id",
                              {**{k: rp[k] for k in rp.keys()}, "batch_id": BATCH_ID})
                existing_pids.add(s["player_id"])
            else:
                ensure_entity(stg, "players", "player_id",
                              {"player_id": s["player_id"], "full_name": s["full_name"],
                               "birth_date": s["birth_date"], "batch_id": BATCH_ID})

        for r in rows:
            cols = list(r.keys())
            stg.execute(f"INSERT INTO transfers ({', '.join(cols)})"
                        f" VALUES ({', '.join('?' for _ in cols)})",
                        tuple(r[c] for c in cols))

    print(f"staged {len(rows)} B018 denominator setters")
    print(f"  reused existing root player ids: {sorted(existing_pids)}")
    for r in rows:
        print(f"  {r['source_season_label']} {r['player_id']:24s} -> "
              f"{r['to_club_id']:20s} €{r['guaranteed_fee']:,} "
              f"(pkg €{r['package_fee']:,} )" if r['package_fee'] else
              f"  {r['source_season_label']} {r['player_id']:24s} -> "
              f"{r['to_club_id']:20s} €{r['guaranteed_fee']:,}")


if __name__ == "__main__":
    main()
