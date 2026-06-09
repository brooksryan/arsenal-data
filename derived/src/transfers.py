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

import re
from datetime import date

import pandas as pd

# R9, operationalized. The ruling: summer-window transfers fund the following
# season (a June 2025 CWC-window signing is 2025-26); winter-window transfers
# fund the season under way; out-of-window dates fall to the July 1-June 30
# containing season. Under agreement-dating (R7) every branch reduces to the
# containing July-June season EXCEPT the summer-window months, which roll
# forward: winter (Jan-Feb) and out-of-window dates already fall in their
# funding season, and July-Sept summer dates already fall in the season they
# fund. The rollforward window is the summer-window months. Singular and
# immutable per the one-denominator standard.
#
# BOUNDARY FIX (B018 gate, historian-verified): the summer window opens in
# LATE MAY, not 1 June. The prior cutoff (month >= 6) misclassified late-May
# summer deals to the season ending — most load-bearing case: Andriy
# Shevchenko (Chelsea, agreement_date 2006-05-31) is the 2006-07 cohort-max
# setter, but month>=6 sent him to 2005-06. The rollforward boundary is now
# 26 May: an agreement on/after 26 May (or in June) funds the following
# season. Validated against source_season_label across the full dataset (61
# derived-vs-label diffs, 52 of them the late-May/June summer-window class the
# fix resolves; the residual handful are genuine end-of-season late-May deals,
# e.g. Alan Smith 2004-05-26 -> 2003-04, Piqué 2008-05-27 -> 2007-08 -- a
# named limitation of any pure-calendar rule, and NONE are denominator
# setters, so the cohort-max table is unaffected by them). The cutoff DAY does
# not move any season's setter (verified: cutoff 22/26/31 give identical
# setters across all 23 seasons); 26 is the documented summer-window opening.
# agreement_date stays the sole source-of-truth (R7); source_season_label is
# validation/reconciliation material only, never an input to the derivation.
SUMMER_ROLLFORWARD_MONTH = 5   # late May onward rolls into the following season
SUMMER_ROLLFORWARD_DAY = 26    # the summer window opens 26 May (B018 gate fix)

TRANSFER_SEASON_RULE = (
    "Transfer Season (R9): the July 1-June 30 season containing the agreement "
    "date, except summer-window dates (26 May onward, through June), which "
    "assign to the FOLLOWING season (summer-window transfers fund the season "
    "ahead; June 2025 CWC-window signings are 2025-26; Shevchenko 31 May 2006 "
    "is the 2006-07 setter). Winter-window and out-of-window dates resolve to "
    "the containing season by construction. agreement_date is the sole "
    "source-of-truth (R7); source_season_label is cross-check material only."
)

SPELL_FEE_RULE = (
    "Spell-scoped permanent-fee cost (R11): each player contributes the "
    "Guaranteed Fee of his most recent permanent Transfer Event into the "
    "fielding club on or before the match date; re-signings use the new fee; "
    "academy and end-of-contract(free) arrivals are a sourced 0; loanees are 0, "
    "flagged, loan fees excluded. Fee classification is the D-020 OUTLET-"
    "INCLUSIVE numerator_fee_value: a guaranteed_fee that is present counts "
    "whether disclosed OR undisclosed/not_stated (outlet-reported); only a "
    "TRULY no-figure event (guaranteed_fee null) is None — a genuine gap, never "
    "coerced to 0. Loan-with-obligation: the permanent fee dates at conversion "
    "(R7), so before conversion the player is a flagged loanee."
)

# Coverage Window Transfer Seasons (CONTEXT.md): the fixed span 2003-04 season
# start -> 1 Jun 2026 maps to Transfer Seasons 2003-04 ... 2025-26 (23 seasons).
# §2 is the Chart-4 transfer-value table — its normalized columns require a
# per-season cohort-max denominator, which exists only in-window. WI-010 pre-
# window arrival events (B022: Ljungberg 1998-99, Henry 1999-00, ...) are
# collected ONLY to spell-scope §3 lineup cost; they must NOT create degenerate,
# un-normalizable pre-window club-season rows here. The filter is applied BEFORE
# FX, so a pre-euro pre-window fee never reaches the converter (no §2 pre-euro
# handling is needed — there are no pre-euro seasons in 2003-26).
COVERAGE_WINDOW_FIRST_SEASON = "2003-04"
COVERAGE_WINDOW_LAST_SEASON = "2025-26"


def _in_coverage_window(season):
    """True if a Transfer Season label is inside the Coverage Window
    (2003-04 ... 2025-26). 'YYYY-YY' labels sort lexicographically by first year,
    so a string range is exact and total over the window's span."""
    return COVERAGE_WINDOW_FIRST_SEASON <= season <= COVERAGE_WINDOW_LAST_SEASON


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


