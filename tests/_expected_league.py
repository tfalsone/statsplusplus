"""A synthetic league for the ratings band's tests (#145): hitters or pitchers whose strikeout share follows a planted line
of one rating, 100 games of 4 plate appearances each, an optional game-level effect, ratings that can be unrelated or missing."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
K_, BB, GO, S = 1, 2, 4, 6
GAMES, PER_GAME = 100, 4                      # 400 plate appearances a player


def p_k(ks):
    return 0.32 - 0.004 * (ks - 20)                 # 20 -> .32, 80 -> .08


def make_league(tmp_path, *, n=120, seed=7, side="batter", related=True, game_effect=0.0, ks_null=False, weights=True, scale="20-80"):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "league_settings.json").write_text(json.dumps({"ratings_scale": scale}))
    if weights:
        (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.33, "woba_weights": W}}))
    conn = get_connection(d)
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
            d_ = (date(2034, 4, 1) + timedelta(days=g // 3)).isoformat()
            for j in range(PER_GAME):
                res = K_ if rng.random() < pg else (BB if rng.random() < 0.1 else GO)
                batter, pitcher = (pid, 9000) if side == "batter" else (8000, pid)
                rows.append((pa_id, 2034, d_, 1905, pid * 1000 + g, 0, batter, pitcher, 1, 1, 0, res, 0, 0, 255, 0.0, 0, 0))
                pa_id += 1
    conn.executemany("INSERT INTO plate_appearances (pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id, "
                     "inning, outs, result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (9000, 'Pit', 27, 2, '1', 1, 11)")
    conn.commit()
    conn.close()
    return d, truth
