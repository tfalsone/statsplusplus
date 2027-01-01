"""tests/data/test_zone_reader.py: the reader behind the zone field and the hand toggle, and the hand view of the batted-ball card (#145).

Temp SQLite databases only. The league is built from a structured generator so every expected value is recomputed here from the seeded
rows with plain arithmetic, never by calling the code under test.
"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from statsplusplus import hit_zones as hz
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import zone_reader as zr
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
YEAR = 2034
# hands: batters 1 right, 2 left, 3 switch; pitchers 101 left, 102 right, 103 right
BATS = {1: "R", 2: "L", 3: "S", 4: "R", 5: "L"}
THROWS = {101: "L", 102: "R", 103: "R"}
# a mix of drawn and undrawn codes (1, 5, 87, 0 are in no cell)
CODES = [46, 46, 63, 67, 98, 99, 29, 31, 28, 12, 35, 19, 1, 5, 87, 0, 55, 76, 64, 22]


def side_of_batter(b: int, p: int) -> str:
    bats = BATS[b]
    return bats if bats != "S" else ("R" if THROWS[p] == "L" else "L")


def make_rows(n: int = 2400, seed: int = 5, year: int = YEAR, extra_batters: int = 0) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        res = 9 if (ev > 98 and 18 < la < 36) else 6 if (ev > 82 and 4 < la < 22) else 4
        batter = list(BATS)[i % 5] if i % 7 else 1000 + i % max(1, extra_batters) if extra_batters else list(BATS)[i % 5]
        out.append({"pa_id": year * 10_000 + i, "year": year, "date": f"{year}-{4 + i * 5 // n:02d}-{1 + i % 27:02d}", "time": 1905, "game_id": 1,
                    "game_type": 0, "batter_id": batter, "pitcher_id": list(THROWS)[i % 3], "team_id": 1, "inning": 1, "outs": 0,
                    "result": res, "sac": 0, "hit_loc": CODES[(i * 7 + i // 20) % len(CODES)], "hit_xy": 0, "exit_velo": ev, "launch_angle": la,
                    "sprint_speed": 24 + i % 9})
    return out


def seed(conn: sqlite3.Connection, rows: list[dict]) -> None:
    for r in rows:
        conn.execute(f"INSERT INTO plate_appearances ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    conn.commit()


def seed_hands(conn: sqlite3.Connection, extra: dict[int, str] | None = None) -> None:
    for pid, bats in {**BATS, **(extra or {})}.items():
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2034-01-01', ?, 'R')", (pid, bats))
    for pid, throws in THROWS.items():
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2034-01-01', 'R', ?)", (pid, throws))
    conn.commit()


@pytest.fixture
def league(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    reader.clear_contact_cache()
    zr.clear_cache()
    return d


@pytest.fixture
def built(league):
    conn = get_connection(league)
    seed_hands(conn)
    rows = make_rows()
    seed(conn, rows)
    assert bba.refresh(conn, league) == [YEAR]
    yield conn, rows
    conn.close()


def cuts_of(conn, season=YEAR):
    r = conn.execute("SELECT hard_ev_cut, sweet_lo, sweet_hi, gb_max, ld_max, fb_max FROM batted_ball_league_season WHERE year = ?", (season,)).fetchone()
    return zr.Cuts(*r)


def expected_zone_counts(rows, player, side):
    """His drawn-cell counts per opposing hand, recomputed from the raw rows."""
    out = {"L": Counter(), "R": Counter()}
    for r in rows:
        if r["game_type"] != 0 or r["result"] not in (4, 5, 6, 7, 8, 9) or r["hit_loc"] <= 0:
            continue
        if side == "batter" and r["batter_id"] == player:
            hand = THROWS[r["pitcher_id"]]
        elif side == "pitcher" and r["pitcher_id"] == player:
            hand = side_of_batter(r["batter_id"], player)
        else:
            continue
        cell = hz.CODE_CELL.get(r["hit_loc"])
        if cell:
            out[hand][cell] += 1
    return out


# --- the reader


def test_a_hitters_balls_are_split_by_the_pitchers_hand_and_a_pitchers_by_the_batters_side(built):
    conn, rows = built
    for pid, side in ((1, "batter"), (2, "batter"), (3, "batter"), (101, "pitcher"), (102, "pitcher")):
        got = zr.zone_counts_by_hand(zr.player_balls(conn, pid, side, YEAR, own_throws=THROWS.get(pid)))
        want = expected_zone_counts(rows, pid, side)
        assert {h: dict(c) for h, c in got.items()} == {h: dict(c) for h, c in want.items()}, (pid, side)
        assert sum(sum(c.values()) for c in want.values()) > 0


def test_a_switch_hitter_bats_opposite_the_pitcher(built):
    conn, _ = built
    b3 = zr.player_balls(conn, 3, "batter", YEAR)
    assert {b.hand for b in b3} == {"L", "R"}
    # against a left-hander (pitcher 101) the switch hitter bats right, so the pitcher's split for batter 3 is the side R
    p101 = zr.player_balls(conn, 101, "pitcher", YEAR, own_throws="L")
    assert {b.hand for b in p101} == {"L", "R"}
    assert zr.opposing_hand("pitcher", "L", "S", None) == "R" and zr.opposing_hand("pitcher", "R", "S", None) == "L"
    assert zr.opposing_hand("batter", None, "R", "L") == "L" and zr.opposing_hand("batter", None, "R", None) is None


def test_only_regular_season_balls_in_play_of_the_season_are_read(league):
    conn = get_connection(league)
    seed_hands(conn)
    base = make_rows(60, year=YEAR)
    for r in base:
        r["batter_id"], r["pitcher_id"] = 1, 101
    odd = []
    for i, (gt, res, yr) in enumerate([(2, 4, YEAR), (0, 1, YEAR), (0, 2, YEAR), (0, 4, YEAR - 1)]):
        odd.append(dict(base[i], pa_id=900_000 + i, game_type=gt, result=res, year=yr))
    seed(conn, base + odd)
    balls = zr.player_balls(conn, 1, "batter", YEAR)
    assert len(balls) == 60, "spring, strikeouts, walks and other seasons are left out"
    assert all(b.result in (4, 5, 6, 7, 8, 9) for b in balls)


def test_the_player_read_is_one_query_however_many_players_the_league_has(league):
    conn = get_connection(league)
    seed_hands(conn, {2000 + i: "R" for i in range(400)})
    seed(conn, make_rows(1500, extra_batters=300))
    reader.league_ev_unit(conn)                       # the unit is detected once per database and cached; not part of the player's read
    statements: list[str] = []
    conn.set_trace_callback(statements.append)
    zr.player_balls(conn, 1, "batter", YEAR)
    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    assert len(selects) == 1 and "hit_loc" in selects[0], "the hands come in the same read"


def test_the_league_read_is_one_grouped_pass_cached_for_a_minute(built, league, monkeypatch):
    conn, rows = built
    cuts = cuts_of(conn)
    now = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: now[0])
    reader.league_ev_unit(conn)                       # the unit is detected once and cached by its own TTL; not part of the league read
    statements: list[str] = []
    conn.set_trace_callback(statements.append)

    def reads() -> int:
        return len([s for s in statements if "hit_loc" in s])          # the league read is the only statement that selects the location

    a = zr.league_matchups(conn, YEAR, cuts)
    assert reads() == 1
    b = zr.league_matchups(conn, YEAR, cuts)
    assert b is a and reads() == 1, "the second request reads nothing"
    now[0] += zr.TTL + 1
    zr.league_matchups(conn, YEAR, cuts)
    assert reads() == 2, "after the TTL it reads again"


def test_league_matchups_count_each_ball_once_in_its_matchup(built):
    conn, rows = built
    stats = zr.league_matchups(conn, YEAR, cuts_of(conn))
    want = {k: Counter() for k in ("LL", "LR", "RL", "RR")}
    for r in rows:
        if r["hit_loc"] <= 0:
            continue
        cell = hz.CODE_CELL.get(r["hit_loc"])
        if cell:
            want[side_of_batter(r["batter_id"], r["pitcher_id"]) + THROWS[r["pitcher_id"]]][cell] += 1
    assert {k: dict(v.zones) for k, v in stats.items()} == {k: dict(v) for k, v in want.items()}
    assert sum(m.bip for m in stats.values()) == sum(1 for r in rows if r["exit_velo"] > 0)
    assert all(sum(m.classes) == m.bip and sum(m.launch) == m.bip for m in stats.values())


def test_the_matchups_a_split_is_compared_with():
    assert zr.matchup_of("batter", "L", "R", None) == ["RL"] and zr.matchup_of("batter", "R", "L", None) == ["LR"]
    assert zr.matchup_of("batter", "L", "S", None) == ["RL"] and zr.matchup_of("batter", "R", "S", None) == ["LR"]
    assert zr.matchup_of("batter", "L", None, None) == ["LL", "RL"]
    assert zr.matchup_of("pitcher", "L", None, "R") == ["LR"] and zr.matchup_of("pitcher", "R", None, "L") == ["RL"]
    assert zr.matchup_of("pitcher", "R", None, None) == ["RL", "RR"]


# --- the field block


def league_cells(rows, matchups):
    """The league's drawn-cell counts over the given matchups (batter side + pitcher hand), recomputed from the raw rows."""
    out = Counter()
    for r in rows:
        cell = hz.CODE_CELL.get(r["hit_loc"]) if r["hit_loc"] > 0 else None
        if cell and r["result"] in (4, 5, 6, 7, 8, 9) and side_of_batter(r["batter_id"], r["pitcher_id"]) + THROWS[r["pitcher_id"]] in matchups:
            out[cell] += 1
    return out


