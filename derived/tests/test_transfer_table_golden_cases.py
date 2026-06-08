"""ARS-005 golden cases for the RAW transfer TABLES (drv_player_spell_fee,
drv_club_season_transfers), asserted as external behavior: building from the
fixed transfer fixture (read via the pinned TRANSFERS_QUERY, exactly as against
root) reproduces HAND-COMPUTED expectations.

Pins: R9 Transfer Season incl. the date-less NULL; R6/R11 fee classification
(disclosed -> fee, free/academy -> sourced 0, undisclosed -> NULL lower bound);
ADR-0002 directional views (academy self-move is never a receipt); R16
Guaranteed-Fee net spend; date-less events excluded from season rows but visible
in the spell table; lower-bound flags."""

import sqlite3

import pandas as pd
import pytest

from derived.src import build


def _norm(value):
    return None if pd.isna(value) else value


def _build(transfers_root_conn):
    mem = sqlite3.connect(":memory:")
    return build.build_transfer_tables(transfers_root_conn, mem, club_id="arsenal")


def test_player_spell_fee_hand_computed(transfers_root_conn, golden_transfers):
    spell = _build(transfers_root_conn)["drv_player_spell_fee"]
    exp = golden_transfers["expected_player_spell_fee"]

    assert len(spell) == exp["row_count"], "one row per permanent spell-start into the club"
    got = {r.spell_transfer_id: r for r in spell.itertuples()}
    for oid in exp["excluded_out_event_ids"]:
        assert oid not in got, f"{oid} is an OUT event, not a spell-start"
    for e in exp["rows"]:
        row = got[e["spell_transfer_id"]]
        assert row.player_id == e["player_id"], e["spell_transfer_id"]
        assert _norm(row.transfer_season) == e["transfer_season"], e["spell_transfer_id"]
        assert row.transfer_type == e["transfer_type"], e["spell_transfer_id"]
        assert row.fee_status == e["fee_status"], e["spell_transfer_id"]
        assert _norm(row.guaranteed_fee) == e["guaranteed_fee"], e["spell_transfer_id"]
        assert _norm(row.guaranteed_fee_value) == e["guaranteed_fee_value"], e["spell_transfer_id"]


def test_club_season_transfers_hand_computed(transfers_root_conn, golden_transfers):
    season = _build(transfers_root_conn)["drv_club_season_transfers"]
    exp = golden_transfers["expected_club_season_transfers"]

    assert len(season) == exp["row_count"]
    got = {r.transfer_season: r for r in season.itertuples()}
    for e in exp["rows"]:
        row = got[e["transfer_season"]]
        assert row.arrivals_count == e["arrivals_count"], e["transfer_season"]
        assert row.departures_count == e["departures_count"], e["transfer_season"]
        assert row.fee_paid_guaranteed == pytest.approx(e["fee_paid_guaranteed"]), e["transfer_season"]
        assert row.fee_received_guaranteed == pytest.approx(e["fee_received_guaranteed"]), e["transfer_season"]
        assert row.net_spend_guaranteed == pytest.approx(e["net_spend_guaranteed"]), e["transfer_season"]
        assert _norm(row.currency) == e["currency"], e["transfer_season"]
        assert bool(row.fee_paid_is_lower_bound) == e["fee_paid_is_lower_bound"], e["transfer_season"]
        assert bool(row.fee_received_is_lower_bound) == e["fee_received_is_lower_bound"], e["transfer_season"]
        assert row.arrivals_undisclosed_count == e["arrivals_undisclosed_count"], e["transfer_season"]
        assert row.departures_undisclosed_count == e["departures_undisclosed_count"], e["transfer_season"]


def test_date_less_event_excluded_from_seasons_but_present_in_spells(
    transfers_root_conn, golden_transfers
):
    """Gaps stay gaps: a date-less disclosed fee has no Transfer Season, so it
    is excluded from every season row (net spend never fabricated), yet remains
    visible in the spell table with a NULL season."""
    tables = _build(transfers_root_conn)
    dl = golden_transfers["expected_club_season_transfers"]["date_less_excluded"]
    season = tables["drv_club_season_transfers"]
    spell = tables["drv_player_spell_fee"]

    # not folded into any season's paid total
    assert season["fee_paid_guaranteed"].sum() == pytest.approx(0.0)
    # but carried in the spell table with a NULL season and its real fee
    row = spell[spell.spell_transfer_id == dl["spell_transfer_id"]].iloc[0]
    assert pd.isna(row.transfer_season)
    assert row.guaranteed_fee_value == pytest.approx(dl["guaranteed_fee"])


def test_transfer_tables_two_builds_identical(transfers_root_conn):
    """Determinism (PRD-001): two independent builds of the transfer tables are
    identical."""
    frames = []
    for _ in range(2):
        t = _build(transfers_root_conn)
        frames.append({k: v.reset_index(drop=True) for k, v in t.items()})
    for name in ("drv_player_spell_fee", "drv_club_season_transfers"):
        pd.testing.assert_frame_equal(frames[0][name], frames[1][name])
