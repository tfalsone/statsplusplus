"""The data behind the player page's "Recent form" panel (#145 slice 5). Read-only: nothing is written anywhere.

``recent_form(conn, league_dir, player_id, window=, stat=)`` gives one JSON-ready dict: the player's current value over
the last ``window`` plate appearances (batters faced for a pitcher), his season value, the league's value and a trend
line over the season, the stats the league can offer and a small card (value and trend) for each of them. It is built
from ``rolling_stats`` over the player's stored series (``data/plate_appearance_reader.py``).

Two things keep a page view cheap. The league reference is one grouped read of the season and the contact-quality model
is built once, both kept in memory per process for ``plate_appearance_reader.CONTACT_TTL`` seconds, so a request inside
that time reads only the player's own rows. And xwOBA is offered only when the league's own gate passed.
"""

from __future__ import annotations

import logging
import math
import sqlite3
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Optional

from statsplusplus import contact_quality as cq
from statsplusplus import rolling_stats as rs
from statsplusplus.data import expected_form
from statsplusplus.data import pitcher_outs
from statsplusplus.data import plate_appearance_reader as reader

# Where he stands: the recent window against the LEAGUE average of the same stat (not against his own season), in the stat's
# own units (a rate in percentage points). A rule of thumb, unvalidated: the "about the same as the league" margin is set once
# for 100 plate appearances (about the usual swing of that many plate appearances in a stat) and narrows with the square root
# of the window, because a longer window moves around less. Beyond the margin he is above or below the league (better or
# worse, by the stat's direction), beyond twice the margin well above or below. A window shorter than MIN_VERDICT_WINDOW is
# too few plate appearances to call, and a league with no average to compare with gets no verdict and no colour.
STEADY_BAND_AT_100 = {"woba": 0.035, "xwoba": 0.035, "ops": 0.08, "k_pct": 4.0, "bb_pct": 3.0}
# A pitcher's margins at 100 batters faced: each is about 0.6 of how far that stat typically moves between 100-batter windows,
# its spread across pitchers with 300 or more batters faced, measured on one league (wOBA against .035 of .056, xwOBA against
# .025 of .040, FIP 0.8 of 1.3 runs, K-BB% 4.5 of 7.1 points, K% 3.5 of 5.8, BB% 2.0 of 3.4). A starting rule of thumb,
# unvalidated (not fitted, not tested on other leagues); like the hitter's it narrows with the square root of the window.
PITCHER_BAND_AT_100 = {"woba": 0.035, "xwoba": 0.025, "fip": 0.8, "k_minus_bb": 4.5, "k_pct": 3.5, "bb_pct": 2.0}
MIN_VERDICT_WINDOW = 50
# The sentence for each tier, from well worse to well better than the league (tier + 2 indexes it). A stat where higher is
# better reads above and below the league; one where lower is better (a pitcher's wOBA against, a batter's K%) reads better
# and worse, so the words always say which side the player is on.
STANDING_KEYS = ("well_worse", "worse", "about", "better", "well_better")
STANDING_TEXT = {
    True: ("Well below the league", "Below the league", "About the league average", "Above the league", "Well above the league"),
    False: ("Well worse than the league", "Worse than the league", "About the league average", "Better than the league",
            "Well better than the league"),
}
NOT_ENOUGH_TEXT = "Too few to compare with the league"
STANDING_NOTE = ("Colour compares the recent numbers with the league average, not with his own season: red is better than "
                 "the league, blue is worse and grey is about the same. \"About the same\" is only a rule of thumb, a margin "
                 "that gets smaller the more plate appearances are counted.")
STANDING_NOTE_PITCHER = STANDING_NOTE.replace("plate appearances", "batters faced")
NO_FIP_TEXT = "Too few outs in this window to work out FIP"
MIN_LEAGUE_PA = 2000                # below this a league average is not shown (a fixed floor, not tuned)
DEFAULT_STAT = "woba"
MAX_POINTS = 140                    # a trend line needs no more points than this to read the same
MIN_DAY_POINTS = 30                 # a hitter's window is offered when it gives at least this many game days of trend
MIN_BF_MARGIN = 30                  # a pitcher's window is offered when he has faced at least the window plus this many batters
HINT = {"batter": f"Greyed out: under {MIN_DAY_POINTS} game days.",
        "pitcher": f"Greyed out: a window opens {MIN_BF_MARGIN} batters after its size."}
