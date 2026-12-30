"""DB queries for the web dashboard — state helpers and league-level queries.

Team queries: web/team_queries.py
Player queries: web/player_queries.py
Percentiles: web/percentiles.py

Note: query functions use sqlite3.Row access. Integer indexing (r[0]) still works
of sqlite3.Row. This is intentional — these functions use positional indexing (r[0],
r[1], etc.) for performance. Do not change without updating all index references.
"""

import os, sys, json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))
from statsplusplus.data import evaluation_store as store
from statsplusplus.utils.positions import display_pos as _display_pos
from statsplusplus.utils.formatting import money_unit
from statsplusplus.config.ratings import norm as _norm_raw, norm_floor as _norm_floor_raw
from web_league_context import get_db, get_cfg, team_abbr_map, team_names_map, pos_order, year, mlb_team_ids, level_map, get_eval_ctx
from statsplusplus.utils.positions import ROLE_MAP
from statsplusplus import presentation as _pres

# Wrap norm functions to use the request-scoped scale
def _norm(val):
    return _norm_raw(val, get_cfg().ratings_scale)

def _norm_floor(val, floor=20):
    return _norm_floor_raw(val, get_cfg().ratings_scale, floor)


from web_league_context import dev_cell as _dev_cell  # shared dev-speed cell builder
from web_league_context import outcome_chips as _outcome_chips  # the list chip (chip C, finalization §5m)

# Legacy module-level aliases — used by app.py and re-export consumers.
# These are properties that re-evaluate each access via get_cfg().
class _DynMap:
    """Lazy proxy so `queries.TEAM_NAMES[tid]` still works in request context."""
    def __init__(self, fn): self._fn = fn
    def get(self, k, d=None): return self._fn().get(k, d)
    def __getitem__(self, k): return self._fn()[k]
    def __contains__(self, k): return k in self._fn()
    def keys(self): return self._fn().keys()
    def values(self): return self._fn().values()
    def items(self): return self._fn().items()

TEAM_ABBR = _DynMap(team_abbr_map)
TEAM_NAMES = _DynMap(team_names_map)


# ── state helpers ────────────────────────────────────────────────────────

def get_state(force=False):
    cfg = get_cfg()
    if force:
        cfg.reload()
    with open(cfg.state_path) as f:
        return json.load(f)


def get_my_team_id():
    return get_cfg().my_team_id


def get_my_team_abbr():
    cfg = get_cfg()
    return cfg.team_abbr(cfg.my_team_id)


def set_my_team(team_id):
    cfg = get_cfg()
    state = get_state()
    state["my_team_id"] = team_id
    with open(cfg.state_path, "w") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    cfg.reload()


# ── league-level queries ────────────────────────────────────────────────

def _get_prospect_eval_date():
    """Get the most recent prospect_fv eval_date, cached per request."""
    from flask import g as _g, has_request_context as _hrc
    if _hrc() and hasattr(_g, "_pf_eval_date_cache"):
        return _g._pf_eval_date_cache
    conn = get_db()
    ed = store.latest_prospect_date(conn)
    if _hrc():
        _g._pf_eval_date_cache = ed
    return ed


def _get_surplus_eval_date():
    """Get the most recent player_surplus eval_date, cached per request."""
    from flask import g as _g, has_request_context as _hrc
    if _hrc() and hasattr(_g, "_ps_eval_date_cache"):
        return _g._ps_eval_date_cache
    conn = get_db()
    ed = store.latest_surplus_date(conn)
    if _hrc():
        _g._ps_eval_date_cache = ed
    return ed


_ETA_BASE = {"MLB": 0, "AAA": 1, "AA": 2, "A": 3,
             "A-Short": 4, "Rookie": 4, "USL": 5, "DSL": 5, "Intl": 5}

def _calc_eta(level, ovr, pot):
    """ETA in calendar year. Pull forward if Ovr already MLB-viable (≥45)."""
    base = _ETA_BASE.get(level, 3)
    if ovr and ovr >= 45 and base > 0:
        base = max(base - 1, 0)
    return year() + base

def get_top_prospects(n=100):
    conn = get_db()
    ed = _get_prospect_eval_date()

    _abbr = team_abbr_map()
    _names = team_names_map()
    _po = pos_order()
    mlb_tids = mlb_team_ids()
    rows = conn.execute("""
        SELECT p.name, p.age, COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) as org_id,
               pf.fv, pf.fv_str, pf.bucket,
               pf.level, pf.prospect_surplus, p.pos, p.player_id,
               r.height, r.bats, r.throws, r.ovr, r.pot,
               r.composite_score, r.ceiling_score, NULL,
               ds.available, ds.css_class, ds.label, ds.confidence, ds.z,
               pf.fv_continuous, pf.bust_pct, pf.fv_if_works
        FROM prospect_fv pf
        JOIN players p ON pf.player_id=p.player_id
        LEFT JOIN latest_ratings r ON pf.player_id=r.player_id
        LEFT JOIN dev_speed ds ON pf.player_id=ds.player_id AND ds.eval_date=pf.eval_date
        WHERE pf.eval_date=?
    """, (ed,)).fetchall()

    rows = [r for r in rows if r[2] in mlb_tids]

    def sort_key(r):
        # FV tier, then continuous FV (the order the grade is built from), then surplus
        return (-r[3], -(r[23] if r[23] is not None else 0), -(r[7] or 0))

    rows = sorted(rows, key=sort_key)[:n]

    def fmt_ht(cm):
        if not cm: return ""
        ft = int(cm / 30.48)
        inch = round((cm % 30.48) / 2.54)
        return f"{ft}'{inch}\""

    return _outcome_chips([{"rank": i + 1, "name": r[0], "age": r[1],
             "team": _abbr.get(r[2], "FA"), "tid": r[2],
             "team_name": _names.get(r[2], ""),
             "fv": r[3], "fv_str": r[4],
             "bucket": _display_pos(r[5], r[8]), "level": r[6],
             "pos_order": _po.get(_display_pos(r[5], r[8]), 99),
             "surplus": round(r[7]) if r[7] else 0,
             "pid": r[9],
             "eta": _calc_eta(r[6], r[13], r[14]),
             "height": fmt_ht(r[10]),
             "bats": r[11] or "", "throws": r[12] or "",
             "composite_score": r[15], "ceiling_score": r[16],
             "bust_pct": r[24], "fv_if_works": r[25], "fv_continuous": r[23],
             "upside": _pres.upside_risk(r[25], r[23]),
             "dev": _dev_cell(r, 18)}
            for i, r in enumerate(rows)])


def _build_league_team_sets():
    """Build team sets per league dynamically from config.leagues."""
    cfg = get_cfg()
    result = {}
    for lg in cfg.leagues:
        tids = set()
        for div_tids in lg["divisions"].values():
            tids.update(div_tids)
        result[lg["short"]] = tids
    return result


def _build_batting_leaders(rows, pa_qual, n=5):
    """Build stat leader panels from a list of batting rows."""
    _abbr = team_abbr_map()
    def top(rows, key, fmt, n=n, low=False, qual=False):
        pool = [(r, key(r)) for r in rows if key(r) is not None and (not qual or (r[12] or 0) >= pa_qual)]
        pool.sort(key=lambda x: x[1], reverse=not low)
        return [{"pid": r[0], "name": r[1], "team": _abbr.get(r[2], "?"),
                 "tid": r[2], "val": fmt(v)} for r, v in pool[:n]]
    return {
        "AVG": top(rows, lambda r: r[4]/r[3] if r[3] else None, lambda v: f"{v:.3f}", qual=True),
        "HR":  top(rows, lambda r: r[7], str),
        "RBI": top(rows, lambda r: r[8], str),
        "SB":  top(rows, lambda r: r[11], str),
        "OPS": top(rows, lambda r: ((r[4]+r[9]+(r[15] or 0))/r[12] + (r[4]+r[5]+2*r[6]+3*r[7])/r[3]) if r[3] and r[12] and (r[12] or 0) >= pa_qual else None,
                    lambda v: f"{v:.3f}", qual=True),
        "WAR": top(rows, lambda r: r[13], lambda v: f"{v:.1f}"),
    }


def get_batting_leaders(yr=None):
    """Top 5 per stat, keyed by 'All' + each league short name.

    Rate-stat panels (AVG, OPS) are gated by a games-scaled qualifier
    (``pa_qual`` = 3.1 PA/team-game) so they stay meaningful all season.
    Counting-stat panels (HR, RBI, SB, WAR) are ungated — a home-run
    leaderboard should not require a full-season plate-appearance minimum.
    No playing-time floor is applied to the row set; the qualifier is the
    only gate, and the top-N selector ignores NULL values.
    """
    yr = yr or year()
    conn = get_db()
    tip = conn.execute("SELECT AVG(ip) FROM team_pitching_stats WHERE year=? AND split_id=1",
                       (yr,)).fetchone()
    team_g = round(tip[0] / 9) if tip and tip[0] else 0
    pa_qual = round(3.1 * team_g)
    rows = conn.execute("""
        SELECT p.player_id, p.name, p.team_id,
               b.ab, b.h, b.d, b.t, b.hr, b.rbi, b.bb, b.k, b.sb, b.pa, b.war, b.r, b.hbp
        FROM mlb_batting_stats b JOIN players p ON b.player_id=p.player_id
        WHERE b.year=? AND b.split_id=1
        ORDER BY b.war DESC
    """, (yr,)).fetchall()
    league_sets = _build_league_team_sets()
    result = {"All": _build_batting_leaders(rows, pa_qual)}
    for lg_short, tids in league_sets.items():
        result[lg_short] = _build_batting_leaders([r for r in rows if r[2] in tids], pa_qual)
    return result


def _build_pitching_leaders(rows, ip_qual, n=5):
    """Build stat leader panels from a list of pitching rows."""
    _abbr = team_abbr_map()
    ip_ok = lambda r: (r[3] or 0) >= ip_qual
    def top(rows, key, fmt, n=n, low=False, qual=False):
        pool = [(r, key(r)) for r in rows if key(r) is not None and (not qual or ip_ok(r))]
        pool.sort(key=lambda x: x[1], reverse=not low)
        return [{"pid": r[0], "name": r[1], "team": _abbr.get(r[2], "?"),
                 "tid": r[2], "val": fmt(v)} for r, v in pool[:n]]
    return {
        "ERA":  top(rows, lambda r: r[4] if ip_ok(r) else None, lambda v: f"{v:.2f}", low=True, qual=True),
        "W":    top(rows, lambda r: r[7], str),
        "K":    top(rows, lambda r: r[5], str),
        "SV":   top(rows, lambda r: r[9] if r[9] else None, str),
        "WHIP": top(rows, lambda r: (r[6]+r[11])/r[3] if ip_ok(r) and r[3] else None,
                     lambda v: f"{v:.2f}", low=True, qual=True),
        "WAR":  top(rows, lambda r: r[10], lambda v: f"{v:.1f}"),
    }


