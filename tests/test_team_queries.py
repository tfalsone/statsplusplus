"""
tests/test_team_queries.py — integration tests for web/team_queries.py

Verifies each query function returns without error and produces the expected shape.
Uses the in-memory DB fixture from conftest.py.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "web"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import team_queries
from conftest import TEAM_ID, HITTER_ID, PITCHER_ID, YEAR


# ── get_summary ──────────────────────────────────────────────────────────────

def _phase_db(reg_first, reg_last, post_first=None, post_last=None):
    """In-memory games table with played regular + (optional) postseason games."""
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE games (date TEXT, game_type INTEGER, played INTEGER)")
    conn.execute("INSERT INTO games VALUES (?,0,1)", (reg_first,))
    conn.execute("INSERT INTO games VALUES (?,0,1)", (reg_last,))
    if post_first:
        conn.execute("INSERT INTO games VALUES (?,3,1)", (post_first,))
    if post_last:
        conn.execute("INSERT INTO games VALUES (?,3,1)", (post_last,))
    return conn


def test_phase_regular_season_in_progress():
    # Current date close to the last played reg game → in-season.
    conn = _phase_db("2034-03-30", "2034-04-09")
    assert team_queries._determine_phase(conn, "2034-04-10", 2034) == "Regular Season"


def test_phase_postseason_within_window():
    conn = _phase_db("1954-04-12", "1954-09-26", "1954-09-29", "1954-10-04")
    assert team_queries._determine_phase(conn, "1954-10-04", 1954) == "Postseason"


def test_phase_offseason_after_playoffs():
    # Well past the last playoff game → offseason (the December-Postseason bug).
    conn = _phase_db("1954-04-12", "1954-09-26", "1954-09-29", "1954-10-04")
    assert team_queries._determine_phase(conn, "1954-12-05", 1954) == "Offseason"


def test_phase_spring_training_new_year_no_games():
    conn = _phase_db("2033-04-01", "2033-09-28", "2033-10-01", "2033-10-10")
    # New calendar year, no 2034 games yet → spring ramp-up.
    assert team_queries._determine_phase(conn, "2034-03-15", 2034) == "Spring Training"


def test_get_summary_returns_dict():
    result = team_queries.get_summary(TEAM_ID)
    assert isinstance(result, dict)

def test_get_summary_has_keys():
    result = team_queries.get_summary(TEAM_ID)
    for key in ("game_date", "year", "mlb_surplus", "farm_surplus", "fv50_count"):
        assert key in result, f"Missing key: {key}"


# ── get_standings ────────────────────────────────────────────────────────────

def test_get_standings_returns_list():
    result = team_queries.get_standings()
    assert isinstance(result, list)

def test_get_standings_has_team():
    result = team_queries.get_standings()
    assert any(r["tid"] == TEAM_ID for r in result)

def test_get_standings_shape():
    result = team_queries.get_standings()
    row = next(r for r in result if r["tid"] == TEAM_ID)
    for key in ("tid", "name", "g", "w", "l", "pct", "rs", "ra", "diff"):
        assert key in row, f"Missing key: {key}"


def test_get_standings_falls_back_to_latest_year_with_team_stats(monkeypatch):
    """When the stats_year has no TEAM stats (a year gap — e.g. player stats
    landed for 1954 but the 1954 team-stat render didn't), standings resolves to
    the most recent year that DOES have team stats, not blindly year-1.

    Regression: a PPL preseason refresh left team stats at 1953 while stats_year
    was 1954, and the old `year - 1` fallback would have shown 1952. It should
    show 1953 (the latest year with actual team stats).
    """
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE team_batting_stats (team_id INT, year INT, split_id INT, name TEXT, r INT)")
    conn.execute("CREATE TABLE team_pitching_stats (team_id INT, year INT, split_id INT, r INT, ip REAL)")
    conn.execute("CREATE TABLE games (home_team INT, away_team INT, runs0 INT, runs1 INT, date TEXT, played INT, game_type INT)")
    # Team stats exist ONLY for 1953 (1954 is a gap).
    conn.execute("INSERT INTO team_batting_stats VALUES (?,1953,1,'Team A',700)", (TEAM_ID,))
    conn.execute("INSERT INTO team_pitching_stats VALUES (?,1953,1,650,1458.0)", (TEAM_ID,))

    monkeypatch.setattr(team_queries, "get_db", lambda: conn)
    monkeypatch.setattr(team_queries, "_get_state",
                        lambda: {"year": 1955, "stats_year": 1954, "game_date": "1955-03-31"})

    result = team_queries.get_standings()
    row = next((r for r in result if r["tid"] == TEAM_ID), None)
    assert row is not None, "standings should resolve to 1953 (latest with team stats)"
    assert row["rs"] == 700 and row["ra"] == 650


# ── get_roster ───────────────────────────────────────────────────────────────

def test_get_roster_returns_two_lists():
    hitters, pitchers = team_queries.get_roster(TEAM_ID)
    assert isinstance(hitters, list)
    assert isinstance(pitchers, list)

def test_get_roster_hitter_shape():
    hitters, _ = team_queries.get_roster(TEAM_ID)
    assert len(hitters) >= 1
    row = hitters[0]
    for key in ("pid", "name", "age", "ovr", "war", "surplus"):
        assert key in row, f"Missing key: {key}"

def test_get_roster_pitcher_shape():
    _, pitchers = team_queries.get_roster(TEAM_ID)
    assert len(pitchers) >= 1
    row = pitchers[0]
    for key in ("pid", "name", "age", "ovr", "war", "surplus"):
        assert key in row, f"Missing key: {key}"


# ── get_roster_hitters ───────────────────────────────────────────────────────

def test_get_roster_hitters_returns_list():
    result = team_queries.get_roster_hitters(TEAM_ID)
    assert isinstance(result, list)

def test_get_roster_hitters_has_splits():
    result = team_queries.get_roster_hitters(TEAM_ID)
    assert len(result) >= 1
    row = result[0]
    assert "splits" in row
    assert "1" in row["splits"]
    s = row["splits"]["1"]
    for key in ("pa", "avg", "obp", "slg", "war"):
        assert key in s, f"Missing split key: {key}"


# ── get_roster_pitchers ──────────────────────────────────────────────────────

def test_get_roster_pitchers_returns_list():
    result = team_queries.get_roster_pitchers(TEAM_ID)
    assert isinstance(result, list)

def test_get_roster_pitchers_has_splits():
    result = team_queries.get_roster_pitchers(TEAM_ID)
    assert len(result) >= 1
    row = result[0]
    assert "splits" in row
    assert "1" in row["splits"]
    s = row["splits"]["1"]
    for key in ("ip", "era", "k", "war"):
        assert key in s, f"Missing split key: {key}"


# ── get_farm ─────────────────────────────────────────────────────────────────

def test_get_farm_returns_list():
    result = team_queries.get_farm(TEAM_ID)
    assert isinstance(result, list)

def test_get_farm_shape():
    result = team_queries.get_farm(TEAM_ID)
    assert len(result) >= 1
    row = result[0]
    for key in ("rank", "name", "age", "level", "fv", "fv_str", "bucket", "surplus", "pid"):
        assert key in row, f"Missing key: {key}"


# ── get_contracts ────────────────────────────────────────────────────────────

def test_get_contracts_returns_tuple():
    display, total = team_queries.get_contracts(TEAM_ID)
    assert isinstance(display, list)
    assert isinstance(total, (int, float))

def test_get_contracts_shape():
    display, _ = team_queries.get_contracts(TEAM_ID)
    assert len(display) >= 1
    row = display[0]
    for key in ("pid", "name", "salary", "years_left", "surplus"):
        assert key in row, f"Missing key: {key}"


# ── get_upcoming_fa ──────────────────────────────────────────────────────────

def test_get_upcoming_fa_returns_list():
    """A free-agency league (perpetual_arb False) gets the list."""
    result = team_queries.get_upcoming_fa(TEAM_ID)
    assert isinstance(result, list)


def test_get_upcoming_fa_none_in_perpetual_arb_league(mock_cfg, monkeypatch):
    """A perpetual-arb league has no free agency, so there is no list to build."""
    monkeypatch.setattr(mock_cfg, "perpetual_arb", True)
    assert team_queries.get_upcoming_fa(TEAM_ID) is None


# ── get_surplus_leaders ──────────────────────────────────────────────────────

def test_get_surplus_leaders_returns_list():
    result = team_queries.get_surplus_leaders(TEAM_ID)
    assert isinstance(result, list)

def test_get_surplus_leaders_shape():
    result = team_queries.get_surplus_leaders(TEAM_ID)
    assert len(result) >= 1
    row = result[0]
    for key in ("pid", "name", "pos", "surplus", "src"):
        assert key in row, f"Missing key: {key}"


# ── get_roster_summary ───────────────────────────────────────────────────────

def test_get_roster_summary_returns_dict():
    result = team_queries.get_roster_summary(TEAM_ID)
    assert isinstance(result, dict)

def test_get_roster_summary_has_groups():
    result = team_queries.get_roster_summary(TEAM_ID)
    for key in ("SP", "RP", "Pos"):
        assert key in result, f"Missing group: {key}"
        assert "count" in result[key] and "avg_age" in result[key]


# ── get_recent_games ─────────────────────────────────────────────────────────

def test_get_recent_games_returns_list():
    result = team_queries.get_recent_games(TEAM_ID)
    assert isinstance(result, list)

def test_get_recent_games_shape():
    result = team_queries.get_recent_games(TEAM_ID)
    if result:
        row = result[0]
        for key in ("date", "home", "opp", "team_runs", "opp_runs", "wl"):
            assert key in row, f"Missing key: {key}"


# ── get_stat_leaders ─────────────────────────────────────────────────────────

def test_get_stat_leaders_returns_dict():
    result = team_queries.get_stat_leaders(TEAM_ID)
    assert isinstance(result, dict)
    assert "batting" in result and "pitching" in result

def test_get_stat_leaders_batting_categories():
    result = team_queries.get_stat_leaders(TEAM_ID)
    for cat in ("HR", "RBI", "AVG", "WAR"):
        assert cat in result["batting"], f"Missing batting category: {cat}"

def test_get_stat_leaders_pitching_categories():
    result = team_queries.get_stat_leaders(TEAM_ID)
    for cat in ("ERA", "W", "K", "WAR"):
        assert cat in result["pitching"], f"Missing pitching category: {cat}"


# ── get_farm_depth ───────────────────────────────────────────────────────────

def test_get_farm_depth_returns_dict():
    result = team_queries.get_farm_depth(TEAM_ID)
    assert isinstance(result, dict)

def test_get_farm_depth_has_keys():
    result = team_queries.get_farm_depth(TEAM_ID)
    for key in ("buckets", "levels", "total_surplus", "lg_avg", "lg_rank", "lg_n"):
        assert key in result, f"Missing key: {key}"


# ── get_age_distribution ─────────────────────────────────────────────────────

def test_get_age_distribution_returns_dict():
    result = team_queries.get_age_distribution(TEAM_ID)
    assert isinstance(result, dict)

def test_get_age_distribution_has_keys():
    result = team_queries.get_age_distribution(TEAM_ID)
    for key in ("mlb", "farm", "lg_mlb", "lg_farm"):
        assert key in result, f"Missing key: {key}"


# ── get_record_breakdown ─────────────────────────────────────────────────────

def test_get_record_breakdown_returns_dict_or_none():
    result = team_queries.get_record_breakdown(TEAM_ID)
    assert result is None or isinstance(result, dict)

def test_get_record_breakdown_shape():
    result = team_queries.get_record_breakdown(TEAM_ID)
    if result:
        for key in ("overall", "home", "away", "streak"):
            assert key in result, f"Missing key: {key}"


# ── get_power_rankings ───────────────────────────────────────────────────────

def test_get_power_rankings_returns_list():
    result = team_queries.get_power_rankings()
    assert isinstance(result, list)

def test_get_power_rankings_has_rank():
    result = team_queries.get_power_rankings()
    if result:
        assert all("rank" in r and "score" in r for r in result)

# ── get_depth_chart ───────────────────────────────────────────────────────────

def test_get_depth_chart_returns_dict():
    result = team_queries.get_depth_chart(1)
    assert isinstance(result, dict)

def test_get_depth_chart_has_years():
    result = team_queries.get_depth_chart(1)
    assert "years" in result
    assert "by_year" in result

def test_get_depth_chart_by_year_shape():
    result = team_queries.get_depth_chart(1)
    if result["years"]:
        yr = result["years"][0]
        yr_data = result["by_year"][yr]
        assert "positions" in yr_data
        assert "sp" in yr_data
        assert "rp" in yr_data


# ── _resolve_depth_score (fallback behavior) ─────────────────────────────────

class TestResolveDepthScore:
    """Regression tests for depth chart score resolution fallback.

    Ensures leagues without OVR ratings (e.g. PPL) get meaningful WAR
    projections by falling through: composite_score > ovr > tool estimate.
    """

    def test_composite_score_preferred_over_ovr(self):
        """When composite_score is available, it takes priority over ovr."""
        row = {"composite_score": 60, "ovr": 45, "cntct": 70, "gap": 60, "pow": 65, "eye": 55}
        assert team_queries._resolve_depth_score(row) == 60

    def test_ovr_used_when_composite_null(self):
        """When composite_score is NULL, fall back to ovr."""
        row = {"composite_score": None, "ovr": 50, "cntct": 70, "gap": 60, "pow": 65, "eye": 55}
        assert team_queries._resolve_depth_score(row) == 50

    def test_tool_estimate_when_both_null_hitter(self):
        """When composite_score AND ovr are both NULL, estimate from hitting tools."""
        row = {"composite_score": None, "ovr": None, "cntct": 60, "gap": 50, "pow": 55, "eye": 50}
        result = team_queries._resolve_depth_score(row, is_pitcher=False)
        # Should produce a reasonable 20-80 scale score (not 0)
        assert result > 20, f"Expected meaningful score, got {result}"
        assert result < 80

    def test_tool_estimate_when_both_null_pitcher(self):
        """When composite_score AND ovr are both NULL, estimate from pitching tools."""
        row = {"composite_score": None, "ovr": None, "stf": 70, "mov": 60, "ctrl": 55}
        result = team_queries._resolve_depth_score(row, is_pitcher=True)
        assert result > 20, f"Expected meaningful score, got {result}"
        assert result < 80

    def test_returns_zero_when_nothing_available(self):
        """When all data is NULL, returns 0 (graceful degradation)."""
        row = {"composite_score": None, "ovr": None, "cntct": None, "gap": None, "pow": None, "eye": None}
        assert team_queries._resolve_depth_score(row, is_pitcher=False) == 0

    def test_composite_score_zero_falls_through(self):
        """composite_score=0 is treated as missing (falls through to ovr)."""
        row = {"composite_score": 0, "ovr": 50, "cntct": 60, "gap": 50, "pow": 55, "eye": 50}
        assert team_queries._resolve_depth_score(row) == 50

    def test_ovr_zero_falls_through_to_tools(self):
        """ovr=0 is treated as missing (falls through to tool estimate)."""
        row = {"composite_score": None, "ovr": 0, "cntct": 60, "gap": 50, "pow": 55, "eye": 50}
        result = team_queries._resolve_depth_score(row, is_pitcher=False)
        assert result > 20

    def test_pitcher_ignores_hitting_tools(self):
        """Pitcher resolution uses stf/mov/ctrl, not cntct/gap/pow/eye."""
        row = {"composite_score": None, "ovr": None,
               "cntct": 80, "gap": 80, "pow": 80, "eye": 80,  # high hitting tools
               "stf": 40, "mov": 35, "ctrl": 35}  # low pitching tools
        result_pitcher = team_queries._resolve_depth_score(row, is_pitcher=True)
        result_hitter = team_queries._resolve_depth_score(row, is_pitcher=False)
        # Pitcher score should be lower since it uses the weak pitching tools
        assert result_pitcher < result_hitter


# ── get_draft_org_depth ───────────────────────────────────────────────────────

def test_get_draft_org_depth_returns_dict():
    result = team_queries.get_draft_org_depth(1)
    assert isinstance(result, dict)

def test_get_draft_org_depth_has_positions():
    result = team_queries.get_draft_org_depth(1)
    for pos in ["C", "1B", "2B", "3B", "SS", "LF/RF", "CF", "SP", "RP"]:
        assert pos in result

def test_get_draft_org_depth_shape():
    result = team_queries.get_draft_org_depth(1)
    for pos, d in result.items():
        assert "mlb" in d and "farm" in d and "total" in d

# ── get_payroll_summary ───────────────────────────────────────────────────────

def test_get_payroll_summary_returns_dict():
    result = team_queries.get_payroll_summary(1)
    assert isinstance(result, dict)

def test_get_payroll_summary_has_total():
    result = team_queries.get_payroll_summary(1)
    assert "players" in result
    assert "totals" in result
    assert "years" in result


# ── _league_pos_rankings behavioral tests (#47) ──────────────────────────────


def _pos_rank_db():
    import sqlite3

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE players (
            player_id INTEGER PRIMARY KEY, level INTEGER, team_id INTEGER, role INTEGER, age INTEGER
        );
        CREATE TABLE latest_ratings (
            player_id INTEGER PRIMARY KEY, league_id INTEGER, ovr INTEGER, pot INTEGER,
            composite_score INTEGER, cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER,
            stf INTEGER, mov INTEGER, ctrl INTEGER
        );
        CREATE TABLE mlb_fielding_stats (
            player_id INTEGER, team_id INTEGER, year INTEGER, position INTEGER, g INTEGER
        );
        CREATE TABLE mlb_pitching_stats (
            player_id INTEGER, year INTEGER, split_id INTEGER
        );
    """)
    # Team 1: star SS (5.0 WAR, 100G at SS + 15G at 2B -> primary SS only), backup SS (2.0 WAR, capped by TOP_N=1)
    # Team 2: weaker SS (3.0 WAR), 6 SPs (5.0, 4.0, 3.0, 2.0, 1.5, 1.0 -> TOP_N=5 sums 15.5, excluding 1.0)
    #         plus 1 RP (role=12, 1.8 WAR)
    # Team 1: 1 SP (role=11, 6.0 WAR)
    players = [
        (1, 1, 1, 0, 26),   # T1 star SS
        (2, 1, 1, 0, 27),   # T1 backup SS
        (3, 1, 2, 0, 25),   # T2 SS
        (10, 1, 1, 11, 28), # T1 SP
        (20, 1, 2, 11, 27), # T2 SP1
        (21, 1, 2, 11, 27), # T2 SP2
        (22, 1, 2, 11, 27), # T2 SP3
        (23, 1, 2, 11, 27), # T2 SP4
        (24, 1, 2, 11, 27), # T2 SP5
        (25, 1, 2, 11, 27), # T2 SP6 (should be excluded by TOP_N=5)
        (30, 1, 2, 12, 26), # T2 RP
    ]
    conn.executemany("INSERT INTO players VALUES (?,?,?,?,?)", players)
    for pid, *_ in players:
        conn.execute("INSERT INTO latest_ratings VALUES (?, 1, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60)", (pid,))
    # Position code 6 = SS, 4 = 2B
    conn.executemany(
        "INSERT INTO mlb_fielding_stats VALUES (?,?,?,?,?)",
        [
            (1, 1, 2033, 6, 100),  # primary SS
            (1, 1, 2033, 4, 15),   # secondary 2B (must NOT count at 2B)
            (2, 1, 2033, 6, 40),   # backup SS on Team 1
            (3, 2, 2033, 6, 120),  # Team 2 SS
        ],
    )
    for pid in (10, 20, 21, 22, 23, 24, 25, 30):
        conn.execute("INSERT INTO mlb_pitching_stats VALUES (?, 2033, 1)", (pid,))
    conn.commit()
    return conn