_PITCHER_ROLES = (11, 12, 13)
_PERCENT = ("k_pct", "bb_pct", "k_minus_bb")
_ERA_LIKE = ("fip",)                # runs per 9 innings: read like an earned run average, two decimals

# Menu order, name and group, by side. The labels are the standard names; the group headings and the one-line description
# under each stat carry the plain meaning. "Results" is what happened, "Expected" what the contact (or his own
# strikeouts, walks and home runs) says should have. A pitcher's menu has no OPS (it says what wOBA does), and a hitter's
# has no FIP or K-BB%.
_STATS_BY_SIDE: dict[str, tuple[tuple[str, str, str], ...]] = {
    "batter": (("woba", "wOBA", "Results"), ("xwoba", "xwOBA", "Expected"), ("k_pct", "K%", "Discipline"),
               ("bb_pct", "BB%", "Discipline"), ("ops", "OPS", "Results")),
    "pitcher": (("woba", "wOBA against", "Results"), ("xwoba", "xwOBA against", "Expected"), ("fip", "FIP", "Expected"),
                ("k_minus_bb", "K-BB%", "Strikeouts and walks"), ("k_pct", "K%", "Strikeouts and walks"),
                ("bb_pct", "BB%", "Strikeouts and walks")),
}
_KNOWN_STATS = frozenset(k for menu in _STATS_BY_SIDE.values() for k, _, _ in menu)
_UNIT_NAMES = {"PA": "plate appearances", "BF": "batters faced"}
_UNIT_OF_SIDE = {"batter": "PA", "pitcher": "BF"}
MAX_CARD_POINTS = 60                # a card's sparkline needs no more points than this
# One plain sentence per stat, worded for the batter and for the pitcher whose batters faced are counted (see _describe).
_DESC = {
    "woba": {"batter": "How much each trip to the plate was worth.",
             "pitcher": "How much each batter he faced added for the batting team."},
    "xwoba": {"batter": "The same, but each ball in play is valued by how hard and at what angle it was hit.",
              "pitcher": "The same, but each ball in play is valued by how hard and at what angle it was hit."},
    "ops": {"batter": "Getting on base plus power.", "pitcher": "Getting on base plus power, against him."},
    "k_pct": {"batter": "Share of plate appearances that end in a strikeout.", "pitcher": "Share of batters faced that strike out."},
    "bb_pct": {"batter": "Share of plate appearances that end in a walk.", "pitcher": "Share of batters faced that walk."},
    "k_minus_bb": {"batter": "Strikeouts minus walks, as a share of plate appearances.",
                   "pitcher": "Share of batters faced that strike out, minus the share that walk."},
    "fip": {"batter": "", "pitcher": "Runs per 9 innings he should have allowed, judged only by strikeouts, walks, hit batters "
                                     "and home runs."},
}
_TIP_EXTRA = {"xwoba": "The league figure is counted the same way over all of this season's plate appearances.",
              "fip": "The league figure is the league's earned run average this season so far: FIP is set so the league "
                     "averages it. Innings are counted from the outs made while he faced each batter, which can miss an out "
                     "in the last inning of a game (about half a percent of a league's outs)."}


_BASIS = "Every plate appearance in the league this season so far, counted the way his are."
_BASIS_FIP = "The league's earned run average this season so far: FIP is set so the league averages it."
_BASIS_CONTACT = ("Every plate appearance in the league this season so far, counted the same way: each ball in play at its "
                  "modelled value, everything else as it happened.")


logger = logging.getLogger(__name__)
EXPECTED_NOTE = ("The grey band is where players with his ratings usually land, worked out from this league's own players: about "
                 "two windows in three end up inside it. It is a rule of thumb and says nothing about the colour, which "
                 "compares with the league average.")