def numerator_fee_value(fee_status, guaranteed_fee):
    """THE spell-fee/spend classifier (D-020 outlet-inclusive). The single
    fee-classification rule (no second copy): derive_club_season_transfers
    (RAW + EUR), resolve_spell_fee's cost path, and
    drv_player_spell_fee.guaranteed_fee_value all call it.

    Coherence ruling (team-lead): the fee is the fee — outlet-inclusive
    EVERYWHERE. The Walcott/B020 backfill lands outlet-reported fees (Ozil
    £42.5m, Mustafi £35m, Maguire £80m, …) as guaranteed_fee carrying
    fee_status='undisclosed'; a disclosed-only filter would silently drop the
    whole backfill and understate spend by hundreds of millions.
      - free / academy           -> 0.0  (a SOURCED zero, not a gap)
      - guaranteed_fee non-null  -> the Guaranteed Fee, whether disclosed OR
                                    undisclosed/not_stated (outlet-inclusive)
      - guaranteed_fee null      -> None (a genuine no-figure gap; NEVER 0)
    Loan governance is the caller's (loans contribute 0, flagged); this is the
    permanent branch only.

    The §1 denominator is the ONLY disclosed-only consumer and pre-filters its
    pool in SQL (WHERE fee_status='disclosed') — it never calls this, so the
    outlet-inclusive switch does not touch the normalization SCALE.
    """
    if fee_status in ("free", "academy"):
        return 0.0
    if guaranteed_fee is None:
        return None
    return float(guaranteed_fee)


