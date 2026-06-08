"""Transfer-side golden cases: R9 Transfer Season, R11 spell-scoping,
ADR-0002 directional views. Expected values hand-computed from the rulings."""

import json
from pathlib import Path

import pytest

from derived.src import transfers

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "golden_transfers.json").read_text()
)


@pytest.mark.parametrize(
    "case", FIXTURE["transfer_season_cases"], ids=lambda c: str(c["agreement_date"])
)
def test_transfer_season_rule(case):
    assert transfers.assign_transfer_season(case["agreement_date"]) == case["expected"], case["why"]


@pytest.mark.parametrize(
    "exp", FIXTURE["expected_spell_fees"], ids=lambda e: e["case"]
)
def test_spell_scoped_fee(exp):
    events = [e for e in FIXTURE["events"] if e["player_id"] == exp["player_id"]]
    got = transfers.resolve_spell_fee(events, exp["club_id"], exp["on_date"])
    assert got["fee"] == exp["fee"], exp["case"]
    assert got["is_loan"] == exp["is_loan"], exp["case"]
    assert got["source_event_id"] == exp["source_event_id"], exp["case"]
    if "fee_status" in exp:
        assert got["fee_status"] == exp["fee_status"], exp["case"]


def test_one_event_two_directional_views():
    exp = FIXTURE["expected_directional"]
    events = FIXTURE["events"]
    a_paid, a_recv = transfers.directional_views(events, exp["club_id_a"])
    b_paid, b_recv = transfers.directional_views(events, exp["club_id_b"])
    assert [e["transfer_id"] for e in a_paid] == exp["a_paid_ids"]
    assert [e["transfer_id"] for e in a_recv] == exp["a_received_ids"]
    assert [e["transfer_id"] for e in b_paid] == exp["b_paid_ids"]
    assert [e["transfer_id"] for e in b_recv] == exp["b_received_ids"]
    # The same physical row appears in both clubs' views — one event, no copy.
    assert a_paid[0] is b_recv[0]


def test_undisclosed_never_becomes_zero():
    """Lower-bound semantics: an undisclosed fee must surface as null in any
    aggregate path, never coerce to 0 — 0 means 'sourced free/academy'."""
    events = [e for e in FIXTURE["events"] if e["player_id"] == "martinelli"]
    got = transfers.resolve_spell_fee(events, "arsenal", "2024-01-01")
    assert got["fee"] is None
    assert got["fee_status"] == "undisclosed"
