"""Transfer-side derivation semantics — R9 Transfer Season, R11 spell-scoped
fees. Pinned against data-curator's stable transfer columns (2026-06-07;
full DDL mirror lands when the schema clears alignment cycle 2).

Transfer Season is a DERIVED classification (R9) — it lives here, in the
derived layer, never in root. ARS-005's acceptance binds to
assign_transfer_season() as THE implementation; no second copy exists.

Interface discipline (data-curator divergence notes, 2026-06-07):
  - Currencies are PER-FEE pairs (guaranteed_fee_currency, package_fee_currency,
    loan_fee_currency) — dual-reported deals can differ by layer (R8).
  - source_season_label is the SOURCE's own season tag, as-sourced cross-check
    material only. It NEVER feeds assign_transfer_season(), which derives from
    agreement_date alone. Date-less events (agreement_date NULL, identity via
    the label) get Transfer Season None and are unusable for spell ordering —
    surfaced as coverage gaps, never inferred into sequence.
  - loan_fee is EXCLUDED from lineup cost per R11 (metric is permanent-fee
    cost). Chart-4 treatment is RULED (R16): loan fees are separately-named
    components (loan_fees_paid / loan_fees_received per club-season); headline
    net spend stays Guaranteed-Fee-based — a numerator fee class the ADR-0003
    denominator excludes would corrupt the normalization; the incl.-loan-fees
    variant renders in NB3 with the inclusion named inline; loan fees never
    enter the denominator. Implemented at ARS-008/009.
  - tpo / payee / accounting_valuation / fee_source_id / fee_source_detail /
    notes / batch_id: deliberately not consumed by these functions; structure
    and provenance flags surface in derived-table documentation, not in fee
    arithmetic.
"""

from datetime import date

import pandas as pd

# R9, operationalized. The ruling: summer-window transfers fund the following
# season (a June 2025 CWC-window signing is 2025-26); winter-window transfers
# fund the season under way; out-of-window dates fall to the July 1-June 30
# containing season. Under agreement-dating (R7) every branch reduces to the
# containing July-June season EXCEPT June, which rolls forward: winter (Jan-
# Feb) and out-of-window dates already fall in their funding season, and
# July-Sept summer dates already fall in the season they fund. June is the
# only month where containment (prior season) and funding (following season)
# disagree. Singular and immutable per the one-denominator standard.
TRANSFER_SEASON_RULE = (
    "Transfer Season (R9): the July 1-June 30 season containing the agreement "
    "date, except June dates, which assign to the FOLLOWING season (summer-"
    "window transfers fund the season ahead; June 2025 CWC-window signings "
    "are 2025-26). Winter-window and out-of-window dates resolve to the "
    "containing season by construction."
)

SPELL_FEE_RULE = (
    "Spell-scoped permanent-fee cost (R11): each player contributes the "
    "Guaranteed Fee of his most recent permanent Transfer Event into the "
    "fielding club on or before the match date; re-signings use the new fee; "
    "academy and end-of-contract arrivals are a sourced 0; loanees are 0, "
    "flagged, loan fees excluded; undisclosed fees are null, making totals "
    "stated lower bounds. Loan-with-obligation: the permanent fee dates at "
    "conversion (R7), so before conversion the player is a flagged loanee."
)

# transfer_type values that establish a fee-bearing permanent spell (ADR-0002).
PERMANENT_TYPES = {"permanent", "end-of-contract", "academy-promotion", "swap"}
LOAN_TYPES = {"loan", "loan-with-obligation"}

# THE single mapping point from the ratified transfer DDL
# (pipelines/schema/transfer_schema.sql, 2026-06-07) to the derivation
# contract. payee / fee_source_id / fee_source_detail / notes / batch_id are
# deliberately not selected — provenance and structure annotation, not fee
# arithmetic (tpo and accounting_valuation ride along as structure flags for
# derived-table documentation).
TRANSFERS_QUERY = """
SELECT transfer_id, player_id, from_club_id, to_club_id,
       agreement_date, source_season_label, transfer_type,
       guaranteed_fee, guaranteed_fee_currency,
       package_fee, package_fee_currency,
       loan_fee, loan_fee_currency,
       fee_status, linked_transfer_id,
       tpo, accounting_valuation
FROM transfers
"""


def permanent_fee_value(fee_status, guaranteed_fee):
    """The Guaranteed-Fee contribution of a PERMANENT-type event under R6/R11.
    THE single fee-classification rule (no second copy): resolve_spell_fee and
    the derived spell-fee table both call it.
      - free / academy  -> 0.0  (a SOURCED zero, not a gap)
      - disclosed       -> the Guaranteed Fee (charts default to Guaranteed, R6)
      - undisclosed / not_stated -> None (lower bound; NEVER coerced to 0)
    Loan governance is handled by the caller (loans contribute 0, flagged); this
    function is the permanent branch only.
    """
    if fee_status in ("free", "academy"):
        return 0.0
    if fee_status == "disclosed":
        return float(guaranteed_fee)
    return None