def _expected(conn: sqlite3.Connection, league_dir: Path, player_id: int, side: str, stat: str, window: int, season: int,
              enough: bool) -> dict[str, Any]:
    """The ratings band for the chosen stat and window (``expected_form.expectation``), with its plain note when it is shown
    (and, for a ``weak`` band, the sentence that the ratings explain little), or the plain ``reason_text`` when there is none.
    Display only and never needed: a fault in the fit costs the band, not the panel."""
    none: dict[str, Any] = {"shown": False, "value": None, "low": None, "high": None, "weak": False}
    out: dict[str, Any]
    if stat not in expected_form.BAND_STATS.get(side, {}):         # a stat without a band is that, whatever the window
        out = dict(none, reason="not_offered")
    elif window < expected_form.MIN_WINDOW:                       # then the window is judged: a short window is short whatever he has
        out = dict(none, reason="short_window")
    elif not enough:
        out = dict(none, reason="short_series")
    else:
        try:
            out = expected_form.expectation(conn, league_dir, player_id, side, stat, window, season)
        except (ValueError, ArithmeticError, sqlite3.Error, OSError):
            logger.warning("the ratings band could not be worked out for player %s (%s)", player_id, stat, exc_info=True)
            out = dict(none, reason="no_fit")
    out["note"] = (EXPECTED_NOTE + (" " + expected_form.WEAK_NOTE if out["weak"] else "")) if out["shown"] else None
    out["weak_note"] = expected_form.WEAK_NOTE if out["shown"] and out["weak"] else None
    out["reason_text"] = expected_form.REASONS.get(out["reason"]) if out["reason"] else None
    return out


class BadRequest(ValueError):
    """A window or stat the caller asked for that the league cannot offer (a 400). Any other ValueError is a fault."""


def band(stat: str, window: int, side: str = "batter") -> float:
    """How far the recent value must be from the league average to be called above or below it: the side's margin at 100
    plate appearances or batters faced (STEADY_BAND_AT_100, PITCHER_BAND_AT_100), scaled by the square root of 100 over the window."""
    table = PITCHER_BAND_AT_100 if side == "pitcher" else STEADY_BAND_AT_100
    return table[stat] * math.sqrt(100 / window)


def _standing(stat: str, window: int, current: Optional[float], league: Optional[float], higher_is_better: bool,
              side: str = "batter") -> tuple[Optional[str], Optional[str]]:
    """``(tier key, sentence)`` for the recent window against the league average: one of STANDING_KEYS, or None with no
    verdict. Better means better for the player (a pitcher is better when the numbers against him are lower:
    ``higher_is_better`` carries the direction). No value or no league average: nothing to say and no colour; a window under
    MIN_VERDICT_WINDOW: a plain "too few" line and no colour."""
    if current is None or league is None:
        return None, None
    if window < MIN_VERDICT_WINDOW:
        return None, NOT_ENOUGH_TEXT
    ahead = (current - league) if higher_is_better else (league - current)      # positive: better than the league
    margin = band(stat, window, side)
    tier = 2 if ahead >= 2 * margin else 1 if ahead >= margin else -2 if ahead <= -2 * margin else -1 if ahead <= -margin else 0
    return STANDING_KEYS[tier + 2], STANDING_TEXT[higher_is_better][tier + 2]


def _describe(stat: str, side: str) -> str:
    """The one-line description under a stat in the menu: what it is, and which way is better for this player."""
    return f"{_DESC[stat][side]} {'Higher' if rs.higher_is_better(stat, side) else 'Lower'} is better."


def _tip(stat: str, side: str) -> str:
    """The tooltip: the description, then what else the reader needs to know about how the stat is counted."""
    return " ".join(x for x in (_describe(stat, side), _TIP_EXTRA.get(stat), rs.NOTES.get(stat)) if x)


def _side(conn: sqlite3.Connection, player_id: int) -> Optional[str]:
    row = conn.execute("SELECT role FROM players WHERE player_id = ?", (player_id,)).fetchone()
    if row is None:
        return None
    return "pitcher" if row[0] in _PITCHER_ROLES else "batter"


