"""FX conversion — the named cross-currency era-adjustment (ADR-0006).

Converts as-sourced fees (root keeps R8 as-sourced currency, GBP or EUR) into a
common EUR basis so the cohort-max denominator (ADR-0003) is well-defined across
£ and € deals, and so EUR-normalized fee columns can be computed.

THE single FX implementation (no second copy): drv_fx_ecb_daily build, the
denominator build, the club-season EUR layer, and the lineup-cost EUR layer all
call to_eur() / FxRates here.

Rules, ratified 2026-06-08 (ADR-0006):
  A. Last-published-rate-carried-forward. The ECB publishes EUR/GBP on TARGET
     business days only; the reference table stores exactly those days. For any
     calendar date, the rate used is the most recent PRECEDING published day's
     rate (Mbappé permanent 01.07.2018, a Sunday -> Fri 29.06.2018). Never
     interpolate, never use a following day.
  C. Direction: EUR = GBP / (GBP-per-EUR rate). EUR passes through at 1.0. A
     currency outside {EUR, GBP} is a LOUD error (Loud-over-silent) — the cohort
     transacts only in EUR/GBP, so anything else is a data fault, not a
     triangulation cue.
  D. One date drives both R9 Transfer-Season bucketing and FX; loan-with-
     obligation uses the R7 conversion date (the permanent event's agreement_date)
     — handled by the caller passing that event's date.

The carry-forward (A) is a LOOKUP semantic, not stored rows: the table holds only
real ECB-published days, so it never fabricates a weekend/holiday rate.
"""

import bisect
import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd

_REF_DIR = Path(__file__).resolve().parent.parent / "reference"
FX_SNAPSHOT_CSV = _REF_DIR / "ecb_gbp_eur_daily.csv"
FX_PROVENANCE_JSON = _REF_DIR / "ecb_gbp_eur_daily.provenance.json"

SUPPORTED_CURRENCIES = {"EUR", "GBP"}

FX_ADJUSTMENT = (
    "EUR conversion (ADR-0006, named era-adjustment) — as-sourced fees (R8: GBP "
    "or EUR) are converted to a common EUR basis at the ECB euro reference rate "
    "(series EXR.D.GBP.EUR.SP00.A, GBP per 1 EUR). Rule A: the rate is the most "
    "recent ECB-PUBLISHED day on or before the event's agreement_date (carry-"
    "forward over weekends/TARGET holidays; never interpolated). Rule C: EUR = "
    "GBP / (GBP-per-EUR); EUR passes at 1.0; any other currency is a loud error. "
    "Rule D: the single agreement_date drives both R9 season bucketing and FX; "
    "loan-with-obligation uses the R7 conversion date. The rate series is a "
    "DERIVED-layer reference table (drv_fx_ecb_daily) with named provenance, not "
    "root — an FX series is a derivation input, not a cohort fact."
)

_FX_TABLE_DOC = (
    "drv_fx_ecb_daily — ECB euro reference rate, GBP per 1 EUR, one row per ECB-"
    "published TARGET business day (1999-01-04 onward). Pinned snapshot of series "
    "EXR.D.GBP.EUR.SP00.A; see derived/reference/ecb_gbp_eur_daily.provenance.json. "
    "Non-publication days are ABSENT by construction (not zero, not blank) and "
    "resolve by ADR-0006 rule A carry-forward at lookup. Reference input to the "
    "FX adjustment; consumed by every EUR/normalized fee column."
)


def _to_iso(d) -> str:
    if isinstance(d, date):
        return d.isoformat()
    return str(d)