def fee_figure_kind(fee_status, guaranteed_fee):
    """Direction of a permanent move's fee uncertainty, for the two §2 flags.
      - 'gap'    : no figure at all (undisclosed/not_stated, guaranteed_fee
                   null) -> the total UNDERSTATES (a floor). Lifts has_fee_gap.
      - 'outlet' : an outlet-reported undisclosed/not_stated figure
                   (guaranteed_fee non-null) -> a SOFT estimate, could over- or
                   under-state. Lifts includes_outlet_figure.
      - 'firm'   : disclosed-with-figure, or a sourced 0 (free/academy) -> no
                   uncertainty contributed.
    The two directions are carried SEPARATELY (team-lead ruling): a gap is a
    floor, an outlet figure is a soft estimate — collapsing them into one
    'lower bound' boolean would mislabel a soft estimate as a floor.
    """
    if fee_status in ("free", "academy", "disclosed"):
        return "firm"
    # undisclosed / not_stated:
    return "outlet" if guaranteed_fee is not None else "gap"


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
    # Summer window opens 26 May (B018 gate fix): June onward, or late May,
    # rolls into the following season. Earlier dates fall to the containing
    # July-June season.
    rolls_forward = agreement_date.month > SUMMER_ROLLFORWARD_MONTH or (
        agreement_date.month == SUMMER_ROLLFORWARD_MONTH
        and agreement_date.day >= SUMMER_ROLLFORWARD_DAY
    )
    start = agreement_date.year if rolls_forward else agreement_date.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def resolve_spell_fee(events, club_id, on_date):
    """R11: the fee a player contributes to club_id's lineup cost on on_date.

    events: that player's Transfer Events (dict-like rows per the ADR-0002
    contract: to_club_id, agreement_date, transfer_type, guaranteed_fee,
    fee_status). Returns dict(fee, fee_status, is_loan, source_event_id).
    fee follows the D-020 outlet-inclusive numerator_fee_value: present whether
    disclosed OR undisclosed-with-figure; None only when the governing event has
    NO figure (guaranteed_fee null) or when no event into the club exists
    on_date (a coverage gap, never an inferred 0).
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
    fee = numerator_fee_value(governing["fee_status"], governing.get("guaranteed_fee"))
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
    "Club-season transfers (§2: ADR-0002 directional views + R9 + R16 + D-020 "
    "outlet-inclusive + ADR-0006 EUR + ADR-0003 normalization) — one row per "
    "(club, Transfer Season). Fee Paid / Fee Received are directional views over "
    "the single Transfer Event row (paid: to==club; received: from==club AND "
    "to!=club — an academy self-move is never a receipt). Fees on permanent-type "
    "events only (loans excluded, R16: loan fees are a separately-named component, "
    "never headline net). The numerator is the D-020 OUTLET-INCLUSIVE "
    "numerator_fee_value: guaranteed_fee present (disclosed OR undisclosed/"
    "not_stated, e.g. the B020 backfill Ozil £42.5m, Mustafi £35m) counts; "
    "guaranteed_fee null is a genuine gap (None, never 0). RAW guaranteed columns "
    "(fee_paid_guaranteed / fee_received_guaranteed / net_spend_guaranteed) are "
    "as-sourced sums kept for GBP-only convenience (`currency` = the single "
    "currency, or 'mixed'); the EUR columns (fee_paid_eur / fee_received_eur / "
    "net_spend_eur) convert every event to EUR at its agreement-date ECB rate "
    "(ADR-0006) then sum — cross-currency-safe (no raise). Normalized columns "
    "(fee_paid_norm / fee_received_norm / net_spend_norm = 100*EUR/D(season)) "
    "rescale by the SAME per-season cohort-max denominator (ADR-0003), so "
    "net_spend_norm == fee_paid_norm - fee_received_norm exactly and the sign "
    "cannot flip. WITHIN-season only — D varies by season, so normalized values "
    "are NEVER accumulated across seasons (no cumulative normalized column "
    "exists). Two directional flags (replacing the retired *_is_lower_bound): "
    "has_fee_gap (a no-figure permanent move -> total UNDERSTATES, a floor) and "
    "includes_outlet_figure (an outlet-reported undisclosed figure -> SOFT "
    "estimate, could over/under-state). Scoped to the COVERAGE WINDOW Transfer "
    "Seasons (2003-04 ... 2025-26): pre-window arrival events collected for §3 "
    "lineup spell-scoping (B022: Ljungberg 1998-99, Henry 1999-00, ...) do NOT "
    "create degenerate, un-normalizable pre-window rows here (the cohort-max "
    "denominator exists only in-window); the filter is applied before FX, so no "
    "pre-euro fee reaches the converter. Date-less events have no Transfer Season "
    "and are EXCLUDED from season rows (visible in drv_player_spell_fee, NULL "
    "season)."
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
    # RAW as-sourced guaranteed sums (outlet-inclusive, D-020). Convenience for
    # GBP-only clubs; `currency` is the single currency or 'mixed'.
    "fee_paid_guaranteed", "fee_received_guaranteed", "net_spend_guaranteed",
    # EUR layer (ADR-0006): every event converted at its agreement-date rate.
    "fee_paid_eur", "fee_received_eur", "net_spend_eur",
    # Normalized layer (ADR-0003): 100*EUR / D(season), within-season only.
    "fee_paid_norm", "fee_received_norm", "net_spend_norm",
    # Two directional uncertainty flags (replace the retired *_is_lower_bound).
    "has_fee_gap", "includes_outlet_figure",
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
            "guaranteed_fee_value": numerator_fee_value(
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


def derive_club_season_transfers(transfers_df, club_id, fx_rates=None, denominator=None):
    """Per-(club, Transfer Season) directional summary — §2 (D-020 outlet-
    inclusive + ADR-0006 EUR + ADR-0003 normalization). See CLUB_SEASON_ADJUSTMENT.

    fx_rates: an fx.FxRates instance. When None (legacy RAW-only call), only the
    RAW guaranteed columns are produced; the EUR/normalized columns and flags are
    NULL. The §2 build always passes fx_rates + denominator.
    denominator: dict season -> D(season) EUR (from drv_season_denominator). A
    season absent from it cannot be normalized (normalized columns stay None);
    that surfaces a denominator gap rather than fabricating a scale.
    """
    events = _events_from_df(transfers_df)
    paid, received = directional_views(events, club_id)

    agg = {}

    def bucket(season):
        return agg.setdefault(season, {
            "arrivals": 0, "departures": 0,
            "fee_paid": 0.0, "fee_received": 0.0,
            "fee_paid_eur": 0.0, "fee_received_eur": 0.0,
            "paid_lb": 0, "recv_lb": 0,
            "currencies": set(),
            "has_gap": False, "has_outlet": False,
        })

    def fold(event_list, side):
        for e in event_list:
            season = assign_transfer_season(e["agreement_date"])
            if season is None:  # date-less: no season, gaps stay gaps
                continue
            if not _in_coverage_window(season):
                # Pre-window (or post-window) Transfer Season: §2 is the Chart-4
                # Coverage-Window table and has no denominator outside 2003-26, so
                # a pre-window row (e.g. Ljungberg 1998-99 from the B022 lineup-
                # cost backfill) would be degenerate / un-normalizable. Skip it
                # BEFORE any FX so a pre-euro fee never reaches the converter; the
                # event still feeds §3 lineup spell-scoping, just not §2.
                continue
            b = bucket(season)
            b["arrivals" if side == "paid" else "departures"] += 1
            if e["transfer_type"] not in PERMANENT_TYPES:
                continue  # loans carry no Guaranteed Fee here (R16 defers loan fees)
            # D-020 outlet-inclusive classifier + direction-of-uncertainty.
            value = numerator_fee_value(e["fee_status"], e["guaranteed_fee"])
            kind = fee_figure_kind(e["fee_status"], e["guaranteed_fee"])
            if kind == "gap":
                # No-figure permanent move -> the total UNDERSTATES (a floor).
                b["has_gap"] = True
                b["paid_lb" if side == "paid" else "recv_lb"] += 1
                continue
            if kind == "outlet":
                # Outlet-reported undisclosed figure -> a SOFT estimate.
                b["has_outlet"] = True
            # value is non-None here (firm-with-0 or a figure). Sum RAW + EUR.
            b["fee_paid" if side == "paid" else "fee_received"] += value
            if value > 0:
                b["currencies"].add(e["guaranteed_fee_currency"])
            if fx_rates is not None and value > 0:
                # In-window seasons are all >= 2003-04, so every agreement_date
                # post-dates the ECB series start — no pre-euro fee reaches here.
                eur, _, _ = fx_rates.to_eur(
                    value, e["guaranteed_fee_currency"], e["agreement_date"]
                )
                b["fee_paid_eur" if side == "paid" else "fee_received_eur"] += eur

    fold(paid, "paid")
    fold(received, "received")

    rows = []
    for season in sorted(agg):
        b = agg[season]
        # EUR summation replaces the old cross-currency RAISE (ADR-0006). The RAW
        # `currency` field is now descriptive only: the single currency, or
        # 'mixed' when a season has both £ and € (the EUR columns are the
        # cross-currency-safe total; RAW guaranteed is a same-currency
        # convenience). No raise — mixing is expected for the European cohort.
        if len(b["currencies"]) > 1:
            currency = "mixed"
        elif b["currencies"]:
            currency = next(iter(b["currencies"]))
        else:
            currency = None

        fee_paid_eur = fee_received_eur = net_spend_eur = None
        fee_paid_norm = fee_received_norm = net_spend_norm = None
        if fx_rates is not None:
            fee_paid_eur = b["fee_paid_eur"]
            fee_received_eur = b["fee_received_eur"]
            net_spend_eur = fee_paid_eur - fee_received_eur
            D = (denominator or {}).get(season)
            if D:  # within-season normalization by the SAME cohort-max D
                fee_paid_norm = 100.0 * fee_paid_eur / D
                fee_received_norm = 100.0 * fee_received_eur / D
                net_spend_norm = 100.0 * net_spend_eur / D

        rows.append({
            "club_id": club_id,
            "transfer_season": season,
            "currency": currency,
            "arrivals_count": b["arrivals"],
            "departures_count": b["departures"],
            "fee_paid_guaranteed": b["fee_paid"],
            "fee_received_guaranteed": b["fee_received"],
            "net_spend_guaranteed": b["fee_paid"] - b["fee_received"],
            "fee_paid_eur": fee_paid_eur,
            "fee_received_eur": fee_received_eur,
            "net_spend_eur": net_spend_eur,
            "fee_paid_norm": fee_paid_norm,
            "fee_received_norm": fee_received_norm,
            "net_spend_norm": net_spend_norm,
            "has_fee_gap": bool(b["has_gap"]),
            "includes_outlet_figure": bool(b["has_outlet"]),
            "arrivals_undisclosed_count": b["paid_lb"],
            "departures_undisclosed_count": b["recv_lb"],
        })

    df = pd.DataFrame(rows, columns=_CLUB_SEASON_COLUMNS)
    # Build-time INVARIANT (ARS-008 AC): normalized net is a pure rescale of EUR
    # net by the SAME D -> net_spend_norm == fee_paid_norm - fee_received_norm,
    # exact. Asserted here so a future denominator-join bug fails loud, never
    # silently flips a sign.
    norm = df.dropna(subset=["net_spend_norm"])
    if not norm.empty:
        lhs = norm["net_spend_norm"].to_numpy()
        rhs = (norm["fee_paid_norm"] - norm["fee_received_norm"]).to_numpy()
        import numpy as np
        if not np.allclose(lhs, rhs, rtol=0, atol=1e-9):
            raise AssertionError(
                f"{club_id}: net_spend_norm != fee_paid_norm - fee_received_norm "
                "— normalized net is not a pure rescale (separate-denominator "
                "bug); refusing to publish a sign-unstable normalization."
            )
    return df


# ---------------------------------------------------------------------------
# drv_season_denominator (ARS-008, derived-contract §1). The cohort-max
# Guaranteed-Fee denominator per Transfer Season, in EUR (ADR-0003 + ADR-0006).
# Reads root cohort-buyer disclosed permanent guaranteed fees, converts each to
# EUR at its agreement-date ECB rate, takes the per-season MAX. Distinct from
# the Arsenal-scoped RAW tables above: this is cohort-WIDE (all 18 buyers).
# ---------------------------------------------------------------------------

SEASON_DENOMINATOR_ADJUSTMENT = (
    "Cohort-max Guaranteed-Fee denominator (ADR-0003 normalization + ADR-0006 "
    "FX) — one row per Transfer Season = the largest GUARANTEED fee paid by any "
    "of the 18 cohort clubs AS BUYER that season, in EUR. Pool: transfers where "
    "to_club_id in the 18-club FULL_COHORT, transfer_type in {permanent, "
    "end-of-contract, academy-promotion, swap}, fee_status='disclosed' (the ONLY "
    "disclosed-only consumer — pre-filtered pool; undisclosed/outlet-backfill "
    "figures are EXCLUDED, never set or tie D), guaranteed_fee non-null (package "
    "is never read). Each candidate's guaranteed_fee is converted to EUR at its "
    "agreement_date ECB reference rate (ADR-0006 rule A carry-forward; EUR passes "
    "at 1.0); D(season) = MAX over candidates AFTER FX (the nominal max can be the "
    "wrong one cross-currency — De Bruyne £54.5m beats Di Maria €63m only post-FX). "
    "transfer_season is DERIVED from agreement_date (R9, summer window opens 26 "
    "May), never source_season_label. DATE-LESS candidates (agreement_date NULL, "
    "season identified via source_season_label) enter their season's pool via the "
    "ADR-0006 rule §0-B canonical anchor (summer -> 01 Aug of the window year) so "
    "candidate_count is complete and none silently drop; when the SETTER itself "
    "used an imputed anchor, fx_date_imputed=1 (Torres 2007-08: date-less £27.2m "
    "-> €40.3m at 01 Aug 2007, the 2007-08 setter). is_tie=1 when >=2 candidates "
    "are within 1% of D (captures equal-headline cross-currency/cross-date deals: "
    "Ronaldinho=Beckham 2003-04, Rice=Caicedo 2023-24, Thiago Silva~Modric "
    "2012-13). Guard: a season with ZERO qualifying candidates refuses to build "
    "(a missing denominator must never silently drop a season's normalization)."
)

# is_tie relative tolerance: two candidates count as tied when within this
# fraction of D. A pure post-FX numeric equality misses the real ties, because
# equal-HEADLINE deals land at slightly different EUR (different agreement-date
# ECB rates, or a GBP-vs-EUR as-sourced pair): Rice and Caicedo are both
# £100m but ~€0.85m apart post-FX (different July/Aug 2023 rates); Ronaldinho
# €25m EUR vs Beckham £17.25m->€24.87m are ~€0.13m apart. 1% of D captures
# these honest ties (and the genuine 2012-13 EUR cluster Thiago Silva~Modric)
# while excluding every clear-setter season (next-nearest gap is 2021-22's
# 2.1%). Named, not silent — quoted in NB3 alongside the tie flag.
TIE_RELATIVE_TOLERANCE = 0.01

_SEASON_DENOMINATOR_COLUMNS = [
    "transfer_season",
    "denominator_eur",
    "setter_transfer_id",
    "setter_player_id",
    "setter_to_club_id",
    "setter_fee_as_sourced",
    "setter_currency",
    "setter_fx_rate",
    "setter_fx_date",
    "is_tie",
    "fx_date_imputed",
    "candidate_count",
]

# Cohort-wide denominator query: cohort-buyer disclosed permanent guaranteed
# fees only (the §1 pre-filtered, disclosed-only pool). Buyer is one of the 18;
# seller is anyone. Cohort ids are bound as parameters by the caller.
SEASON_DENOMINATOR_QUERY = """
SELECT transfer_id, player_id, to_club_id,
       agreement_date, source_season_label, transfer_type,
       guaranteed_fee, guaranteed_fee_currency
