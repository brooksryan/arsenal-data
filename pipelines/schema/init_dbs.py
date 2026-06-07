"""Create the two-database layout (ARS-001).

- data/root.sqlite           Root Data (approved DDL)
- data/staging/staging.sqlite gate room (same DDL)
- data/derived.sqlite        Derived Data: file created empty; tables are
                             analyst's layer — nothing is defined here.

Idempotent. Run only after Team Lead schema approval.
"""
import sqlite3
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from lib.common import DATA_DIR, DERIVED_DB, ROOT_DB, STAGING_DB, apply_schema, connect


def main() -> None:
    (DATA_DIR / "staging").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "raw").mkdir(parents=True, exist_ok=True)

    for db in (ROOT_DB, STAGING_DB):
        conn = connect(db)
        apply_schema(conn)
        conn.commit()
        conn.close()
        print(f"schema applied: {db}")

    # derived.sqlite: physical placeholder only — analyst owns its contents.
    sqlite3.connect(DERIVED_DB).close()
    print(f"created (empty, analyst's layer): {DERIVED_DB}")


if __name__ == "__main__":
    main()