def _expected_from(model: Optional[cq.ContactModel]) -> Optional[rs.Expected]:
    """What a row is worth by contact quality: the model's value for a batted ball, None for anything else."""
    if model is None:
        return None

    def expected(row: Any) -> Optional[float]:
        return model.predict(row["exit_velo"], row["launch_angle"]) if cq.is_batted(row) else None
    return expected


def _format(stat: str) -> str:
    return "pct" if stat in _PERCENT else "era" if stat in _ERA_LIKE else "rate"


def _scale(stat: str, value: Optional[float]) -> Optional[float]:
    return None if value is None else (100.0 * value if stat in _PERCENT else value)


def _by_day(points: Sequence[rs.TrendPoint]) -> list[rs.TrendPoint]:
    """One point per game day: the rolling value after that day's last plate appearance (batter faced).

    A hitter has several plate appearances a game, and the rolling value after each is a different point on the same date,
    which a chart that puts the date on its x axis draws as a vertical stalk. The last value of the day is the number the
    reader means ("where was he after that game"), and its ``pa`` is that day's last, so the tooltip's range stays exact.
    The final point is the last plate appearance, so it equals the current value; the first is the first game day with a
    full window. A point with no date stands alone.
    """
    return [p for i, p in enumerate(points) if p.date is None or i == len(points) - 1 or points[i + 1].date != p.date]


def _pitcher_windows(n: int) -> tuple[list[dict[str, Any]], int]:
    """A pitcher's windows: one point per batter faced, so a window of ``w`` ends on ``n - w + 1`` batters. It is
    ``available`` once he has faced ``w + MIN_BF_MARGIN`` of them (a starter's 28 starts are 670 batters, not 28 points).
    ``reason`` is how many batters he has so far, or how many more it needs."""
    out: list[dict[str, Any]] = []
    for w in rs.WINDOWS:
        ok = n >= w + MIN_BF_MARGIN
        if ok:
            reason = None
        elif n < w:
            reason = f"{n} BF so far"
        else:
            reason = f"needs {w + MIN_BF_MARGIN - n} more BF"
        out.append({"n": w, "available": ok, "points": max(0, n - w + 1), "reason": reason})
    best = [x["n"] for x in out if x["available"]]
    return out, (max(best) if best else rs.WINDOWS[0])


def _trend(points: Sequence[rs.TrendPoint], side: str) -> list[rs.TrendPoint]:
    """The points the chart is drawn from: a hitter's one per game day, a pitcher's one per batter faced (its x axis is
    the count of batters faced, so no two share a position and nothing is drawn as a stalk)."""
    return list(points) if side == "pitcher" else _by_day(points)


def _windows(rows: Sequence[Mapping[str, Any]], unit: str) -> tuple[list[dict[str, Any]], int]:
    """A hitter's windows: each preset with how many game days of trend it would give, in one pass over his dates.

    ``points`` is the count the day-collapsed chart would have (the window's ends, one per date). A window is
    ``available`` from MIN_DAY_POINTS of them. ``reason`` says why not: how many plate appearances he has so far, or how
    many more at his pace (plate appearances a game day) would give 30 days. Returns the list and the default window: the
    longest available one, else the smallest preset.
    """
    n = len(rows)
    dates = [r.get("date") for r in rows]
    days_from = [0] * (n + 1)                       # days_from[i]: game days among the window ends rows[i:], i.e. points of window i + 1
    for i in range(n - 1, -1, -1):
        last = dates[i] is None or i == n - 1 or dates[i + 1] != dates[i]
        days_from[i] = days_from[i + 1] + (1 if last else 0)
    per_day = n / days_from[0] if days_from[0] else 1.0
    out: list[dict[str, Any]] = []
    for w in rs.WINDOWS:
        points = days_from[w - 1] if n >= w else 0
        ok = points >= MIN_DAY_POINTS
        if ok:
            reason = None
        elif n < w:
            reason = f"{n} {unit} so far"
        else:
            reason = f"needs about {max(1, math.ceil((MIN_DAY_POINTS - points) * per_day))} more {unit}"
        out.append({"n": w, "available": ok, "points": points, "reason": reason})
    best = [x["n"] for x in out if x["available"]]
    return out, (max(best) if best else rs.WINDOWS[0])


