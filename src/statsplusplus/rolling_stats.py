"""Rolling-window plate-appearance stats (#145 slice 3). Pure: no database, files or global state. Display only.

``rolling_stat(series, window, stat)`` takes a player's ``plate_appearances`` rows (see
``data/plate_appearance_reader.py``) and returns the stat over the last ``window`` PAs plus a trend. A pitcher's series
is the PAs he faced, counted as batters faced (BF), so every stat is the opposing equivalent. wOBA uses the league's
own calibrated linear weights (``LeagueWoba``: ``run_space.woba_weights``, ``lg_woba``, ``woba_scale``), never constants.

Limits from the source data: result codes are inferred (``RESULT_CODES``); there is no intentional-walk flag, so every
walk counts as unintentional (``NOTES``, to be shown wherever the stat is); the sacrifice flag appears only on results
2, 4 and 5 in the sample and does not say bunt or fly. Inferred, not confirmed: on an out it removes the at-bat, a
flagged air out (code 5) is a sacrifice fly (kept in the wOBA and OBP denominators) and a flagged ground out a
sacrifice hit (left out). On a walk the flag is ignored and what it means there is not confirmed (it may mark an
intentional walk). Order is (date, time, game id, inning, outs, PA id); the API id is not chronological, so a batter
who bats twice in one inning with the same outs can be misordered and a window edge can be off by one PA.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional, Union

WINDOWS: tuple[int, ...] = (25, 50, 100, 200)
STATS: tuple[str, ...] = ("woba", "ops", "avg", "obp", "slg", "k_pct", "bb_pct", "k_minus_bb")
# Contact quality (#145 slice 5): wOBA with each batted ball counted at the value its exit velocity and launch angle
# predict. It needs a model, so ``rolling_stat`` takes ``expected`` for it and it is not one of the plain ``STATS``.
EXPECTED_STATS: tuple[str, ...] = ("xwoba",)
# FIP (#145, pitchers): runs per 9 innings from home runs, walks, hit batters and strikeouts only. It needs the innings, which
# the rows carry as ``outs_made`` (``data/pitcher_outs.py``), and the league's constant, so ``rolling_stat`` takes ``fip_constant``.
PITCHER_STATS: tuple[str, ...] = ("fip",)
ALL_STATS: tuple[str, ...] = STATS + EXPECTED_STATS + PITCHER_STATS
# A row's predicted value, or None when the row is not a batted ball (it then counts at what happened).
Expected = Callable[[Mapping[str, Any]], Optional[float]]

# PA outcome code -> what it counts as. INFERRED from one league's sample (docs/client_reference.md): 1 strikeout,
# 2 walk, 4 ground-ball out, 5 air out (fly or line), 6 single, 7 double, 8 triple, 9 home run, 10 hit by pitch,
# 11 rare (40 rows in 240,011; probably interference). Change the mapping here and nowhere else.
#   ab: counts as an at-bat; hit/tb: hit and total bases; k/bb/hbp: the event; w: wOBA weight key.
RESULT_CODES: dict[int, dict[str, Any]] = {
    1:  {"ab": True,  "hit": False, "tb": 0, "k": True,  "bb": False, "hbp": False, "w": None},
    2:  {"ab": False, "hit": False, "tb": 0, "k": False, "bb": True,  "hbp": False, "w": "ubb"},
    4:  {"ab": True,  "hit": False, "tb": 0, "k": False, "bb": False, "hbp": False, "w": None},
    5:  {"ab": True,  "hit": False, "tb": 0, "k": False, "bb": False, "hbp": False, "w": None},
    6:  {"ab": True,  "hit": True,  "tb": 1, "k": False, "bb": False, "hbp": False, "w": "b1"},
    7:  {"ab": True,  "hit": True,  "tb": 2, "k": False, "bb": False, "hbp": False, "w": "b2"},
    8:  {"ab": True,  "hit": True,  "tb": 3, "k": False, "bb": False, "hbp": False, "w": "b3"},
    9:  {"ab": True,  "hit": True,  "tb": 4, "k": False, "bb": False, "hbp": False, "w": "hr"},
    10: {"ab": False, "hit": False, "tb": 0, "k": False, "bb": False, "hbp": True,  "w": "hbp"},
    11: {"ab": False, "hit": False, "tb": 0, "k": False, "bb": False, "hbp": False, "w": None},
}
_AIR_OUT = 5
_GROUND_OUT = 4
# The calibrated wOBA a ``RollingResult.league`` carries (the last full season). The Recent form panel does not use it:
# it counts the league from this season's own plate appearances (``league_stat``, LEAGUE_SEASON_LABEL).
LEAGUE_REFERENCE_LABEL = "League average, last full season"
LEAGUE_SEASON_LABEL = "League average, this season so far"
# Shown with the stat wherever it is displayed (the API has no intentional-walk flag).
NOTES: dict[str, str] = {s: "Walks include intentional walks (the data does not separate them)."
                         for s in ("woba", "xwoba", "obp", "ops", "bb_pct", "k_minus_bb", "fip")}
# Whether a higher value is better for the BATTER; for a pitcher the opposing stat reads the other way.
_BATTER_HIGHER_IS_BETTER = {"woba": True, "xwoba": True, "ops": True, "avg": True, "obp": True, "slg": True,
                            "bb_pct": True, "k_pct": False, "k_minus_bb": False, "fip": True}
_COUNT_KEYS = ("pa", "ab", "h", "tb", "k", "bb", "hbp", "sf", "b1", "b2", "b3", "hr", "outs")
_UNITS = {"batter": "PA", "pitcher": "BF"}


@dataclass(frozen=True)
class LeagueWoba:
    """A league's wOBA calibration: linear weights (keys ubb, hbp, b1, b2, b3, hr) and the league's wOBA.

    ``lg_woba`` is None when calibration had no season of team stats and wrote its 0.320 placeholder
    (``lg_woba_is_fallback``): there is then no league reference to show. ``woba_scale`` is carried for the later
    run-value conversion (runs per wOBA point); ``rolling_stat`` never uses it, so it is optional.
    """
    weights: Mapping[str, float]
    lg_woba: Optional[float]
    woba_scale: Optional[float] = None
    lg_woba_is_fallback: bool = False


@dataclass(frozen=True)
class PaSeries:
    """A player's plate appearances for one season and which side of the plate they are from."""
    side: str                           # "batter" or "pitcher"
    rows: tuple[Mapping[str, Any], ...]
    year: Optional[int] = None


