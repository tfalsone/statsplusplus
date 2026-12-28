"""scripts/depth_chart_pa_accuracy.py (issue #28, slice 1: harness, no behavior change).

Unit tests on the scoring helpers plus a small fixture league database driven through ``run_league``.
"""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

import pytest

import depth_chart_pa_accuracy as h


def entry(pid, pa):
    return {"player_id": pid, "pa": pa}


# --------------------------------------------------------------------------
# scoring helpers
# --------------------------------------------------------------------------

def test_primary_position_prefers_most_played_fielding_spot():
    assert h.primary_position({4: 90, 6: 40}, 130) == "2B"


def test_primary_position_is_dh_when_non_fielding_games_lead():
    assert h.primary_position({3: 20}, 150) == "DH"


def test_primary_position_none_without_games():
    assert h.primary_position({}, 0) is None


def test_score_counts_within_100_and_slot_matches():
    result = {"SS": [entry(1, 600), entry(2, 50)], "2B": [entry(3, 600)], "DH": [entry(1, 0), entry(4, 300)]}
    actual = {1: 640, 2: 200, 3: 350, 4: 310}
    primary = {1: "SS", 2: "SS", 3: "2B", 4: "DH"}
    s = h.score_team_season(result, actual, primary)
    # player 1 (600 vs 640) and 4 (300 vs 310) are within 100; 2 (50 vs 200) and 3 (600 vs 350) are not
    assert (s["hitters"], s["within"]) == (4, 2)
    # starters: SS=1, 2B=3, DH=4 (the 0-PA first DH entry does not start); all match their primary slot
    assert (s["starters"], s["slot_hits"]) == (3, 3)


def test_multi_slot_starter_matches_only_his_primary_slot():
    result = {"2B": [entry(1, 300)], "SS": [entry(1, 300)]}
    s = h.score_team_season(result, {1: 600}, {1: "SS"})
    assert (s["starters"], s["slot_hits"]) == (2, 1)


def test_hitters_below_min_pa_on_both_sides_are_ignored():
    s = h.score_team_season({"C": [entry(1, 10)]}, {1: 20, 2: 10}, {})
    assert s["hitters"] == 0


def test_excluded_hitters_leave_the_pa_metric():
    s = h.score_team_season({"SS": [entry(1, 600)]}, {1: 200}, {1: "SS"}, frozenset({1}))
    assert s["hitters"] == 0 and s["starters"] == 1


# --------------------------------------------------------------------------
# fixture league
# --------------------------------------------------------------------------

POS = {"C": 2, "1B": 3, "2B": 4, "3B": 5, "SS": 6, "LF": 7, "CF": 8, "RF": 9}
SNAP21 = "2021-03-01"