def _thin(points: Sequence[rs.TrendPoint], limit: int = MAX_POINTS) -> list[rs.TrendPoint]:
    """At most ``limit`` evenly spaced points, always keeping the first and the last."""
    keep = list(points)
    if len(keep) > limit:
        step = (len(keep) - 1) / (limit - 1)
        keep = [keep[round(i * step)] for i in range(limit)]
    return keep


def _card(key: str, label: str, res: rs.RollingResult, side: str = "batter") -> dict[str, Any]:
    """One stat's card for the menu: its value in this window (the season's when there is no full window yet, exact)
    and a small trend of its own (its points rounded to 4 decimals; the chart carries the series at full length).
    The trend is left empty when it is not a line: a series shorter than the window, a window that is the whole series
    (one point), or any point the stat cannot compute (for example OPS over a run of walks, with no at-bats, or a pitcher's FIP
    in a window with too few outs): the card then shows its value and no sparkline, and the chart itself has a gap there."""
    value = _scale(key, res.current if res.enough else res.season)
    pts = [_scale(key, p.value) for p in _thin(_trend(res.points, side), MAX_CARD_POINTS)]
    trend = [round(v, 4) for v in pts if v is not None] if len(pts) >= 2 and None not in pts else []
    return {"key": key, "value": value, "format": _format(key), "points": trend}


def _round(value: Optional[float]) -> Optional[float]:
    """The chart's points to 4 decimals (a rate reads to .001): a smaller payload, no visible difference."""
    return None if value is None else round(value, 4)


# ---------------------------------------------------------------------------------------------------------------------
# one y range per player and stat (#145): switching windows does not rescale the chart
# ---------------------------------------------------------------------------------------------------------------------

AXIS_WINDOWS = (50, 100, 200)       # the windows with a ratings band; their lines and bands set the one range
AXIS_CACHE_SIZE = 512
_AXIS_CACHE: dict[tuple[Any, ...], dict[int, tuple[float, float]]] = {}      # the lines' extents per window; the bands are read fresh
_AXIS_LOCK = threading.Lock()


def clear_axis_cache() -> None:
    with _AXIS_LOCK:
        _AXIS_CACHE.clear()


def _line_extent(res: rs.RollingResult, stat: str, side: str) -> Optional[tuple[float, float]]:
    """The lowest and highest point the chart draws for this window (its thinned points, in panel units), or None."""
    vals = [v for v in (_round(_scale(stat, p.value)) for p in _thin(_trend(res.points, side))) if v is not None]
    return (min(vals), max(vals)) if vals else None


def _axis_lines(conn: sqlite3.Connection, player_id: int, side: str, stat: str, season: int, series: rs.PaSeries,
                windows: Sequence[Mapping[str, Any]], window: int, res: rs.RollingResult, rolled: Any,
                weights: Optional[rs.LeagueWoba], fip: Optional[pitcher_outs.FipConstant],
                model: Optional[cq.ContactModel]) -> dict[int, tuple[float, float]]:
    """``{window: (lowest, highest point drawn)}`` for each of AXIS_WINDOWS that is offered to him and has a full window.
    Kept per database file, player, stat, season and what the series and the league reference hold (his plate appearances
    and the weights, FIP constant and contact model that turn them into values), so the extra windows are rolled once."""
    offered = {x["n"] for x in windows if x["available"]}
    last = series.rows[-1]
    ref = (None if weights is None else (weights.lg_woba, tuple(sorted(weights.weights.items()))),
           None if fip is None else fip.constant,
           None if (model is None or stat != "xwoba") else (model.total_expected(), model.total_actual()))
    path = reader._db_file(conn)
    key = (path, player_id, side, stat, season, len(series.rows), last.get("pa_id"), last.get("date"), ref)
    if path is not None:
        with _AXIS_LOCK:
            hit = _AXIS_CACHE.get(key)
        if hit is not None:
            return hit
    lines: dict[int, tuple[float, float]] = {}
    for w in AXIS_WINDOWS:
        if w not in offered:
            continue
        r = res if w == window else rolled(stat, w)
        ext = _line_extent(r, stat, side) if r.enough else None
        if ext is not None:
            lines[w] = ext
    if path is not None:
        with _AXIS_LOCK:
            while len(_AXIS_CACHE) >= AXIS_CACHE_SIZE and key not in _AXIS_CACHE:
                _AXIS_CACHE.pop(next(iter(_AXIS_CACHE)))
            _AXIS_CACHE[key] = lines
    return lines