def test_league_pos_rankings_primary_pos_top_n_and_ordering(monkeypatch):
    rates = {
        1: 5.0, 2: 2.0, 3: 3.0,
        10: 6.0,
        20: 5.0, 21: 4.0, 22: 3.0, 23: 2.0, 24: 1.5, 25: 1.0,
        30: 1.8,
    }
    monkeypatch.setattr(team_queries.store, "season_war_rates", lambda _conn, _yr: rates)
    conn = _pos_rank_db()
    try:
        ranks = team_queries._league_pos_rankings(conn, 2033)
        # SS: Team 1 gets only top-1 (5.0, NOT 5.0+2.0=7.0), ranked ahead of Team 2 (3.0)
        assert ranks["SS"] == [(1, 5.0), (2, 3.0)]
        # Player 1's 15G at 2B must not double-count into 2B rankings
        assert dict(ranks["2B"])[1] == 0.0
        # SP: Team 2 sums top-5 SPs (5+4+3+2+1.5 = 15.5, excluding 6th SP's 1.0), ahead of Team 1 (6.0)
        assert ranks["SP"] == [(2, 15.5), (1, 6.0)]
        # RP: role != 11 routes to RP
        assert ranks["RP"][0] == (2, 1.8)
    finally:
        conn.close()


def test_league_pos_rankings_handles_store_error_gracefully(monkeypatch):
    def _boom(_conn, _yr):
        raise RuntimeError("missing value path")

    monkeypatch.setattr(team_queries.store, "season_war_rates", _boom)
    conn = _pos_rank_db()
    try:
        ranks = team_queries._league_pos_rankings(conn, 2033)
        assert "SS" in ranks and len(ranks["SS"]) == 2 and all(w == 0.0 for _, w in ranks["SS"])
    finally:
        conn.close()


