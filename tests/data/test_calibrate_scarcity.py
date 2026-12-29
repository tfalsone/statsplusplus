"""Tests for affiliate-scoped, smoothed scarcity calibration (Issue #18, AC-1..AC-4)."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Optional

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import calibrate  # noqa: E402
from statsplusplus.evaluation.constants import (  # noqa: E402
    SCARCITY_MULT_DEFAULT,
    is_valid_scarcity_table,
)


def _make_scarcity_db(
    *,
    primary_league_id: Optional[int] = 100,
    affiliate_ids: tuple[int, ...] = (101,),
    create_affiliate_table: bool = True,
) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE players (
            player_id INTEGER PRIMARY KEY,
            age INTEGER,
            team_id INTEGER,
            level TEXT,
            player_league_id INTEGER
        );
        CREATE TABLE ratings (
            player_id INTEGER,
            snapshot_date TEXT,
            pot INTEGER,
            ceiling_score REAL
        );
        CREATE VIEW latest_ratings AS
            SELECT * FROM ratings
            WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings);
        CREATE TABLE league_meta (
            id INTEGER PRIMARY KEY,
            primary_league_id INTEGER
        );
        """
    )
    if primary_league_id is not None:
        conn.execute(
            "INSERT INTO league_meta (id, primary_league_id) VALUES (1, ?)",
            (primary_league_id,),
        )
    if create_affiliate_table:
        conn.execute("CREATE TABLE affiliate_leagues (league_id INTEGER PRIMARY KEY)")
        for aid in affiliate_ids:
            conn.execute("INSERT INTO affiliate_leagues (league_id) VALUES (?)", (aid,))
    conn.commit()
    return conn


def _seed_bands(
    conn: sqlite3.Connection,
    band_specs: list[tuple[float, int, int]],
    *,
    use_ceiling: bool = True,
    mlb_lid: Optional[int] = 100,
    milb_lid: Optional[int] = 101,
    age: int = 27,
    start_pid: int = 1,
    mlb_level: object = "1",
    milb_level: object = "2",
    pot_override: Optional[int] = None,
) -> int:
    """Insert (score, n_mlb, n_milb) bands into players + ratings. Returns next pid."""
    pid = start_pid
    for score, n_mlb, n_milb in band_specs:
        for _ in range(n_mlb):
            conn.execute(
                "INSERT INTO players (player_id, age, team_id, level, player_league_id) VALUES (?, ?, 1, ?, ?)",
                (pid, age, mlb_level, mlb_lid),
            )
            conn.execute(
                "INSERT INTO ratings (player_id, snapshot_date, pot, ceiling_score) VALUES (?, '2026-07-01', ?, ?)",
                (pid, pot_override if use_ceiling else int(score), score if use_ceiling else None),
            )
            pid += 1
        for _ in range(n_milb):
            conn.execute(
                "INSERT INTO players (player_id, age, team_id, level, player_league_id) VALUES (?, ?, 2, ?, ?)",
                (pid, age, milb_level, milb_lid),
            )
            conn.execute(
                "INSERT INTO ratings (player_id, snapshot_date, pot, ceiling_score) VALUES (?, '2026-07-01', ?, ?)",
                (pid, pot_override if use_ceiling else int(score), score if use_ceiling else None),
            )
            pid += 1
    conn.commit()
    return pid


# Standard empirical absorption profile across ceiling bands 40..60 (20 players/band)
_STANDARD_BANDS: list[tuple[float, int, int]] = [
    (40.0, 1, 19),   # 95% non-MLB
    (44.0, 3, 17),   # 85% non-MLB
    (48.0, 7, 13),   # 65% non-MLB
    (52.0, 12, 8),   # 40% non-MLB
    (56.0, 17, 3),   # 15% non-MLB
    (60.0, 20, 0),   #  0% non-MLB
]


