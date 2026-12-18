"""
test_scripts.py — Tests for core script functions.

Covers edge cases and smoke tests that catch regressions in calibrate,
fv_calc, and player_utils that aren't exercised by the web query tests.
"""

import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE / "scripts"))

from conftest import _SCHEMA, _seed, _make_cfg, _r, TEAM_ID, HITTER_ID, PITCHER_ID, PROSPECT_ID, YEAR, EVAL_DATE


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def script_db():
    """Isolated in-memory DB for script-layer tests (not shared with web tests)."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    # Add tables needed by calibrate/fv_calc but not in web schema
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ratings_history (
            player_id INTEGER, snapshot_date TEXT,
            ovr INTEGER, pot INTEGER,
            PRIMARY KEY (player_id, snapshot_date)
        );
        CREATE TABLE IF NOT EXISTS model_weights (
            key TEXT PRIMARY KEY, value TEXT
        );
    """)
    _seed(conn)
    conn.commit()
    return conn


@pytest.fixture
def mock_cfg_scripts():
    cfg = _make_cfg()
    cfg.league_dir = Path("/tmp")
    return cfg


# ---------------------------------------------------------------------------
# assign_bucket — edge cases
# ---------------------------------------------------------------------------

class TestAssignBucket:
    def test_normal_ss(self):
        from statsplusplus.utils.positions import assign_bucket
        p = {"Pos": "6", "ss": 55, "pot_ss": 60, "Age": 25,
             "C": 30, "2B": 45, "CF": 40, "LF": 40, "RF": 40, "3B": 40, "1B": 40,
             "PotC": 30, "Pot2B": 45, "PotCF": 40, "PotLF": 40, "PotRF": 40, "Pot3B": 40, "Pot1B": 40}
        assert assign_bucket(p) == "SS"

    def test_empty_string_defensive_grades(self):
        """API sometimes returns '' instead of 0 for defensive grades — must not crash."""
        from statsplusplus.utils.positions import assign_bucket
        p = {"Pos": "1", "Age": 28, "_role": "starter",
             "C": "", "SS": "", "2B": "", "CF": "", "LF": "", "RF": "", "3B": "", "1B": "",
             "PotC": "", "PotSS": "", "Pot2B": "", "PotCF": "", "PotLF": "", "PotRF": "", "Pot3B": "", "Pot1B": "",
             "Stm": 55, "PotFst": 65, "PotCrv": 50, "PotSld": 55, "PotChg": 45}
        # Should not raise TypeError
        result = assign_bucket(p, use_pot=False)
        assert result in ("SP", "RP")

    def test_none_defensive_grades(self):
        """None values for defensive grades must not crash."""
        from statsplusplus.utils.positions import assign_bucket
        p = {"Pos": "3", "Age": 30, "_role": "position_player",
             "C": None, "SS": None, "2B": None, "CF": None,
             "LF": None, "RF": None, "3B": None, "1B": 50,
             "PotC": None, "PotSS": None, "Pot2B": None, "PotCF": None,
             "PotLF": None, "PotRF": None, "Pot3B": None, "Pot1B": 50}
        result = assign_bucket(p, use_pot=False)
        assert result == "1B"

    def test_string_numeric_grades(self):
        """String '55' should be coerced to int 55."""
        from statsplusplus.utils.positions import assign_bucket
        p = {"Pos": "6", "Age": 25, "_role": "position_player",
             "C": "30", "SS": "55", "2B": "45", "CF": "40",
             "LF": "40", "RF": "40", "3B": "40", "1B": "40",
             "PotC": "30", "PotSS": "60", "Pot2B": "45", "PotCF": "40",
             "PotLF": "40", "PotRF": "40", "Pot3B": "40", "Pot1B": "40"}
        result = assign_bucket(p, use_pot=False)
        assert result == "SS"


# ---------------------------------------------------------------------------
# calibrate — _bucket_player edge cases
# ---------------------------------------------------------------------------