def get_pitching_leaders(yr=None):
    """Top 5 per stat, keyed by 'All' + each league short name.

    Rate-stat panels (ERA, WHIP) are gated by a games-scaled qualifier
    (``ip_qual`` = 1.0 IP/team-game). Counting-stat panels (W, K, SV, WAR) are
    ungated — a saves leaderboard should not require a full-season innings
    minimum. No playing-time floor is applied to the row set; the qualifier is
    the only gate, and the top-N selector ignores NULL values.
    """
    yr = yr or year()
    conn = get_db()
    tip = conn.execute("SELECT AVG(ip) FROM team_pitching_stats WHERE year=? AND split_id=1",
                       (yr,)).fetchone()
    team_g = round(tip[0] / 9) if tip and tip[0] else 0
    ip_qual = round(1.0 * team_g)
    rows = conn.execute("""
        SELECT p.player_id, p.name, p.team_id,
               ps.ip, ps.era, ps.k, ps.bb, ps.w, ps.l, ps.sv, ps.war, ps.ha, ps.hld
        FROM mlb_pitching_stats ps JOIN players p ON ps.player_id=p.player_id
        WHERE ps.year=? AND ps.split_id=1
        ORDER BY ps.war DESC
    """, (yr,)).fetchall()
    league_sets = _build_league_team_sets()
    result = {"All": _build_pitching_leaders(rows, ip_qual)}
    for lg_short, tids in league_sets.items():
        result[lg_short] = _build_pitching_leaders([r for r in rows if r[2] in tids], ip_qual)
    return result


# Stat sets offered by the Advanced (scatter/distribution) tab. Order defines the
# dropdown order; the first entry is the default stat shown in the 1D view.
SCATTER_HITTER_STATS = ["OPS", "AVG", "OBP", "SLG", "ISO", "HR", "SB",
                        "BB%", "K%", "WAR", "Comp", "Surplus"]
SCATTER_PITCHER_STATS = ["ERA", "FIP", "WHIP", "K/9", "BB/9", "HR/9", "HR/FB%", "K/BB",
                         "IP", "WAR", "Comp"]

# Current (not potential) tool ratings offered as scatter axes — grouped under a
# "Ratings" optgroup in the UI, distinct from the stat axes above. Served
# normalized to the 20-80 scale (via _norm) so the axis is scale-consistent
# across leagues. The "ratings vs stats" view (e.g. Stuff × K/9) uses the 2D
# regression + r² to show how well a tool tracks production league-wide.
SCATTER_HITTER_RATINGS = ["Contact", "Power", "Eye", "Gap", "Speed"]
SCATTER_PITCHER_RATINGS = ["Stuff", "Movement", "Control", "Stamina"]

# Better-direction per axis key: "high" = higher is better, "low" = lower is
# better, "neutral" = directionless (a scale/volume stat with no good/bad end).
# Drives the chart's good-zone gradient and the goodness-oriented r sign. Single
# source of truth — keys match the *_STATS / *_RATINGS lists above. Anything not
# listed is treated as neutral (no gradient, no r-flip).
SCATTER_STAT_DIRECTION = {
    # Hitter stats
    "OPS": "high", "AVG": "high", "OBP": "high", "SLG": "high", "ISO": "high",
    "HR": "high", "SB": "high", "BB%": "high", "K%": "low", "WAR": "high",
    "Comp": "neutral", "Surplus": "high",
    # Pitcher stats
    "ERA": "low", "FIP": "low", "WHIP": "low", "K/9": "high", "BB/9": "low",
    "HR/9": "low", "HR/FB%": "low", "K/BB": "high", "IP": "neutral",
    # Ratings (all higher = better)
    "Contact": "high", "Power": "high", "Eye": "high", "Gap": "high", "Speed": "high",
    "Stuff": "high", "Movement": "high", "Control": "high", "Stamina": "high",
}


def get_scatter_data(yr=None, season=None):
    """League-wide per-player stat points for the Advanced scatter/distribution tab.

    Returns ``{"hitters": [...], "pitchers": [...], "hitter_stats": [...],
    "pitcher_stats": [...]}`` where each player point is a dict of the stat
    values (keys match the *_STATS lists) plus name/team/mine. Only MLB-level
    players who clear the same games-scaled qualifier used by the leaders panels
    are included (hitters 3.1 PA/team-game, pitchers 1.0 IP/team-game). "mine" is
    1 when the player's org matches ``my_team_id``. Pure display data — no eval.

    ``season`` picks the season when the league has batted-ball aggregates (the
    default is the newest season in them): the stats follow it where the stat
    tables have that year, and ``batted_ball_queries`` adds the batted-ball
    metrics. Without aggregates the data is the newest stat year, as before.
    """
    yr = yr or year()
    conn = get_db()
    _abbr = team_abbr_map()
    my_tid = get_my_team_id()

    def _rt(v):
        """Normalize a raw tool rating to the 20-80 scale; None when unrated."""
        return _norm(v) if v is not None else None
    import batted_ball_queries as _bbq
    # Use the latest year that actually HAS stats, not the state game-year — in
    # the offseason the current season (e.g. 2035) is unplayed, so year() points
    # at an empty year. Fall back to the newest year present in the stat tables.
    row = conn.execute("SELECT MAX(year) FROM mlb_batting_stats").fetchone()
    stat_bat_yr = row[0] if row and row[0] else yr
    row = conn.execute("SELECT MAX(year) FROM mlb_pitching_stats").fetchone()
    stat_pit_yr = row[0] if row and row[0] else yr
    latest_stats_yr = stat_bat_yr
    # With batted-ball aggregates the stepper may choose another season; the default is the newest STAT season (the aggregate is
    # built in the background and can lag), so the existing metrics never move back a year.
    agg_years = _bbq.seasons(conn)
    stepper = _bbq.stepper_seasons(agg_years, latest_stats_yr)
    if not agg_years:
        season = None
    elif season not in stepper:
        season = latest_stats_yr
    if season is not None:                                  # its own stat line (none when the tables lack the year)
        stat_bat_yr = stat_pit_yr = season
    # Today's roster filter (level 1) only fits today's season; an earlier season shows everyone who played in it.
    level_sql = "AND p.level='1'" if stat_bat_yr == latest_stats_yr else ""
    tip = conn.execute(
        "SELECT AVG(ip) FROM team_pitching_stats WHERE year=? AND split_id=1", (stat_pit_yr,)
    ).fetchone()
    team_g = round(tip[0] / 9) if tip and tip[0] else 0
    pa_qual = max(1, round(3.1 * team_g))
    ip_qual = max(1, round(1.0 * team_g))
    # Server sends a LOWER floor than the qualified mark so the client slider can
    # loosen the threshold (show part-time players) or tighten it to qualified.
    pa_floor = max(1, round(0.5 * team_g))   # ~ half the qualified PA
    ip_floor = max(1, round(0.2 * team_g))   # ~ a fifth of the qualified IP

    # Hitters — aggregate per player (SUM across stints so a mid-season trade is
    # one row with full-season totals, not one row per team). Rates are recomputed
    # from the summed components, not averaged across stints.
    _POS = {1: 'P', 2: 'C', 3: '1B', 4: '2B', 5: '3B', 6: 'SS', 7: 'LF', 8: 'CF', 9: 'RF', 10: 'DH'}
    # The Surplus axis reads in the league's unit (millions or thousands).
    _surplus_div = {"M": 1e6, "K": 1e3}[money_unit(get_eval_ctx().league_minimum)]
    ps_ed = _get_surplus_eval_date()
    hrows = conn.execute(f"""
        SELECT b.player_id, p.name, p.team_id, p.pos,
               COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) AS org,
               SUM(b.pa) pa, SUM(b.ab) ab, SUM(b.h) h, SUM(b.d) d, SUM(b.t) t,
               SUM(b.hr) hr, SUM(b.bb) bb, SUM(b.k) k, SUM(b.sb) sb,
               SUM(b.hbp) hbp, SUM(b.sf) sf, SUM(b.war) war,
               pe.ovr AS composite, pe.surplus,
               r.cntct, r.pow, r.eye, r.gap, r.speed
        FROM mlb_batting_stats b
        JOIN players p ON p.player_id = b.player_id
        LEFT JOIN player_surplus pe ON pe.player_id = b.player_id AND pe.eval_date = ?
        LEFT JOIN latest_ratings r ON r.player_id = b.player_id
        WHERE b.year=? AND b.split_id=1 {level_sql}
        GROUP BY b.player_id
        HAVING SUM(b.pa) >= ?
    """, (ps_ed, stat_bat_yr, pa_floor)).fetchall()
    hitters = []
    for r in hrows:
        pa = r["pa"] or 0
        ab = r["ab"] or 0
        if pa < 1 or ab < 1:
            continue
        h = r["h"] or 0
        s1 = h - (r["d"] or 0) - (r["t"] or 0) - (r["hr"] or 0)
        tb = s1 + 2*(r["d"] or 0) + 3*(r["t"] or 0) + 4*(r["hr"] or 0)
        avg = h / ab
        obp = (h + (r["bb"] or 0) + (r["hbp"] or 0)) / pa
        slg = tb / ab
        hitters.append({
            "pid": r["player_id"],
            "name": r["name"], "team": _abbr.get(r["team_id"], "?"),
            "pos": _POS.get(r["pos"], "?"),
            "mine": 1 if r["org"] == my_tid else 0, "pt": pa,
            "OPS": round(obp + slg, 3),
            "AVG": round(avg, 3), "OBP": round(obp, 3), "SLG": round(slg, 3),
            "ISO": round(slg - avg, 3),
            "HR": r["hr"] or 0, "SB": r["sb"] or 0,
            "BB%": round(100 * (r["bb"] or 0) / pa, 1),
            "K%": round(100 * (r["k"] or 0) / pa, 1),
            "WAR": round(r["war"] or 0, 1),
            "Comp": r["composite"],
            "Surplus": round(r["surplus"] / _surplus_div, 1) if r["surplus"] is not None else None,
            # Current tool ratings, normalized to 20-80 (None when unrated).
            "Contact": _rt(r["cntct"]), "Power": _rt(r["pow"]), "Eye": _rt(r["eye"]),
            "Gap": _rt(r["gap"]), "Speed": _rt(r["speed"]),
        })

    # Pitchers — aggregate per player (SUM across stints); ERA and all rates
    # recomputed from summed er/outs/ip, not averaged. FIP C ~3.10.
    FIP_C = 3.10
    prows = conn.execute(f"""
        SELECT ps.player_id, p.name, p.team_id, p.role,
               COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) AS org,
               SUM(ps.ip) ip, SUM(ps.outs) outs, SUM(ps.er) er, SUM(ps.k) k,
               SUM(ps.bb) bb, SUM(ps.ha) ha, SUM(ps.hra) hra, SUM(ps.fb) fb,
               SUM(ps.gs) gs, SUM(ps.g) g,
               SUM(ps.war) war, SUM(ps.ra9war) ra9war, pe.ovr AS composite,
               r.stf, r.mov, r.ctrl, r.stm
        FROM mlb_pitching_stats ps
        JOIN players p ON p.player_id = ps.player_id
        LEFT JOIN player_surplus pe ON pe.player_id = ps.player_id AND pe.eval_date = ?
        LEFT JOIN latest_ratings r ON r.player_id = ps.player_id
        WHERE ps.year=? AND ps.split_id=1 {level_sql}
        GROUP BY ps.player_id
        HAVING SUM(ps.ip) >= ?
    """, (ps_ed, stat_pit_yr, ip_floor)).fetchall()
    pitchers = []
    for r in prows:
        # Prefer precise innings from outs; fall back to stored ip.
        outs = r["outs"] or 0
        ip = (outs / 3.0) if outs else (r["ip"] or 0)
        if ip < 1:
            continue
        g = r["g"] or 0
        gs = r["gs"] or 0
        # SP = starts a majority of appearances (usage split, not raw role).
        is_sp = (gs > 0 and gs / g > 0.5) if g > 0 else (str(r["role"]) == '11')
        k = r["k"] or 0
        bb = r["bb"] or 0
        hra = r["hra"] or 0
        er = r["er"] or 0
        war = r["war"] or 0
        if r["ra9war"] is not None:
            war = (war + r["ra9war"]) / 2
        era = (er * 9.0 / ip) if ip else 0
        pitchers.append({
            "pid": r["player_id"],
            "name": r["name"], "team": _abbr.get(r["team_id"], "?"),
            "pos": "SP" if is_sp else "RP",
            "mine": 1 if r["org"] == my_tid else 0, "pt": round(ip, 1),
            "ERA": round(era, 2),
            "FIP": round((13 * hra + 3 * bb - 2 * k) / ip + FIP_C, 2),
            "WHIP": round(((r["ha"] or 0) + bb) / ip, 2),
            "K/9": round(9 * k / ip, 1), "BB/9": round(9 * bb / ip, 1),
            "HR/9": round(9 * hra / ip, 1),
            "HR/FB%": round(100 * hra / r["fb"], 1) if r["fb"] else None,
            "K/BB": round(k / bb, 1) if bb else round(float(k), 1),
            "IP": round(ip, 1), "WAR": round(war, 1),
            "Comp": r["composite"],
            # Current tool ratings, normalized to 20-80 (None when unrated).
            "Stuff": _rt(r["stf"]), "Movement": _rt(r["mov"]),
            "Control": _rt(r["ctrl"]), "Stamina": _rt(r["stm"]),
        })

    # League-average reference values per axis key (for the optional "League avg"
    # reference line). Sourced from league_averages.json — only the keys it
    # actually carries; everything else (ratings, K/9, counting stats) has no
    # league-average entry and the line simply won't draw for those axes.
    lgavg = {}
    try:
        from web_league_context import league_averages as _load_la
        _la = _load_la() or {}
        _b = _la.get("batting", {})
        _p = _la.get("pitching", {})
        _m = {
            "OPS": _b.get("ops"), "AVG": _b.get("avg"), "OBP": _b.get("obp"),
            "SLG": _b.get("slg"), "ISO": _b.get("iso"), "BB%": _b.get("bb_pct"),
            "K%": _b.get("k_pct"),
            "ERA": _p.get("era"), "FIP": _p.get("fip"),
        }
        lgavg = {k: round(v, 3) for k, v in _m.items() if v is not None}
    except Exception:
        lgavg = {}

    if stat_bat_yr != latest_stats_yr:     # league_averages.json is the newest season's: no league line for an earlier one
        lgavg = {}
    data = {
        "hitters": hitters, "pitchers": pitchers,
        "hitter_stats": SCATTER_HITTER_STATS, "pitcher_stats": SCATTER_PITCHER_STATS,
        "hitter_ratings": SCATTER_HITTER_RATINGS, "pitcher_ratings": SCATTER_PITCHER_RATINGS,
        "direction": SCATTER_STAT_DIRECTION,
        "lgavg": lgavg,
        "hitter_pos": ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"],
        "pitcher_pos": ["SP", "RP"],
        "pa_qual": pa_qual, "ip_qual": ip_qual,
        "pa_floor": pa_floor, "ip_floor": ip_floor,
        "stats_season": stat_bat_yr if hitters or pitchers else None,
    }
    if season is not None:
        _bbq.add_batted_ball(conn, data, season, _abbr, my_tid, _POS, agg_years, stepper)
    return data


