-- ============================================================
-- Root Data schema — match-squad side, v1 (ARS-010 / WI-010)
-- Applies to: data/root.sqlite and data/staging/staging.sqlite
-- (same two-database layout; root_schema.sql holds the match side,
--  transfer_schema.sql the transfer side).
-- Standards: .excn/DATA_STANDARDS.md rules 1–5.
-- Purpose (rule 4): chart intents 2 & 3 — Starting XI Cost per game and
--   Matchday Squad Cost over time. Those costs are DERIVED (analyst's
--   drv_match_lineup_cost joins each named player to the most-recent-
--   permanent-spell Guaranteed Fee). Root holds ONLY the as-sourced named
--   squad; NOTHING about cost lives here (root/derived never mix, R1/R6).
--
-- GRAIN: one row per (match, club, player) — the named matchday squad of a
--   club in a fixture. role is the as-sourced split starter|bench. 'bench' is
--   the NAMED bench whether or not the player came on — Matchday Squad Cost is
--   the named squad, and whether a benched player played is Player-Performance
--   domain, deliberately NOT recorded here (zero inference, R5).
--
-- VARIABLE SQUAD SIZE (no count constraint): bench size drifts by era and
--   competition (3 subs pre-1995-era rules, 5–7 in the mid window, up to 9
--   named / 12-squad modern; cup vs league differ). The schema enforces NO
--   per-club row count — it records exactly what the source names. A source
--   that gives the XI but not the bench yields 11 rows; the missing bench is a
--   GAP (absent rows), surfaced by analyst's coverage flag, never inferred or
--   padded (R5, gaps stay gaps; Loud-over-silent at collection).
--
-- ZERO INFERENCE: shirt_number and position are as-sourced and nullable; a
--   value the source omits is NULL, never reconstructed. No 'minutes',
--   'subbed_on', or 'captain' columns — those are either Player-Performance
--   domain or unneeded for the named-squad cost, and recording a derived/
--   inferred appearance would breach R1/R5.
--
-- club_id INTEGRITY: a squad row's club_id MUST be the home_club_id or
--   away_club_id of its match_id. SQLite CHECK cannot subquery, so this is
--   enforced at collection by the validation harness (validate_batch), not by
--   a SQL constraint — documented here so the invariant is explicit.
--
-- Provenance (rules 2+4): batch_id on every row -> collection_batches
--   (source_id, purpose_ref). One mechanism, named source + named purpose.
-- Root contains as-sourced values only. Nothing computed. (rule 1)
-- ============================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS match_squads (
    squad_id     TEXT PRIMARY KEY,   -- deterministic from the natural key:
                                     -- {match_id}~{club_id}~{player_id}
    match_id     TEXT NOT NULL REFERENCES matches(match_id),
    club_id      TEXT NOT NULL REFERENCES clubs(club_id),   -- the side the
                                     -- player lined up for (must be the match's
                                     -- home or away club; enforced in pipeline)
    player_id    TEXT NOT NULL REFERENCES players(player_id),
    role         TEXT NOT NULL CHECK (role IN ('starter', 'bench')),
                                     -- as-sourced: starting XI vs named bench
    shirt_number INTEGER,            -- as-sourced; NULL where the source gives
                                     -- none (gaps stay gaps)
    position     TEXT,               -- as-sourced position label (GK/DF/MF/FW
                                     -- or source-native); NULL where none
    batch_id     TEXT NOT NULL REFERENCES collection_batches(batch_id),

    CHECK (shirt_number IS NULL OR shirt_number >= 0)
);

-- One row per player per club per match. Replays / two-legged ties carry
-- distinct match_ids (matches natural key includes leg/replay/restage), so a
-- player appearing in both legs is two rows under two match_ids — correct.
CREATE UNIQUE INDEX IF NOT EXISTS ux_match_squads_natural
    ON match_squads (match_id, club_id, player_id);

CREATE INDEX IF NOT EXISTS ix_match_squads_match  ON match_squads (match_id, club_id);
CREATE INDEX IF NOT EXISTS ix_match_squads_player ON match_squads (player_id);
CREATE INDEX IF NOT EXISTS ix_match_squads_club   ON match_squads (club_id, role);
