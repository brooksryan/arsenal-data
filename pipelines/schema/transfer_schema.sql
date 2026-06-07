-- ============================================================
-- Root Data schema — transfer side, v1 (ARS-005)
-- Applies to: data/root.sqlite and data/staging/staging.sqlite
-- (same two-database layout; root_schema.sql holds the match side).
-- Standards: .excn/DATA_STANDARDS.md rules 1–5.
-- Decisions: ADR-0002 (Transfer Event grain, Guaranteed/Package fees,
--   as-sourced currency, fee_status, linked events), R6/R7/R8;
--   ADR-0005 (pre-window fees enter THIS shape, purpose charts 2–3);
--   spike ARS-006 (TPO payee annotation; outlet-layer fee provenance).
-- Provenance: batch_id on every row (one mechanism for rules 2+4), plus
--   field-level fee provenance — spike ARS-006 showed the fee layer's
--   source legitimately differs from the event-skeleton source on
--   structured / undisclosed / record / TPO deals.
-- Root contains as-sourced values only. Transfer Season is DERIVED (R9)
--   and deliberately absent here; source_season_label is the source's own
--   as-sourced label, named to prevent confusion with the derived rule.
-- ============================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS players (
    player_id  TEXT PRIMARY KEY,      -- slug + birth-year disambiguator,
                                      -- e.g. 'thierry-henry-1977'
    full_name  TEXT NOT NULL,
    birth_date TEXT,                  -- nullable: gaps stay gaps (rule 5)
    batch_id   TEXT NOT NULL REFERENCES collection_batches(batch_id)
);

CREATE TABLE IF NOT EXISTS player_source_ids (
    player_id    TEXT NOT NULL REFERENCES players(player_id),
    source_id    TEXT NOT NULL REFERENCES sources(source_id),
    id_in_source TEXT NOT NULL,       -- source-native id (TM player id keys the
                                      -- ceapi endpoint; CC0 dump ids land here).
                                      -- Joins use these, never name strings.
    batch_id     TEXT NOT NULL REFERENCES collection_batches(batch_id),
    PRIMARY KEY (source_id, id_in_source),  -- no two players share one native id
    UNIQUE (player_id, source_id)
);

