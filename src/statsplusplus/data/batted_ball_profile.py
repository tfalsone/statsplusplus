"""The data behind the player page's batted-ball card (#145). Read-only: nothing is written anywhere.

``profile(conn, league_dir, player_id, side, season)`` gives one JSON-ready dict for one player and season: what kind of contact he
makes (the share of ground balls, line drives, fly balls and popups, against the league's), how good it is (his expected wOBA
value on contact against the league's), and, for a hitter only, whether his results are in line with his contact (what his contact produced
against what it should have: ahead of it, behind it or in line, never a verdict of chance). For a pitcher it is the balls he allowed, the directions flip
(a lower value is better) and there is no such verdict: the evidence for one is not there (``docs/system_overview.md``, "Results against contact").

It reads ``batted_ball_season`` and ``batted_ball_league_season`` (built by ``batted_ball_aggregate``), his own balls (one indexed
lookup, to tell how good each kind of his contact is) and the league's cached contact model (``plate_appearance_reader``). The
league's results-against-contact histogram (every hitter's season row) is read once per database, season and side and kept in memory until
the season is rebuilt (its ``source_sig`` changes); so a request after the first reads his rows and a few primary-key lookups. Figures
that need the contact model (barrels, expected wOBA, the results gauge, the quality of each kind) are left out of a season whose gate
failed. Below ``MIN_BATTED_BALLS`` there are no figures, only the count. A season he has no rows for is ``{"show": False}``, the same as
no rows at all (the card hides); the route answers it with a 200, and only a season that is not a number is a 400.
"""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any, Optional
from collections.abc import Sequence

from statsplusplus import ball_classes as bc
from statsplusplus import contact_quality as cq
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import plate_appearance_reader as reader

MIN_BATTED_BALLS = 50          # below this a rate is not shown (a fixed constant, like the Advanced tab's slider default)

# The words. One table, so the card never says anything that is not here. The bands below are rules of thumb, unvalidated (not
# fitted, not tested across leagues), like the Recent form panel's hot and cold margins.
PHRASES: dict[str, Any] = {
    "type": {"batter": {"gb": "Ground-ball hitter", "ld": "Line-drive hitter", "fb": "Fly-ball hitter", "even": "Balanced hitter"},
             "pitcher": {"gb": "Ground-ball pitcher", "fb": "Fly-ball pitcher", "even": "Balanced pitcher"}},
    "quality": {"batter": {"good": "Strong contact", "even": "Average contact", "bad": "Weak contact"},
                "pitcher": {"good": "Limits hard contact", "even": "Average contact allowed", "bad": "Gives up hard contact"}},
    "gap": {"ahead": "Results ahead of contact", "behind": "Results behind contact", "even": "Results in line with contact"},
}
TYPE_BAND = 5.0                # points over the league's share of a kind of ball, to be called a hitter of that kind
TYPE_KINDS = {"batter": ("gb", "ld", "fb"), "pitcher": ("gb", "fb")}      # a line-drive pitcher is just a worse one: not a type
QUALITY_BAND = 0.030           # his expected wOBA value on contact against the league's, either way
# One batted ball's wOBA value spreads about 0.58 around its mean (measured on one league's season), so the mean of n of them moves
# around by about 0.58 / sqrt(n): a gap between what his contact produced and what it should have has to clear that to be called ahead
# or behind. The band is one standard error, so about a third of the hitters whose results are truly in line (32% under a normal spread)
# are still called ahead or behind by chance: the verdict is a nudge to look, not a finding. A rule of thumb, unvalidated. Evidence on
# one league's season (docs/system_overview.md, "Results against contact"): for hitters the first half's expected value predicts the
# second half's results better than the first half's results do, and a large gap closes most of the way within a half-season.
GAP_SD_PER_BALL = 0.58
TINT_SPAN = 0.12               # the value gap per ball at which a kind of contact is fully red or fully blue
MIN_CLASS_BALLS = 5            # a kind of his contact is tinted only from this many balls
# The league's results gap: the hitters with at least MIN_BATTED_BALLS balls on his side that season, as HIST_BINS bars from -HIST_SPAN to
# +HIST_SPAN. A score exactly on -HIST_SPAN or +HIST_SPAN is inside (the end bar); only a score beyond it is counted in the payload's
# ``overflow`` (low and high), and it is drawn in the end bar too.
HIST_BINS, HIST_SPAN = 24, 0.08
# The verdicts (type, quality, results against contact) compare values rounded to this many places, so 0.058 is not 0.05799...; the standing sentence's
# percentile ("Further ahead of his contact than N%") compares the unrounded scores, which only decides ties between players a millionth apart.
_EPS_DP = 6
_PITCHER_ROLES = (11, 12, 13)
# The Statcast map: one dot per ball up to MAX_DOTS balls; beyond it the balls are sent counted in the contact model's bins (5 mph by 6
# degrees) per result, and the page shades each bin by how many of the selected results it holds (a season of a full-time starter has
# over 700 balls allowed; a dot per ball would be a blot and a heavy reply).
MAX_DOTS = 700
OUTCOMES = ("s", "d", "t", "h", "o", "f")           # single, double, triple, home run, out, sacrifice fly: the page's key order
_RESULT_OUTCOME = {6: "s", 7: "d", 8: "t", 9: "h"}
_CLASS_NAMES = (("gb", "Ground"), ("ld", "Line"), ("fb", "Fly"), ("pu", "Pop"))


