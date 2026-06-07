"""Parser for Transfermarkt ceapi transferHistory responses (ARS-005).

Pure functions, offline-testable against the spike's captured responses
(.excn/tmp/spikes/{walcott,mbappe,tevez,caicedo,pepe}_th.json).

TM is EVENT SKELETON + BASELINE ONLY (spike ARS-006): rows, dates, club
endpoints, and a baseline fee string. Guaranteed/Package attribution and
structured-deal encoding come from the outlet layer, applied by the
collector under the precedence order — never here.

Collection policy encoded here (named decisions):
- 'End of loan' rows are SKIPPED — no named purpose needs them; lineups
  define squad presence (ruling recorded at transfer-schema adoption).
- Rows TO a special pseudo-club (Retired, Without Club) are SKIPPED —
  retirements/releases are not Transfer Events; a subsequent signing row
  carries the reality.
- Rows FROM a special pseudo-club yield from_club = None (unattached
  arrival — free agents; gaps-stay-gaps NULL, not a fake club row).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect.fee_grammar import parse_fee

_PLAYER_ID_RE = re.compile(r"/spieler/(\d+)/")
_CLUB_ID_RE = re.compile(r"/verein/(\d+)/")
_TRANSFER_ID_RE = re.compile(r"/transfer_id/(\d+)")


def _club(side: dict) -> dict:
    href = side.get("href") or ""
    m = _CLUB_ID_RE.search(href)
    return {
        "name": (side.get("clubName") or "").strip(),
        "tm_club_id": m.group(1) if m else None,
        "special": bool(side.get("isSpecial")),
    }


def parse_history(payload: dict) -> dict:
    """ceapi JSON -> {'tm_player_id', 'events': [...], 'skipped': [...]}.

    Each event: tm_transfer_id, date (ISO or None), season_label,
    from_club {name, tm_club_id, special}, to_club {...}, fee (fee_grammar
    dict), market_value_raw, future (bool). Skipped rows carry a reason —
    surfaced in parse reports, never silently dropped.
    """
    transfers = payload.get("transfers") or []
    tm_player_id = None
    events, skipped = [], []

    for row in transfers:
        url = row.get("url") or ""
        if tm_player_id is None:
            m = _PLAYER_ID_RE.search(url)
            tm_player_id = m.group(1) if m else None

        frm, to = _club(row.get("from") or {}), _club(row.get("to") or {})
        fee = parse_fee(row.get("fee"))
        ev = {
            "tm_transfer_id": (_TRANSFER_ID_RE.search(url).group(1)
                               if _TRANSFER_ID_RE.search(url) else None),
            "date": row.get("dateUnformatted") or None,
            "season_label": (row.get("season") or "").strip() or None,
            "from_club": frm,
            "to_club": to,
            "fee": fee,
            "market_value_raw": row.get("marketValue"),
            "future": bool(row.get("futureTransfer") or row.get("upcoming")),
        }

        if fee["kind"] == "end_of_loan":
            skipped.append({**ev, "skip_reason": "end-of-loan (no named purpose)"})
        elif to["special"]:
            skipped.append({**ev, "skip_reason": f"to special club {to['name']!r}"})
        else:
            events.append(ev)

    return {"tm_player_id": tm_player_id, "events": events, "skipped": skipped}


def baseline_transfer_type(event: dict) -> str:
    """TM baseline event-type guess from the fee row alone. The collector
    upgrades this with the outlet layer (loan-with-obligation, swap, and
    academy promotions are NOT detectable from TM fee strings)."""
    kind = event["fee"]["kind"]
    if kind in ("loan_no_fee", "loan_fee"):
        return "loan"
    if kind == "free":
        return "end-of-contract"
    return "permanent"


if __name__ == "__main__":
    import json
    spikes = Path(__file__).resolve().parents[2] / ".excn/tmp/spikes"
    failures = 0
    expectations = {
        # file: (tm_player_id, min_events, expect_in_events)
        # NB: club names are TM's SHORT display strings ('PSG', 'Man Utd') —
        # unstable presentation data. Identity joins use tm_club_id from the
        # href, never these names.
        "walcott_th.json": ("33713", 5, ("Arsenal", "2006-01-20")),
        "mbappe_th.json": ("342229", 3, ("PSG", "2018-07-01")),
        "tevez_th.json": ("4276", 5, ("Man Utd", "2007-08-10")),
        "caicedo_th.json": ("687626", 3, ("Chelsea", "2023-08-14")),
        "pepe_th.json": ("343052", 4, ("Arsenal", "2019-08-01")),
    }
    for fname, (pid, min_ev, (club, date)) in expectations.items():
        p = spikes / fname
        if not p.exists():
            print(f"SKIP {fname} (not present)")
            continue
        res = parse_history(json.loads(p.read_text()))
        ok_pid = res["tm_player_id"] == pid
        ok_n = len(res["events"]) >= min_ev
        hit = any(e["to_club"]["name"] == club and e["date"] == date
                  for e in res["events"])
        unparsed = [e for e in res["events"] if e["fee"]["kind"] == "unparsed"]
        status = "OK" if (ok_pid and ok_n and hit and not unparsed) else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"{status} {fname}: pid={res['tm_player_id']} events={len(res['events'])}"
              f" skipped={len(res['skipped'])} unparsed={len(unparsed)}"
              f" target-hit={hit}")
    raise SystemExit(1 if failures else 0)
