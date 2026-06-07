---
status: accepted
---
# Match results stored as three score layers; shootout-decided matches score as draws

The Continuous Performance Score (+3/+1/−3) needs one honest result per competitive match, but the record contains extra-time wins (official wins — Spurs 2–1 aet Chelsea, 2008), shootout-decided ties (official draws — Chelsea–Bayern 2012 finished 1–1), awarded results (Inter–Milan 2005), abandoned-and-restaged fixtures (Spurs–Bolton 2012), and FA Cup replays. We decided root match rows store full-time, after-extra-time, and penalty scores as separate as-sourced fields, plus `result_type` ∈ {played, awarded, abandoned, suspended_resumed, replay} and the shootout winner as its own field; the derived score takes the after-extra-time result as the match result and scores shootout-decided matches +1/+1, with the alternative always recomputable from root. Abandoned-unrestaged fixtures don't score, replays are separate fixtures, tie progression lives apart from match results, and points deductions never touch the score — it is results-based, not league points (Milan won the 2007 CL while on −8 in Serie A).

## Considered options

- Shootout counts as a win/loss — rejected: contradicts the official record, and sources that flatten "Chelsea won the 2012 final" into a W would silently corrupt the series.
- Single result column as listed by the source — rejected: sources disagree on exactly these edge cases, making collection uncheckable.