def assign_transfer_season(agreement_date):
    """R9: agreement date -> Transfer Season label, e.g. '2025-26'.

    None in -> None out: a date-less event has NO Transfer Season (gaps stay
    gaps); it cannot join a denominator pool until its date is researched.
    source_season_label is never an input here, by rule.
    """
    if agreement_date is None:
        return None
    if isinstance(agreement_date, str):
        agreement_date = date.fromisoformat(agreement_date)
    start = agreement_date.year if agreement_date.month >= 6 else agreement_date.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def resolve_spell_fee(events, club_id, on_date):
    """R11: the fee a player contributes to club_id's lineup cost on on_date.

    events: that player's Transfer Events (dict-like rows per the ADR-0002
    contract: to_club_id, agreement_date, transfer_type, guaranteed_fee,
    fee_status). Returns dict(fee, fee_status, is_loan, source_event_id).
    fee is None when the governing event's fee is undisclosed (lower-bound
    semantics) or when no event into the club exists on_date (a coverage gap
    for ARS-011/013-class collection, never an inferred 0).
    """
    if isinstance(on_date, str):
        on_date = date.fromisoformat(on_date)
    dated = [
        e for e in events
        if e["to_club_id"] == club_id and e["agreement_date"] is not None
    ]
    undated = [
        e for e in events
        if e["to_club_id"] == club_id and e["agreement_date"] is None
    ]
    into = [e for e in dated if date.fromisoformat(e["agreement_date"]) <= on_date]
    if not into:
        # Date-less events can't be ordered against the match date; they make
        # the gap VISIBLE (undated_events) but are never inferred into sequence.
        status = "undated_events" if undated else "no_event"
        return {"fee": None, "fee_status": status, "is_loan": False,
                "source_event_id": None}
    governing = max(into, key=lambda e: e["agreement_date"])
    if governing["transfer_type"] in LOAN_TYPES:
        return {"fee": 0.0, "fee_status": governing["fee_status"], "is_loan": True,
                "source_event_id": governing["transfer_id"]}
    fee = permanent_fee_value(governing["fee_status"], governing.get("guaranteed_fee"))
    return {"fee": fee, "fee_status": governing["fee_status"], "is_loan": False,
            "source_event_id": governing["transfer_id"]}


def directional_views(events, club_id):
    """ADR-0002: Fee Paid / Fee Received are directional DERIVED views over
    the single Transfer Event row — one event, consumed by both clubs.
    Returns (paid_events, received_events) for club_id.

    Ratified DDL convention: academy promotions carry from_club = to_club
    (the type carries the meaning), so 'received' requires from == club AND
    to != club — a self-move is never a receipt."""
    paid = [e for e in events if e["to_club_id"] == club_id]
    received = [
        e for e in events
        if e["from_club_id"] == club_id and e["to_club_id"] != club_id
    ]
    return paid, received


# ---------------------------------------------------------------------------
# Derived TABLES (ARS-005, RAW — actual fees, not season-normalized). The
# cohort-max Guaranteed-Fee normalization (ADR-0003) and EUR conversion are a
# separate, later concern (ARS-008/009); these tables are as-sourced.
# ---------------------------------------------------------------------------

SPELL_FEE_ADJUSTMENT = (
    "Player spell fee (RAW, R9/R11/R6) — one row per permanent spell-start "
    "Transfer Event INTO the club (transfer_type in {permanent, end-of-contract, "
    "academy-promotion, swap}; loans do not begin a spell). transfer_season is "
    "DERIVED from agreement_date alone (R9; date-less events get NULL — gaps stay "
    "gaps, never ordered by source_season_label). guaranteed_fee_value applies "
    "the R6/R11 classification: disclosed -> Guaranteed Fee; free/academy -> a "
    "sourced 0.0; undisclosed/not_stated -> NULL (lower bound, never 0). Fees are "
    "AS-SOURCED in their own currency (no EUR conversion, no normalization — those "
    "are ADR-0003/ARS-008-9). package_fee is carried raw and is mostly NULL "
    "(named B005 coverage limitation; package completeness deferred to ARS-008)."
)

CLUB_SEASON_ADJUSTMENT = (
    "Club-season transfers (RAW, ADR-0002 directional views + R9 + R16) — one row "
    "per (club, Transfer Season). Fee Paid / Fee Received are directional views "
    "over the single Transfer Event row (paid: to==club; received: from==club AND "
    "to!=club — an academy self-move is never a receipt). fee_paid_guaranteed / "
    "fee_received_guaranteed sum DISCLOSED Guaranteed Fees on permanent-type "
    "events only; net_spend_guaranteed = paid - received (R16: headline net spend "
    "is Guaranteed-Fee-based; loan fees are excluded here and are a separately-"
    "named component deferred to ARS-008/009). *_is_lower_bound flags mark seasons "
    "carrying permanent moves whose fee is undisclosed/not_stated (the sum is then "
    "a stated lower bound, never inferred). RAW: fees are as-sourced in `currency` "
    "(asserted single per season; cohort-max EUR normalization is ADR-0003/ARS-008-9). "
    "Date-less events have no Transfer Season and are EXCLUDED from season rows "
    "(visible instead in drv_player_spell_fee with a NULL season)."
)

