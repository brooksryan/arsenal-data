"""ARS-010 / §3 golden cases for drv_match_squad_cost + drv_match_lineup_cost.

Pins the G1-G9 spell-scoping cases from the §3 contract against the now-
complete spell set, plus the pre-euro named limitation and the aggregate
roll-up. Each expected value is hand-derived from the fixture row + the pinned
ECB snapshot (stated inline), asserted as external behavior over
derive_match_squad_cost / derive_match_lineup_cost — never reverse-fitted.

The fixture is a tiny in-memory root (transfers + match_squads + matches) built
exactly as real root is read (transfers.TRANSFERS_QUERY / MATCH_SQUADS_QUERY).
"""

import sqlite3

import pandas as pd
import pytest

from derived.src import fx, transfers
from derived.tests.conftest import (
    TRANSFER_FIXTURE_DDL,
    TRANSFER_INSERT_COLUMNS,
    TRANSFER_INSERT_DEFAULTS,
)

CLUB = "arsenal"

# --- minimal match_squads + matches mirror (the columns MATCH_SQUADS_QUERY reads)
SQUAD_DDL = """
CREATE TABLE matches (
    match_id TEXT PRIMARY KEY, match_date TEXT NOT NULL, season TEXT NOT NULL
);
CREATE TABLE match_squads (
    squad_id TEXT PRIMARY KEY, match_id TEXT NOT NULL, club_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('starter','bench')),
    shirt_number INTEGER, position TEXT
);
"""


def _ev(tid, player, to_club, date, ttype, fee, cur, status, **kw):
    base = dict(
        transfer_id=tid, player_id=player, from_club_id="seller",
        to_club_id=to_club, agreement_date=date, source_season_label=None,
        transfer_type=ttype, guaranteed_fee=fee, guaranteed_fee_currency=cur,
        fee_status=status, linked_transfer_id=None,
    )
    base.update(kw)
    return base


