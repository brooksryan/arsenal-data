# Data Standards

Checkable rules for data artifacts. Rubric of the `data-discipline` agent. Owned by the Team Lead; grown only through the Retro Loop.

## Root tables

1. **As-sourced only** — root tables contain values exactly as sourced. No computed, aggregated, or adjusted columns.
2. **Provenance on every row** — every root row carries a reference to a named source in the source register.
3. **Schema first** — data enters only a schema that was defined and approved before collection began. No ad-hoc columns.
4. **Named purpose** — every collection batch references the named purpose (e.g., a chart intent) that justifies it.
5. **Gaps stay gaps** — a value the source doesn't provide is recorded as missing, not inferred.
10. **Footnoted-figure capture** — a figure the source presents in a footnote (e.g. `Undisclosed{{efn|Reported as £Xm}}`) is captured as `guaranteed_fee` with `fee_status=undisclosed`, not dropped to a gap.
11. **Field-consistency validators** — a row whose field values are structurally impossible together — a permanent-fee-bearing row typed `loan`, or the inverse — is a PROBLEM validated in the builder, since row-presence reconciliation is blind to a corrupt field.

## Derived tables

6. **Root is read-only** — derived tables are built from root tables; nothing is ever written back.
7. **Separation is physical** — derived tables live in a distinct, clearly-named layer; a reader can tell root from derived by location alone.
8. **Adjustments are named** — any cross-era or normalized metric states its adjustment method (e.g., "season-normalized: max fee paid that season = 100") in the table's documentation.
9. **One denominator** — when a normalization feeds arithmetic across series (e.g., net spend), every series in the calculation shares the same denominator.
