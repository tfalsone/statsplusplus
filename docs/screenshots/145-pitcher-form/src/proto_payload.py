"""Prototype payloads for the pitcher Recent form mockups (#145). Read-only against a SNAPSHOT copy of a league.

    python proto_payload.py SNAPSHOT_LEAGUE_DIR OUT_DIR PID [PID ...]

For each pitcher writes OUT_DIR/payload_<pid>_<option>.json for option in before, a, b, c: a dict keyed "<window>:<stat>"
holding what GET /api/player/<pid>/recent-form would return under that option (the production fields plus x, games,
window_hint). "before" is production's own recent_form() (day collapse, 30-day rule, five stats) so the screenshots
compare like with like. Nothing here is wired into the app.
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus import contact_quality as cq          # noqa: E402
from statsplusplus import rolling_stats as rs            # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader   # noqa: E402
from statsplusplus.data import recent_form as rf          # noqa: E402

LD, OUT, PIDS = Path(sys.argv[1]), Path(sys.argv[2]), [int(x) for x in sys.argv[3:]]
OUT.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect(f"file:{LD}/league.db?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
YEAR = conn.execute("SELECT MAX(year) FROM plate_appearances").fetchone()[0]
WEIGHTS = reader.load_league_woba(LD)
MODEL = reader.league_contact_model(conn, WEIGHTS, YEAR).model
W = WEIGHTS.weights
LA_GB, LA_FB = 10.0, 25.0
OUT_RESULTS = (1, 4, 5)
MIN_POINTS = 30
MAX_POINTS = 140
KEYS = ("pa", "k", "bb", "hbp", "hr", "ab", "sf", "h", "tb", "outs", "den", "wnum", "xnum", "bip", "gb")


def derive_outs(rows):
    """Set r['o'] to the outs recorded on each PA: the gap to the next PA's outs within the half-inning (see FINDINGS.md)."""
    halves = defaultdict(list)
    last_inning = {}
    for r in rows:
        halves[(r["game_id"], r["inning"], r["team_id"])].append(r)
        last_inning[r["game_id"]] = max(last_inning.get(r["game_id"], 0), r["inning"])
        r["o"] = 0.0
    for (g, inn, _t), prs in halves.items():
        prs.sort(key=lambda r: (r["outs"], r["pa_id"]))
        groups = defaultdict(list)
        for r in prs:
            groups[r["outs"]].append(r)
        keys = sorted(groups)
        for i, o in enumerate(keys):
            grp = groups[o]
            outlike = [r for r in grp if r["result"] in OUT_RESULTS]
            if i + 1 < len(keys):
                nxt = keys[i + 1]
            elif inn < last_inning[g] or grp[-1]["result"] in OUT_RESULTS:
                nxt = 3
            else:
                nxt = o
            if nxt > o:
                (outlike or grp)[-1]["o"] += nxt - o


def feats(r):
    e = rs._events(r)
    f = {"pa": 1, "k": e["k"], "bb": e["bb"], "hbp": e["hbp"], "hr": e["hr"], "ab": e["ab"], "sf": e["sf"], "h": e["h"],
         "tb": e["tb"], "outs": r["o"], "den": e["ab"] + e["bb"] + e["hbp"] + e["sf"], "wnum": rs._actual_woba(e, W)}
    batted = cq.is_batted(r)
    f["xnum"] = MODEL.predict(r["exit_velo"], r["launch_angle"]) if batted else f["wnum"]
    f["bip"] = int(batted)
    f["gb"] = int(batted and r["launch_angle"] < LA_GB)
    return f


def season_rows():
    rows = [dict(r) for r in conn.execute(
        "SELECT pa_id, date, time, game_id, team_id, batter_id, pitcher_id, inning, outs, result, sac, exit_velo, launch_angle "
        "FROM plate_appearances WHERE year = ? AND game_type = ?", (YEAR, reader.REGULAR_SEASON))]
    derive_outs(rows)
    for r in rows:
        r["f"] = feats(r)
    return rows


ROWS = season_rows()
TEAM_IDS = sorted({r["team_id"] for r in ROWS})
ps = conn.execute("SELECT SUM(er) er, SUM(outs) outs FROM pitching_stats WHERE year = ? AND split_id = 1 AND team_id IN (%s)"
                  % ",".join(map(str, TEAM_IDS)), (YEAR,)).fetchone()
