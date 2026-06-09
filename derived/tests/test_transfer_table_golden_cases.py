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
    # §2 mirror of the real rebuild order: the denominator (§1) must exist before
    # the club-season table, which normalizes by it. The fixture's own disclosed
    # rows define the fixture's per-season D — so the §2 EUR/normalized columns
    # are derived from the same fixture, not from real root.
    build.build_season_denominator(transfers_root_conn, mem)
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
    # §2 table fans across the 6 collected clubs; the golden block is Arsenal-
    # scoped, so assert against Arsenal's rows.
    all_season = _build(transfers_root_conn)["drv_club_season_transfers"]
    season = all_season[all_season.club_id == "arsenal"]
    exp = golden_transfers["expected_club_season_transfers"]

    assert len(season) == exp["row_count"], "Arsenal club-season row count"
    got = {r.transfer_season: r for r in season.itertuples()}
    for e in exp["rows"]:
        row = got[e["transfer_season"]]
        s = e["transfer_season"]
        assert row.arrivals_count == e["arrivals_count"], s
        assert row.departures_count == e["departures_count"], s
        # RAW guaranteed sums (now D-020 outlet-inclusive).
        assert row.fee_paid_guaranteed == pytest.approx(e["fee_paid_guaranteed"]), s
        assert row.fee_received_guaranteed == pytest.approx(e["fee_received_guaranteed"]), s
        assert row.net_spend_guaranteed == pytest.approx(e["net_spend_guaranteed"]), s
        assert _norm(row.currency) == e["currency"], s
        # EUR layer (ADR-0006).
        assert _norm(row.fee_paid_eur) == pytest.approx(e["fee_paid_eur"]), s
        assert _norm(row.fee_received_eur) == pytest.approx(e["fee_received_eur"]), s
        assert _norm(row.net_spend_eur) == pytest.approx(e["net_spend_eur"]), s
        # Normalized layer (ADR-0003); None where the fixture has no D(season).
        for col in ("fee_paid_norm", "fee_received_norm", "net_spend_norm"):
            got_val, exp_val = _norm(getattr(row, col)), e[col]
            if exp_val is None:
                assert got_val is None, f"{s}.{col} expected None (no fixture D)"
            else:
                assert got_val == pytest.approx(exp_val), f"{s}.{col}"
        # Two directional flags (replace the retired *_is_lower_bound).
        assert bool(row.has_fee_gap) == e["has_fee_gap"], s
        assert bool(row.includes_outlet_figure) == e["includes_outlet_figure"], s
        assert row.arrivals_undisclosed_count == e["arrivals_undisclosed_count"], s
        assert row.departures_undisclosed_count == e["departures_undisclosed_count"], s


def test_norm_invariant_holds_where_denominator_exists(transfers_root_conn):
    """ARS-008 AC: net_spend_norm == fee_paid_norm - fee_received_norm exactly,
    on every row that HAS a normalization (a non-null net_spend_norm)."""
    all_season = _build(transfers_root_conn)["drv_club_season_transfers"]
    norm = all_season.dropna(subset=["net_spend_norm"])
    for r in norm.itertuples():
        assert r.net_spend_norm == pytest.approx(
            r.fee_paid_norm - r.fee_received_norm, abs=1e-9
        ), r.transfer_season


def test_date_less_event_excluded_from_seasons_but_present_in_spells(
    transfers_root_conn, golden_transfers
):
    """Gaps stay gaps: the DATE-LESS disclosed fee (T10 Suker, 3.5) has no
    Transfer Season, so it never lands in any season row (its fee is never
    summed), yet stays visible in the spell table with a NULL season. (T11 Ozil
    DOES land — it is dated 2013-14 — so the season-paid total is its 42.5, not
    0; the date-less guard is specifically that T10's 3.5 is absent.)"""
    tables = _build(transfers_root_conn)
    dl = golden_transfers["expected_club_season_transfers"]["date_less_excluded"]
    season = tables["drv_club_season_transfers"]
    spell = tables["drv_player_spell_fee"]

    # T10's 3.5 is in NO season row: the only paid figure anywhere is T11's 42.5.
    ars = season[season.club_id == "arsenal"]
    assert ars["fee_paid_guaranteed"].sum() == pytest.approx(42.5), (
        "only T11 (dated) contributes; T10 (date-less) is excluded"
    )
    assert dl["guaranteed_fee"] not in set(ars["fee_paid_guaranteed"]), (
        "the date-less 3.5 never appears as a season's paid total"
    )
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
