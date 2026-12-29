"""The data behind the player page's "Recent form" panel (#145 slice 5). Read-only: nothing is written anywhere.

``recent_form(conn, league_dir, player_id, window=, stat=)`` gives one JSON-ready dict: the player's current value over
the last ``window`` plate appearances (batters faced for a pitcher), his season value, the league's value and a trend
line over the season, plus the chips the league can offer. It is built from ``rolling_stats`` over the player's stored
series (``data/plate_appearance_reader.py``).

Two things keep a page view cheap. The league reference is one grouped read of the season and the contact-quality model
is built once, both kept in memory per process for ``plate_appearance_reader.CONTACT_TTL`` seconds, so a request inside
that time reads only the player's own rows. And the contact-quality chip exists only when the league's own gate passed.
"""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from typing import Any, Optional

from statsplusplus import contact_quality as cq
from statsplusplus import rolling_stats as rs
from statsplusplus.data import plate_appearance_reader as reader

# "Is he hot or cold": the recent window against the rest of his season, in the stat's own units (a rate in percentage
# points). A rule of thumb, not a test of luck against skill: the margin he must clear is set once for 100 plate
# appearances (about the usual swing of that many plate appearances in a stat) and narrows with the square root of the
# window, because a longer window moves around less. Inside it he is steady. A window shorter than MIN_VERDICT_WINDOW
# is too few plate appearances to call, and so is an earlier season shorter than MIN_EARLIER_PA to compare it with.
STEADY_BAND_AT_100 = {"woba": 0.035, "xwoba": 0.035, "ops": 0.08, "k_pct": 4.0, "bb_pct": 3.0}
MIN_VERDICT_WINDOW = 50
MIN_EARLIER_PA = 50
FORM_NOTE = ("Hot and cold are a rule of thumb, not a statistical test: his recent numbers have to be clearly better "
             "or worse than the rest of his season, by a margin that gets smaller the more plate appearances are counted.")
MIN_LEAGUE_PA = 2000                # below this a league average is not shown (a fixed floor, not tuned)
DEFAULT_WINDOW = 100
DEFAULT_STAT = "woba"
MAX_POINTS = 140                    # a trend line needs no more points than this to read the same
_PITCHER_ROLES = (11, 12, 13)
_PERCENT = ("k_pct", "bb_pct")

# Chip order and plain names. The standard name appears only in the tooltip (the text after the plain description).
_CHIPS: tuple[tuple[str, str], ...] = (("woba", "Results"), ("xwoba", "Contact quality"), ("k_pct", "K%"),
                                       ("bb_pct", "BB%"), ("ops", "OPS"))
_KNOWN_STATS = frozenset(k for k, _ in _CHIPS)
_UNIT_NAMES = {"PA": "plate appearances", "BF": "batters faced"}
_TIPS = {
    "woba": "How much each trip to the plate was worth, counting what actually happened (standard name: wOBA).",
    "xwoba": ("The same, but each ball in play counts at what its speed off the bat and its angle usually bring in "
              "this league, so luck on where it landed is left out (standard name: xwOBA). The league figure is counted "
              "the same way over all of this season's plate appearances."),
    "k_pct": "Share of {pas} that ended in a strikeout (K%).",
    "bb_pct": "Share of {pas} that ended in a walk (BB%).",
    "ops": "On-base plus slugging (OPS).",
}


_BASIS = "Every plate appearance in the league this season so far, counted the way his are."
_BASIS_CONTACT = ("Every plate appearance in the league this season so far, counted the same way: each ball in play at its "
                  "modelled value, everything else as it happened.")


class BadRequest(ValueError):
    """A window or stat the caller asked for that the league cannot offer (a 400). Any other ValueError is a fault."""


def band(stat: str, window: int) -> float:
    """How far the recent value must be from the earlier season to be called hot or cold (see STEADY_BAND_AT_100)."""
    return STEADY_BAND_AT_100[stat] * math.sqrt(100 / window)


def _form(stat: str, window: int, current: Optional[float], before: Optional[float], higher_is_better: bool,
          before_n: int = MIN_EARLIER_PA) -> tuple[Optional[str], Optional[str]]:
    """``(hot|cold|steady|None, sentence)`` for the recent window against the rest of his season. Hot means better for
    the player, so a pitcher is hot when the numbers against him improve (``higher_is_better`` carries the direction)."""
    if current is None:
        return None, None
    if window < MIN_VERDICT_WINDOW:
        return None, "Too few to call hot or cold"
    if before is None or before_n < MIN_EARLIER_PA:
        return None, "Too few earlier to compare with"
    diff = current - before
    if abs(diff) < band(stat, window):
        return "steady", "Steady compared with the rest of his season"
    form = "hot" if (diff > 0) == higher_is_better else "cold"
    return form, f"Running {form} compared with the rest of his season"