def search_players(query):
    """League-wide player search. Returns up to 15 matches (MLB first, then prospects)."""
    if not query or len(query) < 2:
        return []
    conn = get_db()
    _abbr = team_abbr_map()
    _lm = level_map()
    _pm = {str(k): v for k, v in get_cfg().pos_map.items()}
    pf_ed = _get_prospect_eval_date()
    ps_ed = _get_surplus_eval_date()
    like = f"%{query}%"
    rows = conn.execute("""
        SELECT p.player_id, p.name, p.age, p.level,
               COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) AS org_id,
               r.ovr, pf.fv, COALESCE(pf.bucket, ps.bucket) AS bucket, p.pos,
               r.composite_score
        FROM players p
        LEFT JOIN latest_ratings r ON p.player_id = r.player_id
        LEFT JOIN prospect_fv pf ON p.player_id = pf.player_id AND pf.eval_date = ?
        LEFT JOIN player_surplus ps ON p.player_id = ps.player_id AND ps.eval_date = ?
        WHERE p.name LIKE ?
        ORDER BY (CASE WHEN p.level = '1' THEN 0 ELSE 1 END),
                 COALESCE(r.composite_score, r.ovr, 0) DESC
        LIMIT 15
    """, (pf_ed, ps_ed, like)).fetchall()
    return [{"pid": r[0], "name": r[1], "age": r[2],
             "level": _lm.get(str(r[3]), str(r[3])),
             "team": _abbr.get(r[4], "FA"),
             "ovr": r[9] if r[9] is not None else r[5],
             "fv": r[6],
             "pos": _display_pos(r[7], r[8]) if r[7] else _pm.get(str(r[8]), "?")}
            for r in rows]


def get_all_prospects():
    """All FV≥40 prospects for by-team/by-position views."""
    conn = get_db()
    ed = _get_prospect_eval_date()

    _abbr = team_abbr_map()
    _names = team_names_map()
    _po = pos_order()
    mlb_tids = mlb_team_ids()
    rows = conn.execute("""
        SELECT p.name, p.age, COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) as org_id,
               pf.fv, pf.fv_str, pf.bucket,
               pf.level, pf.prospect_surplus, p.pos, p.player_id,
               r.height, r.bats, r.throws, r.ovr, r.pot,
               r.composite_score, r.ceiling_score, NULL,
               ds.available, ds.css_class, ds.label, ds.confidence, ds.z,
               pf.fv_continuous, pf.bust_pct, pf.fv_if_works
        FROM prospect_fv pf
        JOIN players p ON pf.player_id=p.player_id
        LEFT JOIN latest_ratings r ON pf.player_id=r.player_id
        LEFT JOIN dev_speed ds ON pf.player_id=ds.player_id AND ds.eval_date=pf.eval_date
        WHERE pf.eval_date=? AND pf.fv >= 40
    """, (ed,)).fetchall()

    rows = [r for r in rows if r[2] in mlb_tids]

    def sort_key(r):
        # FV tier, then continuous FV (the order the grade is built from), then surplus
        return (-r[3], -(r[23] if r[23] is not None else 0), -(r[7] or 0))

    rows = sorted(rows, key=sort_key)

    def fmt_ht(cm):
        if not cm: return ""
        ft = int(cm / 30.48)
        inch = round((cm % 30.48) / 2.54)
        return f"{ft}'{inch}\""

    return _outcome_chips([{"name": r[0], "age": r[1],
             "team": _abbr.get(r[2], "FA"), "tid": r[2],
             "team_name": _names.get(r[2], ""),
             "fv": r[3], "fv_str": r[4],
             "bucket": _display_pos(r[5], r[8]), "level": r[6],
             "pos_order": _po.get(_display_pos(r[5], r[8]), 99),
             "surplus": round(r[7]) if r[7] else 0,
             "pid": r[9],
             "eta": _calc_eta(r[6], r[13], r[14]),
             "height": fmt_ht(r[10]),
             "bats": r[11] or "", "throws": r[12] or "",
             "composite_score": r[15], "ceiling_score": r[16],
             "bust_pct": r[24], "fv_if_works": r[25], "fv_continuous": r[23],
             "upside": _pres.upside_risk(r[25], r[23]),
             "dev": _dev_cell(r, 18)}
            for r in rows])


def get_prospect_summary(pid):
    """Prospect side-panel data: ratings, FV, surplus, scouting summary."""
    conn = get_db()
    ed = _get_prospect_eval_date()

    pf = conn.execute("""
        SELECT pf.fv, pf.fv_str, pf.bucket, pf.level, pf.prospect_surplus,
               p.name, p.age,
               COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id),
               p.role
        FROM prospect_fv pf JOIN players p ON pf.player_id=p.player_id
        WHERE pf.eval_date=? AND pf.player_id=?
    """, (ed, pid)).fetchone()
    if not pf:
        return None

    fv, fv_str, bucket, level, surplus, name, age, tid, role = pf

    r = conn.execute("SELECT * FROM latest_ratings WHERE player_id=?", (pid,)).fetchone()
    if not r:
        return None
    cols = [d[0] for d in conn.execute("SELECT * FROM latest_ratings LIMIT 0").description]
    rd = dict(zip(cols, r))

    is_pitcher = bucket in ('SP', 'RP')

    ovr_val = rd.get("ovr")
    pot_val = rd.get("pot")

    out = {
        "pid": pid, "name": name, "age": age, "bucket": bucket, "level": level,
        "team": TEAM_ABBR.get(tid, "FA"), "team_name": TEAM_NAMES.get(tid, ""),
        "fv": fv, "fv_str": fv_str,
        "surplus": round(surplus) if surplus else 0,
        "eta": _calc_eta(level, ovr_val, pot_val),
        "ovr": ovr_val, "pot": pot_val,
        "composite_score": rd.get("composite_score"),
        "ceiling_score": rd.get("ceiling_score"),
        "height": _fmt_ht(rd.get("height")),
        "bats": rd.get("bats", ""), "throws": rd.get("throws", ""),
    }

    _build_tools(rd, is_pitcher, out)

    # Scouting summary
    import json as _json
    try:
        league_dir = get_cfg().league_dir
        with open(os.path.join(str(league_dir), "history", "prospects.json")) as f:
            pros = _json.load(f)
        entry = pros.get(str(pid))
        if entry and entry.get("summary"):
            out["summary"] = entry["summary"]
    except (FileNotFoundError, _json.JSONDecodeError):
        pass

    return out