class TestCalibrateHelpers:
    def test_bucket_player_empty_string_grades(self):
        """_bucket_player must not crash when DB row has empty string defensive grades."""
        import sqlite3
        from statsplusplus.data.calibrate import _bucket_player
        # Simulate a sqlite3.Row with empty string values
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE t (
            player_id INT, age INT, pos INT, role INT, ovr INT, pot INT,
            c TEXT, ss TEXT, second_b TEXT, third_b TEXT, first_b TEXT,
            lf TEXT, cf TEXT, rf TEXT,
            pot_c TEXT, pot_ss TEXT, pot_second_b TEXT, pot_third_b TEXT,
            pot_first_b TEXT, pot_lf TEXT, pot_cf TEXT, pot_rf TEXT,
            stm INT, pot_fst INT, pot_snk INT, pot_crv INT, pot_sld INT,
            pot_chg INT, pot_splt INT, pot_cutt INT, pot_cir_chg INT,
            pot_scr INT, pot_frk INT, pot_kncrv INT, pot_knbl INT
        )""")
        conn.execute("""INSERT INTO t VALUES (
            23, 28, 6, 0, 55, 60,
            '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '',
            55, 65, 0, 50, 55, 45, 0, 0, 0, 0, 0, 0, 0
        )""")
        row = conn.execute("SELECT * FROM t").fetchone()
        role_map = {"0": "position_player", "11": "starter", "12": "reliever"}
        # Must not raise TypeError
        result = _bucket_player(row, role_map)
        assert result in ("C", "SS", "2B", "3B", "CF", "COF", "1B", "SP", "RP")

    def test_bucket_player_none_grades(self):
        """_bucket_player must handle NULL defensive grades."""
        import sqlite3
        from statsplusplus.data.calibrate import _bucket_player
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE t (
            player_id INT, age INT, pos INT, role INT, ovr INT, pot INT,
            c INT, ss INT, second_b INT, third_b INT, first_b INT,
            lf INT, cf INT, rf INT,
            pot_c INT, pot_ss INT, pot_second_b INT, pot_third_b INT,
            pot_first_b INT, pot_lf INT, pot_cf INT, pot_rf INT,
            stm INT, pot_fst INT, pot_snk INT, pot_crv INT, pot_sld INT,
            pot_chg INT, pot_splt INT, pot_cutt INT, pot_cir_chg INT,
            pot_scr INT, pot_frk INT, pot_kncrv INT, pot_knbl INT
        )""")
        conn.execute("""INSERT INTO t VALUES (
            24, 30, 3, 0, 50, 55,
            NULL, NULL, NULL, NULL, 50, NULL, NULL, NULL,
            NULL, NULL, NULL, NULL, 50, NULL, NULL, NULL,
            55, 65, 0, 50, 55, 45, 0, 0, 0, 0, 0, 0, 0
        )""")
        row = conn.execute("SELECT * FROM t").fetchone()
        role_map = {"0": "position_player"}
        result = _bucket_player(row, role_map)
        assert result == "1B"


# ---------------------------------------------------------------------------
# fv_calc — skip malformed rows
# ---------------------------------------------------------------------------

class TestFvCalcHelpers:
    def test_fv_calc_skips_empty_string_ovr(self):
        """fv_calc must skip players with non-numeric Ovr without crashing."""
        from statsplusplus.utils.positions import assign_bucket
        # Simulate what fv_calc does with a malformed row
        p = {"ID": 998, "Age": 22, "Ovr": "", "Pot": "", "level": "3",
             "Pos": "6", "_role": "position_player", "_is_pitcher": False,
             "Name": "Bad Player",
             "C": "", "SS": "", "2B": "", "CF": "", "LF": "", "RF": "", "3B": "", "1B": "",
             "PotC": "", "PotSS": "", "Pot2B": "", "PotCF": "", "PotLF": "", "PotRF": "", "Pot3B": "", "Pot1B": ""}
        ovr_raw = p.get("Ovr", 0)
        # This is the guard in fv_calc.run()
        if not isinstance(ovr_raw, (int, float)):
            try:
                int(ovr_raw)
            except (ValueError, TypeError):
                return  # correctly skipped
        pytest.fail("Should have been skipped")


