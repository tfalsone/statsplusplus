"""tests/test_recent_form_pitcher.py: the Recent form panel for pitchers (#145, pitcher axis).

A pitcher's chart has one point per batter faced and its x axis is the count of batters faced, because a starter faces
about 22 batters on one date and a date axis would draw them as one vertical stalk. A window is offered once the
pitcher has faced at least the window plus 30 batters. A hitter keeps one point per game day on a date axis.
Expected numbers are worked out by hand from the rows the tests write.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_recent_form import (  # noqa: E402,F401  (the fixtures are used by name)
    BB, GO, HR, HITTER, K_, PITCHER, S, _fresh_cache, api_row, background, day, hand_woba, make_league, rf, run, seed)

PATTERN = [K_, S, BB, GO, HR, K_, GO]            # repeating results; a mix so every window has its own value


def appearances(sizes, *, pitcher=PITCHER, start_id=1, every_days=5, first=date(2034, 4, 1)):
    """Rows for a pitcher's outings: outing i faces sizes[i] batters on one date, every_days apart. Returns (rows, codes)."""
    rows, codes, pid = [], [], start_id
    for i, size in enumerate(sizes):
        day = (first + timedelta(days=i * every_days)).isoformat()
        for _ in range(size):
            c = PATTERN[len(codes) % len(PATTERN)]
            rows.append(api_row(pid, day, c, pitcher=pitcher, game=1000 + i))
            codes.append(c)
            pid += 1
    return rows, codes


STARTER_SIZES = [24] * 27 + [23]                  # 28 starts, 671 batters faced: a season's worth, like a 163-inning starter
assert sum(STARTER_SIZES) == 671


def starter(tmp_path):
    d = make_league(tmp_path)
    rows, codes = appearances(STARTER_SIZES)
    seed(d, rows + background(6000, 5))
    return d, codes


# --- a starter: 28 starts used to give 21 to 27 points and so no window at all


def test_a_season_of_starts_offers_all_four_windows_with_a_point_for_every_batter(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER)
    by = {w["n"]: w for w in out["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True] * 4
    assert [by[w]["points"] for w in (25, 50, 100, 200)] == [647, 622, 572, 472]      # 671 - window + 1 window ends
    assert all(by[w]["reason"] is None for w in by)
    assert out["default_window"] == 200 and out["window"] == 200                      # the longest window on offer


def test_a_starters_chart_has_a_point_per_batter_thinned_to_140_and_x_is_batters_faced(tmp_path):
    d, codes = starter(tmp_path)
    out = run(d, PITCHER, window=100)
    pts = out["points"]
    assert out["x"] == "bf" and len(pts) == 140
    assert pts[0]["pa"] == 100 and pts[-1]["pa"] == 671                               # both ends kept: first full window, now
    assert [p["pa"] for p in pts] == sorted({p["pa"] for p in pts})                    # strictly increasing: no two points share an x
    for p in (pts[0], pts[70], pts[-1]):                                               # the value is the hand-computed wOBA against
        assert p["v"] == pytest.approx(hand_woba(codes[p["pa"] - 100:p["pa"]]), abs=1e-4)
    assert pts[-1]["v"] == pytest.approx(out["current"], abs=1e-4)


def test_the_tooltip_date_is_that_of_the_last_batter_in_the_window(tmp_path):
    d, _ = starter(tmp_path)
    pts = run(d, PITCHER, window=100)["points"]
    for p in pts:
        outing = (p["pa"] - 1) // 24 if p["pa"] <= 648 else 27                        # the 28th start faces 23, after 27 x 24 = 648
        assert p["d"] == (date(2034, 4, 1) + timedelta(days=5 * outing)).isoformat()


@pytest.mark.parametrize("w", [25, 50, 100, 200])
def test_every_window_is_offered_from_exactly_the_window_plus_30_batters_faced(tmp_path, w):
    d = make_league(tmp_path / "short")
    rows, _ = appearances([w + 29])                                                    # one batter short of w + 30
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER, window=w)
    one = {x["n"]: x for x in out["windows"]}[w]
    assert not one["available"] and one["reason"] == "needs 1 more BF" and one["points"] == 30
    d2 = make_league(tmp_path / "enough")
    rows, _ = appearances([w + 30])
    seed(d2, rows + background(6000, 5))
    out = run(d2, PITCHER, window=w)
    one = {x["n"]: x for x in out["windows"]}[w]
    assert one["available"] and one["reason"] is None and one["points"] == 31 == len(out["points"])


def test_points_in_windows_counts_the_window_ends_and_the_chart_draws_at_most_140_of_them(tmp_path):
    """``windows[].points`` is how many window ends the series has (before thinning), the number the availability rule counts;
    the chart's own ``points`` are thinned to MAX_POINTS."""
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=25)
    assert {w["n"]: w["points"] for w in out["windows"]}[25] == 647 and len(out["points"]) == rf.MAX_POINTS == 140