def _build_tools(rd, is_pitcher, out):
    """Populate out with tools, pitches, defense from a ratings dict."""
    n80 = _norm
    if is_pitcher:
        ctrl_r, ctrl_l = rd.get("ctrl_r", 0) or 0, rd.get("ctrl_l", 0) or 0
        ctrl = rd.get("ctrl") or (round((ctrl_r + ctrl_l) / 2) if ctrl_r and ctrl_l else ctrl_r or ctrl_l)
        tools = [
            {"name": "Stuff", "cur": n80(rd.get("stf")), "fut": n80(rd.get("pot_stf"))},
            {"name": "Movement", "cur": n80(rd.get("mov")), "fut": n80(rd.get("pot_mov"))},
        ]
        if rd.get("hra") is not None:
            tools.append({"name": "HR Allow", "cur": n80(rd["hra"]), "fut": n80(rd.get("pot_hra")), "sub": True})
        if rd.get("pbabip") is not None:
            tools.append({"name": "BABIP Allow", "cur": n80(rd["pbabip"]), "fut": n80(rd.get("pot_pbabip")), "sub": True})
        tools.append({"name": "Control", "cur": n80(ctrl), "fut": n80(rd.get("pot_ctrl"))})
        if rd.get("stm"):
            tools.append({"name": "Stamina", "cur": n80(rd["stm"]), "fut": None})
        out["tools"] = tools
        if rd.get("vel"):
            out["velocity"] = rd["vel"]
        pitch_map = [
            ("fst", "Fastball"), ("snk", "Sinker"), ("crv", "Curveball"),
            ("sld", "Slider"), ("chg", "Changeup"), ("splt", "Splitter"),
            ("cutt", "Cutter"), ("cir_chg", "Circle Change"), ("scr", "Screwball"),
            ("frk", "Forkball"), ("kncrv", "Knuckle Curve"), ("knbl", "Knuckleball"),
        ]
        pitches = []
        for col, label in pitch_map:
            cur, fut = rd.get(col), rd.get(f"pot_{col}")
            if cur or fut:
                pitches.append({"name": label, "cur": n80(cur), "pot": n80(fut)})
        pitches.sort(key=lambda x: -(x["cur"] or 0))
        out["pitches"] = pitches[:5]
    else:
        tools = [
            {"name": "Hit", "cur": n80(rd.get("cntct")), "fut": n80(rd.get("pot_cntct"))},
        ]
        if rd.get("babip") is not None:
            tools.append({"name": "BABIP", "cur": n80(rd["babip"]), "fut": n80(rd.get("pot_babip")), "sub": True})
        tools.append({"name": "Avoid K's", "cur": n80(rd.get("ks")), "fut": n80(rd.get("pot_ks")), "sub": True})
        tools += [
            {"name": "Gap", "cur": n80(rd.get("gap")), "fut": n80(rd.get("pot_gap"))},
            {"name": "Power", "cur": n80(rd.get("pow")), "fut": n80(rd.get("pot_pow"))},
            {"name": "Eye", "cur": n80(rd.get("eye")), "fut": n80(rd.get("pot_eye"))},
        ]
        tools.append({"name": "Speed", "cur": n80(rd.get("speed")), "fut": n80(rd.get("speed"))})
        out["tools"] = tools
        def_map = {"C": "c", "1B": "first_b", "2B": "second_b", "3B": "third_b",
                    "SS": "ss", "LF": "lf", "CF": "cf", "RF": "rf"}
        _def_order = ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"]
        defense = []
        for pos_lbl, col in def_map.items():
            cur = n80(rd.get(col))
            fut = n80(rd.get(f"pot_{col}"))
            if (cur and cur > 20) or (fut and fut > 20):
                defense.append({"pos": pos_lbl, "cur": cur or 20, "fut": fut or 20})
        defense.sort(key=lambda x: _def_order.index(x["pos"]))
        out["defense"] = defense
        # Defensive tools — only show tools relevant to positions the player can play
        has_if = any(d["pos"] in ("2B", "3B", "SS", "1B") for d in defense)
        has_of = any(d["pos"] in ("LF", "CF", "RF") for d in defense)
        has_c = any(d["pos"] == "C" for d in defense)
        def_tools = []
        if has_if:
            for label, col in [("IF Range", "ifr"), ("IF Error", "ife"), ("IF Arm", "ifa"), ("TDP", "tdp")]:
                v = n80(rd.get(col))
                if v and v > 20:
                    def_tools.append({"name": label, "val": v})
        if has_of:
            for label, col in [("OF Range", "ofr"), ("OF Error", "ofe"), ("OF Arm", "ofa")]:
                v = n80(rd.get(col))
                if v and v > 20:
                    def_tools.append({"name": label, "val": v})
        if has_c:
            for label, col in [("C Arm", "c_arm"), ("C Block", "c_blk"), ("C Frame", "c_frm")]:
                v = n80(rd.get(col))
                if v and v > 20:
                    def_tools.append({"name": label, "val": v})
        out["def_tools"] = def_tools


def get_player_card(pid):
    """Side-panel-style card data for any player (MLB or prospect)."""
    conn = get_db()
    _abbr = team_abbr_map()

    p = conn.execute("""
        SELECT p.name, p.age, p.role, p.team_id, p.parent_team_id, p.level, p.organization_id
        FROM players p WHERE p.player_id = ?
    """, (pid,)).fetchone()
    if not p:
        return None
    name, age, role, tid, ptid, level, org = p
    org_id = org or ptid or tid
    is_pitcher = role in (11, 12, 13)
    stored_bucket = store.stored_bucket(conn, pid)
    if stored_bucket:
        bucket = stored_bucket
    elif is_pitcher:
        bucket = {11: "SP", 12: "RP", 13: "RP"}.get(role, "SP")
    else:
        # Derive bucket from ratings for amateur/untracked players
        from statsplusplus.evaluation.service import player_inputs as load_player_inputs
        _rm = {str(k): v for k, v in get_cfg().role_map.items()}
        _inp = load_player_inputs(conn, _rm, [pid])
        bucket = _inp[0].bucket if _inp else "?"

    r = conn.execute("SELECT * FROM latest_ratings WHERE player_id=?", (pid,)).fetchone()
    if not r:
        return None
    cols = [d[0] for d in conn.execute("SELECT * FROM latest_ratings LIMIT 0").description]
    rd = dict(zip(cols, r))

    _lm = level_map()
    _pos_str = {11:"SP",12:"RP",13:"CL"}.get(role) if is_pitcher else bucket
    _composite = rd.get("composite_score")
    _tool_only = rd.get("tool_only_score")
    _ceiling = rd.get("ceiling_score")
    out = {
        "pid": pid, "name": name, "age": age, "bucket": bucket,
        "pos": _pos_str,
        "level": _lm.get(str(level), str(level)),
        "team": _abbr.get(org_id, "FA"),
        "ovr": rd.get("ovr"), "pot": rd.get("pot"),
        "composite_score": _composite,
        "ceiling_score": _ceiling,
        "height": _fmt_ht(rd.get("height")),
        "bats": rd.get("bats", ""), "throws": rd.get("throws", ""),
    }
    # Divergence detection
    if _tool_only is not None and rd.get("ovr") is not None:
        try:
            from statsplusplus.evaluation.service import divergence
            out["divergence"] = divergence(_tool_only, rd.get("ovr"))
        except Exception:
            pass
    _build_tools(rd, is_pitcher, out)

    # Current season stats
    year = get_cfg().year
    if is_pitcher:
        st = conn.execute("""
            SELECT SUM(ip), SUM(er)*27.0/NULLIF(SUM(outs),0), SUM(k), SUM(bb),
                   SUM(war), SUM(sv), SUM(hld)
            FROM mlb_pitching_stats WHERE player_id=? AND year=? AND split_id=1
        """, (pid, year)).fetchone()
        if st and st[0]:
            out["stats"] = {"ip": round(st[0], 1), "era": round(st[1], 2) if st[1] else None,
                            "k": st[2], "bb": st[3], "war": round(st[4], 1)}
    else:
        st = conn.execute("""
            SELECT SUM(ab), SUM(h)*1.0/NULLIF(SUM(ab),0),
                   (SUM(h)+SUM(bb)+SUM(hbp))*1.0/NULLIF(SUM(ab)+SUM(bb)+SUM(hbp)+SUM(sf),0),
                   (SUM(h)-SUM(d)-SUM(t)-SUM(hr)+2*SUM(d)+3*SUM(t)+4*SUM(hr))*1.0/NULLIF(SUM(ab),0),
                   SUM(hr), SUM(sb), SUM(war)
            FROM mlb_batting_stats WHERE player_id=? AND year=? AND split_id=1
        """, (pid, year)).fetchone()
        if st and st[0]:
            out["stats"] = {"avg": round(st[1], 3) if st[1] else None,
                            "obp": round(st[2], 3) if st[2] else None,
                            "slg": round(st[3], 3) if st[3] else None,
                            "hr": st[4], "sb": st[5], "war": round(st[6], 1)}

    return out


def _fmt_ht(cm):
    if not cm: return ""
    ft = int(cm / 30.48)
    inch = round((cm % 30.48) / 2.54)
    return f"{ft}'{inch}\""


_COMP_POINTS = (("1 in 10", 0.9), ("Median", 0.5), ("If he stalls", 0.25))   # outcome points, as stored (QS)
_COMP_CLOSE_WAR, _COMP_CLOSE_TOOLS = 1.0, 9.5        # a comp within 1 WAR a season and ~9.5 tool points (20-80, rms)
_HIT_TOOL_NAMES = ("contact", "gap", "power", "eye", "avoid K", "speed", "defense")
_PIT_TOOL_NAMES = ("stuff", "movement", "control")