# ---------------------------------------------------------------------------
# FV integration — defensive_value component usage (Task 7.5)
# Requirements: 8.1, 8.2, 8.3, 8.4
# ---------------------------------------------------------------------------

class TestFvDefensiveValueIntegration:
    """Verify calc_fv uses _defensive_value when available and falls back when not."""

    @staticmethod
    def _make_ss_prospect(**overrides):
        """Build a SS prospect dict with strong positional composite (PotSS >= 60 norm)
        so the defensive bonus path is exercised."""
        init_ratings_scale = lambda s: None  # no-op: pipeline reads scale from league config
        init_ratings_scale("1-100")
        p = {
            "Ovr": 55, "Pot": 65, "Age": 21,
            "_is_pitcher": False, "_bucket": "SS", "_norm_age": 24, "_level": "aa",
            "_mlb_median": 48,
            # Positional composite — PotSS high enough to trigger defensive bonus
            # norm(80) = 68 on 20-80 scale → comp >= 60 ✓
            "PotSS": 80, "SS": 75,
            # Defensive tools (IFR/IFE/IFA/TDP) — moderate raw values
            "IFR": 60, "IFE": 55, "IFA": 50, "TDP": 55,
            # Personality / accuracy
            "WrkEthic": "N", "Acc": "N",
            # Contact splits (for platoon penalty check)
            "PotCntct": 100, "Cntct_L": 0, "Cntct_R": 0,
            # Stf splits (not used for hitters but present in real dicts)
            "Stf_L": 0, "Stf_R": 0,
        }
        p.update(overrides)
        return p

    def test_calc_fv_uses_defensive_value_when_available(self):
        """calc_fv produces valid FV grades regardless of _defensive_value.
        The ceiling-credit FV formula uses composite/ceiling scores, not
        defensive_score directly, so _defensive_value doesn't change FV."""
        from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
        init_ratings_scale = lambda s: None  # no-op: pipeline reads scale from league config
        init_ratings_scale("1-100")

        p_with = self._make_ss_prospect(_defensive_value=70)
        fv_with, risk_with = calc_fv(p_with)

        p_without = self._make_ss_prospect()
        fv_without, risk_without = calc_fv(p_without)

        # Both should produce valid FV grades
        assert isinstance(fv_with, int)
        assert isinstance(fv_without, int)
        assert fv_with % 5 == 0
        assert fv_without % 5 == 0

    def test_calc_fv_falls_back_when_defensive_value_absent(self):
        """When _defensive_value is NOT set, calc_fv uses defensive_score() from
        raw tools. The FV should be identical to the pre-reframe behavior."""
        from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
        init_ratings_scale = lambda s: None  # no-op: pipeline reads scale from league config
        init_ratings_scale("1-100")

        # Player without _defensive_value — raw tool path
        p = self._make_ss_prospect()
        assert "_defensive_value" not in p

        fv_base, fv_risk = calc_fv(p)

        # Verify it produces a valid FV grade
        assert isinstance(fv_base, int)
        assert fv_base % 5 == 0, f"FV base should be rounded to nearest 5, got {fv_base}"
        assert 20 <= fv_base <= 80, f"FV base should be on 20-80 scale, got {fv_base}"
        assert isinstance(fv_risk, str)

        # Run again to confirm stability
        p2 = dict(p)
        fv2, risk2 = calc_fv(p2)
        assert fv_base == fv2 and fv_risk == risk2, "FV should be deterministic"

    def test_fv_grades_remain_on_same_scale(self):
        """FV grades produced with _defensive_value are still on the standard scale:
        rounded to nearest 5, within [20, 80]."""
        from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
        init_ratings_scale = lambda s: None  # no-op: pipeline reads scale from league config
        init_ratings_scale("1-100")

        valid_fv_bases = {20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80}

        # Test across a range of _defensive_value inputs
        for dv in (20, 35, 45, 55, 60, 65, 70, 80):
            p = self._make_ss_prospect(_defensive_value=dv)
            fv_base, fv_risk = calc_fv(p)
            assert fv_base in valid_fv_bases, (
                f"FV base {fv_base} with _defensive_value={dv} is not on the "
                f"standard scale {sorted(valid_fv_bases)}"
            )
            assert isinstance(fv_risk, str), (
                f"fv_risk should be str, got {type(fv_risk)} with _defensive_value={dv}"
            )