def check_field(field, mine, league):
    """Every cell of one field against hand-worked values: his count and group, the league's share, and the share shown
    (his share blended toward the league's by n / (n + 40))."""
    mine_g = Counter()
    lg_g = Counter()
    for k, v in mine.items():
        mine_g[hz.CELL_GROUP[k]] += v
    for k, v in league.items():
        lg_g[hz.CELL_GROUP[k]] += v
    for cell in hz.CELLS:
        g = hz.CELL_GROUP[cell]
        c = field["cells"][cell]
        n, den = mine[cell], mine_g[g]
        lg = league[cell] / lg_g[g] if lg_g[g] else 0.0
        w = den / (den + 40)
        shown = w * (n / den) + (1 - w) * lg if den else lg
        assert (c["n"], c["den"]) == (n, den), cell
        assert c["league"] == pytest.approx(lg, abs=6e-5), cell
        assert c["shown"] == pytest.approx(shown, abs=6e-5), cell


# (player, side, own bats, own throws, the league matchup each field is compared with: L field, R field), worked out by hand:
# a right-handed hitter is RL then RR; a switch hitter bats right against a lefty (RL) and left against a righty (LR); a left-handed
# pitcher faces left-handed batters (LL) and right-handed ones (RL); a right-handed pitcher LR and RR.
FIELD_CASES = [(1, "batter", "R", "R", ("RL", "RR")), (2, "batter", "L", "R", ("LL", "LR")), (3, "batter", "S", "R", ("RL", "LR")),
               (101, "pitcher", "R", "L", ("LL", "RL")), (102, "pitcher", "R", "R", ("LR", "RR"))]


