"""Synthetic leagues for the ratings band's tests (#145).

``make_league``: hitters (or pitchers) whose strikeout share follows a planted line of ONE rating (the others are the same for
everybody), for the tests of the reasons, the gate and the cache. ``make_rich_league``: every rating varies and every stat has a
planted truth, so each expected value can be checked against the exact probability the generator used: strikeouts, walks and
the hit types follow their own rating, a hidden per-player talent (``talent_sd``) is added to the strikeout and home-run
chances (the part the ratings cannot explain), each game can shift the strikeout chance (``game_effect``), and with
``contact`` the balls in play carry an exit velocity and launch angle that decide the hit (so a contact model passes its gate).
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
K_, BB, GO, S, D, HR = 1, 2, 4, 6, 7, 9
GAMES, PER_GAME = 100, 4                      # 400 plate appearances a player
SEASON = 2034
INSERT_PA = ("INSERT INTO plate_appearances (pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id, "
             "inning, outs, result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed) "
             "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")


def p_k(ks):
    return 0.32 - 0.004 * (ks - 20)                 # 20 -> .32, 80 -> .08


def _start(tmp_path, scale, weights):
    d = Path(tmp_path) / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "league_settings.json").write_text(json.dumps({"ratings_scale": scale}))
    if weights:
        (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.33, "woba_weights": W}}))
    return d, get_connection(d)


def _day(g):
    return (date(SEASON, 4, 1) + timedelta(days=g // 3)).isoformat()


def make_league(tmp_path, *, n=120, seed=7, side="batter", related=True, game_effect=0.0, ks_null=False, weights=True, scale="20-80"):
    d, conn = _start(tmp_path, scale, weights)
    rng = random.Random(seed)
    rows, pa_id, truth = [], 1, {}
    for i in range(n):
        pid = 100 + i
        ks = rng.randint(20, 80)
        p = p_k(ks) if related else 0.2
        truth[pid] = p
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 8 if side == "batter" else 1, 0 if side == "batter" else 11))
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, cntct, gap, pow, eye, ks, stf, ctrl) VALUES (?,?,?,?,?,?,?,?,?)",
                     (pid, "2034-09-30", 50, 50, 50, 50, None if ks_null else ks, ks, ks))
        for g in range(GAMES):
            shift = rng.uniform(-game_effect, game_effect)
            pg = min(0.95, max(0.02, p + shift))
            for j in range(PER_GAME):
                res = K_ if rng.random() < pg else (BB if rng.random() < 0.1 else GO)
                batter, pitcher = (pid, 9000) if side == "batter" else (8000, pid)
                rows.append((pa_id, SEASON, _day(g), 1905, pid * 1000 + g, 0, batter, pitcher, 1, 1, 0, res, 0, 0, 255, 0.0, 0, 0))
                pa_id += 1
    conn.executemany(INSERT_PA, rows)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (9000, 'Pit', 27, 2, '1', 1, 11)")
    conn.commit()
    conn.close()
    return d, truth


# --- the rich league: every rating varies, every stat has an exact planted truth -----------------------------------------

def batter_probs(r):
    """The exact per-PA chances a hitter with ratings ``r`` (cntct, gap, pow, eye, ks) has, before any hidden talent."""
    pk = p_k(r["ks"])
    pbb = 0.04 + 0.002 * (r["eye"] - 20)                                   # of the plate appearances that are not strikeouts
    return {"k": pk, "bb": pbb, "hr": 0.01 + 0.0006 * (r["pow"] - 20), "d": 0.03 + 0.0005 * (r["gap"] - 20),
            "s": 0.12 + 0.0015 * (r["cntct"] - 20)}                        # of the balls in play


def pitcher_probs(r):
    return {"k": p_k(r["stf"]), "bb": 0.14 - 0.002 * (r["ctrl"] - 20), "hr": 0.05 - 0.0006 * (r["mov"] - 20), "d": 0.04, "s": 0.15}


def truth_of(p):
    """Exact season values from the chances (no hit by pitch, no sacrifice: the wOBA denominator is every plate appearance)."""
    k, bb_all = p["k"], (1 - p["k"]) * p["bb"]
    inplay = (1 - p["k"]) * (1 - p["bb"])
    s, d, hr = inplay * p["s"], inplay * p["d"], inplay * p["hr"]
    ab = 1 - bb_all
    return {"k": k, "bb": bb_all, "kbb": k - bb_all,
            "woba": W["ubb"] * bb_all + W["b1"] * s + W["b2"] * d + W["hr"] * hr,
            "ops": (bb_all + s + d + hr) + (s + 2 * d + 4 * hr) / ab,
            "fip": (13 * hr + 3 * bb_all - 2 * k) / ((k + inplay - s - d - hr) / 3)}   # FIP over his innings (strikeouts and ground outs are his outs), before the constant


def make_rich_league(tmp_path, *, n=150, seed=11, side="batter", talent_sd=0.0, hr_talent_sd=0.0, game_effect=0.0, contact=False,
                     weights=True, scale="20-80", drift=0.0, lines=False):
    """Returns ``(league dir, {player id: (ratings dict, chances without the hidden talent)})``. ``drift`` moves every player's
    strikeout chance down by that much in the first half of his games and up by it in the second (a band for the whole season
    cannot hold his rolling values then); ``lines`` (a pitcher league) stores the league's pitching lines for FIP's constant."""
    d, conn = _start(tmp_path, scale, weights)
    rng = random.Random(seed)
    rows, pa_id, info = [], 1, {}
    count = {"bf": 0, "k": 0, "bb": 0, "hr": 0, "hits": 0}
    for i in range(n):
        pid = 100 + i
        r = {t: rng.randint(20, 80) for t in ("cntct", "gap", "pow", "eye", "ks", "stf", "mov", "ctrl")}
        probs = batter_probs(r) if side == "batter" else pitcher_probs(r)
        info[pid] = (r, probs)
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 8 if side == "batter" else 1, 0 if side == "batter" else 11))
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, cntct, gap, pow, eye, ks, stf, mov, ctrl) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (pid, "2034-09-30", r["cntct"], r["gap"], r["pow"], r["eye"], r["ks"], r["stf"], r["mov"], r["ctrl"]))
        talent_k, talent_hr = rng.gauss(0, talent_sd), rng.gauss(0, hr_talent_sd)
        for g in range(GAMES):
            pk = min(0.95, max(0.01, probs["k"] + talent_k + rng.uniform(-game_effect, game_effect) + (drift if g >= GAMES // 2 else -drift)))
            inn, outs = 1, 0                                  # the half-inning he is in and its outs before this plate appearance
            for _ in range(PER_GAME):
                ev, la = 0.0, 0
                if rng.random() < pk:
                    res = K_
                elif rng.random() < probs["bb"]:
                    res = BB
                else:
                    phr = max(0.0, probs["hr"] + talent_hr)
                    if contact:                                   # the hit follows how hard and at what angle the ball was hit
                        hard = r["pow"] if side == "batter" else 100 - r["mov"]          # a pitcher with little movement is hit hard
                        well = r["cntct"] if side == "batter" else 50
                        ev = round(min(115.0, max(40.0, rng.gauss(60 + 0.8 * (hard - 20) + 0.3 * (well - 20), 9))), 1)
                        la = int(min(70, max(-60, rng.gauss(12 + 0.1 * ((r["gap"] if side == "batter" else 50) - 50), 18))))
                        p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
                        p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
                        u = rng.random()
                        res = HR if u < p_hr else S if u < p_hr + p_hit else GO
                    else:
                        u = rng.random()
                        res = HR if u < phr else D if u < phr + probs["d"] else S if u < phr + probs["d"] + probs["s"] else GO
                batter, pitcher = (pid, 9000) if side == "batter" else (8000, pid)
                rows.append((pa_id, SEASON, _day(g), 1905, pid * 1000 + g, 0, batter, pitcher, 1, inn, outs, res, 0, 0, 255, ev, la,
                             28 if ev else 0))
                if res in (K_, GO):                               # a strikeout or a ground-ball out is an out (no air outs here)
                    outs += 1
                    if outs == 3:
                        inn, outs = inn + 1, 0
                pa_id += 1
                count["bf"] += 1
                count["k"] += res == K_
                count["bb"] += res == BB
                count["hr"] += res == HR
                count["hits"] += res in (S, D, HR)
    conn.executemany(INSERT_PA, rows)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (9000, 'Pit', 27, 2, '1', 1, 11)")
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (8000, 'Bat', 27, 2, '1', 8, 0)")
    if lines:                                                         # the league's stored pitching lines: an ERA of 4.20 over its outs
        outs = count["bf"] - count["bb"] - count["hits"]
        conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, outs, er, hra, bb, hp, k, bf) "
                     "VALUES (900, ?, 1, 1, ?, ?, ?, ?, 0, ?, ?)",
                     (SEASON, outs, round(4.2 * outs / 27), count["hr"], count["bb"], count["k"], count["bf"]))
    conn.commit()
    conn.close()
    return d, info