def _axis(lines: Mapping[int, tuple[float, float]], bands: Sequence[tuple[float, float, float]],
          league: Optional[float]) -> Optional[dict[str, Any]]:
    """The one y range for a player and stat: ``lo``/``hi`` hold every banded window's line (50, 100 and 200 that he has),
    the league value and every band (edges and centre line); ``plain`` is the same without the bands (the range when the
    reader hides the band, or when there is none). ``windows`` are the windows it was made from. None when no banded window
    has a line. The page pads it as it pads an auto-fitted range."""
    if not lines:
        return None
    plain = [v for lo_hi in lines.values() for v in lo_hi] + ([league] if league is not None else [])
    full = plain + [v for b in bands for v in b]
    return {"lo": min(full), "hi": max(full), "plain": {"lo": min(plain), "hi": max(plain)}, "windows": sorted(lines)}


def recent_form(conn: sqlite3.Connection, league_dir: Path, player_id: int, *, window: Optional[int] = None,
                stat: Optional[str] = None) -> dict[str, Any]:
    """The panel data for one player, or ``{"available": False}`` when there is nothing to show.

    Nothing to show means: the player is unknown, the league has never ingested at-bats, or he has no regular-season
    plate appearance this season (a veteran early in a season, before his first game). Raises ``BadRequest`` (a ``ValueError``) for a
    window that is not one of ``rolling_stats.WINDOWS`` or a stat the league cannot offer (``stat`` defaults to the
    league's wOBA, or OPS when it has no calibration). Without a ``window`` the player's own default is used: the longest
    window that is offered, else the smallest. A hitter's window is offered from MIN_DAY_POINTS game days of trend and his
    chart's points are one per game day (see ``_by_day``), placed by date (``x`` is "date"). A pitcher's window is offered
    once he has faced the window plus MIN_BF_MARGIN batters and his points are one per batter faced, placed by the count
    of batters faced (``x`` is "bf"): a starter's 20-plus batters share one date, and a date axis would draw them as a
    stalk. ``windows`` says which windows are offered and why one is not, and ``window_hint`` is the line for the menu.
    """
    if window is not None and window not in rs.WINDOWS:
        raise BadRequest(f"window must be one of {rs.WINDOWS}")
    if stat is not None and stat not in _KNOWN_STATS:             # a stat nobody offers is wrong for every player
        raise BadRequest(f"stat must be one of {sorted(_KNOWN_STATS)}")
    side = _side(conn, player_id)
    if side is None or not reader.has_plate_appearances(conn, player_id, side):
        return {"available": False}
    series = reader.load_series(conn, player_id, side=side)
    if not series.rows or series.year is None:
        return {"available": False}
    season: int = series.year

    windows, default_window = (_pitcher_windows(len(series.rows)) if side == "pitcher"
                               else _windows(rs.ordered(series.rows), _UNIT_OF_SIDE[side]))
    if window is None:
        window = default_window
    weights = reader.load_league_woba(league_dir)
    contact = reader.league_contact_model(conn, weights, season) if weights is not None else None
    model = contact.model if contact is not None else None
    fip = pitcher_outs.league_fip_constant(conn, season) if side == "pitcher" else None
    offered = [(k, label, group) for k, label, group in _STATS_BY_SIDE[side]
               if (k not in ("woba", "xwoba") or weights is not None) and (k != "xwoba" or model is not None)
               and (k != "fip" or fip is not None)]
    keys = [k for k, _, _ in offered]
    if stat is None:
        stat = DEFAULT_STAT if DEFAULT_STAT in keys else ("ops" if "ops" in keys else keys[0])
    if stat not in keys:
        raise BadRequest(f"stat must be one of {keys}")
    if fip is not None:                                           # his innings, from the outs made while he faced each batter
        made = pitcher_outs.load_outs(conn, {r["game_id"] for r in series.rows}, season)
        series = rs.PaSeries(side=side, rows=tuple({**r, "outs_made": made.get(r["pa_id"], 0)} for r in series.rows), year=season)

    expected = _expected_from(model)

    def rolled(key: str, w: Optional[int] = None) -> rs.RollingResult:
        return rs.rolling_stat(series, window if w is None else w, key, weights=weights,
                               expected=expected if key == "xwoba" else None, fip_constant=fip.constant if fip is not None else None)

    res = rolled(stat)
    lines = _axis_lines(conn, player_id, side, stat, season, series, windows, window, res, rolled, weights, fip, model)
    cards = [_card(k, label, res if k == stat else rolled(k), side) for k, label, _ in offered]
    # The result mix and the model are separate in-memory caches, each good for CONTACT_TTL seconds from its own read, so
    # for up to that long the two can describe slightly different data. Both feed one number only for xwOBA.
    mix = reader.league_result_mix(conn, season)
    if sum(n for _, _, n in mix) < MIN_LEAGUE_PA:                 # too few plate appearances to call an average
        league = None
    else:
        batted = (model.total_expected(), model.total_actual()) if (stat == "xwoba" and model is not None) else None
        league = fip.lg_era if (stat == "fip" and fip is not None) else rs.league_stat(mix, stat, weights=weights, batted=batted)
    current, season_value = _scale(stat, res.current), _scale(stat, res.season)
    reference = _scale(stat, league)
    standing, standing_text = _standing(stat, window, current, reference, res.higher_is_better, side)
    if stat == "fip" and res.enough and current is None:         # a window with fewer than rolling_stats.MIN_FIP_OUTS outs
        standing_text = NO_FIP_TEXT
    block = _expected(conn, league_dir, player_id, side, stat, window, season, res.enough)
    bands = []
    for w in lines:                                               # every banded window's band, so the range holds them all
        e = block if w == window else _expected(conn, league_dir, player_id, side, stat, w, season, True)
        if e["shown"]:
            bands.append((e["low"], e["value"], e["high"]))
    return {
        "available": True,
        "role": side,
        "unit": res.unit,
        "unit_name": _UNIT_NAMES[res.unit],
        "season": season,
        "n": res.n,
        "label": res.label,
        "enough": res.enough,
        "window": window,
        "windows": windows,
        "default_window": default_window,
        "window_hint": HINT[side],
        "x": "bf" if side == "pitcher" else "date",
        "stat": stat,
        "stats": [{"key": k, "label": label, "group": group, "desc": _describe(k, side), "tip": _tip(k, side)}
                  for k, label, group in offered],
        "cards": cards,
        "format": _format(stat),
        "current": current,
        "season_value": season_value,
        "standing": standing,
        "standing_text": standing_text,
        "standing_note": STANDING_NOTE_PITCHER if side == "pitcher" else STANDING_NOTE,
        # The one reference the sentence, the value's colour and the line's colours all use is ``league`` below; ``band`` is
        # how far from it counts as above or below. It is None where there is no verdict (a window under 50, no league average).
        "band": band(stat, window, side) if standing is not None else None,
        "expected": block,
        "axis": _axis(lines, bands, reference),
        "league": reference,
        "league_label": rs.LEAGUE_SEASON_LABEL if league is not None else None,
        "league_basis": (_BASIS_FIP if stat == "fip" else _BASIS_CONTACT if stat == "xwoba" else _BASIS) if league is not None else None,
        "higher_is_better": res.higher_is_better,
        "points": [{"pa": p.pa, "d": p.date, "v": _round(_scale(stat, p.value))} for p in _thin(_trend(res.points, side))],
    }
