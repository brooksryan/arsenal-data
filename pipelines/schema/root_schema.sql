-- ============================================================
-- Root Data schema v1.1 — match side (ARS-001; v1.1 pre-ARS-003)
-- v1.1 over v1: matches.restage_no (abandoned-then-restaged fixtures are
--   distinct fixtures per R4 and collided on the v1 natural key — analyst's
--   golden fixture M07, Spurs–Bolton 2012) and matches.stage (historian
--   advisory: from 2009–10 UCL R16/QF/SF legs all carry round='First leg'
--   in one edition; stage context is as-sourced from source structure).
--   restage_no joins the natural key; stage is context, NOT identity — no
--   UEFA/domestic format lets one pairing meet in two stages of one edition
--   with identical round+leg labels, so keying on it would add nothing and
--   null-vs-label drift would weaken the dedup guard.
--   Migration for existing DBs: pipelines/schema/migrate_v1_1.py.
-- Applies to: data/root.sqlite and its staging mirror data/staging/staging.sqlite
-- Standards: .excn/DATA_STANDARDS.md rules 1–5
-- Decisions: ADR-0001 (result encoding). Exactly the six tables ARS-001
--            mandates. Player identity (players, player_source_ids) and
--            transfers are ADR-0002's layer — DDL adopted under ARS-005;
--            match_squads DDL deferred to ARS-010.
-- Provenance mechanism: every root row carries batch_id →
--   collection_batches(source_id, purpose_ref) — one mechanism satisfies
--   rule 2 (named source) and rule 4 (named purpose).
-- Root contains as-sourced values only. Nothing computed. (rule 1)
-- ============================================================

PRAGMA foreign_keys = ON;

-- ---------- provenance ----------

