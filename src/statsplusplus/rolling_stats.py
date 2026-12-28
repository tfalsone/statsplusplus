"""Rolling-window plate-appearance stats (#145 slice 3). Pure: no database, files or global state. Display only.

``rolling_stat(series, window, stat)`` takes a player's ``plate_appearances`` rows (see
``data/plate_appearance_reader.py``) and returns the stat over the last ``window`` PAs plus a trend. A pitcher's series
is the PAs he faced, counted as batters faced (BF), so every stat is the opposing equivalent. wOBA uses the league's
own calibrated linear weights (``LeagueWoba``: ``run_space.woba_weights``, ``lg_woba``, ``woba_scale``), never constants.

Limits from the source data: result codes are inferred (``RESULT_CODES``); there is no intentional-walk flag, so every
walk counts as unintentional; a sacrifice flag does not say bunt or fly, so a flagged air out (code 5) is a sacrifice
fly (kept in the wOBA and OBP denominators) and any other flagged PA a sacrifice hit (left out), neither an at-bat;
order is (date, time, game id, inning, outs, PA id) and the API id is not chronological, so a batter who bats twice in
one inning with the same outs can be misordered and a window edge can be off by one PA.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

WINDOWS: tuple[int, ...] = (25, 50, 100, 200)
STATS: tuple[str, ...] = ("woba", "ops", "avg", "obp", "slg", "k_pct", "bb_pct")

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
_COUNT_KEYS = ("pa", "ab", "h", "tb", "k", "bb", "hbp", "sf", "b1", "b2", "b3", "hr")
_UNITS = {"batter": "PA", "pitcher": "BF"}


@dataclass(frozen=True)
class LeagueWoba:
    """A league's wOBA calibration: linear weights (keys ubb, hbp, b1, b2, b3, hr), league wOBA, and wOBA scale."""
    weights: Mapping[str, float]
    lg_woba: float
    woba_scale: float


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
    league: Optional[float]    # the league's value for the stat when calibrated (wOBA only), else None
    points: tuple[TrendPoint, ...]

    @property
    def label(self) -> str:
        """The available count, e.g. ``"60 PA"``."""
        return f"{self.n} {self.unit}"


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
    if code is None:
        return e                                              # an unknown code is a PA and nothing else
    sac = bool(r.get("sac"))
    e["ab"] = int(code["ab"] and not sac)
    e["h"] = int(code["hit"])
    e["tb"] = code["tb"]
    e["k"] = int(code["k"])
    e["bb"] = int(code["bb"])
    e["hbp"] = int(code["hbp"])
    e["sf"] = int(sac and r.get("result") == _AIR_OUT)
    for k in ("b1", "b2", "b3", "hr"):
        e[k] = int(code["w"] == k)
    return e


def _ratio(num: float, den: float) -> Optional[float]:
    return num / den if den else None


def _value(stat: str, c: Mapping[str, int], weights: Optional[LeagueWoba]) -> Optional[float]:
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
    assert weights is not None
    w = weights.weights
    num = (w["ubb"] * c["bb"] + w["hbp"] * c["hbp"] + w["b1"] * c["b1"] + w["b2"] * c["b2"]
           + w["b3"] * c["b3"] + w["hr"] * c["hr"])
    return _ratio(num, c["ab"] + c["bb"] + c["hbp"] + c["sf"])


def rolling_stat(series: Sequence[Mapping[str, Any]], window: int, stat: str, *,
                 weights: Optional[LeagueWoba] = None, side: str = "batter") -> RollingResult:
    """The stat over the last ``window`` PAs of ``series`` and its trend.

    ``stat`` is one of ``STATS``; ``window`` a positive count (the presets are ``WINDOWS``); ``side`` is
    ``"batter"`` or ``"pitcher"`` (a pitcher's rows are the PAs he faced, counted as BF). ``weights`` is required
    for ``"woba"``. A series shorter than the window gives ``enough=False``: the count (``label``), the whole-series
    value, no current value and no trend. Otherwise ``points`` has one value per PA from the first full window on.
    """
    if stat not in STATS:
        raise ValueError(f"unknown stat {stat!r}; expected one of {STATS}")
    if side not in _UNITS:
        raise ValueError(f"side must be 'batter' or 'pitcher', not {side!r}")
    if not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive number of PAs")
    if stat == "woba" and weights is None:
        raise ValueError("wOBA needs the league's weights (LeagueWoba) from calibration")
    rows = ordered(series)
    n = len(rows)
    prefix = {k: [0] * (n + 1) for k in _COUNT_KEYS}
    for i, r in enumerate(rows):
        e = _events(r)
        for k in _COUNT_KEYS:
            prefix[k][i + 1] = prefix[k][i] + e[k]

    def counts(lo: int, hi: int) -> dict[str, int]:
        return {k: prefix[k][hi] - prefix[k][lo] for k in _COUNT_KEYS}

    season = _value(stat, counts(0, n), weights) if n else None
    league = weights.lg_woba if (stat == "woba" and weights is not None) else None
    unit = _UNITS[side]
    if n < window:
        return RollingResult(stat, window, unit, n, False, None, season, league, ())
    points = tuple(TrendPoint(hi, rows[hi - 1].get("date"), _value(stat, counts(hi - window, hi), weights))
                   for hi in range(window, n + 1))
    return RollingResult(stat, window, unit, n, True, points[-1].value, season, league, points)