# ── get_depth_chart behavioral edge-case tests (#47) ─────────────────────────


def test_get_depth_chart_handles_null_ovr_missing_eval_and_future_departures(monkeypatch):
    """End-to-end behavioral coverage on isolated fixture leagues:
    1) NULL OVR/POT (PPL-style) with stored evaluation allocates non-zero PA/IP/WAR across all 3 years.
    2) Missing player_evaluation/player_value_path falls back cleanly without crashing.
    3) Expiring veteran on a 1-yr deal departs in year 2 while controlled players remain across all 3 years.
    """
    import json
    import sqlite3
    from _fixture_league import build_fixture, remove_fixture, TEAM_ID, MLB_HITTER_ID, MLB_SP_ID
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.data import fv_calc

    slug = "_depth_chart_edge"
    league_dir = build_fixture(slug, with_ovr=False)  # NULL OVR/POT fixture
    conn = sqlite3.connect(league_dir / "league.db")
    conn.row_factory = sqlite3.Row
    try:
        # Configure MLB_HITTER_ID as an expiring veteran (6+ service years, 1-yr deal)
        # while MLB_SP_ID keeps a multi-year contract so we verify departure AND retention.
        vet = conn.execute(
            "SELECT player_id, name FROM players WHERE player_id = ?", (MLB_HITTER_ID,)
        ).fetchone()
        assert vet is not None
        vet_pid, vet_name = vet["player_id"], vet["name"]
        conn.execute("UPDATE players SET mlb_service_days = 1200, age = 31 WHERE player_id = ?", (vet_pid,))
        conn.execute(
            "UPDATE contracts SET years = 1, current_year = 0, salary_0 = 15000000 WHERE player_id = ?",
            (vet_pid,),
        )
        conn.execute(
            "UPDATE contracts SET years = 4, current_year = 0, salary_0 = 5000000, "
            "salary_1 = 6000000, salary_2 = 7000000, salary_3 = 8000000 WHERE player_id = ?",
            (MLB_SP_ID,),
        )
        # Verify OVR is genuinely NULL in this fixture
        assert conn.execute("SELECT COUNT(*) FROM latest_ratings WHERE ovr IS NOT NULL").fetchone()[0] == 0
        conn.commit()

        # Run fv_calc so Case A exercises real stored player_evaluation & player_value_path rows
        fv_calc.run(league_dir=league_dir)
        assert conn.execute("SELECT COUNT(*) FROM player_value_path").fetchone()[0] > 0

        cfg = LeagueConfig(league_dir)
        ectx = load_evaluation_context(league_dir)
        state = json.loads((league_dir / "config" / "state.json").read_text())
        la = json.loads((league_dir / "config" / "league_averages.json").read_text())

        monkeypatch.setattr(team_queries, "get_db", lambda: conn)
        monkeypatch.setattr(team_queries, "get_cfg", lambda: cfg)
        monkeypatch.setattr(team_queries, "get_eval_ctx", lambda: ectx)
        monkeypatch.setattr(team_queries, "get_eval_env", lambda: None)
        monkeypatch.setattr(team_queries, "_get_state", lambda: state)
        monkeypatch.setattr(team_queries, "_load_la", lambda: la)

        # Case A: NULL OVR with stored evaluation -> non-zero PA, IP, and WAR across all 3 years
        dc = team_queries.get_depth_chart(TEAM_ID)
        assert len(dc["years"]) == 3
        y0, y1, y2 = dc["years"]
        for yr in (y0, y1, y2):
            assert dc["by_year"][yr]["team_pa"] > 0
            assert dc["by_year"][yr]["team_ip"] > 0
        assert dc["by_year"][y0]["total_war"] > 0

        # Expiring veteran departs in year 2 while multi-year controlled MLB_SP_ID remains across all 3 years
        y0_pids = {p["pid"] for plist in dc["by_year"][y0]["positions"].values() for p in plist}
        y1_pids = {p["pid"] for plist in dc["by_year"][y1]["positions"].values() for p in plist}
        assert vet_pid in y0_pids
        assert vet_pid not in y1_pids
        assert any(vet_name in d for d in dc["by_year"][y1]["departed"])
        for yr in (y0, y1, y2):
            sp_pids = {p["pid"] for p in dc["by_year"][yr]["sp"]}
            assert MLB_SP_ID in sp_pids

        # Case B: Missing stored evaluation & value paths -> falls back cleanly across all 3 years
        conn.execute("DELETE FROM player_value_path")
        conn.execute("DELETE FROM player_evaluation")
        conn.commit()
        dc_no_eval = team_queries.get_depth_chart(TEAM_ID)
        assert dc_no_eval["years"] == [y0, y1, y2]
        for yr in (y0, y1, y2):
            assert dc_no_eval["by_year"][yr]["team_pa"] > 0
            assert dc_no_eval["by_year"][yr]["team_ip"] > 0
    finally:
        conn.close()
        remove_fixture(slug)



