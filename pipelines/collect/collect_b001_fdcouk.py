"""B001 — Arsenal 2006-07 Premier League results from football-data.co.uk.

Source: https://www.football-data.co.uk/mmz4281/0607/E0.csv (league only, free
with acknowledgement; see .excn/research/source-evaluation.md).
Named purpose: chart-intent-1.
Stages into data/staging/staging.sqlite; commits nothing to root.
"""
import csv
import io
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (RAW_DIR, STAGING_DB, clear_staged_batch, connect,
                        create_batch, ensure_entity, ensure_source, load_club_map,
                        match_id, resolve_club, utc_now_iso)

BATCH_ID = "B001-ars-200607-league"
SOURCE_ID = "football-data-couk"
CSV_URL = "https://www.football-data.co.uk/mmz4281/0607/E0.csv"
SEASON = "2006-07"
COMPETITION = "eng-premier-league"

SOURCE_ROW = {
    "source_id": SOURCE_ID,
    "name": "football-data.co.uk",
    "url": "https://www.football-data.co.uk/",
    "license": "free-with-acknowledgement",
    "access_method": "bulk-csv",
}


def iso_date(ddmmyy: str) -> str:
    d, m, y = ddmmyy.strip().split("/")
    year = int(y)
    if year < 100:  # two-digit years in fd.co.uk files
        year += 2000 if year < 90 else 1900
    return f"{year:04d}-{int(m):02d}-{int(d):02d}"


def main() -> None:
    raw_dir = RAW_DIR / BATCH_ID
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / "E0-0607.csv"

    if raw_path.exists():
        data = raw_path.read_bytes()
        print(f"raw snapshot already present: {raw_path}")
    else:
        req = urllib.request.Request(CSV_URL, headers={"User-Agent": "arsenal-data-pipeline"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        raw_path.write_bytes(data)
        print(f"downloaded {len(data)} bytes -> {raw_path}")

    club_map = load_club_map()
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    ars_rows = [r for r in rows if "Arsenal" in (r.get("HomeTeam"), r.get("AwayTeam"))]
    if len(ars_rows) != 38:
        raise SystemExit(f"FATAL: expected 38 Arsenal league rows, parsed {len(ars_rows)}")

    conn = connect(STAGING_DB)
    try:
        with conn:
            clear_staged_batch(conn, BATCH_ID)
            ensure_source(conn, SOURCE_ROW)
            create_batch(conn, {
                "batch_id": BATCH_ID,
                "source_id": SOURCE_ID,
                "purpose_ref": "chart-intent-1",
                "source_detail": CSV_URL,
                "collected_at": utc_now_iso(),
                "collected_by": "data-curator",
            })
            comp = club_map["competitions"][COMPETITION]
            ensure_entity(conn, "competitions", "competition_id",
                          {"competition_id": COMPETITION, **comp, "batch_id": BATCH_ID})

            for r in ars_rows:
                pairs = []
                for name in (r["HomeTeam"], r["AwayTeam"]):
                    cid = resolve_club(club_map, SOURCE_ID, name)
                    cinfo = club_map["clubs"][cid]
                    ensure_entity(conn, "clubs", "club_id",
                                  {"club_id": cid, "canonical_name": cinfo["canonical_name"],
                                   "country": cinfo["country"], "batch_id": BATCH_ID})
                    conn.execute(
                        "INSERT OR IGNORE INTO club_aliases (club_id, alias, source_id, batch_id)"
                        " VALUES (?,?,?,?)", (cid, name, SOURCE_ID, BATCH_ID))
                    pairs.append(cid)
                home, away = pairs
                conn.execute(
                    "INSERT INTO matches (match_id, competition_id, season, round, leg,"
                    " replay_no, match_date, home_club_id, away_club_id, ft_home, ft_away,"
                    " aet_home, aet_away, pens_home, pens_away, shootout_winner_club_id,"
                    " result_type, notes, batch_id)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,NULL,'played',NULL,?)",
                    (match_id(COMPETITION, SEASON, home, away), COMPETITION, SEASON,
                     None, None, 0, iso_date(r["Date"]), home, away,
                     int(r["FTHG"]), int(r["FTAG"]), BATCH_ID))
        print(f"staged {len(ars_rows)} matches under {BATCH_ID}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
