"""Continuous Performance Score — result semantics per ADR-0001 / R2 / R4.

Named adjustment (DATA_STANDARDS rule 8; quoted inline in notebooks):
"""

ADJUSTMENT_NAME = (
    "Continuous Performance Score — results-based, NOT league points: "
    "+3 win / +1 draw / −3 loss per competitive match; the after-extra-time "
    "result is the match result (ET win = win); shootout-decided matches "
    "score +1/+1 with the shootout winner stored separately; awarded matches "
    "score as the awarded result, flagged; abandoned-unrestaged fixtures do "
    "not score; suspended/resumed matches attribute to kickoff date; points "
    "deductions never touch the score. Accumulation starts at the opening "
    "2006–07 fixtures — a chart choice, not a data boundary."
)

DELTA = {"W": 3, "D": 1, "L": -3}


def score_match(row):
    """One match row (contract of contracts.MATCH_COLUMNS, dict-like) →
    (home_result, away_result, decided_by) or None when the match doesn't score.

    Rules (ADR-0001 + data-curator schema confirmations):
      - abandoned (unrestaged-as-this-fixture) → no score
      - effective score = AET layer when present, else FT layer.
        ft_* may be NULL on ET matches (root keeps the 90' gap when the
        source states only the 120' score) — the aet layer suffices.
      - pens present AND the match score LEVEL → the shootout decided the
        MATCH: a draw, decided_by='shootout'. pens may exist WITHOUT aet
        (Community Shield: straight to pens at 90'); extra time is never
        inferred from pens-presence.
      - pens present but the match score DECISIVE (Roma 2009 / Porto 2024
        leg-2 shape: the leg ended 1-0, the shootout decided the level
        AGGREGATE) → the match scores W/L off its own layers; decided_by
        stays full_time/extra_time. Tie progression never enters the score
        (R4); the tie shootout stays visible via shootout_winner_club_id
        riding along on the scored row.
      - result_type='awarded' → decided_by='awarded' (scores as the awarded result)
    """
    if row["result_type"] == "abandoned":
        return None

    if row["aet_home"] is not None and row["aet_away"] is not None:
        hs, aw = row["aet_home"], row["aet_away"]
        decided_by = "extra_time"
    else:
        hs, aw = row["ft_home"], row["ft_away"]
        decided_by = "full_time"

    if hs is None or aw is None:
        # Gaps stay gaps (DATA_STANDARDS rule 5): a result the source didn't
        # provide is a dispute for data-curator, never an inference here.
        return None

    if row["pens_home"] is not None and row["pens_away"] is not None and hs == aw:
        decided_by = "shootout"  # level match -> the shootout decided IT;
        # decisive match + pens = tie-level shootout, label untouched
    if row["result_type"] == "awarded":
        decided_by = "awarded"

    if hs > aw:
        home_result, away_result = "W", "L"
    elif hs < aw:
        home_result, away_result = "L", "W"
    else:
        home_result = away_result = "D"

    return home_result, away_result, decided_by


def season_start_year(season):
    """'2006-07' → 2006. The single season-ordering rule used in derivation."""
    return int(str(season)[:4])