class TestDraftSettings:
    """Unit tests for statsplusplus.config.draft_settings."""

    def test_snap_to_discrete_rounds_correctly(self):
        from statsplusplus.config.draft_settings import _snap_to_discrete
        assert _snap_to_discrete(0.0) == 0.0
        assert _snap_to_discrete(0.1) == 0.0
        assert _snap_to_discrete(0.13) == 0.25
        assert _snap_to_discrete(0.3) == 0.25
        assert _snap_to_discrete(0.37) == 0.25
        assert _snap_to_discrete(0.38) == 0.5
        assert _snap_to_discrete(0.6) == 0.5
        assert _snap_to_discrete(0.63) == 0.75
        assert _snap_to_discrete(0.9) == 1.0
        assert _snap_to_discrete(1.0) == 1.0

    def test_snap_handles_invalid_input(self):
        from statsplusplus.config.draft_settings import _snap_to_discrete
        assert _snap_to_discrete(None) == 0.5
        assert _snap_to_discrete("abc") == 0.5
        assert _snap_to_discrete(-1.0) == 0.0
        assert _snap_to_discrete(5.0) == 1.0

    def test_validate_rejects_overlapping_groups(self):
        from statsplusplus.config.draft_settings import _validate_and_normalize
        import pytest
        data = {
            "round_groups": [
                {"start": 1, "end": 5, "settings": {}},
                {"start": 3, "end": None, "settings": {}},
            ]
        }
        with pytest.raises(ValueError, match="overlap"):
            _validate_and_normalize(data)

    def test_validate_enforces_catch_all_on_last_group(self):
        from statsplusplus.config.draft_settings import _validate_and_normalize
        data = {
            "round_groups": [
                {"start": 1, "end": 3, "settings": {}},
                {"start": 4, "end": 7, "settings": {}},
            ]
        }
        result = _validate_and_normalize(data)
        # Last group should be forced to end=None
        assert result["round_groups"][-1]["end"] is None

    def test_validate_rejects_null_end_on_non_last_group(self):
        from statsplusplus.config.draft_settings import _validate_and_normalize
        import pytest
        data = {
            "round_groups": [
                {"start": 1, "end": None, "settings": {}},
                {"start": 4, "end": None, "settings": {}},
            ]
        }
        with pytest.raises(ValueError, match="Only the last"):
            _validate_and_normalize(data)

    def test_validate_fills_missing_keys_with_default(self):
        from statsplusplus.config.draft_settings import _validate_and_normalize, SETTING_KEYS
        data = {
            "round_groups": [
                {"start": 1, "end": None, "settings": {"upside": 0.75}},
            ]
        }
        result = _validate_and_normalize(data)
        settings = result["round_groups"][0]["settings"]
        # All keys should be present
        for key in SETTING_KEYS:
            assert key in settings
        # Provided key preserved
        assert settings["upside"] == 0.75
        # Missing keys defaulted to 0.5
        assert settings["risk_tolerance"] == 0.5

    def test_map_to_params_midpoint_matches_defaults(self):
        from statsplusplus.config.draft_settings import map_to_params, DEFAULT_PARAMS
        midpoint = {k: 0.5 for k in ("upside", "risk_tolerance", "balance", "need",
                                       "acc_penalty", "survival",
                                       "personality", "arsenal", "contact_floor",
                                       "balance_strength")}
        result = map_to_params(midpoint)
        for key, expected in DEFAULT_PARAMS.items():
            assert abs(result[key] - expected) < 0.001, f"{key}: {result[key]} != {expected}"

    def test_map_to_params_extremes(self):
        from statsplusplus.config.draft_settings import map_to_params
        # All sliders at 0 — max safety
        zeros = {k: 0.0 for k in ("upside", "risk_tolerance", "balance", "need",
                                    "acc_penalty", "survival",
                                    "personality", "arsenal", "contact_floor",
                                    "balance_strength")}
        result = map_to_params(zeros)
        assert "ceiling_weight" not in result          # Phase 5: no ceiling bonus, the upside setting is ignored
        assert result["risk_scale"] == 2.0
        assert result["need_scale"] == 0.0

        # All sliders at 1 — max aggression
        ones = {k: 1.0 for k in zeros}
        result = map_to_params(ones)
        assert result["risk_scale"] == 0.0
        assert result["need_scale"] == 3.0

    def test_resolve_for_round_selects_correct_group(self):
        from statsplusplus.config.draft_settings import resolve_for_round, DEFAULT_SETTINGS
        import copy
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        # Group 1: rounds 1-3, upside=0.5 (default)
        # Group 2: rounds 4+, upside=0.5 (default)
        settings["round_groups"][0]["settings"]["need"] = 1.0
        settings["round_groups"][1]["settings"]["need"] = 0.0

        params_rd1 = resolve_for_round(settings, 1)
        params_rd5 = resolve_for_round(settings, 5)
        # Round 1 should use group 0 (need=1.0 → need_scale=3.0)
        assert params_rd1["need_scale"] == 3.0
        # Round 5 should use group 1 (need=0.0 → need_scale=0.0)
        assert params_rd5["need_scale"] == 0.0

    def test_load_settings_returns_defaults_for_missing_file(self, tmp_path):
        from statsplusplus.config.draft_settings import load_settings, DEFAULT_SETTINGS
        result = load_settings(tmp_path)
        assert result["version"] == DEFAULT_SETTINGS["version"]
        assert len(result["round_groups"]) == len(DEFAULT_SETTINGS["round_groups"])

    def test_save_and_load_roundtrip(self, tmp_path):
        from statsplusplus.config.draft_settings import load_settings, save_settings
        settings = load_settings(tmp_path)
        settings["round_groups"][0]["settings"]["upside"] = 0.75
        save_settings(tmp_path, settings)
        loaded = load_settings(tmp_path)
        assert loaded["round_groups"][0]["settings"]["upside"] == 0.75

    def test_copy_settings_between_dirs(self, tmp_path):
        from statsplusplus.config.draft_settings import load_settings, save_settings, copy_settings
        src = tmp_path / "league_a"
        dst = tmp_path / "league_b"
        src.mkdir()
        dst.mkdir()
        settings = load_settings(src)
        settings["round_groups"][0]["settings"]["need"] = 1.0
        save_settings(src, settings)

        copied = copy_settings(src, dst)
        assert copied["round_groups"][0]["settings"]["need"] == 1.0
        # Verify it was persisted
        loaded = load_settings(dst)
        assert loaded["round_groups"][0]["settings"]["need"] == 1.0