def side_of(conn: sqlite3.Connection, pid: int) -> str:
    row = conn.execute("SELECT role FROM players WHERE player_id = ?", (pid,)).fetchone()
    return "pitcher" if row is not None and row[0] in _PITCHER_ROLES else "batter"


# batted_ball_season's key is (year, player_id, side) WITHOUT ROWID, so a lookup by player alone scans the table: ask season by season.
HAS_SEASON_SQL = "SELECT 1 FROM batted_ball_season WHERE year = ? AND player_id = ? AND side = ?"


def seasons_of(conn: sqlite3.Connection, pid: int, side: str) -> list[int]:
    """The seasons in which the player has aggregate rows on this side, newest first; none when the league has no aggregates.

    One primary-key lookup per season the league has (a handful), never a scan of every player's rows."""
    try:
        years = [r[0] for r in conn.execute("SELECT year FROM batted_ball_league_season ORDER BY year DESC")]
        return [y for y in years if conn.execute(HAS_SEASON_SQL, (y, pid, side)).fetchone() is not None]
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return []
        raise                                    # a locked or damaged database is a fault, not "nothing to show"


# ---------------------------------------------------------------- the rules
def type_key(mix: dict[str, float], league: dict[str, Optional[float]], side: str) -> str:
    """The kind of ball he hits most beyond the league's share (by at least TYPE_BAND points), or 'even'.

    The excess is rounded before the comparison, so exactly five points is a type. A tie goes to the earlier kind in
    ``TYPE_KINDS`` (ground balls, then line drives, then fly balls). A kind whose league share is missing is skipped."""
    best, over = "even", TYPE_BAND
    for k in TYPE_KINDS[side]:
        lk = league.get(k)
        if lk is None:
            continue
        d = round(mix[k] - lk, _EPS_DP)
        if d >= TYPE_BAND and (best == "even" or d > over):
            best, over = k, d
    return best


def quality_key(expected: float, league_expected: float, side: str) -> str:
    """'good', 'bad' or 'even': his expected value on contact against the league's (a pitcher wants it lower)."""
    d = round(expected - league_expected, _EPS_DP)
    d = -d if side == "pitcher" else d
    return "good" if d >= QUALITY_BAND else ("bad" if d <= -QUALITY_BAND else "even")


def gap_band(bip: int) -> float:
    return GAP_SD_PER_BALL / math.sqrt(bip)


def gap_key(gap: float, bip: int) -> Optional[str]:
    """'ahead', 'behind' or 'even' from a hitter's gap (produced minus expected wOBA value on contact); None below the minimum count."""
    if bip < MIN_BATTED_BALLS:
        return None
    score = round(gap, _EPS_DP)
    band = round(gap_band(bip), _EPS_DP)
    return "ahead" if score >= band else ("behind" if score <= -band else "even")


# ---------------------------------------------------------------- the figures
def figures(t: dict[str, Any]) -> dict[str, Any]:
    """Every figure of one player's season totals; None where the denominator is missing (a failed gate has no model figures).

    ``sum_ev`` (``batted_ball_season``) and ``hard_ev_cut`` (the league row) are NOT NULL in the schema, so they need no guard."""
    bip = t["bip"]
    xw = t["sum_xwoba"] / t["xwoba_bip"] if t["sum_xwoba"] is not None and t["xwoba_bip"] else None
    woba = t["sum_woba"] / t["woba_bip"] if t["sum_woba"] is not None and t["woba_bip"] and xw is not None else None
    return {"ev": t["sum_ev"] / bip, "hard": 100 * t["hard_n"] / bip, "sweet": 100 * t["sweet_n"] / bip, "xw": xw, "woba": woba,
            "barrel": 100 * t["barrel_n"] / t["barrel_bip"] if t["barrel_n"] is not None and t["barrel_bip"] else None,
            "gb": 100 * t["gb_n"] / bip, "ld": 100 * t["ld_n"] / bip, "fb": 100 * t["fb_n"] / bip, "pu": 100 * t["pu_n"] / bip,
            "sprint": t["sprint_sum"] / t["sprint_n"] if t["sprint_n"] else None}