class TestCalibrateScarcityScope:
    """AC-1: Affiliate-scoped _calibrate_scarcity fixes vMLB/eMLB collapse."""

    def test_includes_affiliate_minor_leaguers_and_avoids_collapse(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn, _STANDARD_BANDS, mlb_lid=100, milb_lid=101)
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        assert is_valid_scarcity_table(res)
        assert len(res) >= 3
        assert res[40] < 0.25
        assert res[80] == 1.0
        assert res != {40: 1.0, 80: 1.0}

    def test_excludes_foreign_league_null_level_and_young_prospects(self):
        conn_clean = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn_clean, _STANDARD_BANDS, mlb_lid=100, milb_lid=101)
        expected = calibrate._calibrate_scarcity(conn_clean, "2026-07-01")
        assert expected is not None

        conn_noisy = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        next_pid = _seed_bands(conn_noisy, _STANDARD_BANDS, mlb_lid=100, milb_lid=101)
        # Foreign league (e.g. NPB=228) rows that would corrupt baseline & ceiling if included
        next_pid = _seed_bands(
            conn_noisy, [(40.0, 200, 0), (60.0, 0, 200)],
            mlb_lid=228, milb_lid=228, start_pid=next_pid,
        )
        # NULL-level rows that would look non-MLB if not filtered out
        next_pid = _seed_bands(
            conn_noisy, [(60.0, 0, 200)],
            mlb_lid=100, milb_lid=101, milb_level=None, start_pid=next_pid,
        )
        # Young minor leaguers (age 20 < 24) that should be excluded from MLB-ready absorption
        _seed_bands(
            conn_noisy, [(60.0, 0, 150)],
            mlb_lid=100, milb_lid=101, age=20, start_pid=next_pid,
        )

        noisy = calibrate._calibrate_scarcity(conn_noisy, "2026-07-01")
        assert noisy == expected

    def test_handles_missing_affiliate_leagues_table_without_crashing(self):
        conn = _make_scarcity_db(primary_league_id=100, create_affiliate_table=False)
        # Both MLB and non-MLB rows carry primary_league_id=100 or NULL/0 (legacy DB)
        _seed_bands(conn, _STANDARD_BANDS, mlb_lid=100, milb_lid=None)
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        assert is_valid_scarcity_table(res)
        assert res[40] < 0.25 and res[80] == 1.0

    def test_handles_integer_levels_and_null_primary_league_id(self):
        conn = _make_scarcity_db(primary_league_id=None, create_affiliate_table=False)
        _seed_bands(conn, _STANDARD_BANDS, mlb_lid=100, milb_lid=101, mlb_level=1, milb_level=2)
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        assert is_valid_scarcity_table(res)
        assert res[40] < 0.25 and res[80] == 1.0

    def test_single_column_selection_does_not_blend_pot_when_ceiling_qualifies(self):
        conn_only_ceil = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn_only_ceil, _STANDARD_BANDS, use_ceiling=True, pot_override=None)
        expected = calibrate._calibrate_scarcity(conn_only_ceil, "2026-07-01")

        conn_both = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn_both, _STANDARD_BANDS, use_ceiling=True, pot_override=40)
        actual = calibrate._calibrate_scarcity(conn_both, "2026-07-01")
        assert actual == expected


