"""Schema v1.1 mirror checks: the restaged-fixture disambiguation.

The fixture DB mirrors ux_matches_natural, so this suite proves both sides
of the fix this project's M06/M07 pair surfaced: the restaged fixture inserts
cleanly at restage_no=1, and the pre-v1.1 encoding (restage_no=0 twice)
fails LOUDLY — the index's job is to catch duplicates, not absorb them.
"""

import sqlite3

import pytest


def test_restaged_pair_coexists_under_v11_key(root_conn):
    rows = root_conn.execute(
        "SELECT match_id, restage_no, result_type FROM matches"
        " WHERE match_id IN ('M06','M07') ORDER BY restage_no"
    ).fetchall()
    assert rows == [("M06", 0, "abandoned"), ("M07", 1, "played")]


def test_pre_v11_encoding_collides_loudly(root_conn):
    """Inserting the restaged fixture with restage_no=0 (the v1 encoding)
    must raise on ux_matches_natural — silent absorption would be worse
    than the collision."""
    with pytest.raises(sqlite3.IntegrityError):
        root_conn.execute(
            "INSERT INTO matches (match_id, competition_id, season, round,"
            " replay_no, restage_no, match_date, home_club_id, away_club_id,"
            " ft_home, ft_away, result_type, batch_id)"
            " VALUES ('M07-collision', 'eng-fa-cup', '2011-12', 'Quarter-final',"
            " 0, 0, '2012-03-27', 'TOT', 'BOL', 3, 1, 'played', 'TEST-FIXTURE')"
        )