LG_ERA = 27.0 * ps["er"] / ps["outs"]


def total(prs):
    t = dict.fromkeys(KEYS, 0.0)
    for r in prs:
        for k in KEYS:
            t[k] += r["f"][k]
    return t


def div(a, b):
    return a / b if b else None


LG = total(ROWS)
C_FIP = LG_ERA - (13 * LG["hr"] + 3 * (LG["bb"] + LG["hbp"]) - 2 * LG["k"]) / (LG["outs"] / 3.0)

# label, group, format, higher_is_better (for the pitcher), description, value function, steady band at 100 BF
STATS = {
    "woba": ("wOBA against", "Results", "rate", False, "How much each batter he faced was worth to his team.",
             lambda t: div(t["wnum"], t["den"]), 0.035),
    "xwoba": ("xwOBA against", "Expected", "rate", False,
              "The same, but each ball in play is valued by how hard and at what angle it was hit.",
              lambda t: div(t["xnum"], t["den"]), 0.025),
    "fip": ("FIP", "Expected", "era", False,
            "Runs per 9 innings he should have allowed, judged only by strikeouts, walks, hit batters and home runs.",
            lambda t: None if not t["outs"] else (13 * t["hr"] + 3 * (t["bb"] + t["hbp"]) - 2 * t["k"]) / (t["outs"] / 3.0) + C_FIP, 0.8),
    "k_minus_bb": ("K-BB%", "Strikeouts and walks", "pct", True, "Share of batters faced that strike out, minus the share that walk.",
                   lambda t: 100 * (t["k"] - t["bb"]) / t["pa"], 4.5),
    "k_pct": ("K%", "Strikeouts and walks", "pct", True, "Share of batters faced that strike out.",
              lambda t: 100 * t["k"] / t["pa"], 3.5),
    "bb_pct": ("BB%", "Strikeouts and walks", "pct", False, "Share of batters faced that walk.",
               lambda t: 100 * t["bb"] / t["pa"], 2.0),
    "gb_pct": ("GB%", "Contact", "pct", True, "Share of balls in play hit on the ground.",
               lambda t: None if not t["bip"] else 100 * t["gb"] / t["bip"], 4.0),
}
ORDER = list(STATS)
UNIT = "BF"


def series(pid):
    prs = [r for r in ROWS if r["pitcher_id"] == pid]
    return rs.ordered(prs)


def cum(prs):
    pre = [dict.fromkeys(KEYS, 0.0)]
    for r in prs:
        nxt = dict(pre[-1])
        for k in KEYS:
            nxt[k] += r["f"][k]
        pre.append(nxt)
    return pre


def span(pre, lo, hi):
    return {k: pre[hi][k] - pre[lo][k] for k in KEYS}


def thin(idx, limit=MAX_POINTS):
    idx = list(idx)
    if len(idx) > limit:
        step = (len(idx) - 1) / (limit - 1)
        idx = [idx[round(i * step)] for i in range(limit)]
    return idx


def form(stat, window, cur, before, before_n):
    label, _g, _f, hib, *_ = STATS[stat]
    if cur is None:
        return None, None
    if window < 50:
        return None, "Too few to call hot or cold"
    if before is None or before_n < 50:
        return None, "Too few earlier to compare with"
    band = STATS[stat][6] * math.sqrt(100 / window)
    if abs(cur - before) < band:
        return "steady", "Steady compared with the rest of his season"
    f = "hot" if ((cur - before) > 0) == hib else "cold"
    return f, f"Running {f} compared with the rest of his season"