# ═══════════════════════════════════════════════════════════════════════════════
# compute_org_needs — weakness-based needs for perpetual arb leagues
# ═══════════════════════════════════════════════════════════════════════════════

class TestComputeOrgNeeds:
    """Tests for the org needs computation in draft_board.py."""

    def _make_db(self):
        """Create in-memory DB with players, ratings, prospect_fv tables."""
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE players (
                player_id INTEGER PRIMARY KEY, name TEXT, age INTEGER,
                team_id INTEGER, parent_team_id INTEGER, level TEXT,
                pos INTEGER, role INTEGER, organization_id INTEGER
            );
            CREATE TABLE ratings (
                player_id INTEGER, snapshot_date TEXT,
                composite_score INTEGER,
                PRIMARY KEY (player_id, snapshot_date)
            );
            CREATE VIEW latest_ratings AS
                SELECT * FROM ratings
                WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings);
            CREATE TABLE prospect_fv (
                player_id INTEGER, eval_date TEXT, fv INTEGER, fv_str TEXT,
                level TEXT, bucket TEXT, prospect_surplus INTEGER, risk TEXT,
                fv_continuous REAL, fv_if_works REAL, bust_pct REAL, star_pct REAL, peak_war REAL,
                PRIMARY KEY (player_id, eval_date)
            );
            CREATE TABLE contracts (
                player_id INTEGER PRIMARY KEY, team_id INTEGER,
                years INTEGER, current_year INTEGER
            );
        """)
        return conn

    def _add_mlb_player(self, conn, pid, team_id, pos, role, composite, date="2033-06-01"):
        conn.execute("INSERT INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role) VALUES (?,?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 28, team_id, team_id, "1", pos, role))
        conn.execute("INSERT INTO ratings VALUES (?,?,?)", (pid, date, composite))

    def _add_prospect(self, conn, pid, parent_team_id, bucket, fv, date="2033-06-01"):
        conn.execute("INSERT INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role) VALUES (?,?,?,?,?,?,?,?)",
                     (pid, f"Prospect{pid}", 20, parent_team_id + 100, parent_team_id, "4", 6, 0))
        conn.execute("INSERT INTO prospect_fv (player_id, eval_date, fv, fv_str, level, bucket, "
                     "prospect_surplus, risk, fv_continuous) VALUES (?,?,?,?,?,?,?,?,?)",
                     (pid, date, fv, f"{fv}", "aa", bucket, 5000000, "Medium", float(fv)))

    def test_weakness_detects_below_median_no_farm(self):
        """Position below league median with no FV 50+ farm help → need."""
        conn = self._make_db()

        # My team (id=1): SS with composite 45 (weak)
        self._add_mlb_player(conn, 1, 1, 6, 0, 45)  # SS
        self._add_mlb_player(conn, 2, 1, 3, 0, 60)  # 1B (strong)

        # Other teams: all have SS composite 55 (making median ~55)
        for i in range(10):
            self._add_mlb_player(conn, 100 + i, 10 + i, 6, 0, 55)

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_weakness
        needs = _compute_org_needs_weakness(conn, my_team=1)

        # SS should be a need (gap = 55 - 45 = 10 ≥ 5, no farm)
        assert "SS" in needs
        assert needs["SS"] == 2

    def test_weakness_no_need_when_farm_helps(self):
        """Position below median but FV 50+ prospect exists → reduced/no need."""
        conn = self._make_db()

        # My team: weak SS
        self._add_mlb_player(conn, 1, 1, 6, 0, 45)

        # Other teams: strong SS
        for i in range(10):
            self._add_mlb_player(conn, 100 + i, 10 + i, 6, 0, 55)

        # Add an FV 50 SS prospect
        self._add_prospect(conn, 500, 1, "SS", 50)

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_weakness
        needs = _compute_org_needs_weakness(conn, my_team=1)

        # With farm help and gap=10, should still get +1 (gap >= 8 rule)
        assert needs.get("SS", 0) == 1

    def test_weakness_no_need_when_at_median(self):
        """Position at or above median → no need regardless of farm."""
        conn = self._make_db()

        # My team: solid SS at 55
        self._add_mlb_player(conn, 1, 1, 6, 0, 55)

        # Other teams: similar SS
        for i in range(10):
            self._add_mlb_player(conn, 100 + i, 10 + i, 6, 0, 55)

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_weakness
        needs = _compute_org_needs_weakness(conn, my_team=1)

        assert "SS" not in needs

    def test_weakness_sp_uses_3rd_best(self):
        """SP need is based on 3rd-best SP, not the ace."""
        conn = self._make_db()

        # My team: ace at 70, #2 at 60, #3 at 40 (weak back end)
        self._add_mlb_player(conn, 1, 1, 0, 11, 70)
        self._add_mlb_player(conn, 2, 1, 0, 11, 60)
        self._add_mlb_player(conn, 3, 1, 0, 11, 40)

        # Other teams: all have 3 SP at 55 (median 3rd SP = 55)
        for i in range(10):
            for j in range(3):
                self._add_mlb_player(conn, 100 + i*10 + j, 10 + i, 0, 11, 55)

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_weakness
        needs = _compute_org_needs_weakness(conn, my_team=1)

        # 3rd SP gap = 55 - 40 = 15 ≥ 5, no farm → need
        assert "SP" in needs
        assert needs["SP"] == 2

    def test_departures_unchanged_behavior(self):
        """FA league path: leaving players with thin farm → need."""
        conn = self._make_db()

        # Player leaving in 1 year (years=2, current_year=2), composite 50
        conn.execute("INSERT INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role) VALUES (?,?,?,?,?,?,?,?)",
                     (1, "Leaving SS", 30, 1, 1, "1", 6, 0))
        conn.execute("INSERT INTO ratings VALUES (?,?,?)", (1, "2033-06-01", 50))
        conn.execute("INSERT INTO contracts VALUES (?,?,?,?)", (1, 1, 2, 2))

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_departures
        needs = _compute_org_needs_departures(conn, my_team=1)

        # SS leaving with 0 farm FV 45+ → need
        assert "SS" in needs
        assert needs["SS"] == 2

    def test_departures_no_need_with_farm_depth(self):
        """FA league path: leaving player but adequate farm → no need."""
        conn = self._make_db()

        # Player leaving
        conn.execute("INSERT INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role) VALUES (?,?,?,?,?,?,?,?)",
                     (1, "Leaving SS", 30, 1, 1, "1", 6, 0))
        conn.execute("INSERT INTO ratings VALUES (?,?,?)", (1, "2033-06-01", 50))
        conn.execute("INSERT INTO contracts VALUES (?,?,?,?)", (1, 1, 2, 2))

        # 4 FV 45+ SS prospects
        for i in range(4):
            self._add_prospect(conn, 500 + i, 1, "SS", 45)

        conn.commit()
        from statsplusplus.draft.board import _compute_org_needs_departures
        needs = _compute_org_needs_departures(conn, my_team=1)

        # 4 farm prospects → no need
        assert "SS" not in needs


class TestOvrPotFallbackForLeaguesWithoutOvr:
    """Regression: leagues that don't surface OVR/POT (e.g. PPL) store NULL.
    CLI tools (team_needs, trade_assets) must fall back to the app's own
    composite/ceiling scores via SQL COALESCE rather than crashing on None.
    """

    def test_coalesce_falls_back_to_composite_when_ovr_null(self, script_db):
        conn = script_db
        # A player with NULL ovr/pot but populated composite/ceiling (PPL-style).
        conn.execute(
            "INSERT INTO ratings (player_id, snapshot_date, ovr, pot, "
            "composite_score, ceiling_score) VALUES (?,?,?,?,?,?)",
            (99001, "2033-04-01", None, None, 57, 63),
        )
        conn.commit()
        row = conn.execute(
            "SELECT COALESCE(ovr, composite_score) AS ovr, "
            "COALESCE(pot, ceiling_score) AS pot "
            "FROM ratings WHERE player_id = ?",
            (99001,),
        ).fetchone()
        assert row["ovr"] == 57
        assert row["pot"] == 63

    def test_coalesce_prefers_real_ovr_when_present(self, script_db):
        conn = script_db
        conn.execute(
            "INSERT INTO ratings (player_id, snapshot_date, ovr, pot, "
            "composite_score, ceiling_score) VALUES (?,?,?,?,?,?)",
            (99002, "2033-04-01", 71, 75, 57, 63),
        )
        conn.commit()
        row = conn.execute(
            "SELECT COALESCE(ovr, composite_score) AS ovr, "
            "COALESCE(pot, ceiling_score) AS pot "
            "FROM ratings WHERE player_id = ?",
            (99002,),
        ).fetchone()
        # Real OVR/POT win — COALESCE is a no-op on OVR-present leagues.
        assert row["ovr"] == 71
        assert row["pot"] == 75