def _build(events, squad_rows, match_date="2006-09-01", season="2006-07"):
    """events: transfer dicts. squad_rows: (player_id, role) tuples. Returns the
    detail rows keyed by player_id + the single aggregate row."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(TRANSFER_FIXTURE_DDL)
    conn.executescript(SQUAD_DDL)
    cols = ", ".join(TRANSFER_INSERT_COLUMNS)
    ph = ", ".join("?" for _ in TRANSFER_INSERT_COLUMNS)
    conn.executemany(
        f"INSERT INTO transfers ({cols}, batch_id) VALUES ({ph}, 'T')",
        [[e.get(c, TRANSFER_INSERT_DEFAULTS.get(c)) for c in TRANSFER_INSERT_COLUMNS]
         for e in events],
    )
    conn.execute("INSERT INTO matches (match_id, match_date, season) VALUES (?,?,?)",
                 ("M1", match_date, season))
    for i, (pid, role) in enumerate(squad_rows):
        conn.execute(
            "INSERT INTO match_squads (squad_id, match_id, club_id, player_id, role) "
            "VALUES (?,?,?,?,?)",
            (f"M1~{CLUB}~{pid}", "M1", CLUB, pid, role),
        )
    conn.commit()
    tdf = pd.read_sql(transfers.TRANSFERS_QUERY, conn)
    sdf = pd.read_sql(transfers.MATCH_SQUADS_QUERY, conn)
    rates = fx.FxRates.from_snapshot()
    detail = transfers.derive_match_squad_cost(sdf, tdf, rates, CLUB)
    agg = transfers.derive_match_lineup_cost(detail)
    conn.close()
    by_player = {r["player_id"]: r for _, r in detail.iterrows()}
    return by_player, agg.iloc[0] if len(agg) else None, detail


def test_g1_academy_is_sourced_zero():
    """G1: academy-promotion / fee_status='academy' -> sourced 0.0, not a gap,
    not null, not a loan."""
    d, _, _ = _build(
        [_ev("a", "grad", CLUB, "2005-07-01", "academy-promotion", 0, "GBP", "academy")],
        [("grad", "starter")],
    )
    r = d["grad"]
    assert r["fee_eur"] == 0.0 and not r["is_gap"] and not r["is_loan"]
    assert not r["is_outlet_figure"]


def test_g2_resigning_uses_newest_spell_before_kickoff():
    """G2: two permanent into-club events -> the NEWER one with agreement_date <=
    kickoff governs. Kickoff 2012-09-01: the 2012 re-sign (£10m) wins over the
    1999 spell. £10m / 0.79185 (ECB 2012-08-31, Fri carry-fwd? 2012-09-01 is Sat
    -> 2012-08-31) check: resolve uses the GOVERNING event date 2012-08-15."""
    d, _, _ = _build(
        [
            _ev("old", "henry", CLUB, "1999-08-03", "permanent", 11_000_000, "GBP", "undisclosed"),
            _ev("new", "henry", CLUB, "2012-08-15", "permanent", 10_000_000, "GBP", "disclosed"),
        ],
        [("henry", "starter")],
        match_date="2012-09-01", season="2012-13",
    )
    r = d["henry"]
    assert r["spell_transfer_id"] == "new", "newest spell on/before kickoff governs"
    rate, _ = fx.FxRates.from_snapshot().resolve("2012-08-15")
    assert r["fee_eur"] == pytest.approx(10_000_000 / rate)
    assert not r["is_outlet_figure"], "disclosed -> firm, not a soft estimate"


def test_g3_loanee_is_zero_flagged():
    """G3: loan -> 0.0 contribution, is_loan=1 (loan fee excluded, R16); not a
    gap, not outlet."""
    d, _, _ = _build(
        [_ev("l", "loanee", CLUB, "2006-08-31", "loan", None, None, "not_stated")],
        [("loanee", "bench")],
    )
    r = d["loanee"]
    assert r["fee_eur"] == 0.0 and r["is_loan"] and not r["is_gap"]


def test_g4_free_is_sourced_zero():
    """G4: end-of-contract / fee_status='free' -> sourced 0.0."""
    d, _, _ = _build(
        [_ev("f", "bosman", CLUB, "2006-07-01", "end-of-contract", None, None, "free")],
        [("bosman", "starter")],
    )
    r = d["bosman"]
    assert r["fee_eur"] == 0.0 and not r["is_gap"] and not r["is_loan"]


def test_g5a_undisclosed_no_figure_is_gap():
    """G5a: undisclosed permanent, guaranteed_fee null -> None, is_gap=1,
    counted; never coerced to 0."""
    d, agg, _ = _build(
        [_ev("u", "mystery", CLUB, "2006-07-01", "permanent", None, None, "undisclosed")],
        [("mystery", "starter")],
    )
    r = d["mystery"]
    assert r["fee_eur"] is None and r["is_gap"] and not r["is_outlet_figure"]
    assert agg["xi_gap_count"] == 1 and bool(agg["xi_has_fee_gap"])


def test_g5b_undisclosed_with_outlet_figure_counts():
    """G5b (D-020): undisclosed permanent WITH an outlet figure -> the EUR
    figure, is_outlet_figure=1, counted (not zeroed). Henry £11m @ 1999-08-03 ECB
    0.6588 = €16.697m."""
    d, agg, _ = _build(
        [_ev("h", "henry", CLUB, "1999-08-03", "permanent", 11_000_000, "GBP", "undisclosed")],
        [("henry", "starter")],
        match_date="2006-09-01", season="2006-07",
    )
    r = d["henry"]
    assert r["fee_eur"] == pytest.approx(11_000_000 / 0.6588)
    assert r["is_outlet_figure"] and not r["is_gap"]
    assert bool(agg["xi_includes_outlet_figure"]) and agg["xi_gap_count"] == 0


def test_g6_loan_with_obligation_before_conversion_is_loanee():
    """G6: loan-with-obligation, match BEFORE the conversion date -> the loan leg
    governs -> flagged loanee, 0.0 (R7: permanent fee dates at conversion)."""
    d, _, _ = _build(
        [
            _ev("loanleg", "kid", CLUB, "2006-08-01", "loan-with-obligation", None, None, "not_stated"),
            _ev("permleg", "kid", CLUB, "2007-07-01", "permanent", 20_000_000, "GBP", "disclosed",
                linked_transfer_id="loanleg"),
        ],
        [("kid", "starter")],
        match_date="2006-09-01", season="2006-07",
    )
    r = d["kid"]
    assert r["fee_eur"] == 0.0 and r["is_loan"], "before conversion: a flagged loanee"
    assert r["spell_transfer_id"] == "loanleg"


def test_g7_loan_with_obligation_after_conversion_is_permanent_fee():
    """G7: loan-with-obligation, match AFTER conversion -> the permanent leg
    governs -> the EUR guaranteed fee. £20m @ 2007-07-01 ECB rate."""
    d, _, _ = _build(
        [
            _ev("loanleg", "kid", CLUB, "2006-08-01", "loan-with-obligation", None, None, "not_stated"),
            _ev("permleg", "kid", CLUB, "2007-07-01", "permanent", 20_000_000, "GBP", "disclosed",
                linked_transfer_id="loanleg"),
        ],
        [("kid", "starter")],
        match_date="2007-09-01", season="2007-08",
    )
    r = d["kid"]
    assert r["spell_transfer_id"] == "permleg" and not r["is_loan"]
    rate, _ = fx.FxRates.from_snapshot().resolve("2007-07-01")
    assert r["fee_eur"] == pytest.approx(20_000_000 / rate)


def test_g8_dateless_governing_event_is_gap():
    """G8: a date-less governing event -> None, status 'undated_events', counted;
    never inferred into sequence or zeroed."""
    d, agg, _ = _build(
        [_ev("dl", "ghost", CLUB, None, "permanent", 3_500_000, "GBP", "disclosed",
             source_season_label="1999-00")],
        [("ghost", "bench")],
    )
    r = d["ghost"]
    assert r["fee_eur"] is None and r["is_gap"]
    assert r["fee_status"] == "undated_events"
    assert agg["squad_gap_count"] == 1


def test_g9_no_into_club_event_is_gap():
    """G9: no into-club event on/before the match date -> None, status
    'no_event', counted; never a 0. (Player's only event is AFTER kickoff.)"""
    d, agg, _ = _build(
        [_ev("late", "early-debut", CLUB, "2008-07-01", "academy-promotion", 0, "GBP", "academy")],
        [("early-debut", "starter")],
        match_date="2007-01-09", season="2006-07",
    )
    r = d["early-debut"]
    assert r["fee_eur"] is None and r["is_gap"] and r["fee_status"] == "no_event"
    assert agg["xi_gap_count"] == 1


def test_pre_euro_governing_fee_is_counted_gap():
    """Named ADR-0006/ADR-0005 limitation: a governing fee whose agreement_date
    precedes the ECB series start (1999-01-04) has no reference rate -> fee_eur
    None, status 'pre_euro', a counted gap (never a silent 0 or a build crash).
    Ljungberg 1998-09-19."""
    d, agg, _ = _build(
        [_ev("lj", "ljungberg", CLUB, "1998-09-19", "permanent", 3_000_000, "GBP", "undisclosed")],
        [("ljungberg", "starter")],
        match_date="2006-09-01", season="2006-07",
    )
    r = d["ljungberg"]
    assert r["fee_eur"] is None and r["is_gap"]
    assert r["fee_status"] == "pre_euro"
    assert not r["is_outlet_figure"], "a pre-euro gap is a GAP, not a soft estimate"
    assert agg["xi_gap_count"] == 1


def test_aggregate_rollup_xi_vs_squad():
    """Aggregate: starting_xi_cost_eur sums starters only; matchday_squad_cost_eur
    sums all rows; squad_size is the named-squad row count (never padded); the two
    flags propagate from the contributing rows."""
    d, agg, detail = _build(
        [
            _ev("a", "starter1", CLUB, "2006-07-01", "permanent", 10_000_000, "GBP", "disclosed"),
            _ev("b", "starter2", CLUB, "1999-08-03", "permanent", 11_000_000, "GBP", "undisclosed"),
            _ev("c", "bench1", CLUB, "2006-07-01", "permanent", None, None, "undisclosed"),  # gap
        ],
        [("starter1", "starter"), ("starter2", "starter"), ("bench1", "bench")],
        match_date="2006-09-01", season="2006-07",
    )
    rates = fx.FxRates.from_snapshot()
    eur1 = 10_000_000 / rates.resolve("2006-07-01")[0]
    eur2 = 11_000_000 / 0.6588  # 1999-08-03
    assert agg["starting_xi_cost_eur"] == pytest.approx(eur1 + eur2)
    # squad cost == XI cost here (bench1 is a gap, excluded from the sum but counted)
    assert agg["matchday_squad_cost_eur"] == pytest.approx(eur1 + eur2)
    assert agg["squad_size"] == 3
    assert agg["squad_gap_count"] == 1 and agg["xi_gap_count"] == 0
    assert bool(agg["squad_has_fee_gap"]) and not bool(agg["xi_has_fee_gap"])
    assert bool(agg["xi_includes_outlet_figure"])  # starter2 Henry is outlet


def test_lineup_cost_two_builds_identical():
    """Determinism (PRD-001): two independent §3 builds are byte-identical."""
    events = [
        _ev("a", "p1", CLUB, "2006-07-01", "permanent", 10_000_000, "GBP", "disclosed"),
        _ev("b", "p2", CLUB, "1999-08-03", "permanent", 11_000_000, "GBP", "undisclosed"),
    ]
    squads = [("p1", "starter"), ("p2", "bench")]
    frames = []
    for _ in range(2):
        _, _, detail = _build(events, squads)
        frames.append(detail.reset_index(drop=True))
    pd.testing.assert_frame_equal(frames[0], frames[1])