def get_prospect_comps(pid):
    """MLB comps of a prospect at three points of his stored outcome distribution: 1 in 10, the middle and if he
    stalls (finalization §6z, V6 option B).

    WAR target = the distribution's peak WAR a season at that point (stored view ``detail.peak_war``); tool target =
    today + F x (potential - today), F = that WAR's share of the gap between today's WAR and full closure (capped at
    potential). The MLB pick minimizes 70% tool distance + 30% WAR distance among MLB players at the position. A point
    with no comp within 1.0 WAR and ~9.5 tool points shows as "No close match". Returns ``{"markers", "summary_war",
    "picks"}`` or None (no stored view: the league was evaluated before §6z)."""
    from math import sqrt
    from statsplusplus.config.ratings import norm_continuous as _nc
    from statsplusplus.data.comps import find_comps, summarize
    from statsplusplus.evaluation.service import comp_markers, comp_war

    conn = get_db()
    _abbr = team_abbr_map()
    _DEF_COL = {"C": "r.c", "1B": "r.first_b", "2B": "r.second_b", "3B": "r.third_b",
                "SS": "r.ss", "LF": "r.lf", "CF": "r.cf", "RF": "r.rf", "COF": "r.cf"}
    ed = _get_prospect_eval_date()
    prow = store.get_prospect(conn, pid, ed)
    view = store.get_outcome_view(conn, pid)
    detail = view.detail if view is not None else None
    if not prow or not detail or not detail.get("peak_war"):
        return None
    bucket = prow.bucket
    is_pit = bucket in ("SP", "RP")
    scale = get_eval_ctx().ratings_scale
    def_col = _DEF_COL.get(bucket, "NULL")
    r = conn.execute(f"""
        SELECT r.cntct, r.gap, r.pow, r.eye, r.ks, r.speed,
               r.pot_cntct, r.pot_gap, r.pot_pow, r.pot_eye, r.pot_ks,
               r.stf, r.mov, r.ctrl, r.pot_stf, r.pot_mov, r.pot_ctrl, {def_col}
        FROM latest_ratings r WHERE r.player_id = ?""", (pid,)).fetchone()
    if not r:
        return None
    if is_pit:
        cur = [r[11] or 20, r[12] or 20, r[13] or 20]
        pot = [r[14] or 20, r[15] or 20, r[16] or 20]
        names = _PIT_TOOL_NAMES
    else:
        d = r[17] or 20
        cur = [r[0] or 20, r[1] or 20, r[2] or 20, r[3] or 20, r[4] or 20, r[5] or 20, d]
        pot = [r[6] or 20, r[7] or 20, r[8] or 20, r[9] or 20, r[10] or 20, r[5] or 20, d]
        names = _HIT_TOOL_NAMES
    pot = [max(c, p) for c, p in zip(cur, pot)]
    w0, w1 = float(detail["w0"]), float(detail["w1"])
    qs = list(detail.get("qs") or (0.1, 0.25, 0.5, 0.75, 0.9))

    ps_ed = _get_surplus_eval_date()
    if ps_ed is None:
        return None
    of_buckets = ("CF", "COF", "LF", "RF")
    if bucket in of_buckets:
        bucket_clause, bucket_params = f"ps.bucket IN ({','.join('?' * len(of_buckets))})", list(of_buckets)
    else:
        bucket_clause, bucket_params = "ps.bucket = ?", [bucket]
    tool_sql = "r.stf, r.mov, r.ctrl" if is_pit else f"r.cntct, r.gap, r.pow, r.eye, r.ks, r.speed, {def_col}"
    pf_excl_sql = "AND ps.player_id NOT IN (SELECT player_id FROM prospect_fv WHERE eval_date = ?)" if ed is not None else ""
    pf_excl_params = [ed] if ed is not None else []
    mlb_rows = conn.execute(f"""
        SELECT ps.player_id, p.name, ps.ovr, p.age,
               COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id) AS org_id,
               {tool_sql}
        FROM player_surplus ps
        JOIN players p ON ps.player_id = p.player_id
        JOIN latest_ratings r ON ps.player_id = r.player_id
        WHERE ps.eval_date = ?
          AND {bucket_clause}
          AND (p.age >= 26 OR (r.pot - r.ovr) <= 5)
          AND ps.player_id != ?
          {pf_excl_sql}
    """, [ps_ed] + bucket_params + [pid] + pf_excl_params).fetchall()
    if not mlb_rows:
        return None
    n_tools = len(cur)
    _ctx = get_eval_ctx()
    _evs = store.get_evaluations(conn, [row[0] for row in mlb_rows], ps_ed)
    pool = []
    for row in mlb_rows:
        ev = _evs.get(row[0])
        if ev is None:
            continue
        pool.append({"pid": row[0], "name": row[1], "age": row[3], "team": _abbr.get(row[4], "FA"),
                     "tools": [row[5 + i] or 20 for i in range(n_tools)], "war": round(comp_war(_ctx, ev), 2)})
    if not pool:
        return None
    max_dist = sqrt(n_tools * 60 ** 2)

    def n20(v):
        return _nc(v, scale)

    def why(target, tools):
        d = sorted(((abs(n20(a) - n20(b)), lab, round(n20(b)), round(n20(a)))
                    for a, b, lab in zip(target, tools, names) if lab != "defense"), key=lambda t: t[0])
        closest = ", ".join(f"{t[1]} {t[2]} vs {t[3]}" for t in d[:2])
        return f"Closest tools: {closest}. Furthest: {d[-1][1]} {d[-1][2]} vs {d[-1][3]}"

    picks, used = [], set()
    for label, q in _COMP_POINTS:
        war = float(detail["peak_war"][qs.index(q)])
        share = max(0.0, min(1.0, (war - w0) / (w1 - w0))) if w1 > w0 else 0.0
        target = [c + share * (p - c) for c, p in zip(cur, pot)]
        best, best_score = None, float("inf")
        for mp in pool:
            if mp["pid"] in used:
                continue
            td = sqrt(sum((x - y) ** 2 for x, y in zip(target, mp["tools"]))) / max_dist
            wd = abs(mp["war"] - war) / max(war, 0.5)
            score = 0.7 * td + 0.3 * min(1.0, wd)
            if score < best_score:
                best, best_score = mp, score
        pick = {"label": label, "q": q, "war": round(war, 2), "share": share, "comp": None, "why": None}
        if best is not None:
            used.add(best["pid"])
            rms = sqrt(sum((n20(x) - n20(y)) ** 2 for x, y in zip(target, best["tools"])) / n_tools)
            if abs(best["war"] - war) <= _COMP_CLOSE_WAR and rms <= _COMP_CLOSE_TOOLS:
                pick["comp"] = {k: best[k] for k in ("pid", "name", "team", "age", "war")}
                pick["why"] = why(target, best["tools"])
        picks.append(pick)

    # One line: MLB seasons with the tools of his 1-in-10 outcome (20-80 tools; no WAR bias in the match).
    keys = ("stuff", "movement", "control") if is_pit else ("contact", "gap", "power", "eye")
    up_share = picks[0]["share"]
    idx = (0, 1, 2) if is_pit else (0, 1, 2, 3)
    t_up = {k: n20(cur[i]) + up_share * (n20(pot[i]) - n20(cur[i])) for k, i in zip(keys, idx)}
    try:
        st = summarize(find_comps(conn, t_up, bucket, scale, tolerance=10, min_pa=50 if is_pit else 200))
    except Exception:
        st = None
    return {"markers": comp_markers(picks), "picks": picks, "summary_war": st["median"] if st else None,
            "summary_n": st["n"] if st else 0}


# ── re-exports from extracted modules ───────────────────────────────────

from team_queries import (get_summary, get_standings, get_division_standings,
                          get_roster, get_farm, get_team_stats, get_contracts,
                          get_roster_summary, get_upcoming_fa, get_surplus_leaders,
                          get_age_distribution, get_farm_depth, get_stat_leaders,
                          get_power_rankings, get_recent_games, get_payroll_summary,
                          get_record_breakdown, get_depth_chart,
                          get_roster_hitters, get_roster_pitchers,
                          get_org_overview, get_draft_org_depth,
                          get_minor_league_team, get_minor_league_roster,
                          get_minor_league_notables, get_affiliates,
                          get_org_minor_league_roster,
                          get_head_to_head_matrix)
from player_queries import get_player
from percentiles import get_hitter_percentiles, get_pitcher_percentiles


# ── Draft Pool ──────────────────────────────────────────────────────────

def _detect_amateur_levels(conn):
    """Detect which DB levels represent the amateur draft pool."""
    levels = []
    for lvl in ('10', '11', '0'):
        cnt = conn.execute(
            "SELECT COUNT(*) FROM players WHERE level=? AND age BETWEEN 17 AND 23", (lvl,)
        ).fetchone()[0]
        if cnt >= 50:
            levels.append(lvl)
    return levels


# An uploaded pool is considered "stale" (a prior draft's) when fewer than this
# fraction of its players are still on the amateur (draft-eligible) levels — the
# rest have been drafted and moved into org systems.
_POOL_FRESH_MIN_AMATEUR_FRAC = 0.5


def _pool_is_stale(conn, pool_ids, amateur_levels):
    """True if the uploaded pool looks like a *prior* draft's pool — i.e. most of
    its players are no longer draft-eligible (they've been drafted off the
    amateur levels). Uses the league's detected amateur levels; falls back to the
    standard set when detection is empty. Empty pool → not stale (nothing to
    judge). Conservative: only flags stale when clearly so.
    """
    if not pool_ids:
        return False
    levels = set(amateur_levels) or {'0', '10', '11'}
    # Sample to bound the query for very large pools.
    sample = pool_ids if len(pool_ids) <= 300 else pool_ids[:300]
    ph = ",".join("?" * len(sample))
    rows = conn.execute(
        f"SELECT level FROM players WHERE player_id IN ({ph})", sample).fetchall()
    if not rows:
        # None of the pool IDs resolve in this DB — treat as stale/foreign.
        return True
    amateur = sum(1 for r in rows if str(r[0]) in levels)
    return (amateur / len(rows)) < _POOL_FRESH_MIN_AMATEUR_FRAC