def _build_league(tmp_path, splits=False, epoch="current", epoch_col=True):
    """Team 1, season 2021 (first game 2021-04-01, so the fallback window ends 2021-04-15):
    * 1-7: regulars on the season snapshot (pid 1 also has a later 2021 row that must not replace it);
    * 8: a regular whose 2021 row has a NULL model epoch (epoch 0, another epoch than the current one);
    * 9: only a 2021-07-01 snapshot, past the window (dropped);
    * 10: no 2021 snapshot (dropped);
    * 11: traded to team 2 as well;
    * 12: only a 2021-04-10 snapshot, inside the window (late);
    * 13: on the season snapshot with a NULL composite (null composite);
    * 14: a pinch hitter: 100 batting games but 20 starts, all 20 at 1B (slot by starts is 1B, by games DH).
    2021 is clean, 2022 leaky, 2023 has 3 of 10 games played. ``epoch`` sets every row's epoch ("current" by
    default; an int puts every row on that epoch); ``epoch_col=False`` builds ratings_history without the
    model_epoch column (an install from before the stamp)."""
    lg = tmp_path / "lg"
    lg.mkdir()
    cur = h._svc.model_epoch()
    conn = sqlite3.connect(lg / "league.db")
    split_cols = "".join(f", {c} INTEGER" for c in h.SPLIT_COLS) if splits else ""
    conn.executescript(f"""
        CREATE TABLE games (date TEXT, game_type INTEGER, played INTEGER);
        CREATE TABLE players (player_id INTEGER, role INTEGER);
        CREATE TABLE ratings_history (player_id INTEGER, snapshot_date TEXT, composite_score INTEGER,
            model_epoch INTEGER, cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER,
            c INTEGER, ss INTEGER, second_b INTEGER, third_b INTEGER, first_b INTEGER,
            lf INTEGER, cf INTEGER, rf INTEGER{split_cols});
        CREATE TABLE mlb_batting_stats (player_id INTEGER, year INTEGER, team_id INTEGER, split_id INTEGER,
            pa INTEGER, g INTEGER, gs INTEGER);
        CREATE TABLE mlb_fielding_stats (player_id INTEGER, year INTEGER, team_id INTEGER, position INTEGER,
            g INTEGER, gs INTEGER);
    """)
    for year, n_played, n_sched in ((2020, 10, 10), (2021, 10, 10), (2022, 10, 10), (2023, 3, 10)):
        for i in range(n_sched):
            conn.execute("INSERT INTO games VALUES (?, 0, ?)", (f"{year}-04-{i + 1:02d}", int(i < n_played)))
    regulars = list(POS.items())
    snaps = {2021: SNAP21, 2022: "2022-06-01", 2023: "2023-03-01"}

    def add_row(pid, date, comp, ep, ratings):
        cols = ["player_id", "snapshot_date", "composite_score", *(["model_epoch"] if epoch_col else []), *ratings]
        vals = [pid, date, comp, *([ep] if epoch_col else []), *ratings.values()]
        conn.execute(f"INSERT INTO ratings_history ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     vals)

    if not epoch_col:
        conn.execute("ALTER TABLE ratings_history DROP COLUMN model_epoch")
    for pid in range(1, 15):
        conn.execute("INSERT INTO players VALUES (?, 0)", (pid,))
        pos = "1B" if pid == 14 else regulars[(pid - 1) % 8][0]
        ratings = {k: 40 for k in h.RATING_COLS}
        ratings.update(cntct=50, gap=50, pow=50, eye=50)
        if splits:
            ratings.update({c: (70 if c.endswith("_l") else 40) for c in h.SPLIT_COLS})
        for year, snap in snaps.items():
            ep = cur if epoch == "current" else epoch
            if pid == 8 and year == 2021 and epoch == "current":
                ep = None                                 # NULL = epoch 0
            if pid == 10 and year == 2021:
                continue                                  # no 2021 snapshot at all
            date = {9: "2021-07-01", 12: "2021-04-10"}.get(pid, snap) if year == 2021 else snap
            comp = None if (pid == 13 and year == 2021) else 50 + pid
            add_row(pid, date, comp, ep, ratings)
            if pid == 1 and year == 2021:                 # a later 2021 row must not replace the season snapshot
                add_row(pid, "2021-08-01", 20, ep, ratings)
        for year in (2020, 2021, 2022, 2023):
            pa = 600 if pid <= 8 else 150
            g = 100 if pid == 14 else pa // 4
            gs = 20 if pid == 14 else g
            fg = 20 if pid == 14 else g
            conn.execute("INSERT INTO mlb_batting_stats VALUES (?, ?, 1, 1, ?, ?, ?)", (pid, year, pa, g, gs))
            conn.execute("INSERT INTO mlb_fielding_stats VALUES (?, ?, 1, ?, ?, ?)", (pid, year, POS[pos], fg, fg))
        if pid == 11:
            conn.execute("INSERT INTO mlb_batting_stats VALUES (11, 2021, 2, 1, 300, 70, 70)")
    conn.commit()
    conn.close()
    return lg


@pytest.fixture
def stub_model(monkeypatch):
    monkeypatch.setattr(h, "load_evaluation_context", lambda d: SimpleNamespace(ratings_scale="1-100"))
    monkeypatch.setattr(h._svc, "chain_war_of_score", lambda ctx, score, bucket: (score - 45) / 5)


def test_run_league_skips_leaky_and_unfinished_seasons(tmp_path, stub_model):
    rep = h.run_league(_build_league(tmp_path))
    by_year = {s["year"]: s for s in rep["seasons"]}
    assert by_year[2022]["skipped"] == "leaky snapshot"
    # 3 of 10 scheduled games played: unfinished (counting unplayed games would score it)
    assert by_year[2023]["skipped"] == "season not finished"
    assert "skipped" not in by_year[2021] and by_year[2021]["team_seasons"] >= 1


def test_include_leaky_scores_the_leaky_season(tmp_path, stub_model):
    rep = h.run_league(_build_league(tmp_path), include_leaky=True)
    assert {s["year"]: s.get("leaky") for s in rep["seasons"]}[2022] is True


def test_run_league_reports_dropped_late_and_traded_hitters(tmp_path, stub_model):
    rep = h.run_league(_build_league(tmp_path))
    s21 = next(s for s in rep["seasons"] if s["year"] == 2021)
    # dropped: 9 (snapshot past the window) and 10 (none); late: 12; null composite: 13; epoch: 8.
    # The traded hitter counts once per team he batted for (team 1 and team 2).
    assert (s21["dropped"], s21["late_snapshot"], s21["null_composite"], s21["epoch_excluded"], s21["traded"]) \
        == (2, 1, 1, 1, 2)
    assert s21["team_seasons"] == 2


def test_snapshot_choice_and_fallback(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    conn = h.open_read_only(lg)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=False,
                                 first_game="2021-04-01")
    entries = {e["player_id"]: e for v in built["by_pos"].values() for e in v}
    assert 10 not in entries                           # no snapshot in 2021: dropped, not predicted
    assert entries[12]["war_proj"] == pytest.approx((62 - 45) / 5)  # his own later snapshot, inside the window
    assert entries[1]["war_proj"] == pytest.approx((51 - 45) / 5)   # the season snapshot, not the 2021-08 row
    assert built["traded"] == frozenset({11})


def test_split_fields_are_built_when_available(tmp_path, stub_model):
    lg = _build_league(tmp_path, splits=True)
    conn = h.open_read_only(lg)
    assert h.has_split_columns(conn)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=True,
                                 first_game="2021-04-01")
    e = built["by_pos"]["SS"][0]
    assert e["ops_vs_l"] > e["ops_vs_r"] and e["split_ops_plus"] and e["ovr_ops_plus"]
    assert "built from ratings_history split ratings" in h.format_report(h.run_league(lg))