@pytest.mark.parametrize("pid,side,bats,throws,matchups", FIELD_CASES)
def test_every_cell_of_both_fields_is_against_the_league_at_the_same_matchup(built, pid, side, bats, throws, matchups):
    conn, rows = built
    fb = zr.field_block(conn, pid, side, YEAR, zr.player_balls(conn, pid, side, YEAR, own_throws=throws), cuts_of(conn), bats, throws)
    want = expected_zone_counts(rows, pid, side)
    for field, hand, matchup in zip(fb["fields"], ("L", "R"), matchups):
        assert field["hand"] == hand
        league = league_cells(rows, {matchup})
        assert field["league_balls"] == sum(league.values()) > 0
        check_field(field, want[hand], league)


def test_the_field_has_both_hands_in_order_with_titles(built):
    conn, rows = built
    fb = zr.field_block(conn, 1, "batter", YEAR, zr.player_balls(conn, 1, "batter", YEAR), cuts_of(conn), "R", "R")
    assert [f["hand"] for f in fb["fields"]] == ["L", "R"] and [f["title"] for f in fb["fields"]] == ["vs LHP", "vs RHP"]
    assert fb["fade_k"] == 40 and all(len(f["cells"]) == len(hz.CELLS) for f in fb["fields"])
    assert fb["fields"][0]["thirds"] == ["Pull", "Center", "Oppo"] and fb["unknown_hand"] == 0


def test_a_ball_against_an_unknown_hand_is_counted_and_in_neither_field(built):
    conn, rows = built
    seed(conn, [dict(rows[0], pa_id=8_000_001, batter_id=1, pitcher_id=4242, hit_loc=46)])     # pitcher 4242 has no ratings row
    balls = zr.player_balls(conn, 1, "batter", YEAR)
    fb = zr.field_block(conn, 1, "batter", YEAR, balls, cuts_of(conn), "R", "R")
    want = expected_zone_counts(rows, 1, "batter")
    assert fb["unknown_hand"] == 1 and [f["balls"] for f in fb["fields"]] == [sum(want["L"].values()), sum(want["R"].values())]
    d = bbp.profile(conn, 1, "batter", YEAR)
    assert d["unknown_hand"] == 1