def _pct(v: Optional[float]) -> Optional[float]:
    return None if v is None else 100 * v


def _league_values(lg: dict[str, Any]) -> dict[str, Any]:
    pct = _pct
    return {"ev": lg["lg_ev"], "sweet": pct(lg["lg_sweet"]), "barrel": pct(lg["lg_barrel"]), "xw": lg["lg_xwoba_con"], "woba": lg["lg_woba_con"],
            "gb": pct(lg["lg_gb"]), "ld": pct(lg["lg_ld"]), "fb": pct(lg["lg_fb"]), "pu": pct(lg["lg_pu"]), "sprint": lg["lg_sprint"]}


def _his_rows(conn: sqlite3.Connection, pid: int, side: str, season: int) -> list[tuple[float, float, int, int, Optional[str]]]:
    """His batted balls (exit velocity, launch angle, result code, sacrifice flag, date) for the season: one indexed lookup of his own rows."""
    col = "batter_id" if side == "batter" else "pitcher_id"                # a fixed column name, never the caller's input
    out = []
    for r in conn.execute(f"SELECT exit_velo, launch_angle, result, sac, date FROM plate_appearances WHERE {col} = ? AND year = ? AND game_type = ? "
                          "ORDER BY date", (pid, season, reader.REGULAR_SEASON)):
        if cq.is_batted({"exit_velo": r[0], "launch_angle": r[1], "result": r[2], "sac": r[3]}):
            out.append((r[0], r[1], r[2], r[3] or 0, r[4]))
    return out


def outcome_of(result: int, sac: int) -> str:
    """The page's outcome letter of a batted ball: s, d, t, h for the hits, f for a flagged air out (a sacrifice fly), o for any other out."""
    return _RESULT_OUTCOME.get(result) or ("f" if (result == 5 and sac) else "o")


def _mmdd(date: Any) -> int:
    """Month and day of an ISO date as MMDD (813 for August 13), 0 when the stored date is missing or not a date: the page then says no date."""
    try:
        return int(date[5:7]) * 100 + int(date[8:10])
    except (TypeError, ValueError):
        return 0


def statcast(rows: list[tuple[float, float, int, int, Optional[str]]], lg_shares: Optional[Sequence[float]]) -> dict[str, Any]:
    """The Statcast map's data from his batted balls: each ball's class (``ball_classes``, computed here, never stored), the tally by
    result, his share of balls in each class beside the league's (``lg``, None without a league), and either the balls themselves
    (``balls``: whole exit velocity and angle, result letter, month and day as MMDD (0 when the date is missing), class index) or, over
    ``MAX_DOTS`` balls, the counts per contact-model bin per result (``cells``: bin, then a count for each of ``OUTCOMES``). The class
    of a ball is worked out from its exact values; the dot is sent (and drawn) at whole numbers, so a dot within half a mph or half a
    degree of a class edge can sit on the neighbouring colour while its class in the tooltip and the key is the exact one. ``regions``
    is the class table's painted regions, the same for every league: a constant 1.6 KB table (measured) sent in every reply, which is 15 to 30 KB
    with the balls (measured on the test fixture and one real season); it is not worth a second request."""
    n = len(rows)
    counts = [0] * len(bc.KEYS)
    tally: dict[str, int] = {}
    balls: list[list[Any]] = []
    cells: dict[cq.Bin, list[int]] = {}
    for ev, la, res, sac, date in rows:
        k = bc.class_index(ev, la)
        o = outcome_of(res, sac)
        counts[k] += 1
        tally[o] = tally.get(o, 0) + 1
        if n <= MAX_DOTS:
            balls.append([round(ev), round(la), o, _mmdd(date), k])
        else:
            cells.setdefault(cq.bin_of(ev, la), [0] * len(OUTCOMES))[OUTCOMES.index(o)] += 1
    classes = [{"key": key, "name": name, "desc": desc, "n": counts[i], "share": round(counts[i] / n, 4) if n else 0.0,
                "lg": None if lg_shares is None else round(lg_shares[i], 4)} for i, (key, name, desc) in enumerate(bc.CLASSES)]
    return {"balls": balls if n <= MAX_DOTS else None, "cells": None if n <= MAX_DOTS else [[e, j, *c] for (e, j), c in sorted(cells.items())],
            "tally": tally, "classes": classes, "regions": bc.region_columns(), "ev_step": bc.EV_STEP, "dots_cap": MAX_DOTS}


