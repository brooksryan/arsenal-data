"""Researched-facts supplement staging builder (ADR-0004 precedence layer).

Generalizes the B008 mechanism (Brighton 0-3 Man Utd page-boundary gap) into a
reusable, config-driven builder for researched-facts supplement batches — the
named-cleanup class WI-003 calls out (WFN page-boundary gaps, pens-only LC rows,
per-case abandonment supplements). A supplement batch carries ONE citation-class
source (espn / wikipedia, NOT a scraped primary like worldfootball-net): every
row's provenance is the named source + a per-row citation string.

Each row references entities that ALREADY EXIST (a supplement fills a gap in a
collected season, it never introduces a new club/competition). Referenced
clubs/competitions are hydrated into staging from staging-or-root for FK
integrity; a referent absent from BOTH is a FATAL (supplements reference, never
create).

Usage: python build_supplements.py <config.json>
config: {batch_id, source_id, purpose_ref, source_detail, collected_by,
         rows: [{competition_id, season, round?, match_date, home_club_id,
                 away_club_id, ft_home, ft_away, aet_home?, aet_away?,
                 pens_home?, pens_away?, shootout_winner_club_id?,
                 result_type?, citation, note?}]}
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (CONFIG_DIR, RAW_DIR, ROOT_DB, STAGING_DB,
                        clear_staged_batch, connect, create_batch,
                        ensure_entity, ensure_source, match_id, utc_now_iso)


def main() -> None:
    cfg = json.loads(Path(sys.argv[1]).read_text())
    batch_id = cfg["batch_id"]
    source_id = cfg["source_id"]
    rows = cfg["rows"]
    sources = json.loads((CONFIG_DIR / "sources.json").read_text())["sources"]
    if source_id not in sources:
        raise SystemExit(f"FATAL: source {source_id!r} not in sources.json register")

    root = connect(ROOT_DB)
    stg = connect(STAGING_DB)

    def hydrate(table, pk, value):
        """Ensure an entity row is in staging (FK parent). Prefer the staging
        copy; else hydrate from root under this batch's provenance; else FATAL —
        a supplement references existing entities only."""
        if stg.execute(f"SELECT 1 FROM {table} WHERE {pk}=?", (value,)).fetchone():
            return
        r = root.execute(f"SELECT * FROM {table} WHERE {pk}=?", (value,)).fetchone()
        if r is None:
            raise SystemExit(
                f"FATAL: {table}.{pk}={value!r} absent from staging AND root —"
                f" a supplement references existing entities, never creates them")
        row = {k: r[k] for k in r.keys()}
        row["batch_id"] = batch_id
        ensure_entity(stg, table, pk, row)

    staged = []
    with stg:
        clear_staged_batch(stg, batch_id)
        ensure_source(stg, {"source_id": source_id, **sources[source_id]})
        create_batch(stg, {"batch_id": batch_id, "source_id": source_id,
                           "purpose_ref": cfg["purpose_ref"],
                           "source_detail": cfg["source_detail"],
                           "collected_at": utc_now_iso(),
                           "collected_by": cfg.get("collected_by", "data-curator")})
        def id_exists(mid):
            return bool(stg.execute("SELECT 1 FROM matches WHERE match_id=?",
                                    (mid,)).fetchone()
                        or root.execute("SELECT 1 FROM matches WHERE match_id=?",
                                        (mid,)).fetchone())
        for x in rows:
            hydrate("competitions", "competition_id", x["competition_id"])
            for club in (x["home_club_id"], x["away_club_id"]):
                hydrate("clubs", "club_id", club)
            # Bare id, matching the WFN/B008 convention (round lives in the
            # `round` column + the natural key, NOT the opaque PK); round-suffix
            # only if the bare id already collides — preserves the data-discipline
            # one-grammar property post-merge.
            mid = match_id(x["competition_id"], x["season"], x["home_club_id"],
                           x["away_club_id"], x.get("leg"), x.get("replay_no", 0),
                           x.get("restage_no", 0))
            if id_exists(mid):
                mid = match_id(x["competition_id"], x["season"], x["home_club_id"],
                               x["away_club_id"], x.get("leg"), x.get("replay_no", 0),
                               x.get("restage_no", 0), x.get("round"))
            note = (f"researched-facts supplement (historian-sourced,"
                    f" {x['citation']})"
                    + (f": {x['note']}" if x.get("note") else ""))
            stg.execute(
                "INSERT INTO matches (match_id, competition_id, season, round,"
                " stage, leg, replay_no, restage_no, match_date, home_club_id,"
                " away_club_id, ft_home, ft_away, aet_home, aet_away,"
                " pens_home, pens_away, shootout_winner_club_id, result_type,"
                " notes, batch_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mid, x["competition_id"], x["season"], x.get("round"),
                 x.get("stage"), x.get("leg"), x.get("replay_no", 0),
                 x.get("restage_no", 0), x["match_date"], x["home_club_id"],
                 x["away_club_id"], x.get("ft_home"), x.get("ft_away"),
                 x.get("aet_home"), x.get("aet_away"), x.get("pens_home"),
                 x.get("pens_away"), x.get("shootout_winner_club_id"),
                 x.get("result_type", "played"), note, batch_id))
            staged.append(mid)

    report = [f"# {batch_id} build report",
              f"source={source_id} staged={len(staged)} rows", ""]
    report += [f"- {m}" for m in staged]
    out = RAW_DIR / batch_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "build_report.md").write_text("\n".join(report))
    print("\n".join(report))
    print(f"report -> {out / 'build_report.md'}")


if __name__ == "__main__":
    main()