FROM transfers
WHERE to_club_id IN ({placeholders})
  AND fee_status = 'disclosed'
  AND guaranteed_fee IS NOT NULL
"""


def _normalize_season_label(label):
    """SOURCE season label ('2007-08','07/08','2007-2008') -> 'YYYY-YY', or None
    if unparseable. Used ONLY to place a DATE-LESS candidate into its season's
    pool (ADR-0006 §0-B); never as source-of-truth for a DATED row (R9 derives
    those from agreement_date)."""
    if label is None:
        return None
    label = label.strip()
    for pat, fn in (
        (r"(\d{4})[-/](\d{4})$", lambda m: f"{m.group(1)}-{m.group(2)[-2:]}"),
        (r"(\d{4})[-/](\d{2})$", lambda m: f"{m.group(1)}-{m.group(2)}"),
        (
            r"(\d{2})[-/](\d{2})$",
            lambda m: f"{(2000 if int(m.group(1)) < 80 else 1900) + int(m.group(1))}"
            f"-{m.group(2)}",
        ),
    ):
        m = re.match(pat, label)
        if m:
            return fn(m)
    return None


def _canonical_anchor(season):
    """ADR-0006 §0-B canonical-anchor for a date-less candidate: summer window ->
    01 Aug of the season's first year. (Winter -> 31 Jan is reserved for a
    winter-labeled date-less row; the source label carries only the season, and
    every date-less cohort candidate observed is a summer-window deal, so the
    summer anchor applies. A winter date-less setter, if one ever lands, would
    surface as a register/historian item — not silently anchored summer.)"""
    return f"{int(season[:4])}-08-01"


def derive_season_denominator(transfers_df, fx_rates):
    """Cohort-max EUR Guaranteed-Fee denominator per Transfer Season (§1).

    transfers_df: rows from SEASON_DENOMINATOR_QUERY (already pre-filtered to
    the cohort-buyer, disclosed, guaranteed-non-null pool — the ONLY
    disclosed-only consumer). fx_rates: an fx.FxRates instance.

    Each candidate is converted to EUR at its agreement_date ECB rate; a
    date-less candidate is placed into its season via the source_season_label
    and converted at the §0-B canonical anchor (fx_date_imputed rides on the
    candidate). D(season) = MAX over candidates AFTER FX. See
    SEASON_DENOMINATOR_ADJUSTMENT for the full named method.
    """
    rows = transfers_df.astype(object).where(pd.notnull(transfers_df), None).to_dict(
        "records"
    )
    pools = {}  # season -> list of candidate dicts
    for e in rows:
        if e["transfer_type"] not in PERMANENT_TYPES:
            continue
        agreement_date = e["agreement_date"]
        if agreement_date is not None:
            season = assign_transfer_season(agreement_date)
            fx_lookup_date = agreement_date
            imputed = False
        else:
            # Date-less: place via label + canonical anchor (§0-B). A candidate
            # whose label won't parse cannot be placed in any season; that is a
            # loud root/register gap, not a silent drop.
            season = _normalize_season_label(e["source_season_label"])
            if season is None:
                raise ValueError(
                    f"Date-less disclosed candidate {e['transfer_id']!r} has an "
                    f"unparseable source_season_label "
                    f"{e['source_season_label']!r} — cannot place it in a "
                    "denominator pool. Root/register gap (ADR-0006 §0-B needs a "
                    "resolvable season); refusing to silently drop a candidate."
                )
            fx_lookup_date = _canonical_anchor(season)
            imputed = True
        eur, rate, fx_date = fx_rates.to_eur(
            float(e["guaranteed_fee"]), e["guaranteed_fee_currency"], fx_lookup_date
        )
        pools.setdefault(season, []).append(
            {
                "transfer_id": e["transfer_id"],
                "player_id": e["player_id"],
                "to_club_id": e["to_club_id"],
                "fee_as_sourced": float(e["guaranteed_fee"]),
                "currency": e["guaranteed_fee_currency"],
                "eur": eur,
                "fx_rate": rate,
                # For EUR passthrough fx_date is None (no lookup); record the
                # anchor/agreement date used so provenance is never blank.
                "fx_date": fx_date if fx_date is not None else fx_lookup_date,
                "fx_date_imputed": imputed,
            }
        )

    out = []
    for season in sorted(pools):
        cands = pools[season]
        if not cands:  # unreachable (setdefault only on a real candidate) — guard anyway
            raise ValueError(
                f"{season}: zero qualifying cohort-max candidates — refusing to "
                "build a season with no denominator (would silently drop its "
                "normalization). Surfaces as a B018/register-completeness gap."
            )
        # MAX over candidates AFTER FX; deterministic tiebreak on transfer_id so
        # an exact-equal pair (same EUR) always yields the same setter row.
        setter = max(cands, key=lambda c: (c["eur"], c["transfer_id"]))
        D = setter["eur"]
        tie_count = sum(1 for c in cands if (D - c["eur"]) / D <= TIE_RELATIVE_TOLERANCE)
        out.append(
            {
                "transfer_season": season,
                "denominator_eur": round(D, 2),
                "setter_transfer_id": setter["transfer_id"],
                "setter_player_id": setter["player_id"],
                "setter_to_club_id": setter["to_club_id"],
                "setter_fee_as_sourced": setter["fee_as_sourced"],
                "setter_currency": setter["currency"],
                "setter_fx_rate": setter["fx_rate"],
                "setter_fx_date": setter["fx_date"],
                "is_tie": int(tie_count >= 2),
                "fx_date_imputed": int(setter["fx_date_imputed"]),
                "candidate_count": len(cands),
            }
        )
    return pd.DataFrame(out, columns=_SEASON_DENOMINATOR_COLUMNS)


# ---------------------------------------------------------------------------
# §3: drv_match_squad_cost (detail) + drv_match_lineup_cost (aggregate).
# Chart intents 2 & 3 — Starting XI Cost / Matchday Squad Cost over time. Each
# named squad player's contribution is the historical PURCHASE fee of his
# governing spell (R11, resolve_spell_fee — the SINGLE implementation, now
# outlet-inclusive per D-020), in EUR (ADR-0006). NOT season-normalized: charts
# 2-3 are money-over-time; normalization is chart 4's concern (§1/§2) and stays
# out of this table.
# ---------------------------------------------------------------------------

LINEUP_COST_ADJUSTMENT = (
    "Match lineup cost (§3, R11/R7/R5 + D-020 outlet-inclusive + ADR-0006 EUR) — "
    "each named match_squads player contributes the historical PURCHASE fee of "
    "his governing Arsenal spell: resolve_spell_fee picks the most recent "
    "permanent Transfer Event INTO the club on/before kickoff (R11; re-signings "
    "use the NEWER spell, R7), converted to EUR at that event's agreement_date "
    "ECB rate (ADR-0006). The fee class is the D-020 OUTLET-INCLUSIVE "
    "numerator_fee_value: academy/free -> a sourced 0.0; disclosed OR "
    "undisclosed-WITH-figure -> the figure (undisclosed lifts is_outlet_figure, "
    "a SOFT estimate); a loanee contributes 0.0 (is_loan=1, loan fee excluded, "
    "R16); a no-figure event (undisclosed/not_stated, guaranteed_fee null), a "
    "date-less governing event (undated_events), or no into-club event on/before "
    "kickoff (no_event) -> fee_eur None, a counted GAP (is_gap; gaps stay gaps, "
    "R5, never an inferred 0). PRE-EURO governing fee (agreement_date before the "
    "ECB series start 1999-01-04, e.g. Ljungberg 1998) -> fee_eur None, status "
    "'pre_euro', a counted gap (ADR-0006/ADR-0005 named limitation: a pre-euro "
    "currency has no ECB reference rate; surfaced loud, not silently zeroed). "
    "Cost is money-over-time, NOT season-normalized. squad_size is the as-sourced "
    "named-squad row count (variable by era/competition — never padded)."
)

# Detail table: one row per match_squads row (match x club x player).
_MATCH_SQUAD_COST_COLUMNS = [
    "squad_id", "match_id", "club_id", "player_id", "kickoff_date", "season",
    "role", "shirt_number", "position",
    "spell_transfer_id", "fee_status", "fee_eur",
    "is_loan", "is_gap", "is_outlet_figure",
]

# Aggregate table: one row per (match, club).
_MATCH_LINEUP_COST_COLUMNS = [
    "match_id", "club_id", "kickoff_date", "season",
    "starting_xi_cost_eur", "matchday_squad_cost_eur",
    "xi_has_fee_gap", "squad_has_fee_gap",
    "xi_includes_outlet_figure", "squad_includes_outlet_figure",
    "xi_gap_count", "squad_gap_count",
    "squad_size",
]

# match_squads join: each squad row + its match's kickoff_date and season. The
# single mapping point from root's match_squads + matches to the §3 derivation.
MATCH_SQUADS_QUERY = """
SELECT ms.squad_id, ms.match_id, ms.club_id, ms.player_id,
       ms.role, ms.shirt_number, ms.position,
       m.match_date AS kickoff_date, m.season
