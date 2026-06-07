"""B005 ceapi fetch — TM per-player transfer histories for resolved ids.

Committed source: transfermarkt-ceapi (spike ARS-006 conditions: ≤10
req/min with jitter; event skeleton + baseline only). Input: B005
identity_resolution.json (statuses spine / dump-dob / dump-unique).

Per player: GET /ceapi/transferHistory/list/{tm_id} → raw snapshot at
data/raw/B005-ars-fees/ceapi/{tm_id}.json. Resumable (existing snapshots
skipped). Pace: ~6.5 s ± 1.5 s between live requests ≈ 9/min.

FETCH-TIME NAMESAKE CONFIRMATION: a correctly-resolved player's history
must contain ≥1 event touching Arsenal (TM verein id 11 — verified from
the spike's captured Walcott/Pépé responses). Histories with no Arsenal
event mean the id resolution matched the wrong person (B003's Vieira
class) — flagged loud in fetch_report.md, NEVER staged.

Writes fetch_report.md with per-player confirmation status.
"""
import json
import random
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.tm_history import parse_history
from lib.common import RAW_DIR

OUT_DIR = RAW_DIR / "B005-ars-fees"
CEAPI_DIR = OUT_DIR / "ceapi"
# Arsenal FAMILY verein ids: senior, Reserves, U18, Youth — academy players'
# histories run through youth sides with their own ids (76/215 in the first
# run were family-only; the senior-only rule misflagged them all). Arsenal
# Tula (3729) deliberately EXCLUDED — the Russian club name-collides; zero
# players confirm via Tula alone (verified offline).
ARSENAL_FAMILY = {"11", "9249", "5679", "50683"}
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
      " (KHTML, like Gecko) Chrome/125.0 Safari/537.36")


def fetch_one(tm_id: str) -> dict:
    url = f"https://www.transfermarkt.com/ceapi/transferHistory/list/{tm_id}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def confirm(payload: dict, expected_tm_id: str) -> dict:
    parsed = parse_history(payload)
    arsenal_events = [
        e for e in parsed["events"] + parsed["skipped"]
        if {e["from_club"]["tm_club_id"],
            e["to_club"]["tm_club_id"]} & ARSENAL_FAMILY]
    id_ok = parsed["tm_player_id"] in (expected_tm_id, None)
    return {"arsenal_events": len(arsenal_events),
            "total_events": len(parsed["events"]),
            "response_id_matches": id_ok,
            "confirmed": bool(arsenal_events) and id_ok}


def main() -> None:
    CEAPI_DIR.mkdir(parents=True, exist_ok=True)
    resolution = json.loads((OUT_DIR / "identity_resolution.json").read_text())
    targets = {v["tm_id"]: name for name, v in resolution.items()
               if v["status"] in ("spine", "dump-dob", "dump-unique")}
    print(f"targets: {len(targets)} resolved ids")

    report, fetched, skipped, failed = [], 0, 0, []
    for i, (tm_id, name) in enumerate(sorted(targets.items(),
                                             key=lambda kv: kv[1])):
        path = CEAPI_DIR / f"{tm_id}.json"
        if path.exists():
            payload = json.loads(path.read_text())
            skipped += 1
        else:
            try:
                payload = fetch_one(tm_id)
            except Exception as exc:  # noqa: BLE001 — recorded, run continues
                failed.append((name, tm_id, str(exc)))
                report.append(f"- FAIL-FETCH {name} (tm:{tm_id}): {exc}")
                time.sleep(6.5 + random.uniform(-1.5, 1.5))
                continue
            path.write_text(json.dumps(payload, ensure_ascii=False))
            fetched += 1
            time.sleep(6.5 + random.uniform(-1.5, 1.5))
        c = confirm(payload, tm_id)
        status = "OK" if c["confirmed"] else "NAMESAKE-SUSPECT"
        report.append(f"- {status} {name} (tm:{tm_id}):"
                      f" {c['arsenal_events']}/{c['total_events']} Arsenal events")
        if (i + 1) % 25 == 0:
            print(f"progress: {i + 1}/{len(targets)}"
                  f" (fetched {fetched}, cached {skipped}, failed {len(failed)})")

    suspects = [line for line in report if "NAMESAKE-SUSPECT" in line]
    head = [f"# B005 ceapi fetch report",
            f"targets={len(targets)} fetched={fetched} cached={skipped}"
            f" fetch-failures={len(failed)} namesake-suspects={len(suspects)}",
            ""]
    (OUT_DIR / "fetch_report.md").write_text("\n".join(head + sorted(report)))
    print(f"done: fetched={fetched} cached={skipped} failed={len(failed)}"
          f" namesake-suspects={len(suspects)}")
    print(f"report -> {OUT_DIR / 'fetch_report.md'}")


if __name__ == "__main__":
    main()