@dataclass(frozen=True)
class TrendPoint:
    pa: int                    # how many PAs into the series the window ends (1-based)
    date: Optional[str]        # date of the PA the window ends on
    value: Optional[float]


@dataclass(frozen=True)
class RollingResult:
    stat: str
    window: int
    unit: str                  # "PA" for a batter, "BF" for a pitcher
    n: int                     # PAs in the series
    enough: bool               # n >= window; when False there is no current value and no trend
    current: Optional[float]   # the stat over the last `window` PAs
    season: Optional[float]    # the stat over the whole series
    league: Optional[float]    # the calibration's league wOBA (last full season) for "woba" only, else None; see LEAGUE_REFERENCE_LABEL
    higher_is_better: bool     # whether a higher value is better for the player: true for a batter's wOBA, OPS, AVG,
                               # OBP, SLG and BB% and for a pitcher's K%; false for a batter's K% and for the rest a pitcher allows
    points: tuple[TrendPoint, ...]
    before: Optional[float] = None   # the stat over the PAs before the window (None when the window is the whole series)
    before_n: int = 0                # how many PAs that is

    @property
    def label(self) -> str:
        """The available count, e.g. ``"60 PA"``."""
        return f"{self.n} {self.unit}"


def higher_is_better(stat: str, side: str) -> bool:
    """Whether a higher value of ``stat`` is better for the player: a pitcher reads the batters' side the other way."""
    return _BATTER_HIGHER_IS_BETTER[stat] == (side == "batter")


def _key(r: Mapping[str, Any]) -> tuple[Any, ...]:
    return (r.get("date") or "", r.get("time") or 0, r.get("game_id") or 0, r.get("inning") or 0,
            r.get("outs") or 0, r.get("pa_id") or 0)