def _his_class_values(balls: list[tuple[float, float]], model: cq.ContactModel) -> dict[str, tuple[int, float]]:
    """(balls, summed model value) of his batted balls by launch-angle class."""
    acc: dict[str, tuple[int, float]] = {k: (0, 0.0) for k, _ in _CLASS_NAMES}
    for ev, la in balls:
        k = bba.launch_class(la)
        n, total = acc[k]
        acc[k] = (n + 1, total + model.predict(ev, la))
    return acc


def tint(his: float, league: float, side: str) -> float:
    """0 (blue, worse) to 1 (red, better): his value per ball against the league's over TINT_SPAN, flipped for a pitcher, clamped."""
    d = his - league
    d = -d if side == "pitcher" else d
    return round(0.5 + max(-1.0, min(1.0, d / TINT_SPAN)) * 0.5, 3)


def _tints(conn: sqlite3.Connection, league_dir: Path, balls: list[tuple[float, float]], side: str, season: int) -> dict[str, Optional[float]]:
    """0 (blue, worse) to 1 (red, better) for each kind of his contact: his value per ball against the league's, flipped for a pitcher."""
    none: dict[str, Optional[float]] = {k: None for k, _ in _CLASS_NAMES}
    woba = reader.load_league_woba(league_dir)
    lc = reader.league_contact_model(conn, woba, season) if woba is not None else None
    if lc is None or lc.model is None or lc.class_values is None:
        return none
    out = dict(none)
    for k, (n, total) in _his_class_values(balls, lc.model).items():
        if n >= MIN_CLASS_BALLS:
            out[k] = tint(total / n, lc.class_values[k], side)
    return out


def histogram(scores: list[float]) -> tuple[list[int], dict[str, int]]:
    """HIST_BINS bars from -HIST_SPAN to +HIST_SPAN, both ends inside; a score beyond the span goes in the end bar and is counted as overflow."""
    bars = [0] * HIST_BINS
    overflow = {"low": 0, "high": 0}
    for s in scores:
        if s < -HIST_SPAN:
            overflow["low"] += 1
        elif s > HIST_SPAN:
            overflow["high"] += 1
        c = max(-HIST_SPAN, min(HIST_SPAN, s))
        bars[min(HIST_BINS - 1, int(round((c + HIST_SPAN) / (2 * HIST_SPAN) * HIST_BINS, 9)))] += 1
    return bars, overflow


_GAP_CACHE: dict[tuple[Any, ...], tuple[list[int], list[float], dict[str, int]]] = {}
_GAP_CACHE_MAX = 64           # emptied whole when full: a handful of leagues, seasons and sides is far below this
# No lock: two requests that miss at once both read the season and store the same value; the last write wins and nothing is lost.


def clear_histogram_cache() -> None:
    _GAP_CACHE.clear()


def league_gap(conn: sqlite3.Connection, season: int, source_sig: str) -> tuple[list[int], list[float], dict[str, int]]:
    """The league's hitters' gap scores (produced minus expected wOBA value on contact: high is ahead of his contact), pooled over every
    hitter with at least MIN_BATTED_BALLS balls that season: (bars, sorted scores, overflow). Kept per database file, season and the
    season's ``source_sig`` in ``_GAP_CACHE`` (in memory, per process), so it is read again only when the season is rebuilt. An
    in-memory database (no file) is never cached. Hitters only: a pitcher has no such verdict."""
    path = reader._db_file(conn)
    key = (path, season, source_sig)
    if path is not None and key in _GAP_CACHE:
        return _GAP_CACHE[key]
    scores = []
    for t in bba.season_totals_by_player(conn, "batter", [season], MIN_BATTED_BALLS).values():
        f = figures(t)
        if f["xw"] is not None and f["woba"] is not None:
            scores.append(f["woba"] - f["xw"])
    bars, overflow = histogram(scores)
    value = (bars, sorted(scores), overflow)
    if path is not None:
        if len(_GAP_CACHE) >= _GAP_CACHE_MAX:
            _GAP_CACHE.clear()
        _GAP_CACHE[key] = value
    return value


