# Data layout — two physically separate layers

- `root.sqlite` — **Root Data**. As-sourced values only; every row carries
  batch → source → named-purpose provenance. Writes: data-curator only,
  after football-historian + data-discipline PASS.
- `derived.sqlite` — **Derived Data**. Built from root, read-only against it,
  adjustments named. Writes: analyst only. Nothing here ever flows back to root.
- `staging/staging.sqlite` — gate room. Batches land here (same DDL as root)
  for the validation harness and QA gates; committed to root only on PASS.
- `raw/` — as-downloaded source snapshots per batch (provenance evidence),
  named `{batch_id}/...`.

A reader tells root from derived by file alone (DATA_STANDARDS rule 7).
Schema DDL lives in `pipelines/schema/`.