def _tip(stat: str, side: str) -> str:
    text = _TIPS[stat].format(pas="plate appearances" if side == "batter" else "batters faced")
    note = rs.NOTES.get(stat)
    return f"{text} {note}" if note else text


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


def _scale(stat: str, value: Optional[float]) -> Optional[float]:
    return None if value is None else (100.0 * value if stat in _PERCENT else value)


def _thin(points: tuple[rs.TrendPoint, ...], stat: str) -> list[dict[str, Any]]:
    keep = list(points)
    if len(keep) > MAX_POINTS:
        step = (len(keep) - 1) / (MAX_POINTS - 1)
        keep = [keep[round(i * step)] for i in range(MAX_POINTS)]
    return [{"pa": p.pa, "d": p.date, "v": _scale(stat, p.value)} for p in keep]


def recent_form(conn: sqlite3.Connection, league_dir: Path, player_id: int, *, window: int = DEFAULT_WINDOW,
                stat: Optional[str] = None) -> dict[str, Any]:
    """The panel data for one player, or ``{"available": False}`` when there is nothing to show.

    Nothing to show means: the player is unknown, the league has never ingested at-bats, or he has no regular-season
    plate appearance this season (a veteran early in a season, before his first game). Raises ``BadRequest`` (a ``ValueError``) for a
    window that is not one of ``rolling_stats.WINDOWS`` or a stat the league cannot offer (``stat`` defaults to the
    league's wOBA, or OPS when it has no calibration).
    """
    if window not in rs.WINDOWS:
        raise BadRequest(f"window must be one of {rs.WINDOWS}")
    if stat is not None and stat not in _KNOWN_STATS:             # a stat nobody offers is wrong for every player
        raise BadRequest(f"stat must be one of {sorted(_KNOWN_STATS)}")
    side = _side(conn, player_id)
    if side is None or not reader.has_plate_appearances(conn, player_id, side):
        return {"available": False}
    series = reader.load_series(conn, player_id, side=side)
    if not series.rows or series.year is None:
        return {"available": False}

    weights = reader.load_league_woba(league_dir)
    contact = reader.league_contact_model(conn, weights, series.year) if weights is not None else None
    model = contact.model if contact is not None else None
    offered = [(k, label) for k, label in _CHIPS
               if (k not in ("woba", "xwoba") or weights is not None) and (k != "xwoba" or model is not None)]
    keys = [k for k, _ in offered]
    if stat is None:
        stat = DEFAULT_STAT if DEFAULT_STAT in keys else "ops"
    if stat not in keys:
        raise BadRequest(f"stat must be one of {keys}")

    res = rs.rolling_stat(series, window, stat, weights=weights,
                          expected=_expected_from(model) if stat == "xwoba" else None)
    # The result mix and the model are separate in-memory caches, each good for CONTACT_TTL seconds from its own read, so
    # for up to that long the two can describe slightly different data. Both feed one number only for Contact quality.
    mix = reader.league_result_mix(conn, series.year)
    if sum(n for _, _, n in mix) < MIN_LEAGUE_PA:                 # too few plate appearances to call an average
        league = None
    else:
        batted = (model.total_expected(), model.total_actual()) if (stat == "xwoba" and model is not None) else None
        league = rs.league_stat(mix, stat, weights=weights, batted=batted)
    current, season_value = _scale(stat, res.current), _scale(stat, res.season)
    form, form_text = _form(stat, window, current, _scale(stat, res.before), res.higher_is_better, res.before_n)
    return {
        "available": True,
        "role": side,
        "unit": res.unit,
        "unit_name": _UNIT_NAMES[res.unit],
        "season": series.year,
        "n": res.n,
        "label": res.label,
        "enough": res.enough,
        "window": window,
        "windows": list(rs.WINDOWS),
        "stat": stat,
        "stats": [{"key": k, "label": label, "tip": _tip(k, side)} for k, label in offered],
        "format": "pct" if stat in _PERCENT else "rate",
        "current": current,
        "season_value": season_value,
        "form": form,
        "form_text": form_text,
        "form_note": FORM_NOTE,
        "league": _scale(stat, league),
        "league_label": rs.LEAGUE_SEASON_LABEL if league is not None else None,
        "league_basis": (_BASIS_CONTACT if stat == "xwoba" else _BASIS) if league is not None else None,
        "higher_is_better": res.higher_is_better,
        "points": _thin(res.points, stat),
    }