def gap_standing(score: float, scores: list[float]) -> str:
    """One plain sentence on where a hitter's results sit against his contact among the league's hitters ('' with nobody to compare):
    further ahead of it than most, or further behind."""
    if not scores:
        return ""
    below = 100 * sum(1 for s in scores if s < score) / len(scores)
    above = 100 * sum(1 for s in scores if s > score) / len(scores)
    return (f" Further ahead of his contact than {below:.0f}% of the league's hitters." if below >= above
            else f" Further behind his contact than {above:.0f}% of the league's hitters.")


def _fmt(v: float, dec: int) -> str:
    return f"{v:.{dec}f}"


def _lg(v: Optional[float], dec: int, unit: str = "") -> str:
    """A league figure for the disclosure; '' when the league row has none (a NULL column never breaks the card)."""
    return "" if v is None else f"{v:.{dec}f}{unit}"


def _numbers(side: str, f: dict[str, Any], lgv: dict[str, Any], cut: float, gate: bool) -> list[dict[str, str]]:
    """The exact figures for the 'Show the numbers' disclosure, in plain labels (the standard name is the tooltip)."""
    pit = side == "pitcher"
    he = "they" if pit else "he"
    out = [{"label": f"How hard {he} hit{'' if pit else 's'} it", "value": f"{_fmt(f['ev'], 1)} mph", "league": _lg(lgv['ev'], 1, " mph"), "tip": "Average exit velocity"},
           {"label": "Balls in the league's hardest quarter", "value": f"{_fmt(f['hard'], 0)}%", "note": f"{cut:.0f}+ mph", "tip": "Hard-hit rate"},
           {"label": "Balls at the best angle", "value": f"{_fmt(f['sweet'], 0)}%", "league": _lg(lgv['sweet'], 0, "%"), "tip": "Sweet-spot rate (8 to 32 degrees)"}]
    if f["barrel"] is not None:
        out.append({"label": "Barrels", "value": f"{_fmt(f['barrel'], 1)}%", "league": _lg(lgv['barrel'], 1, "%"), "tip": "Barrel rate: the Barrel class of the Statcast map"})
    for k, name in (("gb", "Ground balls"), ("ld", "Line drives"), ("fb", "Fly balls"), ("pu", "Pop-ups")):
        out.append({"label": name, "value": f"{_fmt(f[k], 0)}%", "league": _lg(lgv[k], 0, "%"), "tip": "Share of batted balls"})
    if gate and f["xw"] is not None and f["woba"] is not None:
        out.append({"label": f"What the contact {'allowed ' if pit else ''}should have produced", "value": _fmt(f["xw"], 3),
                    "league": _lg(lgv["xw"], 3), "tip": "xwOBA on contact"})
        out.append({"label": f"What it {'allowed' if pit else 'produced'}", "value": _fmt(f["woba"], 3), "league": _lg(lgv["woba"], 3), "tip": "wOBA on contact"})
    if not pit and f["sprint"] is not None:
        out.append({"label": "Sprint speed", "value": _fmt(f["sprint"], 1), "league": _lg(lgv["sprint"], 1), "tip": "Sprint speed"})
    return out


