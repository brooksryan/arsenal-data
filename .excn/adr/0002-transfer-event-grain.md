---
status: accepted
---
# Transfers stored as one event row, not per-club Fee Paid / Fee Received rows

The charts speak in Fee Paid and Fee Received, but storing those as separate per-club facts double-enters every intra-cohort transfer and lets the two rows drift. Root stores one row per Transfer Event — player, from-club, to-club, agreement date, type, fees — and Fee Paid / Fee Received become directional derived views per club. Fees carry two as-sourced fields, Guaranteed Fee and Package Fee (Caicedo is £100m or ~£115m depending on which you mean), plus as-sourced currency (converted to EUR only in derived, at the ECB daily reference rate on the agreement date) and `fee_status` ∈ {disclosed, undisclosed, free, academy, not_stated} — a bare null cannot distinguish "source says undisclosed" from "source silent." Loan-with-obligation structures are two linked events with the permanent fee dated at conversion (Mbappé→PSG: loan 2017–18, permanent 2018–19); swap, third-party-ownership, and accounting-driven valuations are flagged.

## Considered options

- Per-club perspective rows — rejected: double-entry plus drift on intra-cohort deals.
- A single "the fee" column — rejected: guaranteed-vs-package ambiguity destabilizes the season normalization denominator.

## Consequences

Getting this grain wrong post-collection means a full re-key of the transfer layer; this is the most expensive schema mistake available to us after player identity.
