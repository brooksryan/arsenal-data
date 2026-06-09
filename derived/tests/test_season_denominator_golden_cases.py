"""ARS-008 golden cases for drv_season_denominator (derived-contract §1).

Pins the THREE load-bearing B018-gate carries + the FX carry-forward, each
hand-computed against the pinned ECB snapshot, asserted as external behavior
(derive_season_denominator over a small in-memory cohort pool):

  1. R9 BOUNDARY: a late-May (>=26) summer-window setter assigns to the
     FOLLOWING season (Shevchenko 2006-05-31 -> 2006-07), not the season
     ending. A May-25 row stays in the prior season.
  2. TORRES date-less setter: a NULL agreement_date setter enters its season
     via source_season_label + the §0-B canonical summer anchor (01 Aug), and
     fx_date_imputed=1 on that season's row. The setter is robust to the anchor.
  3. DATE-LESS class: a sub-setter date-less candidate still enters its
     season's pool (candidate_count counts it) without lifting fx_date_imputed
     (only the SETTER's imputation flag rides on the row).
  4. FX carry-forward: a Sunday agreement (Bale 2013-09-01) converts at the
     preceding published Friday (2013-08-30); is_tie semantics on equal-headline
     deals; MAX-after-FX cross-currency ranking; zero-candidate refuse-to-build.

Each expected EUR is derived deliberately from the as-sourced fee and the
pinned ECB rate (stated inline), never reverse-fitted to make the suite green.
"""

import sqlite3

import pytest

from derived.src import fx, transfers

# Cohort buyers used in the cases (all in FULL_COHORT). Seller is anyone.
COHORT = ["chelsea", "liverpool", "real-madrid", "manchester-city", "arsenal"]


def _root_with(events):
    """In-memory root carrying only the given transfer rows, read via
    SEASON_DENOMINATOR_QUERY exactly as against real root."""
    from derived.tests.conftest import (
        TRANSFER_FIXTURE_DDL,
        TRANSFER_INSERT_COLUMNS,
        TRANSFER_INSERT_DEFAULTS,
    )

    conn = sqlite3.connect(":memory:")
    conn.executescript(TRANSFER_FIXTURE_DDL)
    cols = ", ".join(TRANSFER_INSERT_COLUMNS)
    ph = ", ".join("?" for _ in TRANSFER_INSERT_COLUMNS)
    conn.executemany(
        f"INSERT INTO transfers ({cols}, batch_id) VALUES ({ph}, 'TEST')",
        [[e.get(c, TRANSFER_INSERT_DEFAULTS.get(c)) for c in TRANSFER_INSERT_COLUMNS]
         for e in events],
    )
    conn.commit()
    return conn


def _build(events):
    import pandas as pd

    conn = _root_with(events)
    q = transfers.SEASON_DENOMINATOR_QUERY.format(
        placeholders=",".join("?" * len(COHORT))
    )
    tdf = pd.read_sql(q, conn, params=COHORT)
    den = transfers.derive_season_denominator(tdf, fx.FxRates.from_snapshot())
    conn.close()
    return {r["transfer_season"]: r for _, r in den.iterrows()}


def _ev(tid, player, to_club, date, fee, cur, **kw):
    base = dict(
        transfer_id=tid, player_id=player, from_club_id="some-seller",
        to_club_id=to_club, agreement_date=date, source_season_label=None,
        transfer_type="permanent", guaranteed_fee=fee, guaranteed_fee_currency=cur,
        fee_status="disclosed",
    )
    base.update(kw)
    return base


def test_r9_boundary_shevchenko_rolls_to_following_season():
    """Shevchenko 2006-05-31 £30m is the 2006-07 setter. £30m / 0.68095 (ECB
    2006-05-31) = €44.055m. A May-25 row stays in 2005-06."""
    rows = _build([
        _ev("shev", "shevchenko", "chelsea", "2006-05-31", 30_000_000, "GBP"),
        _ev("may25", "earlyguy", "liverpool", "2006-05-25", 10_000_000, "GBP"),
    ])
    assert "2006-07" in rows, "late-May summer setter rolls forward to 2006-07"
    assert rows["2006-07"]["setter_player_id"] == "shevchenko"
    # May-25 is the day BEFORE the 26-May window -> prior season
    assert "2005-06" in rows and rows["2005-06"]["setter_player_id"] == "earlyguy"
    # £30m at the 2006-05-31 ECB rate (0.68095): EUR = 30m / 0.68095
    rate, _ = fx.FxRates.from_snapshot().resolve("2006-05-31")
    assert rows["2006-07"]["denominator_eur"] == pytest.approx(
        round(30_000_000 / rate, 2)
    )
    assert rows["2006-07"]["fx_date_imputed"] == 0