def profile(conn: sqlite3.Connection, league_dir: Path, pid: int, side: str, season: Optional[int] = None, brief: bool = False) -> dict[str, Any]:
    """The card's data; ``{"show": False}`` when the league has no aggregates, he has no rows, or the season is not one of his
    (an unknown season is not an error: the card simply has nothing to show for it). ``brief`` stops at the headline (the player page's
    one-line Statcast teaser needs no map, ribbon or numbers): no ball is read."""
    seasons = seasons_of(conn, pid, side)
    if not seasons or (season is not None and season not in seasons):
        return {"show": False}
    season = season if season is not None else seasons[0]
    pit = side == "pitcher"
    title = "Batted balls allowed" if pit else "Batted balls"
    lg_row = conn.execute("SELECT * FROM batted_ball_league_season WHERE year = ?", (season,))
    cols = [d[0] for d in lg_row.description]
    lg_vals = lg_row.fetchone()
    t = bba.season_totals(conn, pid, side, [season])
    if lg_vals is None or not t["bip"]:
        return {"show": False}
    lg = dict(zip(cols, lg_vals))
    gate = bool(lg["gate_passed"])
    base = {"show": True, "side": side, "season": season, "seasons": seasons, "bip": t["bip"], "min": MIN_BATTED_BALLS, "title": title, "gate": gate}
    if t["bip"] < MIN_BATTED_BALLS:
        return {**base, "state": "sofar"}
    f = figures(t)
    lgv = _league_values(lg)
    mix = {k: f[k] for k, _ in _CLASS_NAMES}
    lmix = {k: lgv[k] for k, _ in _CLASS_NAMES}
    tkey = type_key(mix, lmix, side)
    qkey = quality_key(f["xw"], lgv["xw"], side) if gate and f["xw"] is not None and lgv["xw"] is not None else None
    tone = None
    if qkey is not None:
        d = f["xw"] - lgv["xw"]
        tone = round(50 + max(-1.0, min(1.0, (-d if pit else d) / (2 * QUALITY_BAND))) * 50)
    headline: dict[str, Any] = {"type": PHRASES["type"][side][tkey], "quality": PHRASES["quality"][side][qkey] if qkey else None, "tone": tone}
    if brief:
        return {**base, "state": "ok", "headline": headline}
    who = "the balls he allowed" if pit else "his batted balls"
    rows = _his_rows(conn, pid, side, season)
    balls = [(r[0], r[1]) for r in rows]
    lg_shares = reader.league_class_shares(conn, season)
    sc = statcast(rows, lg_shares) if rows and lg_shares is not None else None
    tints = _tints(conn, league_dir, balls, side, season) if gate else {k: None for k, _ in _CLASS_NAMES}
    tips = {k: f"{name} balls: {mix[k]:.0f}% of {who}" + (f" (league {lmix[k]:.0f}%)." if lmix[k] is not None else ".") for k, name in _CLASS_NAMES}
    # Barrels are the Barrel class of the Statcast map (ball_classes), counted from his own balls, so the ribbon, the key and the numbers
    # agree. The Advanced tab's barrel rate is a different, model-based figure (the league's top 7% of bins) and is not changed here.
    barrel: Optional[dict[str, Any]] = None
    if sc is not None and lg_shares is not None:
        bv, bl = 100 * sc["classes"][0]["share"], 100 * lg_shares[0]
        barrel = {"value": round(bv, 1), "league": round(bl, 1),
                  "tip": f"Barrels: {bv:.1f}% of {who} (league {bl:.1f}%). Hit hard at the best angle: {bc.BARREL_MIN_EV:.0f} mph or more, in a window of angles that widens with speed."}
    f = {**f, "barrel": None if barrel is None else barrel["value"]}
    lgv = {**lgv, "barrel": None if barrel is None else barrel["league"]}
    results: Optional[dict[str, Any]] = None          # a hitter's results against his contact; a pitcher has none
    if not pit and gate and f["xw"] is not None and f["woba"] is not None:
        gap = f["woba"] - f["xw"]
        key = gap_key(gap, t["bip"])
        bars, scores, overflow = league_gap(conn, season, lg["source_sig"])
        sentence = f"He produced {f['woba']:.3f} on contact; his contact should have produced {f['xw']:.3f}."
        results = {"kind": key, "word": PHRASES["gap"][key], "produced": round(f["woba"], 3), "expected": round(f["xw"], 3), "gap": round(gap, 3),
                   "score": round(gap, 4), "span": HIST_SPAN, "band": round(gap_band(t["bip"]), 4), "hist": bars, "overflow": overflow,
                   "tip": sentence + (gap_standing(gap, scores) if key != "even" else "")}      # inside the band the chip says "in line"
    summary = f"{headline['type']}{', ' + headline['quality'].lower() if headline['quality'] else ''}. {t['bip']} batted balls{' allowed' if pit else ''} in {season}."
    summary += " " + ", ".join(f"{name.lower()} {mix[k]:.0f}%" + (f" (league {lmix[k]:.0f}%)" if lmix[k] is not None else "")
                               for k, name in _CLASS_NAMES) + "."
    if barrel:
        summary += f" Barrels {barrel['value']:.1f}% (league {barrel['league']:.1f}%)."
    if results:
        summary += f" {results['tip']} {results['word']}."
    return {**base, "state": "ok", "headline": headline,
            "mix": {"shares": {k: round(v, 1) for k, v in mix.items()}, "league": {k: None if v is None else round(v, 1) for k, v in lmix.items()},
                    "tint": tints,
                    "names": {k: n for k, n in _CLASS_NAMES}, "tips": tips, "barrel": barrel},
            "results": results, "numbers": _numbers(side, f, lgv, lg["hard_ev_cut"], gate), "summary": summary,
            "statcast": sc}
