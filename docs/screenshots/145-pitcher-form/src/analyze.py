"""Pitcher rolling-stat analysis for #145 (findings only). Read-only against a SNAPSHOT copy of a league database.

    python analyze.py SNAPSHOT_LEAGUE_DIR OUT_DIR

Writes OUT_DIR/pitcher_analysis.json (every number quoted in FINDINGS.md) and prints the tables.
Nothing league-specific is hardcoded: the season is the latest stored one, weights come from the league's own
calibration, the league ERA from its own stored pitching lines.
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

LD = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
conn = sqlite3.connect(f"file:{LD}/league.db?mode=ro", uri=True)
conn.row_factory = sqlite3.Row

YEAR = conn.execute("SELECT MAX(year) FROM plate_appearances").fetchone()[0]
WEIGHTS = reader.load_league_woba(LD)
assert WEIGHTS is not None
CONTACT = reader.league_contact_model(conn, WEIGHTS, YEAR)
MODEL = CONTACT.model
assert MODEL is not None
PITCHER_ROLES = (11, 12, 13)
HARD_HIT_MPH = 95.0                       # a common convention; reported, not tuned
LA_GB, LA_FB = 10.0, 25.0                 # ground ball below 10 degrees, fly ball (with pop-ups) from 25


def corr(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else None


# ---------------------------------------------------------------- load every regular-season PA of the season
rows = [dict(r) for r in conn.execute(
    "SELECT pa_id, date, time, game_id, team_id, batter_id, pitcher_id, inning, outs, result, sac, exit_velo, launch_angle "
    "FROM plate_appearances WHERE year = ? AND game_type = ?", (YEAR, reader.REGULAR_SEASON))]
roles = {r[0]: r[1] for r in conn.execute("SELECT player_id, role FROM players")}
rows = [r for r in rows if roles.get(r["pitcher_id"]) in PITCHER_ROLES]       # position players pitching are a handful of PAs
print("PAs", len(rows), "season", YEAR)

# ---------------------------------------------------------------- outs recorded per PA (see FINDINGS.md "FIP accuracy")
OUT_RESULTS = (1, 4, 5)
halves = defaultdict(list)
for r in rows:
    halves[(r["game_id"], r["inning"], r["team_id"])].append(r)
last_inning = {}
for (g, inn, _t) in halves:
    last_inning[g] = max(last_inning.get(g, 0), inn)
for r in rows:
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
        elif inn < last_inning[g] or (grp[-1]["result"] in OUT_RESULTS):
            nxt = 3                                        # a half-inning ends on the third out; only a walk-off ends it earlier
        else:
            nxt = o                                        # the game's last half ended on a non-out PA (walk-off)
        delta = max(0, nxt - o)                            # the outs recorded between this group's PAs and the next group's:
        if delta:                                          # the batter's own, double plays, caught stealing, pickoffs, reached on error
            tgt = outlike or grp                           # not an out at all when a batter reached (fielder's choice, error)
            tgt[-1]["o"] += delta

# ---------------------------------------------------------------- per-PA feature vector
W = WEIGHTS.weights


def feats(r):
    e = rs._events(r)
    f = {"pa": 1, "k": e["k"], "bb": e["bb"], "hbp": e["hbp"], "hr": e["hr"], "ab": e["ab"], "sf": e["sf"], "h": e["h"], "tb": e["tb"],
         "outs": r["o"]}
    f["den"] = e["ab"] + e["bb"] + e["hbp"] + e["sf"]
    f["wnum"] = rs._actual_woba(e, W)
    batted = cq.is_batted(r)
    f["xnum"] = MODEL.predict(r["exit_velo"], r["launch_angle"]) if batted else f["wnum"]
    f["bip"] = int(batted)
    la = r["launch_angle"] if batted else None
    f["gb"] = int(batted and la < LA_GB)
    f["fb"] = int(batted and la >= LA_FB)
    f["hard"] = int(batted and r["exit_velo"] >= HARD_HIT_MPH)
    return f


KEYS = ("pa", "k", "bb", "hbp", "hr", "ab", "sf", "h", "tb", "outs", "den", "wnum", "xnum", "bip", "gb", "fb", "hard")
for r in rows:
    r["f"] = feats(r)


def total(prs):
    t = dict.fromkeys(KEYS, 0.0)
    for r in prs:
        for k in KEYS:
            t[k] += r["f"][k]
    return t


def div(a, b):
    return a / b if b else None


# ---------------------------------------------------------------- league constants (league-internal)
lg = total(rows)
team_ids = {r["team_id"] for r in rows}
q = ("SELECT SUM(er) er, SUM(outs) outs, SUM(r) r FROM pitching_stats WHERE year = ? AND split_id = 1 AND team_id IN (%s)"
     % ",".join(str(t) for t in sorted(team_ids)))
ps = conn.execute(q, (YEAR,)).fetchone()
LG_ERA = 27.0 * ps["er"] / ps["outs"]
LG_RA9 = 27.0 * ps["r"] / ps["outs"]


def fip_raw(t, per="ip"):
    num = 13 * t["hr"] + 3 * (t["bb"] + t["hbp"]) - 2 * t["k"]
    return num / (t["outs"] / 3.0) if per == "ip" else num / t["pa"]


C_FIP = LG_ERA - fip_raw(lg)
LG_OUTS_PER_BF = lg["outs"] / lg["pa"]
print("league: ERA %.3f RA9 %.3f FIPraw %.3f cFIP %.3f outs/BF %.4f" % (LG_ERA, LG_RA9, fip_raw(lg), C_FIP, LG_OUTS_PER_BF))


def fip(t):
    return fip_raw(t) + C_FIP if t["outs"] else None


def fip_perbf(t):
    """The same formula with the league's outs per batter faced in place of the window's own (no innings needed)."""
    num = 13 * t["hr"] + 3 * (t["bb"] + t["hbp"]) - 2 * t["k"]
    return num / (t["pa"] * LG_OUTS_PER_BF / 3.0) + C_FIP


def woba(t): return div(t["wnum"], t["den"])
def xwoba(t): return div(t["xnum"], t["den"])
def k_pct(t): return 100 * div(t["k"], t["pa"])
def bb_pct(t): return 100 * div(t["bb"], t["pa"])
def kbb(t): return k_pct(t) - bb_pct(t)
def hr_pct(t): return 100 * div(t["hr"], t["pa"])
def hr_fb(t): return None if not t["fb"] else 100 * t["hr"] / t["fb"]
def gb_pct(t): return None if not t["bip"] else 100 * t["gb"] / t["bip"]
def hard_pct(t): return None if not t["bip"] else 100 * t["hard"] / t["bip"]
def ops(t):
    obp = div(t["h"] + t["bb"] + t["hbp"], t["ab"] + t["bb"] + t["hbp"] + t["sf"])
    slg = div(t["tb"], t["ab"])
    return None if obp is None or slg is None else obp + slg


STATFN = {"woba": woba, "xwoba": xwoba, "ops": ops, "k_pct": k_pct, "bb_pct": bb_pct, "k_minus_bb": kbb, "hr_pct": hr_pct,
          "hr_per_fb": hr_fb, "gb_pct": gb_pct, "hard_hit_pct": hard_pct, "fip": fip, "fip_per_bf": fip_perbf}
LOWER_BETTER_FOR_PITCHER = {"woba", "xwoba", "ops", "bb_pct", "hr_pct", "hr_per_fb", "hard_hit_pct", "fip", "fip_per_bf"}

# ---------------------------------------------------------------- per-pitcher series (rs.ordered order)
by_pitcher = defaultdict(list)
for r in rows:
    by_pitcher[r["pitcher_id"]].append(r)
for pid in by_pitcher:
    by_pitcher[pid] = rs.ordered(by_pitcher[pid])

result: dict = {"season": YEAR, "league": {"era": LG_ERA, "ra9": LG_RA9, "fip_raw": fip_raw(lg), "c_fip": C_FIP,
                                           "outs_per_bf": LG_OUTS_PER_BF, "pas": len(rows)}}

# ---------------------------------------------------------------- 1. outs accuracy against the stored pitching lines
stored = {r["player_id"]: (r["outs"], r["bf"], r["hra"], r["k"], r["bb"], r["hp"], r["er"], r["gb"], r["fb"]) for r in conn.execute(
    "SELECT player_id, SUM(outs) outs, SUM(bf) bf, SUM(hra) hra, SUM(k) k, SUM(bb) bb, SUM(hp) hp, SUM(er) er, SUM(gb) gb, SUM(fb) fb "
    "FROM pitching_stats WHERE year = ? AND split_id = 1 AND team_id IN (%s) GROUP BY player_id" % ",".join(str(t) for t in sorted(team_ids)),
    (YEAR,))}
cmp_rows = []
simple_err, full_err = [], []
for pid, prs in by_pitcher.items():
    t = total(prs)
    if pid not in stored or stored[pid][0] is None or t["pa"] < 50:
        continue
    s_outs, s_bf = stored[pid][0], stored[pid][1]
    simple = sum(1 for r in prs if r["result"] in OUT_RESULTS)
    cmp_rows.append((pid, t["pa"], s_bf, t["outs"], s_outs, simple))
    full_err.append(t["outs"] - s_outs)
    simple_err.append(simple - s_outs)
tot_s = sum(x[4] for x in cmp_rows)
result["outs_accuracy"] = {
    "pitchers_compared": len(cmp_rows),
    "bf_exact_match": sum(1 for x in cmp_rows if x[1] == x[2]),
    "bf_total_ours": sum(x[1] for x in cmp_rows), "bf_total_stored": sum(x[2] for x in cmp_rows),
    "outs_total_derived": sum(x[3] for x in cmp_rows), "outs_total_stored": tot_s,
    "derived_mean_abs_err_outs": sum(abs(e) for e in full_err) / len(full_err),
    "derived_max_abs_err_outs": max(abs(e) for e in full_err),
    "derived_exact": sum(1 for e in full_err if abs(e) < 0.5),
    "derived_within_3_outs": sum(1 for e in full_err if abs(e) <= 3),
    "batter_outs_only_total": sum(x[5] for x in cmp_rows),
    "batter_outs_only_mean_abs_err": sum(abs(e) for e in simple_err) / len(simple_err),
    "batter_outs_only_bias_outs_per_pitcher": sum(simple_err) / len(simple_err),
    "derived_bias_outs_per_pitcher": sum(full_err) / len(full_err),
    "corr_derived_vs_stored": corr([x[3] for x in cmp_rows], [x[4] for x in cmp_rows]),
}
print("outs accuracy", json.dumps(result["outs_accuracy"], indent=1))

# ---------------------------------------------------------------- 2. season FIP accuracy against ERA (pitchers with 100+ derived IP-equivalents)
fip_cmp = []
for pid, prs in by_pitcher.items():
    t = total(prs)
    if pid in stored and t["outs"] >= 150 and stored[pid][0]:
        era = 27.0 * stored[pid][6] / stored[pid][0]
        # FIP from the STORED counts (the benchmark), and from the plate appearances plus derived outs
        sh, sk, sbb, shp, so = stored[pid][2], stored[pid][3], stored[pid][4], stored[pid][5], stored[pid][0]
        fip_stored = (13 * sh + 3 * (sbb + shp) - 2 * sk) / (so / 3.0)
        fip_cmp.append({"pid": pid, "era": era, "fip_pa": fip(t), "fip_raw_stored": fip_stored, "fip_perbf": fip_perbf(t),
                        "woba": woba(t), "xwoba": xwoba(t), "k_pct": k_pct(t), "kbb": kbb(t), "bf": t["pa"]})
result["season_vs_era"] = {
    "pitchers": len(fip_cmp),
    "corr_era_fip_pa_derived_outs": corr([x["era"] for x in fip_cmp], [x["fip_pa"] for x in fip_cmp]),
    "corr_era_fip_stored_counts": corr([x["era"] for x in fip_cmp], [x["fip_raw_stored"] for x in fip_cmp]),
    "corr_era_fip_per_bf": corr([x["era"] for x in fip_cmp], [x["fip_perbf"] for x in fip_cmp]),
    "corr_era_woba_against": corr([x["era"] for x in fip_cmp], [x["woba"] for x in fip_cmp]),
    "corr_era_xwoba_against": corr([x["era"] for x in fip_cmp], [x["xwoba"] for x in fip_cmp]),
    "corr_era_k_pct": corr([x["era"] for x in fip_cmp], [x["k_pct"] for x in fip_cmp]),
    "corr_era_k_minus_bb": corr([x["era"] for x in fip_cmp], [x["kbb"] for x in fip_cmp]),
    "mean_abs_diff_fip_pa_vs_stored": sum(abs(x["fip_pa"] - (x["fip_raw_stored"] + C_FIP)) for x in fip_cmp) / len(fip_cmp),
}
print("season vs ERA", json.dumps(result["season_vs_era"], indent=1))

# ---------------------------------------------------------------- 3. is the launch-angle class honest? (result 4 = ground out, 5 = air out)
gb_out = [r for r in rows if r["result"] == 4 and cq.is_batted(r)]
air_out = [r for r in rows if r["result"] == 5 and cq.is_batted(r)]
result["launch_class_check"] = {
    "ground_outs": len(gb_out), "ground_outs_la_below_10": sum(1 for r in gb_out if r["launch_angle"] < LA_GB) / len(gb_out),
    "air_outs": len(air_out), "air_outs_la_10_or_more": sum(1 for r in air_out if r["launch_angle"] >= LA_GB) / len(air_out),
    "hr_with_la_25_or_more": (lambda hrs: sum(1 for r in hrs if r["launch_angle"] >= LA_FB) / len(hrs))(
        [r for r in rows if r["result"] == 9 and cq.is_batted(r)]),
    "hr_count": sum(1 for r in rows if r["result"] == 9),
    "bip_with_ev_and_la": sum(1 for r in rows if cq.is_batted(r)),
    "league_gb_pct": gb_pct(lg), "league_hard_hit_pct": hard_pct(lg), "league_hr_per_fb": hr_fb(lg),
}
# stored gb/fb (OOTP's own ground ball / air ball counts) against the launch-angle classes, season totals
sg = [(stored[p][7], stored[p][8], total(by_pitcher[p])) for p in by_pitcher if p in stored and stored[p][7] is not None and total(by_pitcher[p])["pa"] >= 200]
result["launch_class_check"]["corr_stored_gb_share_vs_la_gb_pct"] = corr(
    [g / (g + f) for g, f, _ in sg if g + f], [gb_pct(t) for g, f, t in sg if g + f])
print("launch check", json.dumps(result["launch_class_check"], indent=1))

# ---------------------------------------------------------------- 4. windows: availability under today's rule vs the candidates
MIN_POINTS_TODAY = 30


def window_counts(prs, window):
    n = len(prs)
    if n < window:
        return 0, 0
    days = 0
    for i in range(window - 1, n):
        if i == n - 1 or prs[i + 1]["date"] != prs[i]["date"]:
            days += 1
    games = len({prs[i]["game_id"] for i in range(window - 1, n)})            # windows ending in distinct appearances (approx.)
    ends_game = 0
    for i in range(window - 1, n):
        if i == n - 1 or prs[i + 1]["game_id"] != prs[i]["game_id"]:
            ends_game += 1
    return days, ends_game


groups = {"starters (role 11)": [], "relievers (role 12)": [], "closers (role 13)": []}
for pid, prs in by_pitcher.items():
    groups[{11: "starters (role 11)", 12: "relievers (role 12)", 13: "closers (role 13)"}[roles[pid]]].append(prs)
avail = {}
for name, lst in groups.items():
    lst = [p for p in lst if len(p) >= 25]
    rec = {"pitchers_with_25plus_bf": len(lst),
           "median_bf": sorted(len(p) for p in lst)[len(lst) // 2] if lst else None,
           "median_bf_per_game": sorted(len(p) / len({r["game_id"] for r in p}) for p in lst)[len(lst) // 2] if lst else None}
    for w in rs.WINDOWS:
        today = sum(1 for p in lst if len(p) >= w and window_counts(p, w)[0] >= MIN_POINTS_TODAY)
        opt_a = sum(1 for p in lst if len(p) >= w + MIN_POINTS_TODAY)                     # (a) 30 points = w + 30 BF
        opt_b15 = sum(1 for p in lst if len(p) >= w and window_counts(p, w)[1] >= 15)     # (b) per appearance, >= 15
        rec[f"w{w}"] = {"offered_today": today, "offered_a_w_plus_30_bf": opt_a, "offered_b_15_appearances": opt_b15}
    avail[name] = rec
result["availability"] = avail
print("availability", json.dumps(avail, indent=1))

# ---------------------------------------------------------------- 5. stability: pitchers with 300+ BF, non-overlapping 100-BF chunks
CHUNK = 100
pool = {pid: prs for pid, prs in by_pitcher.items() if len(prs) >= 300}
result["stability_pitchers"] = len(pool)
chunks = {}
for pid, prs in pool.items():
    chunks[pid] = [total(prs[i:i + CHUNK]) for i in range(0, len(prs) - CHUNK + 1, CHUNK)]


def stability(subset):
    out = {}
    for name, fn in STATFN.items():
        same_x, same_y, nx, ny, self_a, self_b = [], [], [], [], [], []
        for pid in subset:
            cs = chunks[pid]
            for j, c in enumerate(cs):
                a, b = fn(c), woba(c)
                if a is not None:
                    same_x.append(a); same_y.append(b)
            for j in range(len(cs) - 1):
                a, nxt_w, nxt_a = fn(cs[j]), woba(cs[j + 1]), fn(cs[j + 1])
                if a is not None:
                    nx.append(a); ny.append(nxt_w)
                    if nxt_a is not None:
                        self_a.append(a); self_b.append(nxt_a)
        out[name] = {"r_with_woba_same_window": corr(same_x, same_y), "r_with_next_window_woba": corr(nx, ny),
                     "r_with_own_next_window": corr(self_a, self_b), "pairs": len(nx)}
    return out


result["stability_all"] = stability(list(pool))
result["stability_starters"] = stability([p for p in pool if roles[p] == 11])
result["stability_relievers"] = stability([p for p in pool if roles[p] != 11])
result["stability_counts"] = {"all": len(pool), "starters": sum(1 for p in pool if roles[p] == 11),
                              "relievers": sum(1 for p in pool if roles[p] != 11)}
# sample size effect: the same table at 25 and 50 BF would be noisier; report the spread of each stat at 100 BF
spread = {}
for name, fn in STATFN.items():
    vals = [fn(c) for cs in chunks.values() for c in cs]
    vals = [v for v in vals if v is not None]
    m = sum(vals) / len(vals)
    spread[name] = {"mean": m, "sd_across_100bf_windows": math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals))}
result["spread_100bf"] = spread
print("stability counts", result["stability_counts"])
for label in ("stability_all", "stability_starters", "stability_relievers"):
    print(label)
    for name, v in result[label].items():
        print("  %-14s same %6s  next %6s  own-next %6s" % (name, *(("%.2f" % v[k]) if v[k] is not None else "-" for k in
              ("r_with_woba_same_window", "r_with_next_window_woba", "r_with_own_next_window"))))

# ---------------------------------------------------------------- 6. league-internal SIERA-like fit with a holdout (pitcher level)
# Target: runs prevention (ER per 27 outs, stored). Features from the plate appearances. Train on even pitcher ids, test on odd.
feat_rows = []
for pid, prs in by_pitcher.items():
    t = total(prs)
    if pid in stored and stored[pid][0] and t["bip"] >= 100 and t["outs"] >= 150:
        era = 27.0 * stored[pid][6] / stored[pid][0]
        pa = t["pa"]
        so, bb = t["k"] / pa, (t["bb"] + t["hbp"]) / pa
        ngb = (t["gb"] - t["fb"]) / pa
        feat_rows.append({"pid": pid, "y": era, "w": stored[pid][0],
                          "x": [1.0, so, bb, ngb, so * so, bb * bb, ngb * ngb, so * bb, so * ngb, bb * ngb, t["hr"] / pa],
                          "fip": fip(t), "woba": woba(t), "k": t["k"], "bb": t["bb"], "gb": stored[pid][7], "fb": stored[pid][8], "bf": pa})


def solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[p] = M[p], M[i]
        if abs(M[i][i]) < 1e-12:
            return None
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            for c in range(i, n + 1):
                M[r][c] -= f * M[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def wls(rows_, cols, ridge=1e-9):
    k = len(cols)
    A = [[sum(r["w"] * r["x"][a] * r["x"][b] for r in rows_) + (ridge if a == b else 0) for b in cols] for a in cols]
    b = [sum(r["w"] * r["x"][a] * r["y"] for r in rows_) for a in cols]
    return solve(A, b)


train = [r for r in feat_rows if r["pid"] % 2 == 0]
test = [r for r in feat_rows if r["pid"] % 2 == 1]


def r2(ys, preds, ws):
    m = sum(w * y for w, y in zip(ws, ys)) / sum(ws)
    ss_t = sum(w * (y - m) ** 2 for w, y in zip(ws, ys))
    return 1 - sum(w * (y - p) ** 2 for w, y, p in zip(ws, ys, preds)) / ss_t


def eval_set(rows_, pred):
    ys = [r["y"] for r in rows_]
    ws = [r["w"] for r in rows_]
    return r2(ys, [pred(r) for r in rows_], ws)


cols_full = list(range(11))
cols_small = [0, 1, 2, 3]
coef_full = wls(train, cols_full, ridge=1e-6)
coef_small = wls(train, cols_small)
coef_fip = wls([dict(r, x=[1.0, r["fip"]]) for r in train], [0, 1])
coef_woba = wls([dict(r, x=[1.0, r["woba"]]) for r in train], [0, 1])
from statsplusplus.utils.sabermetrics import siera as siera_published      # the project's published-coefficient SIERA (not league-internal)
pub = []
for r in test:
    pub.append(siera_published(r["k"], r["bb"], r["gb"], r["fb"], r["bf"]))
test_pub = [r for r, v in zip(test, pub) if v is not None]
pub = [v for v in pub if v is not None]
result["siera_like_fit"] = {
    "train_pitchers": len(train), "test_pitchers": len(test),
    "holdout_r2_vs_era_fip_as_is": eval_set(test, lambda r: r["fip"]),
    "holdout_r2_vs_era_fip_refit_linear": eval_set(test, lambda r: coef_fip[0] + coef_fip[1] * r["fip"]),
    "holdout_r2_vs_era_woba_against_refit_linear": eval_set(test, lambda r: coef_woba[0] + coef_woba[1] * r["woba"]),
    "holdout_r2_vs_era_k_bb_netgb_linear": eval_set(test, lambda r: sum(c * r["x"][i] for c, i in zip(coef_small, cols_small))),
    "holdout_r2_vs_era_siera_like_full_fit": eval_set(test, lambda r: sum(c * r["x"][i] for c, i in zip(coef_full, cols_full))),
    "holdout_r2_published_siera_stored_gb_fb": eval_set(test_pub, lambda r: pub[test_pub.index(r)]) if pub else None,
    "published_siera_pitchers": len(pub),
}
print("siera-like", json.dumps(result["siera_like_fit"], indent=1))

(OUT / "pitcher_analysis.json").write_text(json.dumps(result, indent=1, default=float))
print("wrote", OUT / "pitcher_analysis.json")
