# Philosophy

Working philosophies particular to this project. Filled by the Setup Grill; grown only through the Retro Loop. The alignment agent enforces these plus the baked Principles.

## Project philosophies

### Provenance over convenience
Every datum is traceable to a named source. A number without a source citation doesn't enter the dataset, even when it's "obviously right." A single scraped source is trustworthy on its facts but not on its structure — which fee class a figure is, whether a score carries a real extra-time layer — so structural claims ride a cross-check layer, not one source's shape.

### Schema before scrape
The canonical shape of each Data Domain is defined before anything is collected into it. No "grab everything, clean later."

### Purpose before collection
Data is collected only when it has a named purpose. We don't hoard data on the chance it becomes useful.

### Era-honest derivation
Derived Data that compares across eras must account for context — monetary inflation in fees and wages, rule and format changes, competitive landscape shifts. No naive 2004-vs-2024 number comparisons; the adjustment used is named alongside the metric.

### Root and derived never mix
Base standard tables (match scores, transfers, events, etc.) form the Root Data layer. All manipulation, aggregation, and computed metrics live in a separate Derived Data layer. Nothing derived is ever written back into root tables.

### Loud over silent
Every stage that can drop a row — parse, identity-resolve, dedup, merge — fails loud, never silently; a silent drop reads as completeness and is the most dangerous failure mode.

### Validate structure before fan-out
A shared parser or extractor is proven only when it has been exercised against the structural diversity of the source set, not one source's values; before fanning a shared extractor across sources, validate it cross-source structurally, and promote each value-level catch to a structural guard so the same class cannot recur silently.