def test_a_lefty_field_flips_pull_and_oppo_and_a_pitcher_field_is_absolute(built):
    conn, _ = built
    cuts = cuts_of(conn)
    fb = zr.field_block(conn, 2, "batter", YEAR, zr.player_balls(conn, 2, "batter", YEAR), cuts, "L", "R")
    assert fb["fields"][0]["thirds"] == ["Oppo", "Center", "Pull"]
    pb = zr.field_block(conn, 101, "pitcher", YEAR, zr.player_balls(conn, 101, "pitcher", YEAR, own_throws="L"), cuts, "R", "L")
    assert [f["title"] for f in pb["fields"]] == ["vs LHB", "vs RHB"] and pb["fields"][0]["thirds"] == ["Left", "Center", "Right"]
    # a switch hitter's two fields are on different sides of the plate
    sb = zr.field_block(conn, 3, "batter", YEAR, zr.player_balls(conn, 3, "batter", YEAR), cuts, "S", "R")
    assert [f["side"] for f in sb["fields"]] == ["R", "L"] and [f["thirds"][0] for f in sb["fields"]] == ["Pull", "Oppo"]


def test_a_player_with_a_few_balls_still_gets_every_field(built):
    conn, rows = built
    cuts = cuts_of(conn)
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (77, '2034-01-01', 'R', 'R')")
    one = dict(rows[0], pa_id=5_000_001, batter_id=77, pitcher_id=102, hit_loc=46)
    seed(conn, [one])
    fb = zr.field_block(conn, 77, "batter", YEAR, zr.player_balls(conn, 77, "batter", YEAR), cuts, "R", "R")
    assert fb is not None and [f["balls"] for f in fb["fields"]] == [0, 1]
    assert all(len(f["cells"]) == len(hz.CELLS) for f in fb["fields"]), "no floor: the empty hand draws too"
    assert fb["fields"][0]["cells"]["of:1:1"]["tone"] == 0.0 and fb["fields"][0]["n"] == 0


def test_a_league_without_locations_draws_no_field(league):
    conn = get_connection(league)
    seed_hands(conn)
    rows = make_rows(800)
    for r in rows:
        r["hit_loc"] = 0
    seed(conn, rows)
    bba.refresh(conn, league)
    cuts = cuts_of(conn)
    assert zr.field_block(conn, 1, "batter", YEAR, zr.player_balls(conn, 1, "batter", YEAR), cuts, "R", "R") is None


# --- the profile


def test_the_profile_carries_the_field_and_is_unchanged_for_all(built):
    conn, rows = built
    d = bbp.profile(conn, 1, "batter", YEAR)
    assert d["hand"] == "all" and d["field"]["kind"] == "batter" and len(d["field"]["fields"]) == 2
    assert d["statcast"]["classes"] and all("all_only" not in n for n in d["numbers"])
    brief = bbp.profile(conn, 1, "batter", YEAR, brief=True)
    assert "field" not in brief and brief["state"] == "ok"


def test_a_hand_view_counts_his_figures_from_the_balls_against_that_hand(built):
    conn, rows = built
    d_all = bbp.profile(conn, 1, "batter", YEAR)
    d_l = bbp.profile(conn, 1, "batter", YEAR, hand="L")
    d_r = bbp.profile(conn, 1, "batter", YEAR, hand="R")
    mine = [r for r in rows if r["batter_id"] == 1 and r["exit_velo"] > 0 and r["result"] in (4, 5, 6, 7, 8, 9)]
    for d, hand in ((d_l, "L"), (d_r, "R")):
        sel = [r for r in mine if THROWS[r["pitcher_id"]] == hand]
        balls = d["statcast"]["balls"]
        assert len(balls) == len(sel) and d["hand"] == hand
        assert sum(c["n"] for c in d["statcast"]["classes"]) == len(sel)
        ev = next(n for n in d["numbers"] if n["tip"] == "Average exit velocity")
        assert ev["value"] == f"{sum(r['exit_velo'] for r in sel) / len(sel):.1f} mph"
    assert len(d_l["statcast"]["balls"]) + len(d_r["statcast"]["balls"]) == len(d_all["statcast"]["balls"])
    assert d_l["field"] == d_all["field"] and d_r["field"] == d_all["field"], "the field always shows both hands"
    # the headline, the results verdict and the aggregate-only numbers stay on all his balls and say so
    assert d_l["headline"] == d_all["headline"] and d_l["results"] == d_all["results"]
    flags = {n["tip"]: n["all_only"] for n in d_l["numbers"]}
    assert flags["xwOBA on contact"] and flags["wOBA on contact"] and flags["Sprint speed"] and not flags["Average exit velocity"]
    by_tip = {n["tip"]: n for n in d_all["numbers"]}
    assert next(n for n in d_l["numbers"] if n["tip"] == "xwOBA on contact")["value"] == by_tip["xwOBA on contact"]["value"]


