# Derived Data layer (analyst-owned)

This directory holds **derivation code and tests** for the Derived Data layer.
The derived SQLite database itself lives at `data/derived.sqlite` (ratified
layout — see `data/README.md`), physically separate from `data/root.sqlite`;
this code only ever **reads** root, via the single pinned query
`src/build.py:MATCHES_QUERY`.

Per `.excn/DATA_STANDARDS.md`:

- **Root is read-only** (rule 6) — nothing here writes to a root table, ever.
- **Separation is physical** (rule 7) — derived tables exist only in `data/derived/`.
- **Adjustments are named** (rule 8) — see `src/scoring.py: ADJUSTMENT_NAME`.
- Rebuilds are **deterministic and idempotent** (PRD-001 testing decision #4);
  corrections propagate by recompute, never by patching derived values.

## Layout

```
derived/
  src/
    contracts.py   # the root `matches` interface this derivation consumes
    scoring.py     # ADR-0001 result semantics → score delta (+3/+1/−3)
    build.py       # deterministic rebuild: root conn → drv_* tables
  tests/
    fixtures/golden_matches.json   # golden cases, hand-computed expected values
    test_golden_cases.py           # PRD-001 edge semantics as passing tests
    test_determinism.py            # rebuild twice → identical tables
```

## Tables built here (PRD-001 derived set, results side)

| table | grain |
|---|---|
| `drv_club_match_scored` | one row = cohort club × scoreable competitive match |
| `drv_performance_running` | one row = cohort club × match in sequence from 2006–07 |

Run tests: `.venv/bin/python -m pytest derived/tests/ -q`
