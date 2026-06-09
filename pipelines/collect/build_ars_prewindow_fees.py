"""WI-010 — bounded pre-window fee fill (ADR-0005) for the Arsenal 2006-07 squad.

Stages the into-Arsenal Transfer Event for every 2006-07 match-squad player whose
arrival PREDATES the Coverage Window (before 2003-07-01) and has no into-Arsenal
event in root — so Starting XI / Squad Cost reflects real money (ADR-0005). This
is the BOUNDED slice ARS-010 absorbs (the players who survived into a 2006-07
lineup), NOT the full ARS-011 enumeration.

Two classes, both AS-SOURCED (zero inference):
  - PAID pre-window arrival -> transfer_type=permanent, the as-sourced fee +
    currency + day-precision agreement_date, fee_status=disclosed (outlet-sourced
    where the cell was undisclosed -> fee_status follows the record).
  - ACADEMY graduate -> transfer_type=academy-promotion, fee_status='academy',
    guaranteed_fee 0.0 (a SOURCED 0, never a gap; G1 golden case).
Free/end-of-contract pre-window arrivals would be fee_status='free', 0.0 (none in
this bounded slice). Seller clubs minted with researched country where absent.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, ROOT_DB, STAGING_DB, clear_staged_batch,
                        connect, create_batch, ensure_entity, ensure_source,
                        utc_now_iso)

BATCH_ID = "B022-ars-prewindow-fees"
ARSENAL = "arsenal"

# Minted seller clubs (researched country, ADR-0005 class).
NEW_CLUBS = {
    "halmstads-bk": ("Halmstads BK", "SWE"),
    "asec-mimosas": ("ASEC Mimosas", "CIV"),
}

# PAID pre-window arrivals — as-sourced fee, day-precision date, outlet.
PAID = [
    {"player_id": "thierry-henry-1977", "from": "juventus",
     "date": "1999-08-03", "fee": 11_000_000, "cur": "GBP",
     "src": "Arsenal 1999 record signing from Juventus, reported ~£11m "
     "(Arsenal.com history / contemporaneous BBC).", "status": "undisclosed"},
    {"player_id": "freddie-ljungberg-1977", "from": "halmstads-bk",
     "date": "1998-09-19", "fee": 3_000_000, "cur": "GBP",
     "src": "Ljungberg from Halmstads BK, Sep 1998, reported ~£3m.",
     "status": "undisclosed"},
    {"player_id": "lauren-1977", "from": "rcd-mallorca",
     "date": "2000-05-25", "fee": 7_200_000, "cur": "GBP",
     "src": "Lauren from RCD Mallorca, May 2000, reported ~£7.2m.",
     "status": "undisclosed"},
    {"player_id": "kolo-toure-1981", "from": "asec-mimosas",
     "date": "2002-02-01", "fee": 150_000, "cur": "GBP",
     "src": "Touré from ASEC Mimosas, Feb 2002, reported ~£150k.",
     "status": "undisclosed"},
    {"player_id": "pascal-cygan-1974", "from": "lille-osc",
     "date": "2002-07-26", "fee": 2_000_000, "cur": "GBP",
     "src": "Cygan from Lille OSC, Jul 2002, reported ~£2m.",
     "status": "undisclosed"},
    {"player_id": "gilberto-silva-1976", "from": "clube-atletico-mineiro",
     "date": "2002-08-08", "fee": 4_500_000, "cur": "GBP",
     "src": "Gilberto Silva from Atlético Mineiro, Aug 2002, reported ~£4.5m.",
     "status": "undisclosed"},
]

# ACADEMY graduates — sourced 0, academy-promotion (G1 golden case). from=to.
# Dated YYYY-07-01 of the season they joined the senior squad (the existing
# academy-promotion convention in root), so the spell resolves on/before every
# 2006-07 kickoff (G2 temporal scoping). All first appear in 2006-07; the two
# established names (Aliadière 2001-02 debut, Justin Hoyte 2003-04) promoted
# earlier — dated to their first senior season.
ACADEMY = [
    ("jeremie-aliadiere-1983", "2001-07-01", "01/02"),
    ("justin-hoyte-1984", "2003-07-01", "03/04"),
    ("gavin-hoyte-1990", "2006-07-01", "06/07"),
    ("joe-o-cearuill-1987", "2006-07-01", "06/07"),
    ("kieran-gibbs-1989", "2006-07-01", "06/07"),
    ("mark-randall-1989", "2006-07-01", "06/07"),
]


def main():
    root = connect(ROOT_DB)
    stg = connect(STAGING_DB)
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]

    # verify no into-Arsenal event already in root (no duplication)
    rows = []
    for p in PAID:
        dup = root.execute(
            "SELECT transfer_id FROM transfers WHERE player_id=? AND to_club_id=?"
            " AND transfer_type='permanent'", (p["player_id"], ARSENAL)).fetchone()
        if dup:
            raise SystemExit(f"FATAL: {p['player_id']} already has an into-Arsenal"
                             f" permanent event ({dup['transfer_id']})")
        tid = f"{p['player_id']}~{ARSENAL}~{p['date']}~permanent"
        rows.append({
            "transfer_id": tid, "player_id": p["player_id"],
            "from_club_id": p["from"], "to_club_id": ARSENAL,
            "agreement_date": p["date"], "source_season_label": None,
            "transfer_type": "permanent", "guaranteed_fee": p["fee"],
            "guaranteed_fee_currency": p["cur"], "package_fee": None,
            "package_fee_currency": None, "loan_fee": None, "loan_fee_currency": None,
            "fee_status": p["status"], "linked_transfer_id": None, "tpo": 0,
            "payee": None, "accounting_valuation": 0,
            "fee_source_id": "wikipedia", "fee_source_detail": p["src"],
            "notes": f"{BATCH_ID}: ADR-0005 bounded pre-window fee fill (Arsenal "
            f"2006-07 squad); as-sourced outlet figure, fee_status={p['status']}.",
            "batch_id": BATCH_ID})
    for pid, adate, season in ACADEMY:
        dup = root.execute(
            "SELECT transfer_id FROM transfers WHERE player_id=? AND to_club_id=?"
            " AND transfer_type='academy-promotion'", (pid, ARSENAL)).fetchone()
        if dup:
            raise SystemExit(f"FATAL: {pid} already has an academy-promotion event")
        tid = f"{pid}~{ARSENAL}~{adate}~academy-promotion"
        rows.append({
            "transfer_id": tid, "player_id": pid, "from_club_id": ARSENAL,
            "to_club_id": ARSENAL, "agreement_date": adate,
            "source_season_label": season, "transfer_type": "academy-promotion",
            "guaranteed_fee": 0.0, "guaranteed_fee_currency": "GBP",
            "package_fee": None, "package_fee_currency": None, "loan_fee": None,
            "loan_fee_currency": None, "fee_status": "academy",
            "linked_transfer_id": None, "tpo": 0, "payee": None,
            "accounting_valuation": 0, "fee_source_id": "wikipedia",
            "fee_source_detail": "Arsenal academy graduate — sourced 0 "
            "(academy-promotion), G1 golden case.",
            "notes": f"{BATCH_ID}: ADR-0005 academy graduate, sourced 0.0 "
            "(never a gap, R5).", "batch_id": BATCH_ID})

    with stg:
        clear_staged_batch(stg, BATCH_ID)
        ensure_source(stg, {"source_id": "wikipedia", **sources["wikipedia"]})
        if stg.execute("SELECT 1 FROM collection_batches WHERE batch_id=?",
                       (BATCH_ID,)).fetchone() is None:
            create_batch(stg, {"batch_id": BATCH_ID, "source_id": "wikipedia",
                               "purpose_ref": "chart-intent-2-3",
                               "source_detail": "ADR-0005 bounded pre-window fee "
                               "fill — into-Arsenal arrival events for 2006-07 "
                               "squad players who arrived before the Coverage "
                               "Window; as-sourced fees, academy graduates = "
                               "sourced 0.", "collected_at": utc_now_iso(),
                               "collected_by": "data-curator"})
        # mint seller clubs absent from root
        for cid, (name, country) in NEW_CLUBS.items():
            if root.execute("SELECT 1 FROM clubs WHERE club_id=?", (cid,)).fetchone():
                continue
            ensure_entity(stg, "clubs", "club_id",
                          {"club_id": cid, "canonical_name": name,
                           "country": country, "batch_id": BATCH_ID})
        # hydrate seller clubs that DO exist + Arsenal + players
        need_clubs = {r["from_club_id"] for r in rows} | {ARSENAL}
        for cid in sorted(need_clubs):
            if cid in NEW_CLUBS:
                continue
            rc = root.execute("SELECT * FROM clubs WHERE club_id=?", (cid,)).fetchone()
            if rc:
                ensure_entity(stg, "clubs", "club_id",
                              {**{k: rc[k] for k in rc.keys()}, "batch_id": BATCH_ID})
        for pid in sorted({r["player_id"] for r in rows}):
            rp = root.execute("SELECT * FROM players WHERE player_id=?", (pid,)).fetchone()
            if rp:
                ensure_entity(stg, "players", "player_id",
                              {**{k: rp[k] for k in rp.keys()}, "batch_id": BATCH_ID})
            # (Gavin Hoyte is staged by B021; here all 12 already exist in root or B021)
        for r in rows:
            cols = list(r.keys())
            stg.execute(f"INSERT INTO transfers ({', '.join(cols)})"
                        f" VALUES ({', '.join(':'+c for c in cols)})", r)

    print(f"staged {len(rows)} pre-window fee events "
          f"({len(PAID)} paid arrivals + {len(ACADEMY)} academy graduates)")
    for p in PAID:
        print(f"  PAID  {p['player_id']:24s} <- {p['from']:22s} {p['date']} "
              f"{p['cur']} {p['fee']:,} [{p['status']}]")
    for pid, adate, _ in ACADEMY:
        print(f"  ACAD  {pid:24s} {adate} sourced 0.0 [academy]")


if __name__ == "__main__":
    main()
