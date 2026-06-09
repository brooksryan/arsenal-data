"""Cross-process per-HOST polite-rate throttle (ARS-008 ph1 fan-out).

ADR-0004's polite rate is per HOST, not per agent. When several collector
subagents run concurrently they must share ONE request budget against each
host or they hit it Nx and risk a block. This is a file-locked token bucket:
every process calls wait_turn(host) before a request; the exclusive flock is
HELD across the inter-request sleep, so only one process fetches a given host
at a time and consecutive requests are spaced >= the host interval — globally,
across all processes.

Stdlib only. Intervals are deliberately conservative (Wikipedia read API
tolerates more with a descriptive UA; Transfermarkt is ToS-sensitive ->
<=10/min). TM is the fee-bearing-subset corroboration host and is usually
unused in the disclosed-only Wikipedia-anchored flow.
"""
from __future__ import annotations

import fcntl
import time
from pathlib import Path

THROTTLE_DIR = Path(__file__).resolve().parents[2] / "data" / ".throttle"
INTERVALS = {"wikipedia": 1.2, "transfermarkt": 6.5}


def wait_turn(host: str) -> None:
    THROTTLE_DIR.mkdir(parents=True, exist_ok=True)
    interval = INTERVALS.get(host, 2.0)
    lock_path = THROTTLE_DIR / f"{host}.lock"
    ts_path = THROTTLE_DIR / f"{host}.ts"
    with open(lock_path, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)        # one process per host at a time
        try:
            try:
                last = float(ts_path.read_text())
            except (FileNotFoundError, ValueError):
                last = 0.0
            wait = last + interval - time.time()
            if wait > 0:
                time.sleep(wait)              # held under lock = global spacing
            ts_path.write_text(str(time.time()))
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