-- Club-entity crosswalk, adopted with the transfer side (ARS-005): the ceapi
-- event skeleton identifies clubs by stable native ids in hrefs while its
-- display names are short unstable strings ('Man Utd', 'PSG', 'Clairef.
-- Yth.') — name-based aliasing for this source is exactly the silent-
-- mismatch class the id-crosswalk pattern (player_source_ids) exists to
-- kill. Match-side sources (football-data, Wikipedia) expose no native club
-- ids; club_aliases remains their mechanism.
CREATE TABLE IF NOT EXISTS club_source_ids (
    club_id      TEXT NOT NULL REFERENCES clubs(club_id),
    source_id    TEXT NOT NULL REFERENCES sources(source_id),
    id_in_source TEXT NOT NULL,       -- TM verein id from the ceapi href
    batch_id     TEXT NOT NULL REFERENCES collection_batches(batch_id),
    PRIMARY KEY (source_id, id_in_source),  -- no two clubs share one native id
    UNIQUE (club_id, source_id)
);

CREATE TABLE IF NOT EXISTS transfers (
    transfer_id     TEXT PRIMARY KEY, -- deterministic:
                                      -- {player_id}~{to_club}~{agreement_date}~{type}
    player_id       TEXT NOT NULL REFERENCES players(player_id),
    from_club_id    TEXT REFERENCES clubs(club_id),      -- NULL: unattached/unknown;
                                      -- academy promotion: from = to club (R6 type
                                      -- carries the meaning)
    to_club_id      TEXT NOT NULL REFERENCES clubs(club_id),
    agreement_date  TEXT,             -- as-sourced; R7 dates events by agreement.
                                      -- NULL where the source gives season only.
    source_season_label TEXT,         -- the SOURCE's own season tag ('17/18'),
                                      -- as-sourced cross-check material; NOT the
                                      -- derived Transfer Season (R9)
    transfer_type   TEXT NOT NULL CHECK (transfer_type IN
                      ('permanent','loan','loan-with-obligation',
                       'end-of-contract','academy-promotion','swap')),  -- R6 verbatim
    -- fee layers (R6): two as-sourced fields; charts default to Guaranteed
    guaranteed_fee          NUMERIC CHECK (guaranteed_fee >= 0),
    guaranteed_fee_currency TEXT,     -- ISO 4217, as-sourced (R8: never converted)
    package_fee             NUMERIC CHECK (package_fee >= 0),  -- guaranteed + max add-ons
    package_fee_currency    TEXT,
    loan_fee                NUMERIC CHECK (loan_fee >= 0),     -- loan deals where sourced
    loan_fee_currency       TEXT,
    fee_status      TEXT NOT NULL CHECK (fee_status IN
                      ('disclosed','undisclosed','free','academy','not_stated')),  -- R6
    -- structure (R6/R7 + spike ARS-006 case B3):
    linked_transfer_id TEXT REFERENCES transfers(transfer_id),
                                      -- R7: loan-with-obligation = two linked events,
                                      -- permanent fee dated at conversion
    tpo             INTEGER NOT NULL DEFAULT 0 CHECK (tpo IN (0,1)),
                                      -- third-party ownership flag (R6)
    payee           TEXT,             -- as-sourced payee identity where it differs
                                      -- from from_club (Tevez: MSI-linked rights
                                      -- holders, not West Ham) — spike B3
    accounting_valuation INTEGER NOT NULL DEFAULT 0 CHECK (accounting_valuation IN (0,1)),
                                      -- accounting-driven valuation flag (R6)
    -- field-level fee provenance (batch_id still governs the row):
    fee_source_id     TEXT REFERENCES sources(source_id),
                                      -- set when the fee layer's source differs
                                      -- from the batch's event-skeleton source
                                      -- (precedence: filing > outlet > TM estimate)
    fee_source_detail TEXT,           -- citation (URL / article id)
    notes           TEXT,             -- annotation: dispute resolutions, structure
    batch_id        TEXT NOT NULL REFERENCES collection_batches(batch_id),

    CHECK (from_club_id IS NULL OR from_club_id <> to_club_id
           OR transfer_type = 'academy-promotion'),
    CHECK ((guaranteed_fee IS NULL) = (guaranteed_fee_currency IS NULL)),
    CHECK ((package_fee IS NULL) = (package_fee_currency IS NULL)),
    CHECK ((loan_fee IS NULL) = (loan_fee_currency IS NULL)),
    CHECK (package_fee IS NULL OR guaranteed_fee IS NULL
           OR package_fee >= guaranteed_fee),
    CHECK (fee_status NOT IN ('free','academy')
           OR COALESCE(guaranteed_fee, 0) = 0)
                                      -- a sourced free/academy move is a sourced 0 (R11)
);

-- Natural-key guard: one event per (player, destination, date, type).
-- The season label carries identity ONLY in the date-less class (alignment
-- ruling, ARS-005 delta review): on dated rows agreement_date already
-- discriminates, and an unconditional label component would let one event
-- collected from two sources with different season-tag conventions
-- ('12/13' vs '2012-13') insert twice — breaching ADR-0002's grain. On
-- date-less rows the label is the only as-sourced temporal datum, so two
-- consecutive season-only loans to one club stay distinct while two
-- date-less same-type same-season moves correctly remain one event.
CREATE UNIQUE INDEX IF NOT EXISTS ux_transfers_natural ON transfers (
    player_id, to_club_id, COALESCE(agreement_date, ''),
    CASE WHEN agreement_date IS NULL THEN COALESCE(source_season_label, '')
         ELSE '' END,
    transfer_type
);

CREATE INDEX IF NOT EXISTS ix_transfers_to   ON transfers (to_club_id, agreement_date);
CREATE INDEX IF NOT EXISTS ix_transfers_from ON transfers (from_club_id, agreement_date);
CREATE INDEX IF NOT EXISTS ix_transfers_player ON transfers (player_id);