def ordered(series: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The series in (date, time, game id, inning, outs, PA id) order."""
    return sorted(series, key=_key)


def _events(r: Mapping[str, Any]) -> dict[str, int]:
    code = RESULT_CODES.get(r.get("result"))                  # type: ignore[arg-type]
    e = dict.fromkeys(_COUNT_KEYS, 0)
    e["pa"] = 1
    e["outs"] = int(r.get("outs_made") or 0)                  # outs made on the PA: only a pitcher's rows carry it (FIP's innings)
    if code is None:
        return e                                              # an unknown code is a PA and nothing else
    sac = bool(r.get("sac"))
    sac_out = sac and r.get("result") in (_GROUND_OUT, _AIR_OUT)   # the flag also rides on walks; hits never carry it
    e["ab"] = int(code["ab"] and not sac_out)
    e["h"] = int(code["hit"])
    e["tb"] = code["tb"]
    e["k"] = int(code["k"])
    e["bb"] = int(code["bb"])
    e["hbp"] = int(code["hbp"])
    e["sf"] = int(sac_out and r.get("result") == _AIR_OUT)
    for k in ("b1", "b2", "b3", "hr"):
        e[k] = int(code["w"] == k)
    return e


def _ratio(num: float, den: float) -> Optional[float]:
    return num / den if den else None


def _actual_woba(e: Mapping[str, int], w: Mapping[str, float]) -> float:
    """The wOBA numerator of one PA's events: its linear weight (an out and a strikeout are 0)."""
    return (w["ubb"] * e["bb"] + w["hbp"] * e["hbp"] + w["b1"] * e["b1"] + w["b2"] * e["b2"]
            + w["b3"] * e["b3"] + w["hr"] * e["hr"])


FIP_WEIGHTS = (13, 3, -2)          # home runs, walks plus hit batters, strikeouts
# A window holding fewer outs than this (four innings) has no FIP: a few home runs and walks around a handful of outs gives a
# number nobody should read (two home runs and eight walks in 8 outs is 12.75 runs per 9 before the constant, and a clean
# window can go below zero). The window is shown as a gap in the line and has no card or summary value. A fixed floor, not tuned.
MIN_FIP_OUTS = 12


def _value(stat: str, c: Mapping[str, float], weights: Optional[LeagueWoba], fip_constant: Optional[float] = None) -> Optional[float]:
    if stat == "avg":
        return _ratio(c["h"], c["ab"])
    if stat == "slg":
        return _ratio(c["tb"], c["ab"])
    if stat in ("obp", "ops"):
        obp = _ratio(c["h"] + c["bb"] + c["hbp"], c["ab"] + c["bb"] + c["hbp"] + c["sf"])
        if stat == "obp":
            return obp
        slg = _ratio(c["tb"], c["ab"])
        return None if obp is None or slg is None else obp + slg
    if stat == "k_pct":
        return _ratio(c["k"], c["pa"])
    if stat == "bb_pct":
        return _ratio(c["bb"], c["pa"])
    if stat == "k_minus_bb":
        return _ratio(c["k"] - c["bb"], c["pa"])
    if stat == "fip":
        if fip_constant is None:
            raise ValueError("FIP needs the league's constant (fip_constant=)")
        if c["outs"] < MIN_FIP_OUTS:
            return None
        raw = _ratio(FIP_WEIGHTS[0] * c["hr"] + FIP_WEIGHTS[1] * (c["bb"] + c["hbp"]) + FIP_WEIGHTS[2] * c["k"], c["outs"] / 3.0)
        return None if raw is None else raw + fip_constant
    assert weights is not None
    num = c["xnum"] if stat == "xwoba" else _actual_woba(c, weights.weights)
    return _ratio(num, c["ab"] + c["bb"] + c["hbp"] + c["sf"])


def league_stat(mix: Iterable[tuple[int, int, int]], stat: str, *, weights: Optional[LeagueWoba] = None,
                batted: Optional[tuple[float, float]] = None) -> Optional[float]:
    """A stat over a whole league's result mix: ``(result code, sacrifice flag, count)`` per group.

    The league reference of the panel, so it counts exactly as a player's series does (a result the API sent as NULL
    arrives as a code no stat knows and is a plate appearance and nothing else, as in a series).

    Contact quality (``xwoba``) counts the league's balls in play at the model's value for each and everything else at
    what happened, as a player's value does. ``batted`` is ``(modelled sum, actual sum)`` over those balls
    (``ContactModel.total_expected`` and ``total_actual``): the mix's actual wOBA numerator has the balls' actual sum
    taken out and their modelled sum put in. It is not the league's wOBA (the model shrinks each bin toward its
    neighbours), and without ``batted`` there is no value.

    None when the mix is empty, or for wOBA and contact quality when there are no weights.
    """
    if stat not in ALL_STATS:
        raise ValueError(f"unknown stat {stat!r}; expected one of {ALL_STATS}")
    if stat == "fip":                                         # the league's FIP is its earned run average, which the plate appearances do not carry
        return None
    if stat in ("woba", "xwoba") and weights is None:
        return None
    if stat == "xwoba" and batted is None:
        return None
    c = dict.fromkeys(_COUNT_KEYS, 0)
    for result, sac, n in mix:
        e = _events({"result": result, "sac": sac})
        for k in _COUNT_KEYS:
            c[k] += e[k] * n
    if not c["pa"]:
        return None
    if stat == "xwoba":
        assert weights is not None and batted is not None
        expected_sum, actual_sum = batted
        full = dict(c, xnum=_actual_woba(c, weights.weights) - actual_sum + expected_sum)
        return _value("xwoba", full, weights)
    return _value(stat, c, weights)


def rolling_stat(series: Union[PaSeries, Sequence[Mapping[str, Any]]], window: int, stat: str, *,
                 weights: Optional[LeagueWoba] = None, side: Optional[str] = None,
                 expected: Optional[Expected] = None, fip_constant: Optional[float] = None) -> RollingResult:
    """The stat over the last ``window`` PAs of ``series`` and its trend.

    ``stat`` is one of ``STATS``; ``window`` a positive count (the presets are ``WINDOWS``). The side ("batter", or
    "pitcher" for the PAs he faced, counted as BF) comes from a ``PaSeries``; a plain list of rows is a batter's unless
    ``side`` says otherwise, and a ``side`` that contradicts a ``PaSeries`` is refused. ``weights`` is required
    for ``"woba"``. A series shorter than the window gives ``enough=False``: the count (``label``), the whole-series
    value, no current value and no trend. Otherwise ``points`` has one value per PA from the first full window on.
    ``"fip"`` is a pitcher's stat: it needs ``fip_constant`` (the league's, ``data/pitcher_outs.py``) and rows that carry
    ``outs_made``; a window holding fewer than MIN_FIP_OUTS outs has no value (None).
    """
    if stat not in ALL_STATS:
        raise ValueError(f"unknown stat {stat!r}; expected one of {ALL_STATS}")
    if stat == "xwoba" and (weights is None or expected is None):
        raise ValueError("contact quality needs the league's weights and a model (expected=)")
    if isinstance(series, PaSeries):
        if side is not None and side != series.side:
            raise ValueError(f"side {side!r} contradicts the series, which is {series.side!r}")
        side, series = series.side, series.rows
    side = side or "batter"
    if side not in _UNITS:
        raise ValueError(f"side must be 'batter' or 'pitcher', not {side!r}")
    if stat == "fip" and (side != "pitcher" or fip_constant is None):
        raise ValueError("FIP is a pitcher's stat and needs the league's constant (fip_constant=)")
    if not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive number of PAs")
    if stat == "woba" and weights is None:
        raise ValueError("wOBA needs the league's weights (LeagueWoba) from calibration")
    rows = ordered(series)
    n = len(rows)
    prefix: dict[str, list[float]] = {k: [0] * (n + 1) for k in (*_COUNT_KEYS, "xnum")}
    for i, r in enumerate(rows):
        e = _events(r)
        for k in _COUNT_KEYS:
            prefix[k][i + 1] = prefix[k][i] + e[k]
        x: Optional[float] = None
        if stat == "xwoba":
            assert weights is not None and expected is not None
            x = expected(r)
            if x is None:                                     # not a batted ball: it counts at what happened
                x = _actual_woba(e, weights.weights)
        prefix["xnum"][i + 1] = prefix["xnum"][i] + (x or 0.0)

    def counts(lo: int, hi: int) -> dict[str, float]:
        return {k: prefix[k][hi] - prefix[k][lo] for k in (*_COUNT_KEYS, "xnum")}

    season = _value(stat, counts(0, n), weights, fip_constant) if n else None
    league = weights.lg_woba if (stat == "woba" and weights is not None) else None
    unit = _UNITS[side]
    better = higher_is_better(stat, side)
    if n < window:
        return RollingResult(stat, window, unit, n, False, None, season, league, better, ())
    points = tuple(TrendPoint(hi, rows[hi - 1].get("date"), _value(stat, counts(hi - window, hi), weights, fip_constant))
                   for hi in range(window, n + 1))
    earlier = n - window
    before = _value(stat, counts(0, earlier), weights, fip_constant) if earlier else None
    return RollingResult(stat, window, unit, n, True, points[-1].value, season, league, better, points, before, earlier)
