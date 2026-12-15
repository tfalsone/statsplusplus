"""Regression intent carried over from main's fixes (408bf2e, 12a8d76), on the inputs loader."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "web"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import queries
from conftest import _ratings, _r

UNTRACKED_HITTER = 9301


def test_player_card_works_for_an_untracked_hitter(db_conn):
    """A hitter with ratings but no stored evaluation gets a derived bucket (no NameError, no '?')."""
    _r(db_conn, "players", player_id=UNTRACKED_HITTER, name="Una Tracked", age=19,
       team_id=0, parent_team_id=0, level="0", pos=6, role=0)
    r = _ratings(UNTRACKED_HITTER)
    db_conn.execute("INSERT INTO ratings ({}) VALUES ({})".format(", ".join(r), ", ".join("?" * len(r))),
                    list(r.values()))
    try:
        card = queries.get_player_card(UNTRACKED_HITTER)
        assert card is not None
        assert card["bucket"] not in ("?", None, "")
    finally:
        db_conn.execute("DELETE FROM ratings WHERE player_id=?", (UNTRACKED_HITTER,))
        db_conn.execute("DELETE FROM players WHERE player_id=?", (UNTRACKED_HITTER,))


def test_player_page_shows_the_stored_value_path_for_a_minor_league_veteran(db_conn):
    """Regression intent of main's fallback fix: a minor leaguer without a prospect row shows a real
    surplus and per-year breakdown. R4 reads both from the stored evaluation (player_value_path)."""
    import player_queries
    pid = 9302
    db_conn.executescript("""
        CREATE TABLE IF NOT EXISTS player_evaluation (
            player_id INTEGER, eval_date TEXT, name TEXT, bucket TEXT, age INTEGER, level TEXT, team_id INTEGER,
            parent_team_id INTEGER, composite INTEGER, ceiling INTEGER, fv INTEGER, fv_str TEXT, fv_continuous REAL,
            risk TEXT, tool_war REAL, stat_war REAL, stat_confidence REAL, peak_war REAL, surplus INTEGER,
            surplus_yr1 INTEGER, years_control INTEGER, ctrl_type TEXT, fv_if_works REAL, bust_pct REAL, star_pct REAL,
            PRIMARY KEY (player_id, eval_date));
        CREATE TABLE IF NOT EXISTS player_value_path (
            player_id INTEGER, eval_date TEXT, year_index INTEGER, season INTEGER, age REAL, war REAL, salary REAL,
            value REAL, surplus REAL, war_rate REAL, PRIMARY KEY (player_id, eval_date, year_index));
    """)
    _r(db_conn, "players", player_id=pid, name="Minor Vet", age=31, team_id=1, parent_team_id=1, level="3", pos=6, role=0)
    r = _ratings(pid)
    db_conn.execute("INSERT INTO ratings ({}) VALUES ({})".format(", ".join(r), ", ".join("?" * len(r))), list(r.values()))
    _r(db_conn, "player_evaluation", player_id=pid, eval_date="2033-04-01", name="Minor Vet", bucket="SS", age=31,
       level="AA", composite=50, ceiling=52, stat_confidence=0.1, peak_war=1.2, surplus=3_000_000,
       surplus_yr1=1_000_000, years_control=3, ctrl_type="pre-arb")
    for i, (war, sal, val, sp) in enumerate([(1.0, 800_000, 8_000_000, 1_000_000), (1.2, 800_000, 8_400_000, 1_000_000),
                                              (1.1, 900_000, 7_900_000, 1_000_000)]):
        _r(db_conn, "player_value_path", player_id=pid, eval_date="2033-04-01", year_index=i, season=2034 + i,
           age=31.0 + i, war=war, salary=sal, value=val, surplus=sp)
    try:
        d = player_queries.get_player(pid)
        det = d["surplus_detail"]
        assert det is not None and [r["year"] for r in det["rows"]] == [2034, 2035, 2036]
        assert det["total"]["base"] == 3_000_000 == sum(r["surplus"] for r in det["rows"])
        assert d["valuation"]["surplus"] == 3_000_000
    finally:
        for t in ("player_value_path", "player_evaluation", "ratings", "players"):
            db_conn.execute(f"DELETE FROM {t} WHERE player_id=?", (pid,))
        db_conn.execute("DROP TABLE player_value_path"); db_conn.execute("DROP TABLE player_evaluation")


def test_player_page_says_why_an_unevaluated_player_has_no_valuation(db_conn, tmp_path, monkeypatch):
    """A foreign-league player and one outside the league's organizations get no valuation and the reason, also when
    the model could value them: the page's evaluation context is pinned to a working league (a tmp copy of the fixture
    league), so the test does not depend on which league the machine has or on evaluation setup failing."""
    import shutil
    import player_queries
    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation.service import build_env
    slug = "_unevaluated_page_fixture"
    league = tmp_path / "lg"
    try:
        shutil.copytree(build_fixture(slug, True), league)
    finally:
        remove_fixture(slug)
    ctx = load_evaluation_context(league)
    monkeypatch.setattr(player_queries, "get_eval_ctx", lambda: ctx)
    monkeypatch.setattr(player_queries, "get_eval_env", lambda conn=None: build_env(conn or db_conn, ctx))
    for pid, level, why in ((9401, "7", "foreign league"), (9402, "3", "outside the league's organizations")):
        _r(db_conn, "players", player_id=pid, name=f"Unevaluated {pid}", age=25, team_id=9999, parent_team_id=9999,
           level=level, pos=6, role=0)
        r = _ratings(pid)
        db_conn.execute("INSERT INTO ratings ({}) VALUES ({})".format(", ".join(r), ", ".join("?" * len(r))), list(r.values()))
        try:
            d = player_queries.get_player(pid)
            assert not d["valuation"] and d["not_evaluated"] == why
        finally:
            db_conn.execute("DELETE FROM ratings WHERE player_id=?", (pid,))
            db_conn.execute("DELETE FROM players WHERE player_id=?", (pid,))
