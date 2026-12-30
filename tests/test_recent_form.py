"""tests/test_recent_form.py: the data behind the player page's Recent form panel (#145 slice 5).

The data layer runs on a temp league directory; the route on the real app against an on-disk fixture league in the
pytest data dir. Expected numbers are worked out by hand from the rows the test writes.
"""

from __future__ import annotations

import json
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import recent_form as rf
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
K_, BB, GO, AO, S, D, T, HR, HBP = 1, 2, 4, 5, 6, 7, 8, 9, 10
HITTER, PITCHER, PROSPECT, SLUG = 100, 101, 103, "_rf_route"


def day(i, per_day=2):
    """A real 2034 regular-season date for the i-th row: per_day rows a day from April 1 (400 rows end in October)."""
    return (date(2034, 4, 1) + timedelta(days=i // per_day)).isoformat()


def api_row(pa_id, date, result, ev=0.0, la=0, batter=HITTER, pitcher=PITCHER, game=None, sac=0, game_type=0):
    return {"id": pa_id, "player_id": batter, "pitcher_id": pitcher, "team_id": 1, "game_id": game or pa_id,
            "date": date, "time": 1905, "game_type": game_type, "inning": 1, "outs": 0, "result": result, "sac": sac,
            "hit_loc": 0, "hit_xy": 255, "exit_velo": ev, "launch_angle": la, "sprint_speed": 28 if ev else 0}


def player_rows(n, start_id=1, batter=HITTER, pitcher=PITCHER):
    """n PAs on consecutive days: a repeating strikeout, walk, single, ground out, home run, fly out pattern."""
    pattern = [(K_, 0.0, 0), (BB, 0.0, 0), (S, 92.0, 12), (GO, 70.0, -10), (HR, 104.0, 28), (AO, 85.0, 30)]
    return [api_row(start_id + i, day(i), *pattern[i % 6], batter=batter, pitcher=pitcher)
            for i in range(n)]


def background(n, seed, signal=True, first_id=10_000):
    """The rest of the league: n batted balls from other players, results following exit velocity and angle."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        if signal:
            p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
            p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
            u = rng.random()
            res = HR if u < p_hr else S if u < p_hr + p_hit else GO
        else:
            res = rng.choice([GO, GO, GO, S, HR])
        out.append(api_row(first_id + i, f"2034-{4 + i * 100 // n // 30:02d}-{1 + (i * 100 // n) % 28:02d}", res, ev, la,
                           batter=500 + i % 40, pitcher=600 + i % 30, game=first_id + i))
    return out


def make_league(tmp_path, *, weights=True):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    conn = get_connection(d)
    for pid, role in ((HITTER, 0), (PITCHER, 11), (PROSPECT, 0)):
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 8 if role == 0 else 1, role))
    conn.commit()
    conn.close()
    if weights:
        (d / "config" / "tool_weights.json").write_text(json.dumps(
            {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    return d


def seed(league_dir, rows):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def _fresh_cache():
    reader.clear_contact_cache()
    yield
    reader.clear_contact_cache()


def run(league_dir, pid=HITTER, **kw):
    conn = get_connection(league_dir)
    try:
        return rf.recent_form(conn, league_dir, pid, **kw)
    finally:
        conn.close()


def hand_woba(codes, sacs=()):
    n = len(codes)
    num = sum({BB: W["ubb"], S: W["b1"], D: W["b2"], T: W["b3"], HR: W["hr"], HBP: W["hbp"]}.get(c, 0.0) for c in codes)
    return num / n


# --- hidden states


def test_a_player_with_no_plate_appearances_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, background(300, 1))
    assert run(d, PROSPECT) == {"available": False}


def test_a_league_that_never_ingested_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    assert run(d, HITTER) == {"available": False}


def test_an_unknown_player_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(40))
    assert run(d, 424242) == {"available": False}


def test_a_player_with_only_spring_training_in_the_season_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, [api_row(i + 1, "2034-03-01", S, 90.0, 10, game_type=2) for i in range(30)])
    assert run(d, HITTER) == {"available": False}


def test_the_page_gate_is_an_indexed_lookup(tmp_path):
    d = make_league(tmp_path)
    conn = get_connection(d)
    assert reader.has_plate_appearances(conn, HITTER, "batter") is False             # the table exists but is empty
    conn.close()
    seed(d, player_rows(3))
    conn = get_connection(d)
    assert reader.has_plate_appearances(conn, HITTER, "batter") is True
    assert reader.has_plate_appearances(conn, HITTER, "pitcher") is False
    assert reader.has_plate_appearances(conn, PITCHER, "pitcher") is True
    with pytest.raises(ValueError):
        reader.has_plate_appearances(conn, HITTER, "umpire")
    conn.close()


# --- a hitter with a full window


def test_a_hitter_gets_the_last_100_pa_against_his_season_and_the_league(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 2))
    out = run(d, window=100)
    codes = [r["result"] for r in mine]
    assert out["available"] is True and out["role"] == "batter" and out["unit"] == "PA" and out["n"] == 130
    assert out["window"] == 100 and out["stat"] == "woba" and out["enough"] is True
    assert out["current"] == pytest.approx(hand_woba(codes[-100:]))
    assert out["season_value"] == pytest.approx(hand_woba(codes))
    bg = [r["result"] for r in background(6000, 2)]
    assert out["league"] == pytest.approx(hand_woba(codes + bg))
    assert out["higher_is_better"] is True and out["format"] == "rate"
    assert [w["n"] for w in out["windows"]] == [25, 50, 100, 200] and out["season"] == 2034
    assert len(out["points"]) == days_of(130, 100) == 16 and out["points"][-1]["v"] == pytest.approx(out["current"], abs=1e-4)
    assert out["points"][0]["pa"] == 100 and out["points"][-1]["pa"] == 130


def test_every_stat_the_league_can_show_is_listed_by_its_name_group_and_plain_description(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 3))
    out = run(d)
    assert [(s["key"], s["label"], s["group"]) for s in out["stats"]] == [
        ("woba", "wOBA", "Results"), ("xwoba", "xwOBA", "Expected"), ("k_pct", "K%", "Discipline"),
        ("bb_pct", "BB%", "Discipline"), ("ops", "OPS", "Results")]
    by = {s["key"]: s for s in out["stats"]}
    assert by["woba"]["desc"] == "How much each trip to the plate was worth. Higher is better."
    assert by["k_pct"]["desc"] == "Share of plate appearances that end in a strikeout. Lower is better."
    assert all(s["desc"] and s["tip"].startswith(s["desc"]) for s in out["stats"])
    assert "intentional" in by["bb_pct"]["tip"].lower()                  # the walk caveat stays in the tooltip
    assert not {s["label"] for s in out["stats"]} & {"Results", "Contact quality"}
    assert "standard name" not in json.dumps(out["stats"])


def test_a_pitchers_descriptions_read_the_other_way_and_say_batters_faced(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 3))
    by = {s["key"]: s for s in run(d, PITCHER)["stats"]}
    assert by["k_pct"]["desc"] == "Share of batters faced that strike out. Higher is better."
    assert by["woba"]["desc"] == "How much each batter he faced added for the batting team. Lower is better."
    assert by["woba"]["label"] == "wOBA against" and by["xwoba"]["label"] == "xwOBA against"


def test_the_cards_give_every_stats_value_and_a_small_trend_for_the_chosen_window(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(400)
    seed(d, mine + background(6000, 3))
    out = run(d, window=50)
    codes = [r["result"] for r in mine]
    cards = {c["key"]: c for c in out["cards"]}
    assert list(cards) == [s["key"] for s in out["stats"]]                # same stats, same order
    assert cards["woba"]["value"] == pytest.approx(hand_woba(codes[-50:]))
    assert cards["k_pct"]["value"] == pytest.approx(100 * codes[-50:].count(K_) / 50)
    assert cards["k_pct"]["format"] == "pct" and cards["woba"]["format"] == "rate"
    for c in cards.values():
        assert 2 <= len(c["points"]) <= rf.MAX_CARD_POINTS == 60
        assert c["points"][-1] == pytest.approx(c["value"], abs=1e-3)       # the sparkline ends on the card's value
    assert out["cards"][0]["points"] != out["cards"][1]["points"]
    assert len(json.dumps(out["cards"])) < 4_000 and len(json.dumps(out)) < 12_000   # small enough to ride along every request


def test_the_payload_carries_the_league_reference_and_the_band_the_verdict_used(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(220)
    seed(d, mine + background(6000, 3))
    codes = [r["result"] for r in mine]
    out = run(d, window=50)
    assert out["league"] is not None and out["band"] == pytest.approx(rf.band("woba", 50))
    ahead = out["current"] - out["league"]                                  # what the sentence and the colours compare with: the league
    tier = 2 if ahead >= 2 * out["band"] else 1 if ahead >= out["band"] else -2 if ahead <= -2 * out["band"] else -1 if ahead <= -out["band"] else 0
    assert out["standing"] == rf.STANDING_KEYS[tier + 2] and out["standing_text"] == rf.STANDING_TEXT[True][tier + 2]
    assert "earlier" not in out and "form" not in out and "form_text" not in out and "form_note" not in out    # his own season is no reference
    k = run(d, window=100, stat="k_pct")                                    # a percent stat: points, as the verdict reads it
    assert k["band"] == pytest.approx(rf.band("k_pct", 100)) and k["season_value"] == pytest.approx(100 * codes.count(K_) / 220)


def test_no_band_is_given_where_there_is_no_verdict(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(220) + background(6000, 3))
    out = run(d, window=25)                                                  # under 50: a plain line and no colour
    assert out["standing"] is None and out["band"] is None and out["standing_text"] == "Too few to compare with the league"
    assert out["league"] is not None                                         # the league line itself is still drawn


def test_every_card_equals_the_same_stat_asked_for_on_its_own(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(400) + background(6000, 3))
    for pid in (HITTER, PITCHER):
        for w in (25, 100):
            out = run(d, pid, window=w)
            for card in out["cards"]:
                alone = run(d, pid, window=w, stat=card["key"])
                assert card["value"] == alone["current"], (pid, w, card["key"])            # exactly the chart's number
                main = [p["v"] for p in alone["points"]]
                assert card["points"][0] == main[0] and card["points"][-1] == main[-1]       # same ends
                assert set(card["points"]) <= set(main)                                      # every card point is a chart point
    assert {c["key"] for c in run(d, PITCHER, window=50)["cards"]} == {"woba", "xwoba", "k_minus_bb", "k_pct", "bb_pct"}    # no OPS, and no FIP without the league's pitching lines


def test_the_xwoba_card_is_the_hand_computed_value_of_his_last_window(tmp_path):
    from statsplusplus import contact_quality as cq
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 9))
    league_rows = [dict(result=r["result"], exit_velo=r["exit_velo"], launch_angle=r["launch_angle"], sac=r["sac"],
                        date=r["date"]) for r in mine + background(6000, 9)]
    model = cq.fit(league_rows, W)
    key = {BB: "ubb", S: "b1", D: "b2", T: "b3", HR: "hr", HBP: "hbp"}
    last = [r for r in mine][-50:]
    want = sum(model.predict(r["exit_velo"], r["launch_angle"]) if cq.is_batted(r) else W.get(key.get(r["result"]), 0.0)
               for r in last) / 50
    card = {c["key"]: c for c in run(d, window=50)["cards"]}["xwoba"]
    assert card["value"] == pytest.approx(want, abs=1e-9)
    assert card["value"] != pytest.approx({c["key"]: c for c in run(d, window=50)["cards"]}["woba"]["value"], abs=1e-6)


def test_a_card_has_no_trend_when_the_window_is_the_whole_series(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(100)
    seed(d, mine + background(6000, 3))
    out = run(d, window=100)                                                 # n == window: one point, not a line
    assert len(out["points"]) == 1
    cards = {c["key"]: c for c in out["cards"]}
    assert cards["woba"]["value"] == pytest.approx(hand_woba([r["result"] for r in mine]))
    assert all(c["points"] == [] for c in cards.values())


def test_a_card_has_no_trend_when_a_stat_cannot_be_computed_somewhere_in_it(tmp_path):
    d = make_league(tmp_path)
    walks = rows_of([BB] * 30)                                               # no at-bats: slugging, so OPS, is undefined
    seed(d, walks + background(6000, 3))
    cards = {c["key"]: c for c in run(d, window=25)["cards"]}
    assert cards["ops"]["points"] == [] and cards["ops"]["value"] is None
    assert len(cards["woba"]["points"]) >= 2                                 # the others keep theirs


def test_a_card_for_a_short_series_shows_the_season_and_no_trend(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(60)
    seed(d, mine + background(6000, 3))
    out = run(d, window=100)
    card = {c["key"]: c for c in out["cards"]}["woba"]
    assert card["points"] == [] and card["value"] == pytest.approx(hand_woba([r["result"] for r in mine]))


def test_the_cards_follow_the_gate_and_the_side(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 8, signal=False))
    assert [c["key"] for c in run(d)["cards"]] == ["woba", "k_pct", "bb_pct", "ops"]
    assert [c["key"] for c in run(d, PITCHER)["cards"]] == ["woba", "k_minus_bb", "k_pct", "bb_pct"]


def test_a_rate_in_percent_is_formatted_as_a_percent(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(120)
    seed(d, mine + background(6000, 4))
    out = run(d, window=25, stat="k_pct")
    last = [r["result"] for r in mine][-25:]
    assert out["format"] == "pct" and out["current"] == pytest.approx(100 * last.count(K_) / 25)
    assert out["higher_is_better"] is False


def test_the_window_and_the_stat_can_be_asked_for(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 5))
    out = run(d, window=50, stat="bb_pct")
    assert out["window"] == 50 and out["stat"] == "bb_pct"
    assert out["current"] == pytest.approx(100 * [r["result"] for r in mine][-50:].count(BB) / 50)


def test_a_window_or_stat_that_is_not_offered_is_refused(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 6))
    for kw in ({"window": 30}, {"stat": "avg"}, {"stat": "nonsense"}):
        with pytest.raises(ValueError):
            run(d, **kw)


# --- fewer PAs than the window


def test_a_short_series_shows_the_count_and_no_trend(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(60) + background(6000, 7))
    out = run(d, window=100)
    assert out["available"] is True and out["enough"] is False
    assert out["label"] == "60 PA" and out["n"] == 60
    assert out["current"] is None and out["points"] == []
    assert out["season_value"] is not None and out["league"] is not None       # the season and league still show


# --- contact quality only when the league's gate passed


def test_contact_quality_is_offered_only_when_the_gate_passed(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 8, signal=False))
    out = run(d)
    assert [s["key"] for s in out["stats"]] == ["woba", "k_pct", "bb_pct", "ops"]
    assert "xwoba" not in [c["key"] for c in out["cards"]]
    with pytest.raises(ValueError):
        run(d, stat="xwoba")


def test_contact_quality_counts_each_batted_ball_at_the_modelled_value(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 9))
    got = run(d, stat="xwoba")
    plain = run(d, stat="woba")
    assert got["stat"] == "xwoba" and got["current"] is not None
    assert got["current"] != pytest.approx(plain["current"])             # the modelled values differ from the results
    # the league reference is counted the way the player's own value is: every ball in play at the model's value for
    # it, every other plate appearance at what happened, over the same denominator. Worked out here per row.
    from statsplusplus import contact_quality as cq
    league_rows = [dict(result=r["result"], exit_velo=r["exit_velo"], launch_angle=r["launch_angle"], sac=r["sac"],
                        date=r["date"]) for r in mine + background(6000, 9)]
    model = cq.fit(league_rows, W)
    key = {BB: "ubb", S: "b1", D: "b2", T: "b3", HR: "hr", HBP: "hbp"}
    total = sum(model.predict(r["exit_velo"], r["launch_angle"]) if cq.is_batted(r) else W.get(key.get(r["result"]), 0.0)
                for r in league_rows)
    assert got["league"] == pytest.approx(total / len(league_rows), abs=1e-9)
    assert got["league"] != pytest.approx(plain["league"], abs=1e-6)     # not the league's wOBA by another name
    assert abs(got["league"] - plain["league"]) < 0.01                   # the two stay close on a league the gate passed


def test_the_payload_says_what_the_league_value_is_made_of(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 9))
    x, w = run(d, stat="xwoba"), run(d, stat="woba")
    assert w["league_label"] == "League average, this season so far" == x["league_label"]
    assert "this season" in w["league_basis"] and "every plate appearance" in w["league_basis"].lower()
    assert "modelled" in x["league_basis"] and "same" in x["league_basis"]
    tips = {s["key"]: s["tip"] for s in x["stats"]}
    assert "league figure" in tips["xwoba"].lower()                      # the tooltip says how the league figure is counted


def test_a_league_too_small_to_average_shows_no_league_value(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(500, 9))                       # 630 plate appearances in the whole league
    out = run(d)
    assert out["available"] is True and out["league"] is None and out["league_label"] is None
    assert out["current"] is not None and out["season_value"] is not None


def test_without_a_calibration_there_is_no_results_or_contact_chip(tmp_path):
    d = make_league(tmp_path, weights=False)
    seed(d, player_rows(130) + background(6000, 10))
    out = run(d)
    assert [s["key"] for s in out["stats"]] == ["k_pct", "bb_pct", "ops"] and out["stat"] == "ops"
    with pytest.raises(ValueError):
        run(d, stat="woba")


# --- every window on one player, worked out by hand


def test_every_window_of_a_220_pa_season_has_its_own_hand_computed_value(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(220)
    seed(d, mine + background(6000, 14))
    codes = [r["result"] for r in mine]
    seen = {}
    for w in (25, 50, 100, 200):
        out = run(d, window=w)
        assert out["enough"] is True and out["window"] == w
        assert out["current"] == pytest.approx(hand_woba(codes[-w:])), w
        assert out["points"][-1]["v"] == pytest.approx(out["current"], abs=1e-4) and len(out["points"]) == min(days_of(220, w), rf.MAX_POINTS)
        assert out["season_value"] == pytest.approx(hand_woba(codes))
        seen[w] = out["current"]
    assert len({round(v, 9) for v in seen.values()}) == 4             # four different numbers, one per window
    k = [run(d, window=w, stat="k_pct")["current"] for w in (25, 50, 100, 200)]
    assert k == [pytest.approx(100 * codes[-w:].count(K_) / w) for w in (25, 50, 100, 200)]


# --- what is hidden, what is logged, what is refused


def test_a_league_that_never_ingested_logs_nothing_worse_than_info(tmp_path, caplog):
    d = make_league(tmp_path)
    conn = get_connection(d)
    conn.execute("DROP TABLE plate_appearances")                         # a league that has never ingested has no table
    conn.commit()
    with caplog.at_level("DEBUG"):
        assert rf.recent_form(conn, d, HITTER) == {"available": False}
    conn.close()
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR", "CRITICAL")]


def test_only_a_missing_table_is_taken_for_never_ingested(tmp_path):
    import sqlite3

    class Locked:
        def execute(self, *a, **k):
            raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError):
        reader.has_plate_appearances(Locked(), HITTER, "batter")             # a real fault is not hidden


def test_null_result_rows_count_in_the_league_reference_as_they_do_in_a_series(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 15))
    conn = get_connection(d)
    conn.executemany(                                                    # a PA the API sent with no result
        "INSERT INTO plate_appearances (year, pa_id, batter_id, pitcher_id, date, game_type, result) VALUES (2034, ?, 500, 600, '2034-05-05', 0, NULL)",
        [(900_000 + i,) for i in range(600)])
    conn.commit()
    conn.close()
    reader.clear_contact_cache()
    out = run(d, stat="k_pct")
    bg = [r["result"] for r in background(6000, 15)]
    codes = [r["result"] for r in mine] + bg
    assert out["league"] == pytest.approx(100 * codes.count(K_) / (len(codes) + 600))   # the 600 are plate appearances


def test_a_player_with_both_sides_is_read_by_his_stored_role_only(tmp_path):
    """A two-way player gets one side, the one his stored role names (documented limit)."""
    d = make_league(tmp_path)
    as_batter = player_rows(60, start_id=1, batter=PITCHER, pitcher=HITTER)       # he also bats (60 PA)
    as_pitcher = player_rows(130, start_id=1000, batter=HITTER, pitcher=PITCHER)  # and faced 130 batters
    seed(d, as_batter + as_pitcher + background(6000, 16))
    out = run(d, PITCHER)
    assert out["role"] == "pitcher" and out["n"] == 130 and out["unit"] == "BF"


# --- pitchers: batters faced, the other direction


def test_a_pitcher_reads_the_batters_he_faced_and_the_other_direction(tmp_path):
    d = make_league(tmp_path)
    faced = player_rows(130)                                  # HITTER batting against PITCHER
    seed(d, faced + background(6000, 11))
    out = run(d, PITCHER, stat="k_pct", window=100)
    assert out["role"] == "pitcher" and out["unit"] == "BF" and out["n"] == 130 and out["label"] == "130 BF"
    assert out["higher_is_better"] is True                    # a pitcher wants more strikeouts
    assert out["current"] == pytest.approx(100 * [r["result"] for r in faced][-100:].count(K_) / 100)
    assert run(d, PITCHER, stat="woba")["higher_is_better"] is False
    assert run(d, PITCHER, stat="bb_pct")["higher_is_better"] is False


# --- a page view does not re-aggregate


def test_a_second_request_inside_the_ttl_does_not_read_the_league_again(tmp_path, monkeypatch):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 12))
    calls = {"balls": 0, "mix": 0}
    real_balls = reader.load_batted_balls
    monkeypatch.setattr(reader, "load_batted_balls",
                        lambda *a, **k: (calls.__setitem__("balls", calls["balls"] + 1), real_balls(*a, **k))[1])
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    conn = get_connection(d)
    first = rf.recent_form(conn, d, HITTER, stat="xwoba")
    seen = []
    conn.set_trace_callback(lambda sql: seen.append(sql))
    clock[0] += 10
    again = rf.recent_form(conn, d, HITTER, window=50, stat="k_pct")
    conn.close()
    assert calls["balls"] == 1 and first["available"] and again["available"]
    assert not [s for s in seen if "GROUP BY" in s.upper()]               # no league aggregate inside the TTL
    assert not [s for s in seen if "FROM plate_appearances WHERE year" in s and "exit_velo" in s]   # no fingerprint


# --- the route


@pytest.fixture(scope="module")
def route_client():
    from _fixture_league import build_fixture, remove_fixture
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    seed(league, player_rows(130) + background(6000, 13))
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = SLUG
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    try:
        with app.test_client() as c:
            yield c
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SLUG)


@pytest.mark.real_web
def test_the_route_returns_the_panel_data_with_the_default_window_and_stat(route_client):
    r = route_client.get(f"/api/player/{HITTER}/recent-form")
    assert r.status_code == 200 and r.is_json
    j = r.get_json()
    assert j["available"] is True and j["window"] == j["default_window"] == 50 and j["stat"] == "woba" and j["unit"] == "PA"


@pytest.mark.real_web
def test_the_route_carries_the_ratings_band_block_for_every_stat_and_window(route_client):
    for q in ("", "?window=25&stat=k_pct", "?window=100&stat=ops", "?window=50&stat=xwoba"):
        j = route_client.get(f"/api/player/{HITTER}/recent-form{q}").get_json()
        e = j["expected"]
        assert set(e) == {"shown", "reason", "value", "low", "high", "weak", "note", "weak_note", "reason_text"}
        assert e["shown"] is False and e["reason"]               # the fixture league is far too small to fit; the panel is whole
        assert j["available"] is True


@pytest.mark.real_web
def test_the_route_takes_a_window_and_a_stat(route_client):
    j = route_client.get(f"/api/player/{HITTER}/recent-form?window=25&stat=k_pct").get_json()
    assert j["window"] == 25 and j["stat"] == "k_pct" and len(j["points"]) == days_of(130, 25) == 53


@pytest.mark.real_web
def test_the_route_reads_a_pitcher_as_batters_faced(route_client):
    j = route_client.get(f"/api/player/{PITCHER}/recent-form").get_json()
    assert j["role"] == "pitcher" and j["unit"] == "BF"


@pytest.mark.real_web
def test_the_route_refuses_what_is_not_offered(route_client):
    assert route_client.get(f"/api/player/{HITTER}/recent-form?window=30").status_code == 400
    assert route_client.get(f"/api/player/{HITTER}/recent-form?stat=avg").status_code == 400
    assert route_client.get(f"/api/player/{HITTER}/recent-form?window=abc").status_code == 400


@pytest.mark.real_web
def test_a_stat_nobody_offers_is_a_bad_request_for_every_player(route_client):
    for pid in (HITTER, PITCHER, PROSPECT, 999999):                       # with plate appearances, without, and unknown
        assert route_client.get(f"/api/player/{pid}/recent-form?stat=avg").status_code == 400, pid


def test_a_bad_stat_is_refused_before_anyone_is_looked_up(tmp_path):
    d = make_league(tmp_path)
    for pid in (HITTER, PROSPECT, 424242):
        with pytest.raises(rf.BadRequest):
            run(d, pid, stat="nonsense")


@pytest.mark.real_web
def test_a_fault_inside_the_data_layer_is_a_server_error_not_a_bad_request(route_client, monkeypatch):
    def boom(*a, **k):
        raise ValueError("an internal failure")

    monkeypatch.setattr(rf.rs, "rolling_stat", boom)
    config = route_client.application.config
    before = config.get("PROPAGATE_EXCEPTIONS")
    config["PROPAGATE_EXCEPTIONS"] = False
    try:
        assert route_client.get(f"/api/player/{HITTER}/recent-form").status_code == 500
        assert route_client.get(f"/api/player/{HITTER}/recent-form?window=30").status_code == 400   # still the caller's fault
    finally:
        config["PROPAGATE_EXCEPTIONS"] = before


@pytest.mark.real_web
def test_the_route_says_nothing_to_show_for_a_player_with_no_plate_appearances(route_client):
    r = route_client.get(f"/api/player/{PROSPECT}/recent-form")
    assert r.status_code == 200 and r.get_json() == {"available": False}
    assert route_client.get("/api/player/999999/recent-form").get_json() == {"available": False}


# --- where he stands: the recent window against the league average (not his own season)


def days_of(n, w, per_day=2):
    """How many game days of trend a w window gives a series of n plate appearances at per_day a day (the test fixture's pace)."""
    return len({day(i, per_day) for i in range(w - 1, n)})


def rows_of(codes, start_id=1, batter=HITTER, pitcher=PITCHER):
    """One PA per code on consecutive days (no velocity, so a hit is a hit)."""
    return [api_row(start_id + i, day(i), c, batter=batter, pitcher=pitcher)
            for i, c in enumerate(codes)]


HIGHER_TEXT = ("Well below the league", "Below the league", "About the league average", "Above the league", "Well above the league")
LOWER_TEXT = ("Well worse than the league", "Worse than the league", "About the league average", "Better than the league",
              "Well better than the league")


def test_the_phrase_table_has_one_sentence_per_tier_worded_by_the_stats_direction():
    assert rf.STANDING_KEYS == ("well_worse", "worse", "about", "better", "well_better")
    assert rf.STANDING_TEXT == {True: HIGHER_TEXT, False: LOWER_TEXT}
    assert rf.NOT_ENOUGH_TEXT == "Too few to compare with the league"


# (stat, window, side, higher_is_better, league, current, key): each row is one cell of the table. A margin is the side's band
# for the window: wOBA .035 at 100, so .0495 at 50 and .02475 at 200; pitcher K% 3.5, batter K% 4.0, pitcher wOBA against .035.
@pytest.mark.parametrize("stat, window, side, hib, league, current, key", [
    ("woba", 100, "batter", True, 0.320, 0.320, "about"),
    ("woba", 100, "batter", True, 0.320, 0.3549, "about"),                       # just inside the band
    ("woba", 100, "batter", True, 0.320, 0.3551, "better"),                      # just outside it
    ("woba", 100, "batter", True, 0.320, 0.3899, "better"),                      # just inside twice the band
    ("woba", 100, "batter", True, 0.320, 0.3901, "well_better"),
    ("woba", 100, "batter", True, 0.320, 0.2851, "about"),
    ("woba", 100, "batter", True, 0.320, 0.2849, "worse"),
    ("woba", 100, "batter", True, 0.320, 0.2499, "well_worse"),
    ("woba", 50, "batter", True, 0.320, 0.3690, "about"),                        # the band is .0495 at 50
    ("woba", 50, "batter", True, 0.320, 0.3700, "better"),
    ("woba", 200, "batter", True, 0.320, 0.3450, "better"),                      # and .02475 at 200: .025 is clear of it
    ("woba", 100, "batter", True, 0.320, 0.3450, "about"),                       # but inside it at 100
    ("k_pct", 100, "batter", False, 22.0, 25.9, "about"),                        # a batter strikes out more: worse (band 4.0)
    ("k_pct", 100, "batter", False, 22.0, 26.1, "worse"),
    ("k_pct", 100, "batter", False, 22.0, 30.1, "well_worse"),
    ("k_pct", 100, "batter", False, 22.0, 17.9, "better"),
    ("k_pct", 100, "batter", False, 22.0, 13.9, "well_better"),
    ("woba", 100, "pitcher", False, 0.320, 0.2849, "better"),                    # a pitcher: lower wOBA against is better (band .035)
    ("woba", 100, "pitcher", False, 0.320, 0.2499, "well_better"),
    ("woba", 100, "pitcher", False, 0.320, 0.3551, "worse"),
    ("woba", 100, "pitcher", False, 0.320, 0.3901, "well_worse"),
    ("xwoba", 100, "pitcher", False, 0.320, 0.2951, "about"),                    # a pitcher's xwOBA band is .025
    ("xwoba", 100, "pitcher", False, 0.320, 0.2949, "better"),
    ("k_pct", 100, "pitcher", True, 22.0, 25.6, "better"),                       # a pitcher strikes out more: better (band 3.5)
    ("k_pct", 100, "pitcher", True, 22.0, 29.1, "well_better"),
    ("k_pct", 100, "pitcher", True, 22.0, 18.4, "worse"),
    ("k_minus_bb", 100, "pitcher", True, 14.0, 18.6, "better"),                  # band 4.5
    ("k_minus_bb", 100, "pitcher", True, 14.0, 23.1, "well_better"),
    ("bb_pct", 100, "pitcher", False, 8.0, 5.9, "better"),                       # band 2.0
    ("fip", 100, "pitcher", False, 4.4, 3.5, "better"),                          # band 0.8
    ("fip", 100, "pitcher", False, 4.4, 6.1, "well_worse"),
])
def test_the_tier_is_by_distance_from_the_league_in_bands_with_the_direction_applied(stat, window, side, hib, league, current, key):
    got, text = rf._standing(stat, window, current, league, hib, side)
    assert got == key
    assert text == rf.STANDING_TEXT[hib][rf.STANDING_KEYS.index(key)]


def test_a_window_under_50_has_no_verdict_and_no_league_or_no_value_has_none_either():
    assert rf._standing("woba", 25, 0.5, 0.320, True) == (None, "Too few to compare with the league")
    assert rf._standing("woba", 49, 0.5, 0.320, True)[0] is None and rf._standing("woba", 50, 0.5, 0.320, True)[0] == "well_better"
    assert rf._standing("woba", 100, 0.5, None, True) == (None, None)             # no league average: nothing to say, nothing coloured
    assert rf._standing("woba", 25, 0.5, None, True) == (None, None)
    assert rf._standing("woba", 100, None, 0.320, True) == (None, None)


def test_the_margins_are_a_fixed_rule_of_thumb_that_narrows_as_the_window_grows():
    assert rf.STEADY_BAND_AT_100 == {"woba": 0.035, "xwoba": 0.035, "ops": 0.08, "k_pct": 4.0, "bb_pct": 3.0}
    assert rf.PITCHER_BAND_AT_100 == {"woba": 0.035, "xwoba": 0.025, "fip": 0.8, "k_minus_bb": 4.5, "k_pct": 3.5, "bb_pct": 2.0}
    assert rf.MIN_VERDICT_WINDOW == 50
    assert rf.band("woba", 100) == pytest.approx(0.035)
    assert rf.band("woba", 50) == pytest.approx(0.035 * 2 ** 0.5)                # 0.0495
    assert rf.band("woba", 200) == pytest.approx(0.035 / 2 ** 0.5)               # 0.02475
    assert rf.band("k_pct", 25) == pytest.approx(8.0) and rf.band("bb_pct", 100) == pytest.approx(3.0)


def test_the_owners_hitter_far_above_the_league_all_season_is_above_it_whatever_his_own_season_did(tmp_path):
    """A hitter who hit a home run every time for 100 plate appearances, then a single every time for 50: his last 50 are far
    below his own season (2.0 to .9) and far above the league. The old rule called that cold; it is well above the league."""
    d = make_league(tmp_path)
    seed(d, rows_of([HR] * 100 + [S] * 50) + background(6000, 17))
    out = run(d, window=50)
    assert out["current"] < out["season_value"] and out["current"] > out["league"] + 2 * out["band"]
    assert (out["standing"], out["standing_text"]) == ("well_better", "Well above the league")
    assert min(p["v"] for p in out["points"]) > out["league"] + 2 * out["band"]       # and the whole line is above the league


def test_a_hitter_who_is_improving_but_still_under_the_league_is_below_it(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([GO] * 100 + [S] * 4 + [GO] * 46) + background(6000, 17))        # 4 singles in the last 50: .072, from nothing
    out = run(d, window=50)
    assert out["current"] > 0 and out["current"] < out["league"] - 2 * out["band"]
    assert (out["standing"], out["standing_text"]) == ("well_worse", "Well below the league")


def test_a_pitcher_is_better_than_the_league_when_the_numbers_against_him_are_lower_whatever_he_did_before(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([GO] * 100 + [K_] * 50, batter=HITTER, pitcher=PITCHER) + background(6000, 20))
    out = run(d, PITCHER, window=50, stat="k_pct")
    assert out["higher_is_better"] is True and (out["standing"], out["standing_text"]) == ("well_better", "Well above the league")
    d2 = make_league(tmp_path / "b")
    seed(d2, rows_of([HR] * 150, batter=HITTER, pitcher=PITCHER) + background(6000, 20))     # all home runs against him, all season
    worse = run(d2, PITCHER, window=50)
    assert worse["higher_is_better"] is False and (worse["standing"], worse["standing_text"]) == ("well_worse", "Well worse than the league")


def test_a_batter_striking_out_more_than_the_league_is_worse_and_less_is_better(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([K_] * 100) + background(6000, 21))
    out = run(d, window=100, stat="k_pct")
    assert out["higher_is_better"] is False and out["current"] == pytest.approx(100.0) and out["current"] > out["league"] + 2 * out["band"]
    assert (out["standing"], out["standing_text"]) == ("well_worse", "Well worse than the league")
    d2 = make_league(tmp_path / "b")
    strikeouts = rows_of([K_] * 700 + [GO] * 300, start_id=20_000, batter=777, pitcher=778)         # a league that does strike out: 10%
    seed(d2, rows_of([GO] * 100) + background(6000, 21) + strikeouts)
    better = run(d2, window=100, stat="k_pct")
    assert better["current"] == 0.0 and better["league"] > 8.0 and better["standing_text"] == "Well better than the league"


def test_a_series_shorter_than_the_window_has_no_verdict(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(60) + background(6000, 19))
    out = run(d, window=100)
    assert out["enough"] is False and out["standing"] is None and out["standing_text"] is None


def test_a_league_too_small_for_an_average_gives_no_verdict_and_no_colour(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([HR] * 150) + background(300, 17))                           # under MIN_LEAGUE_PA plate appearances in all
    out = run(d, window=50)
    assert out["league"] is None and out["standing"] is None and out["standing_text"] is None and out["band"] is None


def test_the_season_and_the_league_are_both_in_the_payload_and_only_the_league_is_a_reference(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([GO] * 100 + [HR] * 50) + background(6000, 17))
    out = run(d, window=50)
    assert out["season_value"] == pytest.approx(hand_woba([GO] * 100 + [HR] * 50))
    assert out["league"] is not None and out["league"] != out["season_value"]


def test_the_note_says_colour_is_against_the_league_and_only_a_rule_of_thumb(tmp_path):
    d = make_league(tmp_path)
    seed(d, rows_of([GO] * 100 + [HR] * 50) + background(6000, 17))
    note = run(d, window=50)["standing_note"]
    assert "league average, not with his own season" in note and "red is better than the league, blue is worse" in note
    assert "only a rule of thumb" in note and "statistical" not in note
    assert run(d, window=25)["standing_note"] == note                              # said whatever the window


# --- one point per game day, and windows that are offered only when they give a trend (#145 owner decision)


def dated(dates, codes=None, start_id=1, batter=HITTER, pitcher=PITCHER):
    """One plate appearance per entry of ``dates`` (the same date repeated for several in a day); a single when not told."""
    codes = codes or [S] * len(dates)
    return [api_row(start_id + i, dt, c, batter=batter, pitcher=pitcher) for i, (dt, c) in enumerate(zip(dates, codes))]


def test_a_game_day_is_one_point_the_value_after_the_days_last_plate_appearance(tmp_path):
    d = make_league(tmp_path)
    # 12 days of 4 plate appearances: day i is K, S, BB, HR repeated, so each day (four in a row) is worth the same
    dates = [f"2034-04-{1 + i // 4:02d}" for i in range(48)]
    codes = [[K_, S, BB, HR][i % 4] for i in range(48)]
    rows = dated(dates, codes)
    seed(d, rows + background(6000, 5))
    out = run(d, window=25)
    pts = out["points"]
    # window 25 ends on plate appearances 25..48; the last of each date is 28, 32, 36, 40, 44, 48 (and 25..27 share the 7th date)
    assert [p["pa"] for p in pts] == [28, 32, 36, 40, 44, 48]
    assert [p["d"] for p in pts] == [f"2034-04-{7 + i:02d}" for i in range(6)]
    for p in pts:                                                              # each value is the hand-computed wOBA of the 25 ending there
        assert p["v"] == pytest.approx(hand_woba(codes[p["pa"] - 25:p["pa"]]), abs=1e-4)
    assert pts[-1]["v"] == pytest.approx(out["current"], abs=1e-4) and pts[-1]["pa"] == out["n"]    # the last day is NOW
    assert pts[0]["pa"] == 28                                                  # the first day that has a full window (its last value)


def test_the_last_point_is_now_even_when_the_last_day_is_only_one_plate_appearance(tmp_path):
    d = make_league(tmp_path)
    dates = [f"2034-04-{1 + i // 4:02d}" for i in range(50)]                   # the last day has two plate appearances
    seed(d, dated(dates, [[K_, S, BB, HR][i % 4] for i in range(50)]) + background(6000, 5))
    out = run(d, window=25)
    assert out["points"][-1]["pa"] == 50 and out["points"][-1]["v"] == pytest.approx(out["current"], abs=1e-4)


def test_the_cards_are_collapsed_to_game_days_too(tmp_path):
    d = make_league(tmp_path)
    dates = [f"2034-04-{1 + i // 4:02d}" for i in range(48)]
    seed(d, dated(dates, [[K_, S, BB, HR][i % 4] for i in range(48)]) + background(6000, 5))
    out = run(d, window=25)
    assert len({c["key"] for c in out["cards"]}) == 5
    for c in out["cards"]:
        assert len(c["points"]) == 6 and c["points"][-1] == pytest.approx(c["value"], abs=1e-3), c["key"]


def test_a_long_run_of_days_is_thinned_to_the_limit_keeping_both_ends(tmp_path):
    d = make_league(tmp_path)
    n = 700                                                                    # 700 plate appearances, one a day for 700 days is out of a season;
    dates = [(date(2034, 3, 1) + timedelta(days=i // 4)).isoformat() for i in range(n)]    # so four a day: 175 game days
    seed(d, dated(dates, [[K_, S, BB, HR][i % 4] for i in range(n)]) + background(6000, 5))
    out = run(d, window=25)
    assert len(out["points"]) == rf.MAX_POINTS == 140 and out["points"][-1]["pa"] == n
    assert out["points"][0]["pa"] == 28                                       # the first full-window day's last plate appearance
    assert len(json.dumps(out)) < 14_000                                       # still small


def test_each_window_says_how_many_game_days_it_gives_and_why_not(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(124) + background(6000, 5))                            # two plate appearances a day: 62 game days
    out = run(d)
    by = {w["n"]: w for w in out["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True, True, False, False]
    assert by[25]["points"] == days_of(124, 25) and by[50]["points"] == days_of(124, 50) == 38
    assert by[100]["points"] == days_of(124, 100) == 13 and by[100]["reason"] == "needs about 34 more PA"     # (30 - 13) days at 2 a day
    assert by[200]["points"] == 0 and by[200]["reason"] == "124 PA so far"
    assert by[25]["reason"] is None and by[50]["reason"] is None


def test_a_pitchers_reasons_say_batters_faced(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(124) + background(6000, 5))
    by = {w["n"]: w for w in run(d, PITCHER)["windows"]}
    assert by[200]["reason"] == "124 BF so far" and by[100]["reason"].endswith("more BF")


def test_the_default_window_is_the_longest_that_gives_thirty_game_days(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(124) + background(6000, 5))
    short = run(d)
    assert short["default_window"] == 50 and short["window"] == 50              # a 124 PA hitter
    d2 = make_league(tmp_path / "long")
    four_a_day = [(date(2034, 3, 1) + timedelta(days=i // 4)).isoformat() for i in range(600)]       # 150 game days, a real pace
    seed(d2, dated(four_a_day, [[K_, S, BB, HR][i % 4] for i in range(600)]) + background(6000, 5))
    big = run(d2)
    assert big["default_window"] == 200 and big["window"] == 200                # a 600 PA hitter: 200 gives 101 game days
    assert all(w["available"] for w in big["windows"])


def test_a_hitter_with_too_few_days_for_any_window_defaults_to_the_smallest(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(40) + background(6000, 5))                              # 40 PA: window 25 gives 8 days
    out = run(d)
    assert out["default_window"] == 25 and out["window"] == 25 and out["enough"] is True
    assert not out["windows"][0]["available"] and out["windows"][0]["reason"].startswith("needs about")
    tiny = run(d, window=100)
    assert tiny["enough"] is False and tiny["label"] == "40 PA"                 # asked for a bigger window: the count, no trend


def test_the_windows_come_from_one_pass_and_the_payload_stays_small(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(400) + background(6000, 5))
    out = run(d, window=25)
    assert len(json.dumps(out)) < 12_000
    assert len(json.dumps(out["windows"])) < 600


@pytest.mark.real_web
def test_the_route_without_a_window_uses_the_players_default(route_client):
    j = route_client.get(f"/api/player/{HITTER}/recent-form").get_json()
    assert j["window"] == j["default_window"] and [w["n"] for w in j["windows"]] == [25, 50, 100, 200]
    asked = route_client.get(f"/api/player/{HITTER}/recent-form?window=200").get_json()
    assert asked["window"] == 200 and asked["enough"] is False and asked["default_window"] == j["default_window"]


# --- review round 1: the thresholds exactly, and a doubleheader

def one_a_day(n, codes=None):
    """n plate appearances, one on each of n consecutive days from 1 April."""
    return dated([(date(2034, 4, 1) + timedelta(days=i)).isoformat() for i in range(n)], codes)


@pytest.mark.parametrize("k, offered", [(29, False), (30, True), (39, True), (40, True)])
def test_a_window_is_offered_from_exactly_thirty_game_days(tmp_path, k, offered):
    d = make_league(tmp_path)
    seed(d, one_a_day(24 + k) + background(6000, 5))                          # window 25 ends on k different days
    out = run(d, window=25)
    w = {x["n"]: x for x in out["windows"]}[25]
    assert w["points"] == k == len(out["points"])                              # and the chart has exactly k points
    assert w["available"] is offered
    assert w["reason"] is None if offered else w["reason"] == f"needs about {30 - k} more PA"
    assert out["default_window"] == 25                                         # the smallest is the default either way


def test_a_doubleheader_is_one_point_and_it_is_the_value_after_the_later_game(tmp_path):
    d = make_league(tmp_path)
    before = one_a_day(24, [S] * 24)
    # the later game (time 1900) has the LOWER game id, and one date has two games: still one point, ending on the later game's last plate appearance
    early = [api_row(500 + i, "2034-04-25", c, game=100) for i, c in enumerate([K_, K_])]
    late = [api_row(600 + i, "2034-04-25", c, game=99) for i, c in enumerate([HR, HR])]
    for r in early:
        r["time"] = 1300
    for r in late:
        r["time"] = 1900
    seed(d, before + early + late + background(6000, 5))
    out = run(d, window=25)
    codes = [S] * 24 + [K_, K_, HR, HR]
    assert [p["pa"] for p in out["points"]] == [28]                           # four plate appearances, two games, one date: one point
    assert out["points"][0]["v"] == pytest.approx(hand_woba(codes[-25:]), abs=1e-4)
    assert out["current"] == pytest.approx(hand_woba(codes[-25:]))


def test_a_doubleheader_with_no_game_times_falls_back_to_the_game_id(tmp_path):
    d = make_league(tmp_path)
    before = one_a_day(24, [S] * 24)
    first = [api_row(500 + i, "2034-04-25", c, game=10) for i, c in enumerate([HR, HR])]
    second = [api_row(600 + i, "2034-04-25", c, game=11) for i, c in enumerate([K_, K_])]
    for r in first + second:
        r["time"] = None
    seed(d, before + first + second + background(6000, 5))
    out = run(d, window=25)
    codes = [S] * 24 + [HR, HR, K_, K_]
    assert [p["pa"] for p in out["points"]] == [28]
    assert out["points"][0]["v"] == pytest.approx(hand_woba(codes[-25:]), abs=1e-4)      # after the higher game id, the K K game


def test_two_dates_in_a_row_are_two_points_even_when_the_second_is_a_continuation(tmp_path):
    d = make_league(tmp_path)
    rows = one_a_day(24, [S] * 24) + [api_row(900, "2034-04-25", HR), api_row(901, "2034-04-26", K_)]
    seed(d, rows + background(6000, 5))
    assert [p["pa"] for p in run(d, window=25)["points"]] == [25, 26]          # the rule is one point per calendar date