FROM match_squads ms
JOIN matches m ON m.match_id = ms.match_id
"""


def _events_by_player(transfers_df):
    """player_id -> list of that player's Transfer Events (NaN->None). The event
    universe resolve_spell_fee scans; built once, indexed by player."""
    recs = _events_from_df(transfers_df)
    idx = {}
    for e in recs:
        idx.setdefault(e["player_id"], []).append(e)
    return idx


def derive_match_squad_cost(squads_df, transfers_df, fx_rates, club_id):
    """§3 detail table — one row per match_squads row, with the player's
    governing-spell purchase fee in EUR. See LINEUP_COST_ADJUSTMENT.

    The fee converts at the GOVERNING event's agreement_date (the fee is fixed at
    agreement, R7), not at kickoff — consistent with §1/§2. A pre-euro governing
    fee cannot convert (ADR-0006) -> a counted gap (status 'pre_euro'), never a
    silent 0 or a build crash.
    """
    by_player = _events_by_player(transfers_df)
    # event_id -> event, so the governing event's currency/agreement_date is
    # recoverable from resolve_spell_fee's source_event_id.
    by_id = {e["transfer_id"]: e for plist in by_player.values() for e in plist}
    squads = squads_df.astype(object).where(pd.notnull(squads_df), None).to_dict("records")

    rows = []
    for s in squads:
        events = by_player.get(s["player_id"], [])
        res = resolve_spell_fee(events, club_id, s["kickoff_date"])
        fee = res["fee"]                      # as-sourced number, or None
        status = res["fee_status"]
        is_loan = bool(res["is_loan"])
        src_id = res["source_event_id"]

        fee_eur = None
        is_gap = False
        is_outlet_figure = False

        if is_loan:
            # Loanee: 0.0 cost (loan fee excluded, R16); not a gap, not outlet.
            fee_eur = 0.0
        elif fee is None:
            # No resolvable fee: no_event / undated_events / undisclosed-no-figure
            # -> a counted gap (gaps stay gaps, R5).
            is_gap = True
        else:
            gov = by_id.get(src_id)
            currency = gov["guaranteed_fee_currency"] if gov else None
            gov_date = gov["agreement_date"] if gov else None
            # Sourced 0 (academy/free) needs no FX; it is a real 0.0, not a gap.
            if fee == 0.0:
                fee_eur = 0.0
            else:
                try:
                    fee_eur, _, _ = fx_rates.to_eur(fee, currency, gov_date)
                except ValueError:
                    # Pre-euro / out-of-range: no ECB rate exists. Named limitation
                    # (ADR-0006/ADR-0005) -> a counted gap, never a silent 0.
                    is_gap = True
                    status = "pre_euro"
            # An undisclosed-WITH-figure governing fee is a SOFT estimate.
            if fee_eur is not None and status in ("undisclosed", "not_stated"):
                is_outlet_figure = True

        rows.append({
            "squad_id": s["squad_id"],
            "match_id": s["match_id"],
            "club_id": s["club_id"],
            "player_id": s["player_id"],
            "kickoff_date": s["kickoff_date"],
            "season": s["season"],
            "role": s["role"],
            "shirt_number": s["shirt_number"],
            "position": s["position"],
            "spell_transfer_id": src_id,
            "fee_status": status,
            "fee_eur": fee_eur,
            "is_loan": is_loan,
            "is_gap": is_gap,
            "is_outlet_figure": is_outlet_figure,
        })

    df = pd.DataFrame(rows, columns=_MATCH_SQUAD_COST_COLUMNS)
    if df.empty:
        return df
    return df.sort_values(["match_id", "club_id", "role", "player_id"]).reset_index(drop=True)


def derive_match_lineup_cost(squad_cost_df):
    """§3 aggregate table — one row per (match, club), summed from the detail.
    Starting XI cost = Sigma role='starter'; matchday squad cost = Sigma all rows.
    Gaps are EXCLUDED from the sum and COUNTED (every total carries its hole size,
    R5); the two flags (gap = floor / understates; outlet = soft estimate) say in
    which direction the total is uncertain. squad_size is the named-squad row
    count, never padded."""
    if squad_cost_df.empty:
        return pd.DataFrame(columns=_MATCH_LINEUP_COST_COLUMNS)

    rows = []
    for (match_id, club_id), grp in squad_cost_df.groupby(["match_id", "club_id"], sort=True):
        xi = grp[grp["role"] == "starter"]

        def cost(frame):
            # Gaps (fee_eur None) drop out of the sum; a 0.0 (sourced/loan) stays.
            return float(frame["fee_eur"].dropna().sum())

        rows.append({
            "match_id": match_id,
            "club_id": club_id,
            "kickoff_date": grp["kickoff_date"].iloc[0],
            "season": grp["season"].iloc[0],
            "starting_xi_cost_eur": cost(xi),
            "matchday_squad_cost_eur": cost(grp),
            "xi_has_fee_gap": bool(xi["is_gap"].any()),
            "squad_has_fee_gap": bool(grp["is_gap"].any()),
            "xi_includes_outlet_figure": bool(xi["is_outlet_figure"].any()),
            "squad_includes_outlet_figure": bool(grp["is_outlet_figure"].any()),
            "xi_gap_count": int(xi["is_gap"].sum()),
            "squad_gap_count": int(grp["is_gap"].sum()),
            "squad_size": int(len(grp)),
        })

    df = pd.DataFrame(rows, columns=_MATCH_LINEUP_COST_COLUMNS)
    return df.sort_values(["kickoff_date", "match_id", "club_id"]).reset_index(drop=True)