# ── Org attribution of contract queries (#62) ────────────────────────────────

TRADED_IN_ID = 701    # now on TEAM_ID; contract still names another team
TRADED_AWAY_ID = 702  # now elsewhere; contract still names TEAM_ID
_OTHER_TEAM = 2


def _traded_players_conn():
    """Private seeded DB with one traded-in and one traded-away MLB contract.

    Both contracts are multi-year with 2 years left so every consumer
    (contracts, payroll, upcoming FA, org retention) keeps the row.
    """
    import sqlite3
    import conftest
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(conftest._SCHEMA)
    conftest._seed(conn)
    r = conftest._r
    r(conn, "teams", team_id=_OTHER_TEAM, name="Other Team", level="1",
      parent_team_id=0, league="TL")
    specs = ((TRADED_IN_ID, "Traded In", TEAM_ID, _OTHER_TEAM),
             (TRADED_AWAY_ID, "Traded Away", _OTHER_TEAM, TEAM_ID))
    for pid, name, cur_team, contract_team in specs:
        r(conn, "players", player_id=pid, name=name, age=31, team_id=cur_team,
          parent_team_id=0, level="1", pos=8, role=0)
        r(conn, "contracts", player_id=pid, team_id=cur_team,
          contract_team_id=contract_team, is_major=1, season_year=YEAR,
          years=3, current_year=1, salary_0=9_000_000, salary_1=9_000_000,
          salary_2=9_000_000)
        r(conn, "player_surplus", player_id=pid, eval_date=conftest.EVAL_DATE,
          name=name, bucket="CF", age=31, ovr=55, surplus=6_000_000,
          surplus_yr1=2_000_000, level="1", team_id=cur_team, parent_team_id=0)
    conn.commit()
    return conn