def test_the_leagues_reference_in_a_hand_view_is_the_same_matchup(built):
    conn, rows = built
    d = bbp.profile(conn, 1, "batter", YEAR, hand="L")
    want = [r for r in rows if r["exit_velo"] > 0 and r["result"] in (4, 5, 6, 7, 8, 9) and BATS[r["batter_id"]] == "R" or
            (r["exit_velo"] > 0 and BATS[r["batter_id"]] == "S" and THROWS[r["pitcher_id"]] == "L")]
    want = [r for r in want if THROWS[r["pitcher_id"]] == "L" and side_of_batter(r["batter_id"], r["pitcher_id"]) == "R" and r["result"] in (4, 5, 6, 7, 8, 9)]
    ev = next(n for n in d["numbers"] if n["tip"] == "Average exit velocity")
    assert ev["league"] == f"{sum(r['exit_velo'] for r in want) / len(want):.1f} mph"
    lg_share = d["statcast"]["classes"][0]["lg"]
    assert lg_share == pytest.approx(sum(1 for r in want if r["launch_angle"] is not None and _is_barrel(r)) / len(want), abs=1e-4)


def _is_barrel(r):
    from statsplusplus import ball_classes as bc
    return bc.classify(r["exit_velo"], r["launch_angle"]) == "barrel"


def test_a_hand_with_no_balls_has_no_numbers_and_no_map(built):
    conn, _ = built
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (88, '2034-01-01', 'R', 'R')")
    rows = [dict(r, pa_id=6_000_000 + i, batter_id=88, pitcher_id=102) for i, r in enumerate(make_rows(60, seed=9))]
    seed(conn, rows)
    bba.refresh(conn, conn_dir(conn))
    d = bbp.profile(conn, 88, "batter", YEAR, hand="L")
    assert d["state"] == "ok" and d["numbers"] == [] and d["statcast"] is None and len(d["field"]["fields"]) == 2


def conn_dir(conn):
    return Path(conn.execute("PRAGMA database_list").fetchone()[2]).parent


def test_the_sofar_state_still_has_the_field(built):
    conn, rows = built
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (55, '2034-01-01', 'L', 'R')")
    seed(conn, [dict(r, pa_id=7_000_000 + i, batter_id=55, pitcher_id=101) for i, r in enumerate(make_rows(20, seed=2))])
    bba.refresh(conn, conn_dir(conn))
    d = bbp.profile(conn, 55, "batter", YEAR)
    assert d["state"] == "sofar" and d["field"] is not None and "headline" not in d


def test_an_unknown_hand_is_refused(built):
    conn, _ = built
    with pytest.raises(ValueError):
        bbp.profile(conn, 1, "batter", YEAR, hand="X")


# --- review round 1


def slow_matchups(rows, cuts):
    """The league reference worked out ball by ball from the raw rows with the plain helpers (hit_zones.cell_counts,
    contact_quality.is_batted), the way the first version counted: the fast read must give exactly this."""
    from statsplusplus import ball_classes as bc
    from statsplusplus import contact_quality as cq
    out = {m: {"zones": Counter(), "bip": 0, "sum_ev": 0.0, "hard": 0, "sweet": 0, "launch": [0] * 4, "classes": [0] * len(bc.KEYS)}
           for m in ("LL", "LR", "RL", "RR")}
    for r in rows:
        if r["game_type"] != 0 or r["year"] != YEAR or r["result"] not in cq.IN_PLAY:
            continue
        m = out[side_of_batter(r["batter_id"], r["pitcher_id"]) + THROWS[r["pitcher_id"]]]
        if r["hit_loc"] > 0:
            m["zones"].update(hz.cell_counts([r["hit_loc"]]))
        if cq.is_batted(r):
            ev, la = r["exit_velo"], r["launch_angle"]
            m["bip"] += 1
            m["sum_ev"] += ev
            m["hard"] += ev >= cuts.hard_ev
            m["sweet"] += cuts.sweet_lo <= la <= cuts.sweet_hi
            m["launch"][zr.launch_index(la, cuts)] += 1
            m["classes"][bc.class_index(ev, la)] += 1
    return out