CREATE TABLE IF NOT EXISTS sources (
    source_id     TEXT PRIMARY KEY,   -- slug, e.g. 'football-data-couk'
    name          TEXT NOT NULL,
    url           TEXT,
    license       TEXT,               -- e.g. 'free-with-acknowledgement', 'CC-BY-SA-4.0'
    access_method TEXT,               -- 'bulk-csv' | 'api' | 'scrape' | ...
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS collection_batches (
    batch_id      TEXT PRIMARY KEY,   -- e.g. 'B001-ars-200607-league'
    source_id     TEXT NOT NULL REFERENCES sources(source_id),
    purpose_ref   TEXT NOT NULL,      -- named purpose: 'chart-intent-1' … 'chart-intent-4',
                                      -- or 'coverage-window-full-parity' (R14)
    source_detail TEXT,               -- exact URL / file / Wikipedia revision id pulled
    collected_at  TEXT NOT NULL,      -- ISO-8601 UTC
    collected_by  TEXT NOT NULL,      -- collecting agent
    notes         TEXT
);

-- ---------- entities ----------

CREATE TABLE IF NOT EXISTS clubs (
    club_id        TEXT PRIMARY KEY,  -- slug, e.g. 'arsenal'. Includes ALL opponents,
                                      -- not just the 18-club cohort. Cohort membership is
                                      -- project metadata (pipelines/config/), never a root column.
    canonical_name TEXT NOT NULL,
    country        TEXT NOT NULL,     -- 'ENG','ESP','GER','FRA','ITA','RUS',...
    batch_id       TEXT NOT NULL REFERENCES collection_batches(batch_id)
);

CREATE TABLE IF NOT EXISTS club_aliases (
    club_id   TEXT NOT NULL REFERENCES clubs(club_id),
    alias     TEXT NOT NULL,          -- the spelling exactly as the source prints it
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    batch_id  TEXT NOT NULL REFERENCES collection_batches(batch_id),
    PRIMARY KEY (alias, source_id)    -- one spelling maps to one club per source
);

-- (players + player_source_ids deliberately absent: ADR-0002's layer,
--  adopted with the transfer-side schema under ARS-005.)

CREATE TABLE IF NOT EXISTS competitions (
    competition_id TEXT PRIMARY KEY,  -- e.g. 'eng-premier-league', 'uefa-champions-league'
    name           TEXT NOT NULL,
    country        TEXT,              -- NULL for UEFA / FIFA competitions
    comp_type      TEXT NOT NULL CHECK (comp_type IN
                     ('league','domestic-cup','league-cup','european',
                      'super-cup','club-world-cup','promotion-playoff')),
                                      -- R3 whitelist; Intertoto = 'european';
                                      -- Community Shield & UEFA Super Cup = 'super-cup'
    tier           INTEGER,           -- league pyramid tier (PL=1, Serie B=2, League One=3);
                                      -- NULL for non-league comps. Per-match tier resolves
                                      -- via competition_id (Juventus 2006-07 rows point at
                                      -- 'ita-serie-b', tier 2) — satisfies R3 tagging.
    batch_id       TEXT NOT NULL REFERENCES collection_batches(batch_id)
);

-- ---------- facts ----------

CREATE TABLE IF NOT EXISTS matches (
    match_id        TEXT PRIMARY KEY, -- deterministic from the natural key:
                                      -- {competition_id}~{season}~{home}~{away}[~leg{n}][~r{n}]
    competition_id  TEXT NOT NULL REFERENCES competitions(competition_id),
    season          TEXT NOT NULL,    -- as-sourced edition label, e.g. '2006-07'
                                      -- (match Season is part of the competition edition's
                                      -- identity = as-sourced; Transfer Season is derived — R9)
    round           TEXT,             -- as-sourced ('Third round', 'Final', 'Semi-final');
                                      -- NULL where the source provides none (league rows)
    stage           TEXT,             -- as-sourced stage context for multi-stage comps
                                      -- ('Third qualifying round', 'Group stage',
                                      -- 'Round of 16'); NULL where the source's
                                      -- structure provides none. Context, not identity.
    leg             INTEGER CHECK (leg IN (1, 2)),  -- two-legged ties; NULL otherwise
    replay_no       INTEGER NOT NULL DEFAULT 0,     -- 0 = original fixture; 1+ = cup replays
                                                    -- (replays are separate fixtures, R4)
    restage_no      INTEGER NOT NULL DEFAULT 0,     -- 0 = original scheduling; 1+ = restaged
                                                    -- after abandonment (distinct fixtures
                                                    -- per R4; mirrors replay_no)
    match_date      TEXT NOT NULL,    -- kickoff date, ISO-8601; suspended/resumed matches
                                      -- attribute to kickoff date (R4)
    home_club_id    TEXT NOT NULL REFERENCES clubs(club_id),
    away_club_id    TEXT NOT NULL REFERENCES clubs(club_id),
    -- three as-sourced score layers (ADR-0001):
    ft_home         INTEGER CHECK (ft_home >= 0),   -- score at 90'
    ft_away         INTEGER CHECK (ft_away >= 0),
    aet_home        INTEGER CHECK (aet_home >= 0),  -- score at 120'; NULL = no extra time
    aet_away        INTEGER CHECK (aet_away >= 0),
    pens_home       INTEGER CHECK (pens_home >= 0), -- shootout score; NULL = no shootout
    pens_away       INTEGER CHECK (pens_away >= 0), -- (no aet precondition: Community
                                                    -- Shield goes straight to pens at 90')
    shootout_winner_club_id TEXT REFERENCES clubs(club_id),  -- as-sourced own field (ADR-0001);
                                                    -- harness cross-checks vs pens scores
    result_type     TEXT NOT NULL CHECK (result_type IN
                      ('played','awarded','abandoned','suspended_resumed','replay')),
                                      -- ADR-0001 enum verbatim. 'awarded': the awarded
                                      -- scoreline sits in ft_*, flagged here + notes.
    notes           TEXT,             -- annotation (award reason, abandonment minute, ...)
    batch_id        TEXT NOT NULL REFERENCES collection_batches(batch_id),

    CHECK ((aet_home IS NULL)  = (aet_away IS NULL)),
    CHECK ((pens_home IS NULL) = (pens_away IS NULL)),
    CHECK (home_club_id <> away_club_id),
    -- A played match must carry at least one score layer. ft_* may be NULL on
    -- ET matches: sources state the 120' score ("2-1 a.e.t.") without the 90'
    -- score, and reconstructing 90' from goal minutes would be inference
    -- (rule 5, gaps stay gaps). R4 scores off the after-extra-time result,
    -- so the aet layer suffices.
    CHECK (result_type NOT IN ('played','replay')
           OR (ft_home IS NOT NULL AND ft_away IS NOT NULL)
           OR (aet_home IS NOT NULL AND aet_away IS NOT NULL))
);

-- Natural-key guard: date+home+away is NOT safe (FA Cup replays, two-legged
-- ties, abandoned-then-restaged fixtures). Identity anchors on competition
-- edition + pairing + round + leg + replay_no + restage_no.
CREATE UNIQUE INDEX IF NOT EXISTS ux_matches_natural ON matches (
    competition_id, season, home_club_id, away_club_id,
    COALESCE(round, ''), COALESCE(leg, 0), replay_no, restage_no
);

CREATE INDEX IF NOT EXISTS ix_matches_date ON matches (match_date);
CREATE INDEX IF NOT EXISTS ix_matches_home ON matches (home_club_id, season);
CREATE INDEX IF NOT EXISTS ix_matches_away ON matches (away_club_id, season);