_SPELL_FEE_COLUMNS = [
    "club_id", "player_id", "spell_transfer_id", "from_club_id",
    "agreement_date", "transfer_season", "transfer_type", "fee_status",
    "guaranteed_fee", "guaranteed_fee_currency", "guaranteed_fee_value",
    "package_fee", "package_fee_currency", "tpo", "accounting_valuation",
]

_CLUB_SEASON_COLUMNS = [
    "club_id", "transfer_season", "currency",
    "arrivals_count", "departures_count",
    "fee_paid_guaranteed", "fee_received_guaranteed", "net_spend_guaranteed",
    "fee_paid_is_lower_bound", "fee_received_is_lower_bound",
    "arrivals_undisclosed_count", "departures_undisclosed_count",
]


def _events_from_df(transfers_df):
    """Root rows (read via TRANSFERS_QUERY) -> event dicts with NaN -> None, so
    the ruling helpers see real Nones (gaps stay gaps)."""
    df = transfers_df.astype(object).where(pd.notnull(transfers_df), None)
    return df.to_dict("records")


def derive_player_spell_fee(transfers_df, club_id):
    """RAW per-spell fee table for club_id. See SPELL_FEE_ADJUSTMENT."""
    rows = []
    for e in _events_from_df(transfers_df):
        if e["to_club_id"] != club_id or e["transfer_type"] not in PERMANENT_TYPES:
            continue
        rows.append({
            "club_id": club_id,
            "player_id": e["player_id"],
            "spell_transfer_id": e["transfer_id"],
            "from_club_id": e["from_club_id"],
            "agreement_date": e["agreement_date"],
            "transfer_season": assign_transfer_season(e["agreement_date"]),
            "transfer_type": e["transfer_type"],
            "fee_status": e["fee_status"],
            "guaranteed_fee": e["guaranteed_fee"],
            "guaranteed_fee_currency": e["guaranteed_fee_currency"],
            "guaranteed_fee_value": permanent_fee_value(
                e["fee_status"], e["guaranteed_fee"]
            ),
            "package_fee": e["package_fee"],
            "package_fee_currency": e["package_fee_currency"],
            "tpo": e["tpo"],
            "accounting_valuation": e["accounting_valuation"],
        })
    df = pd.DataFrame(rows, columns=_SPELL_FEE_COLUMNS)
    if df.empty:
        return df
    # Deterministic order; date-less spells sort last (NULL season).
    df = df.assign(_k=df["agreement_date"].where(df["agreement_date"].notna(), "9999-99-99"))
    return df.sort_values(["_k", "spell_transfer_id"]).drop(columns="_k").reset_index(drop=True)


def derive_club_season_transfers(transfers_df, club_id):
    """RAW per-(club, Transfer Season) directional summary. See
    CLUB_SEASON_ADJUSTMENT."""
    events = _events_from_df(transfers_df)
    paid, received = directional_views(events, club_id)

    agg = {}

    def bucket(season):
        return agg.setdefault(season, {
            "arrivals": 0, "departures": 0,
            "fee_paid": 0.0, "fee_received": 0.0,
            "paid_lb": 0, "recv_lb": 0,
            "currencies": set(),
        })

    def fold(event_list, side):
        for e in event_list:
            season = assign_transfer_season(e["agreement_date"])
            if season is None:  # date-less: no season, gaps stay gaps
                continue
            b = bucket(season)
            b["arrivals" if side == "paid" else "departures"] += 1
            if e["transfer_type"] not in PERMANENT_TYPES:
                continue  # loans carry no Guaranteed Fee here (R16 defers loan fees)
            value = permanent_fee_value(e["fee_status"], e["guaranteed_fee"])
            if value is None:
                b["paid_lb" if side == "paid" else "recv_lb"] += 1
            else:
                b["fee_paid" if side == "paid" else "fee_received"] += value
                if value > 0:
                    b["currencies"].add(e["guaranteed_fee_currency"])

    fold(paid, "paid")
    fold(received, "received")

    rows = []
    for season in sorted(agg):
        b = agg[season]
        if len(b["currencies"]) > 1:
            raise ValueError(
                f"{club_id} {season}: disclosed fees mix currencies "
                f"{sorted(b['currencies'])} — RAW net spend cannot sum across "
                "currencies without the ADR-0003 EUR conversion (ARS-008/009). "
                "Refusing to fabricate a cross-currency total."
            )
        currency = next(iter(b["currencies"])) if b["currencies"] else None
        rows.append({
            "club_id": club_id,
            "transfer_season": season,
            "currency": currency,
            "arrivals_count": b["arrivals"],
            "departures_count": b["departures"],
            "fee_paid_guaranteed": b["fee_paid"],
            "fee_received_guaranteed": b["fee_received"],
            "net_spend_guaranteed": b["fee_paid"] - b["fee_received"],
            "fee_paid_is_lower_bound": bool(b["paid_lb"]),
            "fee_received_is_lower_bound": bool(b["recv_lb"]),
            "arrivals_undisclosed_count": b["paid_lb"],
            "departures_undisclosed_count": b["recv_lb"],
        })
    return pd.DataFrame(rows, columns=_CLUB_SEASON_COLUMNS)
