"""Ratified transfer DDL mirror checks: the conditional date-less natural key
(ux_transfers_natural), the free/academy sourced-0 CHECK, and the SQL
round-trip through transfers.TRANSFERS_QUERY."""

import sqlite3
from datetime import date

import pytest

from derived.src import transfers


def _insert(conn, **kw):
    defaults = {
        "transfer_id": None, "player_id": None, "from_club_id": None,
        "to_club_id": None, "agreement_date": None, "source_season_label": None,
        "transfer_type": "permanent", "guaranteed_fee": None,
        "guaranteed_fee_currency": None, "fee_status": "not_stated",
    }
    row = {**defaults, **kw}
    conn.execute(
        "INSERT INTO transfers (transfer_id, player_id, from_club_id, to_club_id,"
        " agreement_date, source_season_label, transfer_type, guaranteed_fee,"
        " guaranteed_fee_currency, fee_status, batch_id)"
        " VALUES (:transfer_id, :player_id, :from_club_id, :to_club_id,"
        " :agreement_date, :source_season_label, :transfer_type, :guaranteed_fee,"
        " :guaranteed_fee_currency, :fee_status, 'TEST-FIXTURE')",
        row,
    )


def test_dated_rows_label_drift_cannot_double_insert(transfers_root_conn):
    """The alignment ruling's core case: one dated event collected from two
    sources with different season-tag conventions ('12/13' vs '2012-13')
    must NOT insert twice — on dated rows the label carries no identity."""
    _insert(transfers_root_conn, transfer_id="X1", player_id="hazard",
            to_club_id="chelsea", agreement_date="2012-06-04",
            source_season_label="12/13", guaranteed_fee=32.0,
            guaranteed_fee_currency="GBP", fee_status="disclosed")
    with pytest.raises(sqlite3.IntegrityError):
        _insert(transfers_root_conn, transfer_id="X2", player_id="hazard",
                to_club_id="chelsea", agreement_date="2012-06-04",
                source_season_label="2012-13", guaranteed_fee=32.0,
                guaranteed_fee_currency="GBP", fee_status="disclosed")


def test_dateless_rows_distinct_by_label(transfers_root_conn):
    """Date-less class: the label is the only as-sourced temporal datum, so
    two consecutive season-only loans to one club stay distinct..."""
    _insert(transfers_root_conn, transfer_id="Y1", player_id="journeyman",
            to_club_id="aston-villa", transfer_type="loan",
            source_season_label="2004-05")
    _insert(transfers_root_conn, transfer_id="Y2", player_id="journeyman",
            to_club_id="aston-villa", transfer_type="loan",
            source_season_label="2005-06")  # inserts cleanly


def test_dateless_duplicate_same_label_collides(transfers_root_conn):
    """...while two date-less same-type same-season moves remain one event."""
    _insert(transfers_root_conn, transfer_id="Z1", player_id="journeyman2",
            to_club_id="everton", transfer_type="loan",
            source_season_label="2004-05")
    with pytest.raises(sqlite3.IntegrityError):
        _insert(transfers_root_conn, transfer_id="Z2", player_id="journeyman2",
                to_club_id="everton", transfer_type="loan",
                source_season_label="2004-05")


def test_sourced_zero_check_blocks_nonzero_academy_fee(transfers_root_conn):
    """R11 at the schema layer: a free/academy row cannot carry a nonzero
    guaranteed fee — the sourced-0 rule is enforced, not conventional."""
    with pytest.raises(sqlite3.IntegrityError):
        _insert(transfers_root_conn, transfer_id="W1", player_id="prospect",
                from_club_id="arsenal", to_club_id="arsenal",
                agreement_date="2020-07-01", transfer_type="academy-promotion",
                guaranteed_fee=5.0, guaranteed_fee_currency="GBP",
                fee_status="academy")


def test_sql_roundtrip_reproduces_spell_fee_golden_cases(
    transfers_root_conn, golden_transfers
):
    """Reading the mirrored root via the pinned TRANSFERS_QUERY reproduces
    every hand-computed spell-fee expectation — DDL, query, and semantics
    agree end to end."""
    cur = transfers_root_conn.execute(transfers.TRANSFERS_QUERY)
    cols = [d[0] for d in cur.description]
    events = [dict(zip(cols, r)) for r in cur.fetchall()]
    by_player = {}
    for e in events:
        by_player.setdefault(e["player_id"], []).append(e)
    for exp in golden_transfers["expected_spell_fees"]:
        got = transfers.resolve_spell_fee(
            by_player.get(exp["player_id"], []), exp["club_id"], exp["on_date"]
        )
        assert got["fee"] == exp["fee"], exp["case"]
        assert got["is_loan"] == exp["is_loan"], exp["case"]
        assert got["source_event_id"] == exp["source_event_id"], exp["case"]


def test_academy_self_move_never_a_receipt(transfers_root_conn):
    """Ratified from=to convention for academy promotions must not leak into
    Fee Received: Saka's promotion appears in Arsenal's paid view (a sourced-0
    'in'), never in received."""
    cur = transfers_root_conn.execute(transfers.TRANSFERS_QUERY)
    cols = [d[0] for d in cur.description]
    events = [dict(zip(cols, r)) for r in cur.fetchall()]
    paid, received = transfers.directional_views(events, "arsenal")
    assert "T07" in [e["transfer_id"] for e in paid]
    assert "T07" not in [e["transfer_id"] for e in received]