def payload(pid, prs, pre, option, window, stat):
    n = len(prs)
    label, group, fmt, hib, desc, fn, band100 = STATS[stat]
    scale = 1.0
    dates = [r["date"] for r in prs]
    game_end = [i for i in range(n) if i == n - 1 or prs[i + 1]["game_id"] != prs[i]["game_id"]]       # index of an appearance's last BF
    enough = n >= window
    # which windows are offered, and why not
    wins = []
    for w in rs.WINDOWS:
        if option == "a" or option == "c":
            ok = n >= w + MIN_POINTS
            pts = max(0, n - w + 1)
            reason = None if ok else (f"{n} BF so far" if n < w else f"needs {w + MIN_POINTS - n} more BF")
        else:        # b: one point per appearance, offered from 15 appearances that end with a full window behind them
            pts = sum(1 for i in game_end if i + 1 >= w)
            ok = pts >= 15
            reason = None if ok else (f"{n} BF so far" if n < w else f"needs {15 - pts} more appearances")
        wins.append({"n": w, "available": ok, "points": pts, "reason": reason})
    avail = [x["n"] for x in wins if x["available"]]
    default = max(avail) if avail else rs.WINDOWS[0]
    if option == "before":
        raise AssertionError("before payloads come from production")
    cur = fn(span(pre, n - window, n)) if enough else None
    season = fn(span(pre, 0, n))
    before = fn(span(pre, 0, n - window)) if enough and n > window else None
    verdict, text = form(stat, window, cur, before, n - window)
    if option == "b":
        idx = [i for i in game_end if i + 1 >= window]
    else:
        idx = thin(range(window - 1, n))
    pts = [{"pa": i + 1, "d": dates[i], "v": round(fn(span(pre, i + 1 - window, i + 1)), 4)} for i in idx] if enough else []
    cards = []
    for k in ORDER:
        f2 = STATS[k][5]
        val = f2(span(pre, n - window, n)) if enough else f2(span(pre, 0, n))
        cidx = idx if option != "b" else idx
        sp = [f2(span(pre, i + 1 - window, i + 1)) for i in thin(cidx, 60)] if enough else []
        cards.append({"key": k, "value": val, "format": STATS[k][2], "points": [round(v, 4) for v in sp if v is not None] if None not in sp else []})
    lg = STATS[stat][5](LG) if stat != "fip" else LG_ERA
    return {
        "available": True, "role": "pitcher", "unit": UNIT, "unit_name": "batters faced", "season": YEAR, "n": n,
        "label": f"{n} BF", "enough": enough, "window": window, "windows": wins, "default_window": default, "stat": stat,
        "stats": [{"key": k, "label": STATS[k][0], "group": STATS[k][1],
                   "desc": f"{STATS[k][4]} {'Higher' if STATS[k][3] else 'Lower'} is better.",
                   "tip": f"{STATS[k][4]} {'Higher' if STATS[k][3] else 'Lower'} is better."} for k in ORDER],
        "cards": cards, "format": fmt, "current": cur, "season_value": season, "form": verdict, "form_text": text,
        "form_note": rf.FORM_NOTE, "earlier": before if verdict else None,
        "band": band100 * math.sqrt(100 / window) if verdict else None, "league": lg,
        "league_label": "League average, this season so far", "league_basis": "Every pitcher's batters faced this season so far.",
        "higher_is_better": hib,
        "x": "date" if option == "b" else "bf",
        "games": [i + 1 for i in game_end] if option == "c" else [],
        "window_hint": ("Greyed out: a window needs 30 more batters faced than its size." if option in ("a", "c")
                        else "Greyed out: under 15 appearances."),
        "points": pts,
    }


def build(pid):
    prs = series(pid)
    pre = cum(prs)
    result = {"before": {}, "a": {}, "b": {}, "c": {}}
    for w in rs.WINDOWS:
        for s in ("woba", "xwoba", "k_pct", "bb_pct", "ops"):
            try:
                d = rf.recent_form(conn, LD, pid, window=w, stat=s)
                result["before"][f"{w}:{s}"] = d
            except Exception as e:                                                            # noqa: BLE001
                result["before"][f"{w}:{s}"] = {"available": False, "error": str(e)}
    for opt in ("a", "b", "c"):
        for w in rs.WINDOWS:
            for s in ORDER:
                result[opt][f"{w}:{s}"] = payload(pid, prs, pre, opt, w, s)
    for opt, d in result.items():
        # the plain request (no window) and a request for a window the option does not offer: the default, as the route does
        keyed = {}
        for k, v in d.items():
            keyed[k] = v
        d["default"] = keyed["%d:%s" % (next(iter(keyed.values()))["default_window"], "woba")]
        (OUT / f"payload_{pid}_{opt}.json").write_text(json.dumps(d))
    return prs


if __name__ == "__main__":
    for pid in PIDS:
        prs = build(pid)
        print(pid, len(prs), "BF", len({r["game_id"] for r in prs}), "appearances")
    print("league ERA %.3f cFIP %.3f" % (LG_ERA, C_FIP))