def test_the_reasons_are_in_batters_faced(tmp_path):
    d = make_league(tmp_path)
    rows, _ = appearances([20, 20, 20, 20, 20, 20])                                    # 120 BF
    seed(d, rows + background(6000, 5))
    by = {w["n"]: w for w in run(d, PITCHER)["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True, True, False, False]
    assert by[100]["reason"] == "needs 10 more BF" and by[200]["reason"] == "120 BF so far"


# --- a reliever: 1 to 4 batters an outing


def test_a_reliever_with_one_to_four_batters_an_outing_gets_one_point_per_batter(tmp_path):
    d = make_league(tmp_path)
    sizes = [1, 3, 4, 2, 1, 4, 3, 2] * 8                                               # 64 outings, 160 BF
    rows, codes = appearances(sizes, every_days=2)
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    by = {w["n"]: w for w in out["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True, True, True, False]
    assert by[100]["points"] == 61 and by[200]["reason"] == "160 BF so far"
    assert out["default_window"] == 100 and len(out["points"]) == 61                    # fewer than 140: none thinned
    last = out["points"][-1]
    assert last["pa"] == 160 and last["v"] == pytest.approx(hand_woba(codes[-100:]), abs=1e-4)
    first = out["points"][0]                                                           # a window that ends inside an outing: that outing's date
    assert first["pa"] == 100 and first["d"] == rows[99]["date"]


def test_a_pitcher_with_too_few_batters_for_any_window_defaults_to_the_smallest(tmp_path):
    d = make_league(tmp_path)
    rows, _ = appearances([20, 20])
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    assert out["default_window"] == 25 and not out["windows"][0]["available"]
    assert out["windows"][0]["reason"] == "needs 15 more BF"


def test_the_cards_follow_the_same_per_batter_series(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=100)
    assert len({c["key"] for c in out["cards"]}) == 5
    for c in out["cards"]:
        assert len(c["points"]) == 60 and c["points"][-1] == pytest.approx(c["value"], abs=1e-3), c["key"]


def test_the_payload_stays_small(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=25)
    assert len(json.dumps(out)) < 16_000


# --- hitters are unchanged


def test_a_hitter_keeps_the_date_axis_and_the_game_day_rule(tmp_path):
    d = make_league(tmp_path)
    rows = [api_row(i + 1, (date(2034, 3, 1) + timedelta(days=i // 4)).isoformat(), PATTERN[i % 7]) for i in range(400)]
    seed(d, rows + background(6000, 5))
    out = run(d, HITTER, window=25)
    assert out["x"] == "date" and len(out["points"]) == 94
    by = {w["n"]: w for w in out["windows"]}
    assert by[25]["points"] == 100 - 6                                                 # game days the window ends on: days 7..100
    assert out["window_hint"] == "Greyed out: under 30 game days."


def test_a_pitchers_hint_for_a_greyed_window_says_batters_faced(tmp_path):
    d, _ = starter(tmp_path)
    assert run(d, PITCHER)["window_hint"] == "Greyed out: a window opens 30 batters after its size."


# --- the pitcher's menu: FIP and K-BB% (PR 2); the league's pitching lines give FIP its constant

from statsplusplus.data import pitcher_outs as po  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402

INNING = [(0, K_), (1, 9), (1, K_), (2, K_)]      # outs before, result: a strikeout, a home run, two more strikeouts: 4 batters, 3 outs
INNING_OUTS = [1, 0, 1, 1]


@pytest.fixture(autouse=True)
def _fresh_outs_cache():
    po.clear_cache()
    yield
    po.clear_cache()


def innings_rows(games, innings=9, *, pitcher=PITCHER, first=date(2034, 4, 1)):
    """``games`` outings of ``innings`` whole innings each (4 batters, 3 outs, one home run: raw FIP 7 an inning).
    Returns (rows, results, outs_made) in order."""
    rows, results, made, pid = [], [], [], 1
    for g in range(games):
        day = (first + timedelta(days=5 * g)).isoformat()
        for inn in range(1, innings + 1):
            for (outs, res), o in zip(INNING, INNING_OUTS):
                r = api_row(pid, day, res, pitcher=pitcher, game=2000 + g)
                r.update(inning=inn, outs=outs, team_id=10)
                rows.append(r)
                results.append(res)
                made.append(o)
                pid += 1
    return rows, results, made


def seed_pitching_lines(league_dir, *, outs=4050, er=900, hra=150, bb=450, hp=75, k=1350):
    conn = get_connection(league_dir)
    conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, outs, er, hra, bb, hp, k) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (900, 2034, 1, 1, outs, er, hra, bb, hp, k))
    conn.commit()
    conn.close()


LG_ERA = 6.0
C_FIP = 6.0 - (13 * 150 + 3 * 525 - 2 * 1350) / 1350.0      # 1,350 innings, ERA 9 x 900 / 1,350 = 6.00: raw FIP 825 / 1,350


def hand_fip(results, made, const):
    hr, bbhbp, k = results.count(9), results.count(BB) + results.count(10), results.count(K_)
    return (13 * hr + 3 * bbhbp - 2 * k) / (sum(made) / 3.0) + const


def fip_league(tmp_path):
    d = make_league(tmp_path)
    rows, results, made = innings_rows(6)                                      # 6 games, 216 batters faced
    seed(d, rows + background(6000, 5))
    seed_pitching_lines(d)
    return d, results, made


def test_a_pitchers_menu_is_woba_xwoba_fip_k_minus_bb_k_and_bb_and_has_no_ops(tmp_path):
    d, _, _ = fip_league(tmp_path)
    out = run(d, PITCHER)
    assert [(s["key"], s["label"], s["group"]) for s in out["stats"]] == [
        ("woba", "wOBA against", "Results"), ("xwoba", "xwOBA against", "Expected"), ("fip", "FIP", "Expected"),
        ("k_minus_bb", "K-BB%", "Strikeouts and walks"), ("k_pct", "K%", "Strikeouts and walks"),
        ("bb_pct", "BB%", "Strikeouts and walks")]
    assert [c["key"] for c in out["cards"]] == [s["key"] for s in out["stats"]]
    for k in ("ops", "gb_pct", "hr_pct"):
        with pytest.raises(rf.BadRequest):
            run(d, PITCHER, stat=k)


def test_a_hitters_menu_is_unchanged_and_has_no_fip_or_k_minus_bb(tmp_path):
    d, _, _ = fip_league(tmp_path)
    seed(d, [api_row(70_000 + i, day(i), [K_, S, BB, HR][i % 4], batter=HITTER, pitcher=777) for i in range(60)])
    out = run(d, HITTER)
    assert [s["key"] for s in out["stats"]] == ["woba", "xwoba", "k_pct", "bb_pct", "ops"]
    for k in ("fip", "k_minus_bb"):
        with pytest.raises(rf.BadRequest):
            run(d, HITTER, stat=k)


def test_fip_is_the_hand_computed_value_of_his_last_window_and_the_league_value_is_its_era(tmp_path):
    d, results, made = fip_league(tmp_path)
    out = run(d, PITCHER, window=100, stat="fip")
    assert out["format"] == "era" and out["higher_is_better"] is False
    assert out["current"] == pytest.approx(hand_fip(results[-100:], made[-100:], C_FIP), abs=1e-9)
    assert out["current"] == pytest.approx(7.0 + C_FIP)                          # 25 innings of 4 batters: 7 an inning
    assert out["season_value"] == pytest.approx(hand_fip(results, made, C_FIP))
    assert out["league"] == pytest.approx(LG_ERA) and "earned run" in out["league_basis"]
    for p in (out["points"][0], out["points"][50], out["points"][-1]):
        assert p["v"] == pytest.approx(hand_fip(results[p["pa"] - 100:p["pa"]], made[p["pa"] - 100:p["pa"]], C_FIP), abs=1e-3)


def test_fip_is_not_offered_when_the_league_has_no_stored_pitching_lines(tmp_path):
    d = make_league(tmp_path)
    rows, _, _ = innings_rows(6)
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    assert "fip" not in [s["key"] for s in out["stats"]] and "fip" not in [c["key"] for c in out["cards"]]
    with pytest.raises(rf.BadRequest):
        run(d, PITCHER, stat="fip")


def test_k_minus_bb_is_in_percent_points_and_a_higher_value_is_better_for_a_pitcher(tmp_path):
    d = make_league(tmp_path)
    rows, codes = appearances([20, 20, 20, 20])                                  # the 7-result pattern: 2 strikeouts and 1 walk in 7
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER, window=25, stat="k_minus_bb")
    last = codes[-25:]
    assert out["format"] == "pct" and out["higher_is_better"] is True
    assert out["current"] == pytest.approx(100.0 * (last.count(K_) - last.count(BB)) / 25)
    assert out["league"] is not None


def test_the_fip_tooltip_says_how_the_innings_are_counted_and_what_it_can_miss(tmp_path):
    d, _, _ = fip_league(tmp_path)
    fip = {s["key"]: s for s in run(d, PITCHER)["stats"]}["fip"]
    assert fip["desc"].startswith("Runs per 9 innings he should have allowed") and fip["desc"].endswith("Lower is better.")
    assert "last inning" in fip["tip"] and "intentional" in fip["tip"]


def test_the_fip_card_has_the_value_and_a_trend_ending_on_it(tmp_path):
    d, _, _ = fip_league(tmp_path)
    out = run(d, PITCHER, window=100)
    card = {c["key"]: c for c in out["cards"]}["fip"]
    assert card["format"] == "era" and card["value"] == pytest.approx(7.0 + C_FIP)
    assert len(card["points"]) == 60 and card["points"][-1] == pytest.approx(card["value"], abs=1e-3)


def test_a_pitcher_with_a_fip_far_under_the_league_era_is_well_better_and_one_far_over_it_well_worse(tmp_path):
    """The league's ERA is 6.00 here. All strikeouts is a FIP of about -0.6 (a constant of 5.39 less 6): far better than the
    league, however he pitched before. Seven runs an inning of home runs is a FIP near 12.4: far worse. The band is 0.8 runs at 100
    batters faced, 1.13 at 50, and the reference is the league, not his own earlier FIP."""
    for name, hr_to_k, want, text in (("good", True, "well_better", "Well better than the league"),
                                      ("bad", False, "well_worse", "Well worse than the league")):
        d = make_league(tmp_path / name)
        rows, _, _ = innings_rows(4)
        for r in rows:
            if hr_to_k and r["result"] == 9:
                r["result"] = K_
        seed(d, rows + background(6000, 5))
        seed_pitching_lines(d)
        out = run(d, PITCHER, window=50, stat="fip")
        assert (out["standing"], out["standing_text"]) == (want, text), (name, out["current"], out["league"], out["band"])
        assert out["league"] == pytest.approx(6.0) and out["band"] == pytest.approx(0.8 * (100 / 50) ** 0.5)
        assert "earlier" not in out and "form" not in out



# --- FIP over thin windows, and a literal end-to-end number (review round 1)


def sim_rows(results, *, pitcher=PITCHER, game=3000, first_id=1, day_="2034-05-01"):
    """One game's batters faced in order, with the inning and the outs before each as a scorer would write them: a strikeout or an
    out in play is an out, anything else is not, and three outs end the inning."""
    rows, inning, outs = [], 1, 0
    for i, res in enumerate(results):
        r = api_row(first_id + i, day_, res, pitcher=pitcher, game=game)
        r.update(inning=inning, outs=outs, team_id=10)
        rows.append(r)
        if res in (K_, GO, 5):
            outs += 1
            if outs == 3:
                inning, outs = inning + 1, 0
    return rows


def test_a_window_with_too_few_outs_has_no_fip_no_card_value_and_says_why(tmp_path):
    d = make_league(tmp_path)
    good = [K_] * 35                                                           # 35 batters, 35 outs
    bad = [BB] * 16 + [K_] * 8 + [HR]                                          # the last 25: 8 outs and a home run, the game ends on it
    seed(d, sim_rows(good + bad) + background(6000, 5))
    seed_pitching_lines(d)
    out = run(d, PITCHER, window=25, stat="fip")
    assert out["n"] == 60 and out["enough"]
    assert out["current"] is None and out["standing"] is None and out["band"] is None
    assert out["standing_text"] == "Too few outs in this window to work out FIP"
    assert out["season_value"] is not None                                     # the whole season has the outs
    assert out["points"][-1]["pa"] == 60 and out["points"][-1]["v"] is None    # a gap at the end of the line
    assert out["points"][0]["v"] is not None and out["points"][0]["v"] == pytest.approx(-6.0 + C_FIP, abs=1e-4)      # 25 strikeouts: -2 x 25 / (25 / 3)
    card = {c["key"]: c for c in out["cards"]}["fip"]
    assert card["value"] is None and card["points"] == []
    others = run(d, PITCHER, window=25, stat="k_pct")                          # every other stat still has its value for the same window
    assert others["current"] == pytest.approx(100.0 * 8 / 25)


def test_a_normal_window_has_a_fip_and_a_verdict_text_of_its_own(tmp_path):
    d = make_league(tmp_path)
    seed(d, sim_rows([K_] * 60) + background(6000, 5))
    seed_pitching_lines(d)
    out = run(d, PITCHER, window=25, stat="fip")
    assert out["current"] == pytest.approx(-6.0 + C_FIP) and out["standing_text"] != "Too few outs in this window to work out FIP"


def test_fip_end_to_end_against_a_number_worked_out_by_hand(tmp_path):
    """Six innings of strikeout, home run, strikeout, strikeout (24 batters, 18 outs) and a walk, then the game ends: 25 batters,
    6 home runs, 1 walk, 18 strikeouts, 18 outs = 6 innings. Raw FIP = (13 x 6 + 3 x 1 - 2 x 18) / 6 = 7.5. The league's lines:
    1,500 innings (4,500 outs), 750 earned runs (ERA 4.50), 150 home runs, 500 walks, 100 hit batters, 1,500 strikeouts: raw
    (1,950 + 1,800 - 3,000) / 1,500 = 0.50, so the constant is 4.00. FIP = 7.5 + 4.0 = 11.5. No formula from the code is used."""
    d = make_league(tmp_path)
    seed(d, sim_rows([K_, HR, K_, K_] * 6 + [BB]) + background(6000, 5))
    seed_pitching_lines(d, outs=4500, er=750, hra=150, bb=500, hp=100, k=1500)
    out = run(d, PITCHER, window=25, stat="fip")
    assert out["n"] == 25 and out["current"] == pytest.approx(11.5) and out["season_value"] == pytest.approx(11.5)
    assert out["league"] == pytest.approx(4.5) and out["format"] == "era"


def test_a_league_with_too_little_pitching_does_not_offer_fip(tmp_path):
    d = make_league(tmp_path)
    seed(d, sim_rows([K_] * 60) + background(6000, 5))
    seed_pitching_lines(d, outs=2999)
    assert "fip" not in [s["key"] for s in run(d, PITCHER)["stats"]]


# --- the pitcher's own hot and cold margins (PR 3)


def test_a_pitchers_margins_are_his_own_and_narrow_with_the_square_root_of_the_window():
    for stat, at_100 in ("woba", 0.035), ("xwoba", 0.025), ("fip", 0.8), ("k_minus_bb", 4.5), ("k_pct", 3.5), ("bb_pct", 2.0):
        assert rf.band(stat, 100, "pitcher") == pytest.approx(at_100)
        assert rf.band(stat, 25, "pitcher") == pytest.approx(2 * at_100) and rf.band(stat, 200, "pitcher") == pytest.approx(at_100 / 2 ** 0.5)
    assert rf.band("k_pct", 100) == 4.0 and rf.band("k_pct", 100, "pitcher") == 3.5     # a hitter's K% margin is unchanged
    assert rf.band("xwoba", 100) == 0.035 and rf.band("xwoba", 100, "pitcher") == 0.025


def test_the_payload_carries_the_margin_of_the_side_and_the_note_says_it_is_a_rule_of_thumb(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=100, stat="k_pct")
    assert out["standing"] is not None and out["band"] == pytest.approx(3.5)
    assert "only a rule of thumb" in out["standing_note"] and "statistical" not in out["standing_note"]
    assert "league average, not with his own season" in out["standing_note"] and "batters faced" in out["standing_note"]
    assert "plate appearances" not in out["standing_note"]


def test_a_pitchers_descriptions_say_batters_faced_and_which_way_is_better(tmp_path):
    d, _ = starter(tmp_path)
    by = {s["key"]: s for s in run(d, PITCHER)["stats"]}
    assert by["woba"]["desc"] == "How much each batter he faced added for the batting team. Lower is better."
    assert by["xwoba"]["desc"] == "The same, but each ball in play is valued by how hard and at what angle it was hit. Lower is better."
    assert by["k_minus_bb"]["desc"] == "Share of batters faced that strike out, minus the share that walk. Higher is better."
    assert by["k_pct"]["desc"] == "Share of batters faced that strike out. Higher is better."
    assert by["bb_pct"]["desc"] == "Share of batters faced that walk. Lower is better."
    assert all(s["tip"].startswith(s["desc"]) for s in by.values())


# --- review round 2: a card with a thin window in the middle, and the default stat of an uncalibrated pitcher


def test_a_card_with_a_thin_window_in_its_series_has_its_value_and_no_sparkline_while_the_chart_has_the_gap(tmp_path):
    d = make_league(tmp_path)
    bad = [BB] * 16 + [K_] * 8 + [HR]                                           # 25 batters, 8 outs, then good again
    seed(d, sim_rows([K_] * 30 + bad + [K_] * 29 + [BB]) + background(6000, 5))
    seed_pitching_lines(d)
    out = run(d, PITCHER, window=25, stat="fip")
    card = {c["key"]: c for c in out["cards"]}["fip"]
    assert card["value"] == pytest.approx((3 - 2 * 24) / 8 + C_FIP) and card["points"] == []        # 24 strikeouts and a walk: 8 innings; the rule: any point with no value, no sparkline
    assert any(p["v"] is None for p in out["points"]) and out["points"][-1]["v"] is not None   # the chart keeps the values around the gap
    other = {c["key"]: c for c in out["cards"]}["k_pct"]
    assert len(other["points"]) > 2                                             # a card whose stat has a value everywhere keeps its sparkline


def test_a_pitcher_in_a_league_with_no_calibration_opens_on_k_minus_bb_or_on_fip_when_it_has_pitching_lines(tmp_path):
    d = make_league(tmp_path / "plain", weights=False)
    rows, _ = appearances(STARTER_SIZES)
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    assert [s["key"] for s in out["stats"]] == ["k_minus_bb", "k_pct", "bb_pct"] and out["stat"] == "k_minus_bb"
    d2 = make_league(tmp_path / "lines", weights=False)
    seed(d2, sim_rows([K_] * 60) + background(6000, 5))
    seed_pitching_lines(d2)
    assert run(d2, PITCHER)["stat"] == "fip"                                    # the first stat on a pitcher's menu that the league offers