def test_the_fast_league_read_gives_exactly_the_ball_by_ball_counts(built):
    conn, rows = built
    cuts = cuts_of(conn)
    # a sacrifice hit, a ball with no angle and one with no velocity: not batted balls, but their locations still count
    extra = [dict(rows[0], pa_id=9_000_001, sac=1, result=4), dict(rows[1], pa_id=9_000_002, launch_angle=None),
             dict(rows[2], pa_id=9_000_003, exit_velo=0.0)]
    seed(conn, extra)
    got = zr.league_matchups(conn, YEAR, cuts)
    want = slow_matchups(rows + extra, cuts)
    for m, w in want.items():
        g = got[m]
        assert dict(g.zones) == dict(w["zones"]) and (g.bip, g.hard_n, g.sweet_n, g.launch, g.classes) == (w["bip"], w["hard"], w["sweet"], w["launch"], w["classes"])
        assert g.sum_ev == pytest.approx(w["sum_ev"])


def test_clearing_the_contact_cache_clears_the_zone_reference(built, monkeypatch):
    conn, _ = built
    cuts = cuts_of(conn)
    a = zr.league_matchups(conn, YEAR, cuts)
    assert zr.league_matchups(conn, YEAR, cuts) is a
    reader.clear_contact_cache()
    assert not zr._CACHE and zr.league_matchups(conn, YEAR, cuts) is not a


def test_a_hand_view_says_what_stays_on_all_his_balls_and_how_many_it_holds(built):
    conn, rows = built
    d = bbp.profile(conn, 1, "batter", YEAR, hand="L")
    sel = [r for r in rows if r["batter_id"] == 1 and THROWS[r["pitcher_id"]] == "L" and r["exit_velo"] > 0]
    assert d["hand_bip"] == len(sel)
    assert d["all_only_fields"][:2] == ["headline", "results"] and {"xwOBA on contact", "wOBA on contact", "Sprint speed"} <= set(d["all_only_fields"])
    allv = bbp.profile(conn, 1, "batter", YEAR)
    assert "all_only_fields" not in allv and "hand_bip" not in allv and allv["unknown_hand"] == 0


def test_a_hand_view_below_the_cards_floor_draws_what_it_has_and_all_keeps_the_so_far_state(built):
    conn, rows = built
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (66, '2034-01-01', 'R', 'R')")
    few = [dict(r, pa_id=9_500_000 + i, batter_id=66, pitcher_id=101 if i < 7 else 102) for i, r in enumerate(make_rows(20, seed=4))]
    seed(conn, few)
    bba.refresh(conn, conn_dir(conn))
    allv = bbp.profile(conn, 66, "batter", YEAR)
    assert allv["state"] == "sofar" and allv["field"] is not None, "the season card keeps its floor; the field still draws"
    for hand, n in (("L", 7), ("R", 13)):
        d = bbp.profile(conn, 66, "batter", YEAR, hand=hand)
        assert d["state"] == "ok" and d["hand_bip"] == n and d["headline"] is None and d["results"] is None
        assert sum(c["n"] for c in d["statcast"]["classes"]) == n and d["numbers"] and not any(x["all_only"] for x in d["numbers"])
        assert d["all_only_fields"] == []
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (67, '2034-01-01', 'R', 'R')")
    seed(conn, [dict(r, pa_id=9_600_000 + i, batter_id=67, pitcher_id=102) for i, r in enumerate(make_rows(5, seed=5))])
    bba.refresh(conn, conn_dir(conn))
    d = bbp.profile(conn, 67, "batter", YEAR, hand="L")
    assert d["state"] == "ok" and d["hand_bip"] == 0 and d["statcast"] is None and d["numbers"] == []


def test_the_real_leagues_hand_letters_are_the_ones_the_code_reads():
    """Every league checked (three) stores ratings.bats as R, L or S and ratings.throws as R or L, as text."""
    assert zr._SIDE_BY_HANDS == {("L", "L"): "LL", ("L", "R"): "LR", ("R", "L"): "RL", ("R", "R"): "RR", ("S", "L"): "RL", ("S", "R"): "LR"}
    for bats, throws in ((1, 2), ("1", "R"), ("B", "R"), (None, "R"), ("R", None), ("r", "l")):
        assert (bats, throws) not in zr._SIDE_BY_HANDS