def _annotate_adp(results):
    """Add expected draft position (ADP) data to each prospect entry.

    Ranks by POT descending (how other GMs draft), compares to our FV rank,
    and labels value gaps.
    """
    if not results:
        return
    try:
        num_teams = len(get_cfg().mlb_team_ids)
    except Exception:
        num_teams = 30

    # POT rank (other GMs' likely order): POT desc, age asc for ties
    # When POT is unavailable (league doesn't surface it), fall back to ceiling.
    has_pot = any(results[i].get("pot") for i in range(min(20, len(results))))
    if has_pot:
        pot_sorted = sorted(range(len(results)),
                            key=lambda i: (-(results[i].get("pot") or 0), results[i].get("age") or 99))
    else:
        pot_sorted = sorted(range(len(results)),
                            key=lambda i: (-(results[i].get("true_ceiling") or results[i].get("ceiling_score") or results[i].get("pot") or 0), results[i].get("age") or 99))
    pot_rank = {}
    for rank, idx in enumerate(pot_sorted, 1):
        pot_rank[idx] = rank

    for i, entry in enumerate(results):
        fv_rank = i + 1  # results are already sorted by our value
        pr = pot_rank[i]
        exp_round = (pr - 1) // num_teams + 1
        gap = pr - fv_rank  # positive = others undervalue (will fall)

        if gap >= num_teams:
            label = "Sleeper"
        elif gap >= num_teams // 2:
            label = "Value"
        elif gap <= -num_teams:
            label = "Reach"
        elif gap <= -(num_teams // 2):
            label = "Goes Early"
        else:
            label = ""

        entry["adp"] = {
            "pot_rank": pr,
            "exp_round": exp_round,
            "gap": gap,
            "label": label,
        }


def is_draft_picks_stale(conn, picks) -> bool:
    """Return True when `/draftv2/` picks belong to a completed prior draft.

    Samples up to the first 10 made picks in ``players``: during an active draft
    the drafted players still sit on amateur levels (`10`, `11`, `0`); once a
    draft completes and players sign into orgs, most sit on org rosters
    (resolved via ``organization_id`` / ``parent_team_id`` / ``team_id`` so MLB
    players with ``parent_team_id = 0`` are counted accurately). Unknown IDs
    (e.g. a brand-new draft before a local DB refresh) are NOT treated as stale.
    Shared by ``get_draft_pool()`` and ``/api/draft-picks`` (#25).
    """
    if not picks:
        return False
    sample_pids = [p["pid"] for p in picks[:10] if p.get("pid")]
    if not sample_pids:
        return False
    cols = {r[1] for r in conn.execute("PRAGMA table_info(players)").fetchall()}
    org_terms = [
        f"NULLIF({c}, 0)"
        for c in ("organization_id", "parent_team_id", "team_id")
        if c in cols
    ]
    org_expr = f"COALESCE({', '.join(org_terms)}, 0)" if org_terms else "0"
    in_amateur = 0
    in_org = 0
    for pid in sample_pids:
        row = conn.execute(
            f"SELECT level, {org_expr} FROM players WHERE player_id=?", (pid,)
        ).fetchone()
        if row:
            if str(row[0]) in ("10", "11", "0"):
                in_amateur += 1
            elif row[1] and row[1] > 0:
                in_org += 1
    return in_org > 0 and in_org >= in_amateur


def _parse_draft_pool_rows(raw):
    """Parse `/draftpool/` CSV rows into `(player_ids, bonus_demands_by_pid)`."""
    from statsplusplus.draft.board import parse_draft_pool_rows
    return parse_draft_pool_rows(raw)


def get_draft_pool():
    """Return draft board: either from API picks (if draft is active/complete)
    or top 800 amateurs by Pot (pre-draft scouting approximation).

    Returns dict with 'state', 'players', and optionally 'picks'.
    """
    conn = get_db()
    amateur_levels = _detect_amateur_levels(conn)

    # Draft year — used by the web UI to namespace per-draft pick storage so a
    # newly uploaded pool never inherits a prior draft's picks (localStorage).
    draft_year = None
    try:
        import json as _sj
        # Use the request/session league (get_cfg), NOT the process-global active
        # league — they differ when the browser switched leagues via the nav.
        _state_path = get_cfg().league_dir / "config" / "state.json"
        if _state_path.exists():
            draft_year = _sj.loads(_state_path.read_text()).get("year")
    except Exception:
        draft_year = None

    from statsplusplus.evaluation.service import player_inputs as load_player_inputs
    from statsplusplus.config.ratings import norm

    n = _norm
    role_map = {str(k): v for k, v in get_cfg().role_map.items()}

    def _load_pool(**kw):
        # Draft board adds bats / throws.
        return load_player_inputs(conn, role_map, extra_select="r.bats AS Bats, r.throws AS Throws",
                                  ratings_scale=get_cfg().ratings_scale, **kw)
    _POS_LABEL = {1:'P',2:'C',3:'1B',4:'2B',5:'3B',6:'SS',7:'LF',8:'CF',9:'RF',10:'DH'}

    def _build_prospect(inp, views=None):
        p = inp.row
        ng = _norm_floor
        bucket = inp.bucket
        level = str(p["level"])
        # The batch grades every pool player (data.evaluation_run); read the stored evaluation.
        pf_row = store.get_graded_evaluation(conn, p["ID"])
        if pf_row:
            fv_base = pf_row.fv
            fv_cont = pf_row.fv_continuous if pf_row.fv_continuous is not None else float(pf_row.fv)
            peak_war = pf_row.peak_war
            fv_str_display = pf_row.fv_str
            pf_surplus = pf_row.surplus or 0
            pf_bust, pf_iiw = pf_row.bust_pct, pf_row.fv_if_works
        else:   # not graded (no ratings snapshot yet): shown last, no grade
            fv_base, fv_str_display, pf_surplus, pf_bust, pf_iiw = 0, "–", 0, None, None
            fv_cont, peak_war = 0.0, None
        pos_str = ROLE_MAP.get(p.get("role"), _POS_LABEL.get(p.get("pos"), "?"))
        college_hs = "College" if level == '10' else "HS" if level == '11' else ("HS" if (p.get("Age") or 0) <= 18 else "College")
        entry = {
            "pid": p["ID"], "name": p["Name"], "age": p["Age"],
            "pos": pos_str, "bucket": bucket, "type": college_hs,
            "ovr": n(p["Ovr"]) or p.get("composite_score") or 0,
            "pot": n(p["Pot"]) or p.get("true_ceiling") or p.get("ceiling_score") or 0,
            "fv": fv_base, "fv_cont": fv_cont, "peak_war": peak_war, "fv_str": fv_str_display,
            # The upside label (Upper tail - fv_continuous, display only; Phase 5), not the stored risk column.
            "upside": (_pres.upside_risk(pf_row.fv_if_works, pf_row.fv_continuous) if pf_row else None),
            "bats": p.get("Bats", ""), "throws": p.get("Throws", ""),
            "acc": p.get("Acc", ""), "we": p.get("WrkEthic", ""),
            "lead": p.get("Lead", ""), "int": p.get("Int", ""),
        }
        if inp.is_pitcher:
            # Count viable pitches (pot >= 45)
            from statsplusplus.utils.positions import PITCH_FIELDS
            _pitch_names = {'Fst':'FB','Snk':'SI','Crv':'CB','Sld':'SL','Chg':'CH',
                            'Splt':'SPL','Cutt':'CUT','CirChg':'CC','Scr':'SCR',
                            'Frk':'FRK','Kncrv':'KC','Knbl':'KN'}
            pitch_data = {}
            num_p = 0
            best_p = 20
            for pf in PITCH_FIELDS:
                v = ng(p.get("Pot" + pf) or 0)
                if v and v >= 30:
                    pitch_data[_pitch_names.get(pf, pf)] = v
                    num_p += 1
                    if v > best_p: best_p = v
            entry["tools"] = {
                "stf": [ng(p.get("Stf") or 0), ng(p.get("PotStf") or 0)],
                "mov": [ng(p.get("Mov") or 0), ng(p.get("PotMov") or 0)],
                "ctrl": [ng(p.get("Ctrl") or 0), ng(p.get("PotCtrl") or 0)],
                "stm": ng(p.get("Stm") or 0),
                "vel": p.get("Vel"),
                "num_pitches": num_p,
                "best_pitch": best_p,
                "pitches": pitch_data,
            }
        else:
            entry["tools"] = {
                "con": [ng(p.get("Cntct") or 0), ng(p.get("PotCntct") or 0)],
                "gap": [ng(p.get("Gap") or 0), ng(p.get("PotGap") or 0)],
                "pow": [ng(p.get("Pow") or 0), ng(p.get("PotPow") or 0)],
                "eye": [ng(p.get("Eye") or 0), ng(p.get("PotEye") or 0)],
                "spd": ng(p.get("Speed") or 0),
            }
            _def_fields = [("C","PotC"),("1B","Pot1B"),("2B","Pot2B"),("3B","Pot3B"),
                           ("SS","PotSS"),("LF","PotLF"),("CF","PotCF"),("RF","PotRF")]
            defs = {}
            best_def = 20
            for pos_label, field in _def_fields:
                v = ng(p.get(field) or 0)
                if v and v > 20:
                    defs[pos_label] = v
                    if v > best_def:
                        best_def = v
            entry["tools"]["def"] = best_def
            entry["defense"] = defs
            entry["field"] = {
                "ifr": ng(p.get("IFR") or 0), "ifa": ng(p.get("IFA") or 0),
                "ofr": ng(p.get("OFR") or 0), "ofa": ng(p.get("OFA") or 0),
                "cblk": ng(p.get("CBlk") or 0), "cfrm": ng(p.get("CFrm") or 0),
            }
            # Position mismatch detection: show note when our evaluation bucket
            # differs meaningfully from the player's listed position.
            listed_pos = entry["pos"]
            bucket_display = "LF/RF" if bucket == "COF" else bucket
            # Determine if there's a real mismatch worth showing
            same = (bucket_display == listed_pos or
                    (bucket == "COF" and listed_pos in ("LF", "RF")) or
                    listed_pos in ("P", "DH", "?"))
            if not same:
                entry["pos_note"] = bucket_display

        # Career outcome summary for range indicator
        try:
            from statsplusplus.evaluation import service as _svc
            # Use composite_score as fallback when OVR is unavailable
            _ovr = n(p["Ovr"]) or p.get("composite_score") or 0
            _pot = n(p["Pot"]) or p.get("true_ceiling") or p.get("ceiling_score") or 0
            # Map Ovr to equivalent minor league level for outcome model
            if _ovr >= 45: _oc_level = 'aaa'
            elif _ovr >= 35: _oc_level = 'aa'
            elif _ovr >= 28: _oc_level = 'a'
            else: _oc_level = 'a-short'
            # The stored outcome distribution (hitters and pitchers); a league not yet
            # refreshed on it shows no odds.
            _v = views.get(p["ID"]) if views is not None else None
            _v_loaded = views is not None
            oc = _svc.outcome_display(conn, get_eval_ctx(), p["ID"], fv=fv_base, age=p["Age"],
                                      level=_oc_level, bucket=bucket, ovr=_ovr, pot=_pot,
                                      view=_v, view_loaded=_v_loaded)
            if oc:
                entry["outcome"] = {
                    "thresholds": oc.get("thresholds", {}),
                    "likely": oc.get("likely_range", [0, 0]),
                    "dist": "bust" in oc,   # True = the stored outcome distribution (FV-ladder thresholds)
                    "star_capped": bool(oc.get("star_capped")),   # show "--" for Star%
                }
            else:
                entry["outcome_note"] = _svc.odds_refresh_note(conn, p["ID"], view=_v, view_loaded=_v_loaded)
            surplus_val = pf_surplus or 0
            entry["surplus"] = round(surplus_val) if surplus_val else 0
            # Prospects: Bust % and the Upper tail grade (stored as fv_if_works, same distribution).
            entry["bust_pct"] = pf_bust
            entry["fv_if_works"] = pf_iiw
            entry["fv_continuous"] = fv_cont if pf_row else None   # chip C's FV marker (finalization §5m)
            # Upper-tail value: the point price of the Upper tail outcome (its P90 grade), with the
            # prospect development/certainty/option multipliers off. Hitter and pitcher prospects (one ladder).
            if pf_iiw is not None:
                _raw_result = _svc.price_fv_point(
                    get_eval_ctx(), float(pf_iiw), bucket=bucket, age=p["Age"],
                    level=_oc_level, composite=_ovr, ceiling=_pot or _ovr, conn=conn)
                if _raw_result and _raw_result.get("breakdown"):
                    raw_total = sum(b["market_value"] - b["salary"] for b in _raw_result["breakdown"])
                    entry["raw_surplus"] = max(entry["surplus"], round(max(0, raw_total)))
                else:
                    entry["raw_surplus"] = entry["surplus"]
            else:
                entry["raw_surplus"] = entry["surplus"]
        except Exception:
            entry["surplus"] = 0

        return entry

    # Try to load uploaded draft pool first
    uploaded_pids = None
    try:
        # Session/request league (get_cfg), NOT the process-global active league:
        # get_draft_pool renders the draft board, whose /player links resolve via
        # the session league. Reading the pool file from the global active league
        # (app_config.json) loads the wrong league's pool when the browser has
        # switched leagues via the nav — the board would show a foreign/empty pool.
        pool_path = get_cfg().league_dir / "config" / "draft_pool.json"
        if pool_path.exists():
            import json as _json
            uploaded_pids = _json.loads(pool_path.read_text()).get("player_ids", [])
    except Exception:
        pass

    # Try to get live draft picks & remaining draft pool from API (#25, #53)
    picks = []
    live_pool_pids = []
    bonus_demands = {}
    try:
        from statsplusplus.client import statsplus as _dc
        from statsplusplus.config.league_context import get_statsplus_token
        cfg = get_cfg()
        slug = cfg.settings.get("statsplus_slug", "")
        # Session-league credentials (pass league_dir) — not the global active
        # league's, which would fetch picks with the wrong team's token.
        token = get_statsplus_token(cfg.league_dir)
        if slug and token:
            _dc.configure(slug, token)
        try:
            raw = _dc.get_draft()
            picks = [{"pid": d["ID"], "name": d["Player Name"], "team": d["Team"],
                      "tid": d["Team ID"], "pos": d["Position"], "age": d["Age"],
                      "round": d["Round"], "pick": d["Pick In Round"],
                      "overall": d["Overall"], "college": d["College"]}
                     for d in raw if d.get("ID")]
        except Exception:
            picks = []
        try:
            raw_pool = _dc.get_draft_pool()
            live_pool_pids, bonus_demands = _parse_draft_pool_rows(raw_pool)
        except Exception:
            live_pool_pids, bonus_demands = [], {}
    except Exception:
        pass

    picks_stale = is_draft_picks_stale(conn, picks) if picks else False
    active_picks = [] if picks_stale else picks

    # Determine state and build pool
    state = "no_data"
    if uploaded_pids:
        # Staleness guard: an uploaded draft_pool.json persists on disk, but the
        # players in a *prior* draft's pool get drafted and moved off the amateur
        # levels (level 0/10/11 → org levels). If most of the uploaded pool is no
        # longer draft-eligible, it's a stale pool from a past draft — discard it
        # and fall through to the live/DB-derived pool (per draft-page spec
        # State 3: "new season → previous draft's IDs don't match current pool").
        if _pool_is_stale(conn, uploaded_pids, amateur_levels):
            uploaded_pids = None
    if uploaded_pids:
        state = "uploaded"
    elif live_pool_pids:
        state = "active" if active_picks else "live_pool"
    elif active_picks:
        state = "active"
    elif amateur_levels:
        state = "pre_draft"

    def _attach_demands(rows):
        if bonus_demands:
            for r in rows:
                if r["pid"] in bonus_demands:
                    r["bonus_demand"] = bonus_demands[r["pid"]]
        return rows

    def _build_pool_entries(inputs):
        views = store.get_outcome_views(conn, [i.row["ID"] for i in inputs]) if inputs else {}
        return [_build_prospect(i, views) for i in inputs]

    if state == "uploaded":
        # Use exact uploaded pool. Keep picks only if they belong to the active draft (#25).
        results = _build_pool_entries(_load_pool(player_ids=uploaded_pids))
        results.sort(key=lambda x: (x['surplus'], store.prospect_rank_score(x['fv_cont'], x['peak_war'])), reverse=True)
        _annotate_adp(results)
        _attach_demands(results)
        for i, r in enumerate(results):
            r['rank'] = i + 1
        return {"state": state, "players": _outcome_chips(results), "picks": active_picks, "year": draft_year}

    elif state == "live_pool":
        # Live /draftpool/ gives the authoritative undrafted pool (+ bonus demands) with zero CSV upload (#53).
        results = _build_pool_entries(_load_pool(player_ids=live_pool_pids))
        results.sort(key=lambda x: (x['surplus'], store.prospect_rank_score(x['fv_cont'], x['peak_war'])), reverse=True)
        _annotate_adp(results)
        _attach_demands(results)
        for i, r in enumerate(results):
            r['rank'] = i + 1
        return {"state": state, "players": _outcome_chips(results), "picks": [], "year": draft_year}

    elif state == "active":
        # Combine live remaining undrafted pool with active-draft made picks so the full class stays ranked.
        pick_pids = [p["pid"] for p in active_picks]
        combined_pids = list(dict.fromkeys(live_pool_pids + pick_pids))
        if not combined_pids:
            return {"state": state, "players": [], "picks": active_picks, "year": draft_year}
        results = _build_pool_entries(_load_pool(player_ids=combined_pids))
        results.sort(key=lambda x: (x['surplus'], store.prospect_rank_score(x['fv_cont'], x['peak_war'])), reverse=True)
        _annotate_adp(results)
        _attach_demands(results)
        for i, r in enumerate(results):
            r['rank'] = i + 1
        return {"state": state, "players": _outcome_chips(results), "picks": active_picks, "year": draft_year}

    elif state == "pre_draft" and amateur_levels:
        # Scouting approximation: top 800 amateurs by Pot. Discard API picks — stale from prior draft.
        clauses = []
        for lvl in amateur_levels:
            min_age = 19 if lvl == '10' else 18
            clauses.append(f"(p.level = '{lvl}' AND p.age >= {min_age})")
        where = " OR ".join(clauses)
        results = _build_pool_entries(_load_pool(where=where, suffix="ORDER BY r.pot DESC LIMIT 800"))
        results.sort(key=lambda x: (x['surplus'], store.prospect_rank_score(x['fv_cont'], x['peak_war'])), reverse=True)
        _annotate_adp(results)
        for i, r in enumerate(results):
            r['rank'] = i + 1
        return {"state": state, "players": _outcome_chips(results), "picks": [], "year": draft_year}

    return {"state": "no_data", "players": [], "picks": [], "year": draft_year}



# ---------------------------------------------------------------------------
# Positional Rankings
# ---------------------------------------------------------------------------

_POS_GROUPS = [
    ("C", {"positions": [2], "roles": [], "label": "C"}),
    ("1B", {"positions": [3], "roles": [], "label": "1B"}),
    ("2B", {"positions": [4], "roles": [], "label": "2B"}),
    ("3B", {"positions": [5], "roles": [], "label": "3B"}),
    ("SS", {"positions": [6], "roles": [], "label": "SS"}),
    ("CF", {"positions": [8], "roles": [], "label": "CF"}),
    ("COF", {"positions": [7, 9], "roles": [], "label": "COF"}),
    ("SP", {"positions": [], "roles": [11], "label": "SP"}),
    ("RP", {"positions": [], "roles": [12, 13], "label": "RP"}),
]

_BUCKET_TO_GROUP = {
    "C": "C", "1B": "1B", "2B": "2B", "3B": "3B", "SS": "SS",
    "CF": "CF", "COF": "COF", "SP": "SP", "RP": "RP",
}


def get_positional_rankings():
    """Return positional rankings: MLB players by composite, prospects by FV.

    Returns list of (key, {label, mlb: [...], prospects: [...]}).
    """
    conn = get_db()
    teams = team_abbr_map()
    cfg = get_cfg()
    stats_year = cfg.year

    # Get MLB org IDs for filtering. Use the request-scoped mlb_team_ids()
    # (web_league_context), NOT LeagueConfig().mlb_team_ids — that fresh
    # singleton lazily caches whichever league it first computed for the life
    # of the process and never invalidates on /switch-league, so it can return
    # another league's team IDs and reject every player here (empty rankings).
    try:
        mlb_org_ids = set(mlb_team_ids())
    except Exception:
        mlb_org_ids = set(teams.keys())

    # MLB players with composite scores, PLUS unsigned free agents (team_id=0,
    # free_agent=1) that have played in this league — so users can see where an
    # available FA stacks up against rostered players at each position. FAs are
    # tagged is_fa=1 for the template to badge; foreign-league players (no stats
    # in this league) are excluded via the EXISTS check.
    mlb_rows = conn.execute("""
        SELECT p.player_id, p.name, p.age, p.pos, p.role, p.team_id,
               r.composite_score, r.true_ceiling,
               r.offensive_grade, r.defensive_value, r.ctrl,
               0 AS is_fa
        FROM players p
        JOIN latest_ratings r ON r.player_id = p.player_id
        WHERE p.level = '1' AND r.composite_score IS NOT NULL
        UNION ALL
        SELECT p.player_id, p.name, p.age, p.pos, p.role, p.team_id,
               r.composite_score, r.true_ceiling,
               r.offensive_grade, r.defensive_value, r.ctrl,
               1 AS is_fa
        FROM players p
        JOIN latest_ratings r ON r.player_id = p.player_id
        WHERE p.free_agent = 1 AND p.team_id = 0 AND r.composite_score IS NOT NULL
          AND (EXISTS (SELECT 1 FROM mlb_batting_stats b WHERE b.player_id = p.player_id)
            OR EXISTS (SELECT 1 FROM mlb_pitching_stats pt WHERE pt.player_id = p.player_id))
        ORDER BY composite_score DESC
    """).fetchall()

    # For pitchers, determine SP/RP from actual usage (GS ratio) rather than
    # role codes, which are unreliable across leagues (e.g. PPL uses role=12
    # for some starters).
    pitcher_is_sp = {}
    pit_stats = conn.execute("""
        SELECT player_id, gs, g
        FROM mlb_pitching_stats
        WHERE split_id = 1 AND year = ?
    """, (stats_year,)).fetchall()
    # Fall back to prior year if current year has no data (spring training)
    if not pit_stats:
        pit_stats = conn.execute("""
            SELECT player_id, gs, g
            FROM mlb_pitching_stats
            WHERE split_id = 1 AND year = ?
        """, (stats_year - 1,)).fetchall()
    for r in pit_stats:
        g = r["g"] or 0
        gs = r["gs"] or 0
        if g > 0:
            # A starter starts the majority of their appearances. The gs/g
            # ratio is the real discriminator; do NOT add an absolute GS floor
            # (e.g. gs > 3) — early in a season an ace has only 1-2 starts, and
            # such a floor would misclassify every starter as a reliever until
            # ~a month in. A reliever's occasional spot start keeps gs/g well
            # below 0.5, so the ratio alone handles that case.
            pitcher_is_sp[r["player_id"]] = (gs > 0 and gs / g > 0.5)

    # Prospects with FV grades — only from MLB orgs. The dev_speed join is guarded
    # on table existence so the view degrades gracefully on a league whose
    # dev_speed table hasn't been populated yet (older data / pre-dev_speed refresh).
    pf_ed = _get_prospect_eval_date()
    _has_dev = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dev_speed'"
    ).fetchone() is not None
    if pf_ed is None:
        prospect_rows = []
    elif _has_dev:
        prospect_rows = conn.execute(f"""
            SELECT p.player_id, p.name, p.age, pf.bucket, p.team_id, p.parent_team_id, p.organization_id,
                   pf.fv, pf.fv_str, pf.fv_continuous, r.true_ceiling, pf.prospect_surplus,
                   ds.available, ds.css_class, ds.label, ds.confidence, ds.z,
                   pf.bust_pct, pf.fv_if_works
            FROM prospect_fv pf
            JOIN players p ON pf.player_id = p.player_id
            JOIN latest_ratings r ON r.player_id = p.player_id
            LEFT JOIN dev_speed ds ON pf.player_id = ds.player_id AND ds.eval_date = pf.eval_date
            WHERE pf.eval_date = ? AND pf.fv >= 40
            ORDER BY {store.prospect_rank_order('pf')}, pf.prospect_surplus DESC
        """, (pf_ed,)).fetchall()
    else:
        prospect_rows = conn.execute(f"""
            SELECT p.player_id, p.name, p.age, pf.bucket, p.team_id, p.parent_team_id, p.organization_id,
                   pf.fv, pf.fv_str, pf.fv_continuous, r.true_ceiling, pf.prospect_surplus,
                   NULL, NULL, NULL, NULL, NULL,
                   pf.bust_pct, pf.fv_if_works
            FROM prospect_fv pf
            JOIN players p ON pf.player_id = p.player_id
            JOIN latest_ratings r ON r.player_id = p.player_id
            WHERE pf.eval_date = ? AND pf.fv >= 40
            ORDER BY {store.prospect_rank_order('pf')}, pf.prospect_surplus DESC
        """, (pf_ed,)).fetchall()

    result = []
    for key, cfg in _POS_GROUPS:
        group = {"label": cfg["label"], "mlb": [], "prospects": []}

        # Collect all MLB players for this position (for median calculation)
        all_composites = []

        # Assign MLB players
        for r in mlb_rows:
            pos, role = r["pos"], r["role"]
            pid = r["player_id"]

            # For pitchers (pos=1), use stats-based SP/RP classification
            # rather than role codes which are unreliable across leagues
            if pos == 1 and key in ("SP", "RP"):
                is_sp = pitcher_is_sp.get(pid)
                if is_sp is None:
                    # No stats — fall back to role code
                    is_sp = (role == 11)
                if key == "SP" and not is_sp:
                    continue
                if key == "RP" and is_sp:
                    continue
                matched = True
            else:
                matched = (role in cfg["roles"] or pos in cfg["positions"])

            if not matched:
                continue
            is_fa = bool(r["is_fa"])
            if not is_fa and r["team_id"] not in mlb_org_ids:
                continue

            all_composites.append(r["composite_score"])
            if len(group["mlb"]) < 20:
                group["mlb"].append({
                    "pid": r["player_id"], "name": r["name"], "age": r["age"],
                    "team": "FA" if is_fa else teams.get(r["team_id"], "?"),
                    "is_fa": is_fa,
                    "composite": r["composite_score"], "ceiling": r["true_ceiling"],
                    "off": r["offensive_grade"],
                    # DEF = the engine's run-space defensive grade (defensive_value),
                    # the same number the player-page evaluation panel shows and what
                    # feeds composite/WAR — NOT the raw single-position fielding tool
                    # (which read 5-10 pts off defensive_value and confused users).
                    "def": round(r["defensive_value"]) if r["defensive_value"] is not None else None,
                    "rank": len(group["mlb"]) + 1,
                })

        # Compute positional median and add vs_avg
        pos_median = 0
        if all_composites:
            sorted_comps = sorted(all_composites)
            pos_median = sorted_comps[len(sorted_comps) // 2]
        group["median"] = pos_median
        for p in group["mlb"]:
            p["vs_avg"] = p["composite"] - pos_median if p["composite"] and pos_median else 0

        # Assign prospects
        for r in prospect_rows:
            if len(group["prospects"]) >= 20:
                break
            if _BUCKET_TO_GROUP.get(r["bucket"]) == key:
                org_id = r["organization_id"] or r["parent_team_id"] or r["team_id"]
                if org_id not in mlb_org_ids:
                    continue
                group["prospects"].append({
                    "pid": r["player_id"], "name": r["name"], "age": r["age"],
                    "team": teams.get(org_id, "?"),
                    "fv": r["fv"], "fv_str": r["fv_str"],
                    "bust_pct": r["bust_pct"], "fv_if_works": r["fv_if_works"],
                    "upside": _pres.upside_risk(r["fv_if_works"], r["fv_continuous"]),
                    "ceiling": r["true_ceiling"],
                    "surplus": round(r["prospect_surplus"]) if r["prospect_surplus"] else 0,
                    "dev": _dev_cell(r, 12),
                    "rank": len(group["prospects"]) + 1,
                })

        _outcome_chips(group["prospects"])
        result.append((key, group))

    return result


# ── Waiver Wire ──────────────────────────────────────────────────────────

def get_waiver_wire():
    """Return players currently on waivers with evaluation context.

    Returns list of dicts sorted by composite score descending, with:
    - Player identity (name, age, pos, bats/throws)
    - Current ability (composite, ceiling, OVR)
    - Recent stats (current or prior year)
    - Contract/control context (salary, service time, years remaining)
    - Waiver context (days remaining, was DFA'd)
    - FV grade if prospect-eligible
    """
    conn = get_db()
    pf_ed = _get_prospect_eval_date()

    rows = conn.execute("""
        SELECT p.player_id, p.name, p.age, p.pos, p.role, p.level,
               p.days_on_waivers, p.days_on_waivers_left,
               p.designated_for_assignment, p.parent_team_id, p.team_id,
               p.mlb_service_years, p.mlb_service_days,
               p.injury_is_injured, p.injury_left,
               r.composite_score, r.true_ceiling, r.ceiling_score, r.ovr, r.pot,
               r.bats, r.throws,
               pf.fv, pf.bucket, pf.bust_pct, pf.prospect_surplus,
               c.years AS contract_years, c.current_year AS contract_current_year,
               c.salary_0, p.organization_id
        FROM players p
        LEFT JOIN latest_ratings r ON p.player_id = r.player_id
        LEFT JOIN prospect_fv pf ON p.player_id = pf.player_id AND pf.eval_date = ?
        LEFT JOIN contracts c ON p.player_id = c.player_id
        WHERE p.is_on_waivers = 1
        ORDER BY COALESCE(r.composite_score, r.ovr, 0) DESC
    """, (pf_ed,)).fetchall()

    from web_league_context import team_abbr_map, get_cfg
    _abbr = team_abbr_map()
    _year = get_cfg().year
    _pos_labels = {1: 'P', 2: 'C', 3: '1B', 4: '2B', 5: '3B', 6: 'SS', 7: 'LF', 8: 'CF', 9: 'RF', 10: 'DH'}

    results = []
    for row in rows:
        pid = row[0]
        pos_num = row[3]
        role = row[4]
        if role in (11, 12):
            pos_str = "SP"
        elif role == 13:
            pos_str = "RP"
        else:
            pos_str = _pos_labels.get(pos_num, "?")

        composite = row[15] or row[18] or 0
        ceiling = row[16] or row[17] or row[19] or 0
        org_id = row[29] or row[9] or row[10]

        # Get most recent stats
        stat_row = conn.execute("""
            SELECT year, pa, war FROM mlb_batting_stats
            WHERE player_id=? AND split_id=1 ORDER BY year DESC LIMIT 1
        """, (pid,)).fetchone() if role not in (11, 12, 13) else None

        pit_row = conn.execute("""
            SELECT year, ip, era, war FROM mlb_pitching_stats
            WHERE player_id=? AND split_id=1 ORDER BY year DESC LIMIT 1
        """, (pid,)).fetchone() if role in (11, 12, 13) else None

        # Service time and control
        from statsplusplus.evaluation.service import service_time as _svc_time
        _st = _svc_time(conn, pid)
        contract_years = row[26]
        contract_cur = row[27]
        salary = row[28] or 0
        years_remaining = (contract_years - contract_cur) if contract_years and contract_cur is not None else None

        results.append({
            "player_id": pid,
            "name": row[1],
            "age": row[2],
            "pos": pos_str,
            "level": row[5],
            "team_abbr": _abbr.get(org_id, "?"),
            "bats": {1: "R", 2: "L", 3: "S"}.get(row[20], "?"),
            "throws": {1: "R", 2: "L"}.get(row[21], "?"),
            "composite": round(composite),
            "ceiling": round(ceiling),
            "days_left": row[7],
            "was_dfa": bool(row[8]),
            "injured": bool(row[13]) and (row[14] or 0) > 0,
            "fv": row[22],
            "bucket": row[23],
            "bust_pct": row[24],   # Phase 5: Bust %, not the stored risk label
            "surplus": row[25],  # prospect_surplus from pf table
            "service": _st.display() if _st.total_days > 0 else None,
            "salary": salary,
            "years_control": years_remaining,
            "bat_stats": {"year": stat_row[0], "pa": stat_row[1], "war": round(stat_row[2], 1)} if stat_row else None,
            "pit_stats": {"year": pit_row[0], "ip": round(pit_row[1], 1), "era": round(pit_row[2], 2), "war": round(pit_row[3], 1)} if pit_row else None,
        })

    return results