def test_report_states_missing_splits_and_limits(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    assert not h.has_split_columns(h.open_read_only(lg))
    text = h.format_report(h.run_league(lg))
    assert "splits: not available point-in-time" in text
    assert "limit: strength" in text and "limit: roster" in text and "limit: traded" in text


def test_connection_is_read_only(tmp_path):
    conn = h.open_read_only(_build_league(tmp_path))
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO players VALUES (99, 0)")


def test_run_league_does_not_write_the_database(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    before = (lg / "league.db").read_bytes()
    h.run_league(lg, include_leaky=True)
    assert (lg / "league.db").read_bytes() == before


def test_uncalibrated_league_records_every_season_as_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "load_evaluation_context", lambda d: SimpleNamespace(ratings_scale="1-100"))
    monkeypatch.setattr(h._svc, "chain_war_of_score", lambda ctx, score, bucket: None)
    lg = _build_league(tmp_path)
    rep = h.run_league(lg)
    assert {s["year"]: s["skipped"] for s in rep["seasons"]} == {
        2021: "no run-space calibration", 2022: "no run-space calibration", 2023: "no run-space calibration"}
    assert h.main(["--league-dir", str(lg)]) == 1      # nothing scored
    assert "n/a" in h.format_report(rep)


def test_baseline_delta_and_mismatch(tmp_path, stub_model, capsys):
    lg = _build_league(tmp_path)
    out = tmp_path / "base.json"
    assert h.main(["--league-dir", str(lg), "--out", str(out)]) == 0
    assert h.main(["--league-dir", str(lg), "--baseline", str(out)]) == 0
    text = capsys.readouterr().out
    assert "+0.0 / +0.0 pt" in text and "team-seasons changed vs baseline: 0 of" in text
    # a baseline from a different run mode is refused
    assert h.main(["--league-dir", str(lg), "--include-leaky", "--baseline", str(out)]) == 2
    other = json.loads(out.read_text())
    other["league"] = "other"
    out.write_text(json.dumps(other))
    assert h.main(["--league-dir", str(lg), "--baseline", str(out)]) == 2


# --------------------------------------------------------------------------
# review fix round 2: model epochs, baseline modes, fallback window, null composites, starts, bad baseline
# --------------------------------------------------------------------------

def test_other_epoch_rows_are_excluded_and_reported(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    rep = h.run_league(lg)
    s21 = next(s for s in rep["seasons"] if s["year"] == 2021)
    cur = str(h._svc.model_epoch())
    assert s21["epoch_excluded"] == 1 and set(s21["epochs"]) == {cur}
    conn = h.open_read_only(lg)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=False,
                                 first_game="2021-04-01")
    assert 8 not in {e["player_id"] for v in built["by_pos"].values() for e in v}
    assert f"rows used by model epoch: epoch {cur}:" in h.format_report(rep)
    mixed = h.run_league(lg, allow_mixed_epochs=True)
    m21 = next(s for s in mixed["seasons"] if s["year"] == 2021)
    assert m21["epoch_excluded"] == 0 and m21["epochs"]["0"] == 1


def test_all_rows_from_another_epoch_scores_nothing(tmp_path, stub_model, capsys):
    lg = _build_league(tmp_path, epoch=h._svc.model_epoch() - 1)
    assert h.main(["--league-dir", str(lg)]) == 1
    out = capsys.readouterr().out
    assert "nothing scored:" in out and "another model epoch" in out
    assert h.main(["--league-dir", str(lg), "--allow-mixed-epochs"]) == 0


def test_baseline_mismatch_on_splits_and_epochs(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    out = tmp_path / "base.json"
    assert h.main(["--league-dir", str(lg), "--out", str(out)]) == 0
    base = json.loads(out.read_text())
    for key, value in (("splits", True), ("epochs", [0, 1]), ("allow_mixed_epochs", True)):
        out.write_text(json.dumps(dict(base, **{key: value})))
        assert h.main(["--league-dir", str(lg), "--baseline", str(out)]) == 2, key
    assert h.main(["--league-dir", str(lg), "--allow-mixed-epochs", "--baseline", str(tmp_path / "base.json")]) == 2


def test_fallback_window_and_late_dates(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    conn = h.open_read_only(lg)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=False,
                                 first_game="2021-04-01")
    entries = {e["player_id"] for v in built["by_pos"].values() for e in v}
    assert 9 not in entries and 12 in entries            # 2021-07-01 is past the window, 2021-04-10 is not
    assert built["late_dates"] == ["2021-04-10"]
    rep = h.run_league(lg)
    s21 = next(s for s in rep["seasons"] if s["year"] == 2021)
    assert (s21["late_min"], s21["late_max"]) == ("2021-04-10", "2021-04-10")
    assert "late snapshots 2021-04-10 to 2021-04-10" in h.format_report(rep)


def test_null_composite_counted_apart_and_slot_by_starts(tmp_path, stub_model):
    lg = _build_league(tmp_path)
    conn = h.open_read_only(lg)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=False,
                                 first_game="2021-04-01")
    assert built["null_composite"] == 1 and built["dropped"] == 2
    assert built["primary"][14] == "1B"                  # 20 starts, all at 1B; his pinch-hit games are not DH


def test_report_labels_mode_and_tripwire(tmp_path, stub_model):
    text = h.format_report(h.run_league(_build_league(tmp_path)))
    assert "mode: WAR-only (no split ratings available)" in text
    assert "regression tripwire, not production-equivalent evidence" in text
    assert "limit: calibration" in text


def test_malformed_baseline_exits_2(tmp_path, stub_model, capsys):
    lg = _build_league(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert h.main(["--league-dir", str(lg), "--baseline", str(bad)]) == 2
    assert "cannot read baseline" in capsys.readouterr().err
    bad.write_text("[1, 2]")
    assert h.main(["--league-dir", str(lg), "--baseline", str(bad)]) == 2


# --------------------------------------------------------------------------
# #147 delta-review follow-ups (N1, N3, N4)
# --------------------------------------------------------------------------

def test_unrated_hitters_are_left_out_of_the_pa_metric(tmp_path, stub_model, monkeypatch):
    # N1: a hitter the harness could not rate (epoch-excluded 8, dropped 9 and 10, null composite 13) is predicted
    # 0 PA by construction; counting him would bias within_100 down by the exclusion itself.
    lg = _build_league(tmp_path)
    conn = h.open_read_only(lg)
    built = h.team_season_inputs(conn, SimpleNamespace(ratings_scale="1-100"), 1, 2021, SNAP21, splits=False,
                                 first_game="2021-04-01")
    assert built["unscored"] == frozenset({8, 9, 10, 13})
    seen = {}
    real = h.score_team_season

    def spy(res, actual, primary, exclude=frozenset()):
        seen[frozenset(actual)] = exclude
        return real(res, actual, primary, exclude)

    monkeypatch.setattr(h, "score_team_season", spy)
    h.run_league(lg)
    team1 = next(ex for ids, ex in seen.items() if 1 in ids)
    assert {8, 9, 10, 13, 11} <= team1               # unrated plus the traded hitter


def test_report_prints_code_and_stored_evaluation_epochs(tmp_path, stub_model):
    # N3: the fixture has no player_evaluation table, so the stored evaluation epoch reads 0
    text = h.format_report(h.run_league(_build_league(tmp_path)))
    assert f"code model epoch {h._svc.model_epoch()} (used for the exclusion)" in text
    assert "stored evaluation epoch 0" in text


def test_ratings_history_without_model_epoch_column(tmp_path, stub_model):
    # N4: rows without the column read as epoch 0
    lg = _build_league(tmp_path, epoch_col=False)
    rep = h.run_league(lg)
    s21 = next(s for s in rep["seasons"] if s["year"] == 2021)
    assert s21["team_seasons"] == 0 and s21["epoch_excluded"] > 0
    mixed = next(s for s in h.run_league(lg, allow_mixed_epochs=True)["seasons"] if s["year"] == 2021)
    assert mixed["team_seasons"] == 2 and set(mixed["epochs"]) == {"0"}


def test_table_info_is_read_once_per_league(tmp_path, stub_model, monkeypatch):
    # N4: the PRAGMA is hoisted out of the per-team-season loop
    lg = _build_league(tmp_path)
    statements: list[str] = []
    real_open = h.open_read_only

    def traced(d):
        conn = real_open(d)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(h, "open_read_only", traced)
    h.run_league(lg, include_leaky=True)
    assert sum("table_info(ratings_history)" in st for st in statements) <= 2