def test_contract_queries_attribute_by_current_org_not_contract_team_id(monkeypatch):
    """A traded-in player appears for his current org on every contract query,
    and a traded-away player who keeps the old contract_team_id does not."""
    conn = _traded_players_conn()
    monkeypatch.setattr(team_queries, "get_db", lambda: conn)
    monkeypatch.setattr(team_queries, "_get_state",
                        lambda: {"year": YEAR, "stats_year": YEAR, "game_date": "2033-04-02"})
    try:
        contracts, total = team_queries.get_contracts(TEAM_ID)
        pids = {c["pid"] for c in contracts}
        assert TRADED_IN_ID in pids
        assert TRADED_AWAY_ID not in pids

        payroll = team_queries.get_payroll_summary(TEAM_ID)
        assert TRADED_IN_ID in {p["pid"] for p in payroll["players"]}
        assert TRADED_AWAY_ID not in {p["pid"] for p in payroll["players"]}
        base = 5_000_000 + 4_000_000  # seeded hitter + pitcher, year 0
        assert payroll["totals"][0] == base + 9_000_000

        assert TRADED_IN_ID in {f["pid"] for f in team_queries.get_upcoming_fa(TEAM_ID)}
        assert TRADED_AWAY_ID not in {f["pid"] for f in team_queries.get_upcoming_fa(TEAM_ID)}

        retention = {x["pid"] for x in team_queries.get_org_overview(TEAM_ID)["retention"]}
        assert TRADED_IN_ID in retention
        assert TRADED_AWAY_ID not in retention
    finally:
        conn.close()
