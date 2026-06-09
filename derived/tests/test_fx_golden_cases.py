"""FX adjustment golden cases (ADR-0006). Pins rules A (carry-forward),
C (direction + loud non-EUR/GBP), and the undisclosed->None / out-of-range
guards. Some cases run against the REAL pinned snapshot so the concrete
denominator-setter conversions (Mbappé/Bale Sunday carry-forward, a GBP deal)
are under test, not just synthetic logic."""

import hashlib
import json
import sqlite3

import pytest

from derived.src import fx


# --- synthetic series: three published days with a weekend gap -------------
# 2018-06-28 Thu, 2018-06-29 Fri, 2018-07-02 Mon  (Sat/Sun absent, as ECB).
@pytest.fixture()
def rates():
    return fx.FxRates(
        ["2018-06-28", "2018-06-29", "2018-07-02"],
        [0.8852, 0.88605, 0.8865],
    )


# --- real pinned snapshot --------------------------------------------------
@pytest.fixture(scope="module")
def snapshot_rates():
    return fx.FxRates.from_snapshot()


# === Rule A — carry-forward over non-publication days ======================

def test_published_day_uses_its_own_rate(rates):
    rate, fx_date = rates.resolve("2018-06-29")
    assert (rate, fx_date) == (0.88605, "2018-06-29")


def test_sunday_carries_forward_to_prior_friday(rates):
    # Mbappé permanent dated 01.07.2018 (Sunday) -> Fri 29.06.2018.
    rate, fx_date = rates.resolve("2018-07-01")
    assert fx_date == "2018-06-29"
    assert rate == 0.88605


def test_saturday_carries_forward(rates):
    rate, fx_date = rates.resolve("2018-06-30")
    assert fx_date == "2018-06-29"


def test_date_before_series_start_is_loud(rates):
    with pytest.raises(ValueError, match="no ECB rate on/before"):
        rates.resolve("1998-12-31")


def test_real_snapshot_mbappe_and_bale_sundays(snapshot_rates):
    # Both setters land on Sundays; carry-forward to the prior Friday.
    assert snapshot_rates.resolve("2018-07-01") == (0.88605, "2018-06-29")
    assert snapshot_rates.resolve("2013-09-01") == (0.85395, "2013-08-30")


# === Rule C — direction, EUR passthrough, loud on unsupported ==============

def test_eur_passes_through_at_unity(rates):
    eur, rate, fx_date = rates.to_eur(80_000_000, "EUR", "2018-07-01")
    assert eur == 80_000_000.0
    assert rate == 1.0
    assert fx_date is None  # EUR is the basis; no lookup


def test_gbp_converts_by_division(rates):
    # EUR = GBP / (GBP-per-EUR). £100m at 0.88605 -> ~€112.86m.
    eur, rate, fx_date = rates.to_eur(100_000_000, "GBP", "2018-07-01")
    assert rate == 0.88605
    assert fx_date == "2018-06-29"
    assert eur == pytest.approx(100_000_000 / 0.88605)


def test_real_snapshot_de_bruyne_gbp_to_eur(snapshot_rates):
    # De Bruyne £54.5m, 2015-08-30 (Sun) -> Fri 2015-08-28; register says ≈€76m.
    eur, rate, fx_date = snapshot_rates.to_eur(54_500_000, "GBP", "2015-08-30")
    assert fx_date == "2015-08-28"
    assert eur == pytest.approx(54_500_000 / rate)
    assert 70_000_000 < eur < 80_000_000  # the post-FX band ARS-008 asserts


def test_unsupported_currency_is_loud(rates):
    with pytest.raises(ValueError, match="unsupported currency"):
        rates.to_eur(10_000_000, "USD", "2018-07-01")


def test_currency_case_insensitive(rates):
    eur_lower, _, _ = rates.to_eur(1_000_000, "gbp", "2018-07-01")
    eur_upper, _, _ = rates.to_eur(1_000_000, "GBP", "2018-07-01")
    assert eur_lower == eur_upper


# === Undisclosed / None guards (never coerced to 0) ========================

def test_none_amount_returns_none_not_zero(rates):
    eur, rate, fx_date = rates.to_eur(None, "GBP", "2018-07-01")
    assert eur is None  # FX of an undisclosed fee is undisclosed, never 0.0


def test_none_amount_eur_returns_none(rates):
    eur, rate, fx_date = rates.to_eur(None, "EUR", "2018-07-01")
    assert eur is None
    assert rate == 1.0


def test_none_currency_with_amount_is_loud(rates):
    with pytest.raises(ValueError, match="currency is None"):
        rates.to_eur(10_000_000, None, "2018-07-01")


# === Pinned-snapshot integrity + build determinism =========================

def test_snapshot_matches_pinned_sha256():
    digest = hashlib.sha256(fx.FX_SNAPSHOT_CSV.read_bytes()).hexdigest()
    prov = json.loads(fx.FX_PROVENANCE_JSON.read_text())
    assert digest == prov["sha256"], "pinned FX snapshot drifted from provenance"


def test_build_fx_reference_is_deterministic():
    import pandas as pd

    frames = []
    for _ in range(2):
        conn = sqlite3.connect(":memory:")
        fx.build_fx_reference(conn)
        frames.append(pd.read_sql("SELECT * FROM drv_fx_ecb_daily ORDER BY rate_date", conn))
        conn.close()
    pd.testing.assert_frame_equal(frames[0], frames[1])
    assert len(frames[0]) == 7022  # ECB-published days, 1999-01-04 .. 2026-06-08
    assert frames[0]["gbp_per_eur"].notna().all()  # no holiday blanks