class FxRates:
    """Sorted ECB EUR/GBP series with carry-forward lookup (rule A).

    Pure-Python, sqlite-free, so the FX rules are unit-testable in isolation.
    """

    def __init__(self, dates, rates):
        # dates MUST be ascending ISO strings; rates aligned GBP-per-EUR floats.
        self._dates = list(dates)
        self._rates = list(rates)
        if self._dates != sorted(self._dates):
            raise ValueError("FxRates: rate dates must be ascending")
        self.first_day = self._dates[0] if self._dates else None
        self.last_day = self._dates[-1] if self._dates else None

    @classmethod
    def from_snapshot(cls, path: Path = FX_SNAPSHOT_CSV) -> "FxRates":
        rows = []
        with open(path, newline="") as fh:
            for row in csv.DictReader(fh):
                raw = (row["gbp_per_eur"] or "").strip()
                if raw == "":
                    # The pinned snapshot excludes ECB blank-value (TARGET-
                    # holiday) rows by construction; a blank here = drift.
                    raise ValueError(
                        f"FX snapshot has a blank rate on {row['rate_date']} — "
                        "pinned file drifted; re-pin without holiday blanks."
                    )
                rows.append((row["rate_date"], float(raw)))
        rows.sort(key=lambda r: r[0])
        return cls([r[0] for r in rows], [r[1] for r in rows])

    def resolve(self, on_date):
        """Rule A: (gbp_per_eur, fx_date) for the published day on/before on_date.

        Raises if on_date precedes the series start (pre-euro / out of range) —
        Loud-over-silent: a fee we cannot honestly convert is never silently
        dropped or zero-rated.
        """
        iso = _to_iso(on_date)
        if not self._dates or iso < self._dates[0]:
            raise ValueError(
                f"FX: no ECB rate on/before {iso} (series starts "
                f"{self.first_day}; pre-euro or out-of-range fee needs a "
                "separately-named convention — ADR-0006 consequence)."
            )
        # rightmost published day <= iso
        idx = bisect.bisect_right(self._dates, iso) - 1
        return self._rates[idx], self._dates[idx]

    def to_eur(self, amount, currency, on_date):
        """Rule C+A: convert an as-sourced amount to EUR.

        amount is None -> None (FX of an undisclosed fee is undisclosed; never
        coerced to 0). Returns (eur_amount, gbp_per_eur, fx_date); for EUR the
        rate is 1.0 and fx_date is None (no lookup needed — EUR is the basis).
        """
        if currency is None:
            raise ValueError("FX: currency is None on a fee that has an amount")
        cur = currency.upper()
        if cur not in SUPPORTED_CURRENCIES:
            raise ValueError(
                f"FX: unsupported currency {currency!r} — cohort transacts only "
                f"in {sorted(SUPPORTED_CURRENCIES)}; refusing to triangulate "
                "(ADR-0006 rule C, Loud-over-silent)."
            )
        if amount is None:
            return None, (1.0 if cur == "EUR" else None), None
        if cur == "EUR":
            return float(amount), 1.0, None
        rate, fx_date = self.resolve(on_date)
        return float(amount) / rate, rate, fx_date  # EUR = GBP / (GBP-per-EUR)


# ---------------------------------------------------------------------------
# drv_fx_ecb_daily build (pure derived reference; data-discipline-gated).
# ---------------------------------------------------------------------------

def _provenance() -> dict:
    with open(FX_PROVENANCE_JSON) as fh:
        return json.load(fh)


def build_fx_reference(derived_conn):
    """(Re)build drv_fx_ecb_daily from the pinned snapshot. Deterministic:
    two consecutive builds produce an identical table (PRD-001)."""
    prov = _provenance()
    df = pd.read_csv(FX_SNAPSHOT_CSV, dtype={"rate_date": str})
    df = df.sort_values("rate_date").reset_index(drop=True)
    if df["gbp_per_eur"].isna().any():
        raise ValueError(
            "FX snapshot has null rate(s) — pinned file drifted (holiday blanks "
            "must be excluded at pin time)."
        )
    df["source"] = prov["series_key"]
    df["retrieved"] = prov["retrieved"]
    derived_conn.execute("DROP TABLE IF EXISTS drv_fx_ecb_daily")
    df.to_sql("drv_fx_ecb_daily", derived_conn, index=False)
    derived_conn.commit()
    return df