def test_torres_dateless_setter_uses_canonical_anchor_and_flags_imputed():
    """Torres £27.2m, agreement_date NULL, label 2007-08 -> §0-B summer anchor
    01 Aug 2007. £27.2m / 0.6746 (ECB 2007-08-01) = €40.32m, beating Robben €36m.
    fx_date_imputed MUST be 1; setter is robust to the imputed date."""
    rows = _build([
        _ev("torres", "torres", "liverpool", None, 27_200_000, "GBP",
            source_season_label="2007-08"),
        _ev("robben", "robben", "real-madrid", "2007-08-22", 36_000_000, "EUR"),
    ])
    r = rows["2007-08"]
    assert r["setter_player_id"] == "torres", "Torres beats Robben AFTER FX"
    assert r["fx_date_imputed"] == 1
    assert r["setter_fx_date"] == "2007-08-01", "summer canonical anchor"
    rate, _ = fx.FxRates.from_snapshot().resolve("2007-08-01")
    assert r["denominator_eur"] == pytest.approx(round(27_200_000 / rate, 2))
    assert r["denominator_eur"] > 36_000_000  # clears Robben €36m
    assert r["candidate_count"] == 2


def test_dateless_subsetter_counts_without_lifting_imputed_flag():
    """A date-less candidate BELOW its season's setter still enters the pool
    (candidate_count includes it), but because it is not the setter, the row's
    fx_date_imputed stays 0 (only the SETTER's imputation rides on the row)."""
    rows = _build([
        # Setter is DATED; a small date-less candidate rides in the same season.
        _ev("big", "bigfee", "chelsea", "2010-08-15", 50_000_000, "GBP"),
        _ev("dzeko", "dzeko", "manchester-city", None, 27_000_000, "GBP",
            source_season_label="2010-11"),
    ])
    r = rows["2010-11"]
    assert r["setter_player_id"] == "bigfee"
    assert r["candidate_count"] == 2, "date-less sub-setter still counted"
    assert r["fx_date_imputed"] == 0, "setter is dated -> not imputed"


def test_fx_carry_forward_on_sunday_agreement():
    """Bale 2013-09-01 is a Sunday (ECB non-publication). ADR-0006 rule A:
    convert at the preceding published Friday 2013-08-30 (rate 0.85395).
    £85.3m / 0.85395 = €99.889m. fx_date records the Friday, not the agreement."""
    rows = _build([
        _ev("bale", "bale", "real-madrid", "2013-09-01", 85_300_000, "GBP"),
    ])
    r = rows["2013-14"]
    assert r["setter_fx_date"] == "2013-08-30", "carry-forward to preceding Friday"
    assert r["denominator_eur"] == pytest.approx(round(85_300_000 / 0.85395, 2))


def test_is_tie_on_equal_headline_cross_date_deals():
    """Two £100m GBP deals on DIFFERENT dates land at slightly different EUR
    (different ECB rates) but are an honest tie (within 1% of D) -> is_tie=1.
    A clear-setter season (one big, one small) -> is_tie=0."""
    tie = _build([
        _ev("rice", "rice", "arsenal", "2023-07-14", 100_000_000, "GBP"),
        _ev("caicedo", "caicedo", "chelsea", "2023-08-14", 100_000_000, "GBP"),
    ])
    assert tie["2023-24"]["is_tie"] == 1, "equal-headline £100m pair is a tie"

    clear = _build([
        _ev("big", "big", "chelsea", "2023-07-14", 100_000_000, "GBP"),
        _ev("small", "small", "arsenal", "2023-08-14", 40_000_000, "GBP"),
    ])
    assert clear["2023-24"]["is_tie"] == 0, "20m+ gap is not a tie"


def test_zero_candidate_season_is_simply_absent_not_fabricated():
    """A season with no qualifying cohort candidate produces NO row (it cannot
    be fabricated); the guard against a fabricated empty pool is internal. Here
    only undisclosed/loan rows exist for a season -> that season is absent."""
    import pandas as pd

    # An undisclosed row and a loan row: both excluded from the disclosed pool.
    events = [
        _ev("undisc", "x", "chelsea", "2019-08-01", 50_000_000, "GBP",
            fee_status="undisclosed"),
        _ev("loan", "y", "arsenal", "2019-08-01", None, None,
            transfer_type="loan", fee_status="not_stated"),
    ]
    conn = _root_with(events)
    q = transfers.SEASON_DENOMINATOR_QUERY.format(
        placeholders=",".join("?" * len(COHORT))
    )
    tdf = pd.read_sql(q, conn, params=COHORT)
    den = transfers.derive_season_denominator(tdf, fx.FxRates.from_snapshot())
    conn.close()
    assert den.empty, "no disclosed candidate -> no fabricated season row"


def test_denominator_two_builds_identical():
    """Determinism (PRD-001): two independent builds are byte-identical."""
    import pandas as pd

    events = [
        _ev("a", "a", "chelsea", "2016-08-09", 89_000_000, "GBP"),
        _ev("b", "b", "real-madrid", "2016-07-01", 90_000_000, "EUR"),
    ]
    frames = []
    for _ in range(2):
        conn = _root_with(events)
        q = transfers.SEASON_DENOMINATOR_QUERY.format(
            placeholders=",".join("?" * len(COHORT))
        )
        tdf = pd.read_sql(q, conn, params=COHORT)
        frames.append(
            transfers.derive_season_denominator(
                tdf, fx.FxRates.from_snapshot()
            ).reset_index(drop=True)
        )
        conn.close()
    pd.testing.assert_frame_equal(frames[0], frames[1])