class TestCalibrateScarcitySourcesAndSmoothing:
    """AC-2 & AC-4: ceiling_score primary (NULL pot), norm(pot) fallback, and 3-band smoothing."""

    def test_calibrates_from_ceiling_score_when_pot_is_all_null(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn, _STANDARD_BANDS, use_ceiling=True, pot_override=None)
        assert conn.execute("SELECT COUNT(*) FROM latest_ratings WHERE pot IS NOT NULL").fetchone()[0] == 0
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        assert is_valid_scarcity_table(res)
        assert res[40] < 0.25 and res[80] == 1.0

    def test_falls_back_to_normalized_pot_on_1_100_scale_when_ceiling_null(self, monkeypatch):
        monkeypatch.setattr(calibrate, "_ratings_scale", lambda: "1-100")
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        # 1-100 raw pot -> norm(pot, "1-100"): 33->40, 42->45 (band 44), 50->50, 58->55 (band 54), 67->60
        pot_bands = [
            (33.0, 1, 19),
            (42.0, 4, 16),
            (50.0, 10, 10),
            (58.0, 16, 4),
            (67.0, 20, 0),
        ]
        _seed_bands(conn, pot_bands, use_ceiling=False)
        assert conn.execute("SELECT COUNT(*) FROM latest_ratings WHERE ceiling_score IS NOT NULL").fetchone()[0] == 0
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        assert is_valid_scarcity_table(res)
        assert set(res.keys()) == {40, 44, 50, 54, 60, 80}
        assert res[40] == pytest.approx(0.0)
        assert res[44] == pytest.approx(0.20)
        assert res[50] == pytest.approx(0.47)
        assert res[54] == pytest.approx(0.76)
        assert res[60] == pytest.approx(1.0)
        assert res[80] == pytest.approx(1.0)

    def test_applies_3_band_interior_smoothing_over_empirical_absorption(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        # Non-linear raw absorption so interior smoothing (0.25, 0.50, 0.25) is directly observable
        # Band 40: non_mlb=20/20=1.0 -> baseline=1.0, raw=0.00
        # Band 46: non_mlb=18/20=0.9 -> raw=0.10
        # Band 50: non_mlb=4/20=0.2  -> raw=0.80  (sharp jump in raw)
        # Band 54: non_mlb=4/20=0.2  -> raw=0.80
        # Band 60: non_mlb=0/20=0.0  -> raw=1.00
        bands = [
            (40.0, 0, 20),
            (46.0, 2, 18),
            (50.0, 16, 4),
            (54.0, 16, 4),
            (60.0, 20, 0),
        ]
        _seed_bands(conn, bands, use_ceiling=True)
        res = calibrate._calibrate_scarcity(conn, "2026-07-01")
        assert res is not None
        # Expected smoothed:
        # 40 (edge): 0.00
        # 46: 0.25*0.00 + 0.50*0.10 + 0.25*0.80 = 0.25
        # 50: 0.25*0.10 + 0.50*0.80 + 0.25*0.80 = 0.625 -> round 0.62 (or 0.63)
        # 54: 0.25*0.80 + 0.50*0.80 + 0.25*1.00 = 0.85
        # 60 (edge): 1.00
        assert res[40] == pytest.approx(0.0)
        assert res[46] == pytest.approx(0.25)
        assert res[50] == pytest.approx(0.62)
        assert res[54] == pytest.approx(0.85)
        assert res[60] == pytest.approx(1.0)
        assert res[80] == pytest.approx(1.0)


class TestCalibrateScarcityGuardsAndOffseason:
    """AC-3: Degeneracy guard and offseason preservation / healing via calibrate()."""

    def test_returns_none_in_offseason(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        _seed_bands(conn, _STANDARD_BANDS)
        assert calibrate._calibrate_scarcity(conn, "2026-02-15") is None
        assert calibrate._calibrate_scarcity(conn, "2026-11-15") is None

    def test_returns_none_when_minor_league_data_absent(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        all_mlb = [(float(b), 20, 0) for b in (40, 44, 48, 52, 56, 60)]
        _seed_bands(conn, all_mlb)
        assert calibrate._calibrate_scarcity(conn, "2026-07-01") is None

    def test_returns_none_when_curve_is_flat(self):
        conn = _make_scarcity_db(primary_league_id=100, affiliate_ids=(101,))
        flat = [(float(b), 2, 18) for b in (40, 44, 48, 52, 56, 60)]
        _seed_bands(conn, flat)
        assert calibrate._calibrate_scarcity(conn, "2026-07-01") is None

    def test_offseason_calibrate_preserves_valid_and_heals_degenerate_curve(self, monkeypatch):
        slug = "_scarcity_offseason_test"
        ld = build_fixture(slug, with_ovr=True)
        try:
            monkeypatch.setenv("STATSPP_LEAGUE", slug)
            state_path = ld / "config" / "state.json"
            st = json.loads(state_path.read_text())
            st["game_date"] = "2033-12-01"  # offseason
            state_path.write_text(json.dumps(st))

            mw_path = ld / "config" / "model_weights.json"
            valid_curve = {"40": 0.0, "46": 0.22, "52": 0.68, "60": 1.0, "80": 1.0}
            mw_path.write_text(json.dumps({"SCARCITY_MULT": valid_curve}))

            calibrate.calibrate(dry_run=False, ensure_dev_caches=False)
            out_valid = json.loads(mw_path.read_text())["SCARCITY_MULT"]
            assert out_valid == valid_curve

            # Now write a degenerate curve and verify offseason calibrate heals it to default
            mw_path.write_text(json.dumps({"SCARCITY_MULT": {"40": 1.0, "80": 1.0}}))
            calibrate.calibrate(dry_run=False, ensure_dev_caches=False)
            out_healed = json.loads(mw_path.read_text())["SCARCITY_MULT"]
            assert out_healed == {str(k): v for k, v in SCARCITY_MULT_DEFAULT.items()}
        finally:
            remove_fixture(slug)
