"""What a player's ratings alone say his rolling stat should be, and the range it usually lands in (#145, the ratings band).

Display only: nothing here feeds FV, composite, surplus or any stored value, and nothing is written. The Recent form panel draws a
neutral band around a thin line at ``expected`` (see ``expectation``). It stays beside, and never changes, the league-relative
colour and verdict (``recent_form``).

The fit is a rule of thumb, league-internal (no external tables), made once per league and season from the league's own players:

* ``expected``: a weighted least squares map from a player's CURRENT ratings (``latest_ratings``, on the 20-80 scale through
  ``norm_continuous``) to his season rate, over players with at least ``MIN_PA`` plate appearances (``MIN_BF`` batters faced).
  Weights are 1 / (sampling variance + the spread the ratings leave unexplained). A player in the fit is read from the fold that
  did not contain him, so he is never in his own line. Current ratings are used for the whole season: within a season they move
  far less than a window's sampling spread (checked on two leagues), so the line is flat and needs no ratings history.
* ``half``: ``sqrt(v(expected) / (window * den per PA) + tau^2)``. ``v`` is the per-denominator variance of the stat with each
  GAME's plate appearances counted as one draw (they share the opposing pitcher and park; counting every PA as independent makes
  the band about a quarter too narrow), as a straight line in the expected value. ``tau^2`` is what is left of the players'
  spread after the ratings and the sampling are taken out. On held-out rolling values it covers about two in three (see the
  coverage test and the PR evidence), which is what "usually" means here.
* the gate: the out-of-fold R-squared of the map against the league mean (PA-weighted), from the same fit. Under ``GATE_R2`` the
  stat has no band in that league.

Limits: depends on the league's ratings scale (a coarse 20-80 export explains less than a 1-100 one) and on whether stored
ratings are the scouted or the game's own values for players off the user's team (the data does not say). Ratings written after
the season ended (offseason development) are read as current. The fit and the gate are cached per process like the contact model.
"""

from __future__ import annotations

import math
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from statsplusplus import contact_quality as cq
from statsplusplus import rolling_stats as rs
from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import plate_appearance_reader as reader

GATE_R2 = 0.40               # out-of-fold R-squared a stat's map needs in this league; a fixed floor, not tuned
MIN_WINDOW = 50              # under this the panel gives no verdict, and no band either
MIN_PA, MIN_BF = 300, 200    # a player's season counts toward the fit from here
MIN_POOL = 60                # players a fit needs
FOLDS = 5

# panel stat -> (side, internal stat, ratings columns, panel units multiplier). Stats not listed here have no band.
BAND_STATS: dict[str, dict[str, tuple[str, tuple[str, ...], float]]] = {
    "batter": {"woba": ("woba", ("cntct", "gap", "pow", "eye", "ks"), 1.0),
               "xwoba": ("xwoba", ("cntct", "gap", "pow", "eye", "ks"), 1.0),
               "ops": ("ops", ("cntct", "gap", "pow", "eye", "ks"), 1.0),
               "k_pct": ("k", ("ks",), 100.0),
               "bb_pct": ("bb", ("eye",), 100.0)},
    "pitcher": {"k_pct": ("k", ("stf", "ctrl"), 100.0),
                "bb_pct": ("bb", ("ctrl",), 100.0),
                "k_minus_bb": ("kbb", ("stf", "ctrl"), 100.0)},
}
REASONS = {
    "short_window": "A window under 50 is too short to draw a band.",
    "short_series": "He has fewer plate appearances than the window.",
    "not_offered": "This stat has no band.",
    "no_ratings": "No ratings stored for this player.",
    "no_fit": "Too few players to fit the league's ratings.",
    "missing_ratings": "This league's ratings export lacks the ratings this stat needs.",
    "no_contact_model": "The league has no contact-quality model.",
    "no_weights": "The league has no wOBA calibration.",
    "weak": "In this league the ratings explain too little of this stat.",
}
_COLUMNS = frozenset(c for side in BAND_STATS.values() for _, cols, _ in side.values() for c in cols)

# one cluster (a player's plate appearances in one game) as a vector of sums
_PA, _AB, _H, _TB, _K, _BB, _HBP, _SF, _WNUM, _XNUM = range(10)
_NV = 10


# ---------------------------------------------------------------------------------------------------------------------
# small pure maths
# ---------------------------------------------------------------------------------------------------------------------

def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        if abs(m[c][c]) < 1e-12:
            raise ValueError("singular")
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c] / m[c][c]
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    return [m[i][n] / m[i][i] for i in range(n)]


def wls(x: Sequence[Sequence[float]], y: Sequence[float], w: Sequence[float]) -> list[float]:
    """Weighted least squares with an intercept: ``[intercept, slope per column...]``."""
    p = len(x[0])
    sw = sum(w)
    mx = [sum(wi * xi[j] for wi, xi in zip(w, x)) / sw for j in range(p)]
    my = sum(wi * yi for wi, yi in zip(w, y)) / sw
    a = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    for wi, xi, yi in zip(w, x, y):
        c = [xi[j] - mx[j] for j in range(p)]
        for i in range(p):
            b[i] += wi * c[i] * (yi - my)
            for j in range(p):
                a[i][j] += wi * c[i] * c[j]
    for i in range(p):                                   # a column that never varies gets a slope of 0 rather than a singular system
        a[i][i] += 1e-9 * (a[i][i] + sw)
    beta = _solve(a, b)
    return [my - sum(bj * mj for bj, mj in zip(beta, mx))] + beta


def _predict(beta: Sequence[float], x: Sequence[float]) -> float:
    return beta[0] + sum(b * v for b, v in zip(beta[1:], x))


# ---------------------------------------------------------------------------------------------------------------------
# a stat from clusters
# ---------------------------------------------------------------------------------------------------------------------

def _den(v: Sequence[float]) -> float:
    return v[_AB] + v[_BB] + v[_HBP] + v[_SF]


def _num_den(stat: str, v: Sequence[float]) -> tuple[float, float]:
    if stat == "woba":
        return v[_WNUM], _den(v)
    if stat == "xwoba":
        return v[_XNUM], _den(v)
    if stat == "k":
        return v[_K], v[_PA]
    if stat == "bb":
        return v[_BB], v[_PA]
    if stat == "kbb":
        return v[_K] - v[_BB], v[_PA]
    raise KeyError(stat)


def _ops_parts(v: Sequence[float]) -> Optional[tuple[float, float, float, float]]:
    d1, ab = _den(v), v[_AB]
    if not d1 or not ab:
        return None
    return (v[_H] + v[_BB] + v[_HBP]) / d1, v[_TB] / ab, d1, ab


def season_value(stat: str, tot: Sequence[float]) -> Optional[float]:
    """The stat over summed counts (a fraction for a rate)."""
    if stat == "ops":
        p = _ops_parts(tot)
        return None if p is None else p[0] + p[1]
    n, d = _num_den(stat, tot)
    return n / d if d else None


def unit_size(stat: str, tot: Sequence[float]) -> float:
    """What the stat is a ratio over: batters faced or plate appearances, and for wOBA, xwOBA and OPS the on-base denominator."""
    return _den(tot) if stat in ("woba", "xwoba", "ops") else tot[_PA]


def sampling_variance(stat: str, clusters: Sequence[Sequence[float]], tot: Sequence[float]) -> Optional[float]:
    """Variance of the season value by the delta method with each cluster (one game) as one draw: the sum over games of
    ((numerator - R * denominator) / total denominator) squared. OPS is the linearised variance of OBP plus SLG."""
    if stat == "ops":
        p = _ops_parts(tot)
        if p is None:
            return None
        o, s, d1, ab = p
        return sum(((c[_H] + c[_BB] + c[_HBP] - o * _den(c)) / d1 + (c[_TB] - s * c[_AB]) / ab) ** 2 for c in clusters)
    big_n, big_d = _num_den(stat, tot)
    if not big_d:
        return None
    r = big_n / big_d
    out = 0.0
    for c in clusters:
        n, d = _num_den(stat, c)
        out += ((n - r * d) / big_d) ** 2
    return out


# ---------------------------------------------------------------------------------------------------------------------
# the fit
# ---------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Map:
    beta: tuple[float, ...]
    tau2: float
    va: float                # variance per unit as a straight line in the expected value: va + vb * expected
    vb: float
    mean: float


@dataclass(frozen=True)
class StatFit:
    """One stat's map in one league and season: five out-of-fold maps, one over everyone, the gate."""
    stat: str
    columns: tuple[str, ...]
    folds: tuple[_Map, ...]
    full: _Map
    members: frozenset[int]
    r2: float
    per_pa: float            # median denominator units per plate appearance (wOBA's is under 1)

    @property
    def usable(self) -> bool:
        return self.r2 >= GATE_R2

    def map_for(self, player_id: int) -> _Map:
        return self.folds[player_id % FOLDS] if player_id in self.members else self.full


def _fit_map(x: Sequence[Sequence[float]], obs: Sequence[float], n: Sequence[float], var: Sequence[float]) -> _Map:
    """Weights start as the unit counts, then 1 / (sampling variance + tau^2) twice, tau^2 by moments."""
    k = len(obs)
    beta = wls(x, obs, n)
    tau2 = 1e-9
    for _ in range(2):
        res = [o - _predict(beta, xi) for o, xi in zip(obs, x)]
        tau2 = max(1e-9, sum(r * r for r in res) / k - sum(var) / k)
        beta = wls(x, obs, [1.0 / (v + tau2) for v in var])
    res = [o - _predict(beta, xi) for o, xi in zip(obs, x)]
    tau2 = max(1e-9, sum(r * r for r in res) / k - sum(var) / k)
    ex = [_predict(beta, xi) for xi in x]
    va, vb = wls([[e] for e in ex], [v * u for v, u in zip(var, n)], [1.0] * k)
    return _Map(tuple(beta), tau2, va, vb, sum(o * u for o, u in zip(obs, n)) / sum(n))


def fit_stat(stat: str, columns: tuple[str, ...], players: Mapping[int, tuple[list[float], list[list[float]]]]
             ) -> Optional[StatFit]:
    """The map for one stat from ``players``: id -> (his ratings in ``columns`` order, the list of his game clusters).
    None when fewer than MIN_POOL players have a value."""
    ids: list[int] = []
    x: list[list[float]] = []
    obs: list[float] = []
    n: list[float] = []
    var: list[float] = []
    dens: list[float] = []
    for pid in sorted(players):
        ratings, clusters = players[pid]
        tot = [sum(c[i] for c in clusters) for i in range(_NV)]
        v, u, sv = season_value(stat, tot), unit_size(stat, tot), sampling_variance(stat, clusters, tot)
        if v is None or sv is None or not u:
            continue
        ids.append(pid)
        x.append(ratings)
        obs.append(v)
        n.append(u)
        var.append(sv)
        dens.append(u / tot[_PA])
    if len(ids) < MIN_POOL:
        return None

    def pick(idx: Sequence[int]) -> tuple[list[list[float]], list[float], list[float], list[float]]:
        return [x[i] for i in idx], [obs[i] for i in idx], [n[i] for i in idx], [var[i] for i in idx]

    folds = []
    sse = sst = 0.0
    for f in range(FOLDS):
        tr = [i for i, p in enumerate(ids) if p % FOLDS != f]
        m = _fit_map(*pick(tr))
        folds.append(m)
        for i, p in enumerate(ids):
            if p % FOLDS == f:
                sse += n[i] * (obs[i] - _predict(m.beta, x[i])) ** 2
                sst += n[i] * (obs[i] - m.mean) ** 2
    full = _fit_map(*pick(range(len(ids))))
    return StatFit(stat, columns, tuple(folds), full, frozenset(ids), 1 - sse / sst if sst else 0.0, sorted(dens)[len(dens) // 2])


# ---------------------------------------------------------------------------------------------------------------------
# reading the league
# ---------------------------------------------------------------------------------------------------------------------

_EVENT_CACHE: dict[tuple[Any, Any], dict[str, int]] = {}


def _events(result: Any, sac: Any) -> dict[str, int]:
    key = (result, sac)
    e = _EVENT_CACHE.get(key)
    if e is None:
        e = _EVENT_CACHE[key] = rs._events({"result": result, "sac": sac})
    return e


def _read_clusters(conn: sqlite3.Connection, season: int, side: str, weights: Optional[rs.LeagueWoba],
                   model: Optional[cq.ContactModel]) -> dict[int, list[list[float]]]:
    """player id -> his game clusters (sums of the counts the stats need) over the season's regular-season plate appearances."""
    col = "batter_id" if side == "batter" else "pitcher_id"
    w = weights.weights if weights is not None else None
    by: dict[tuple[int, Any], list[float]] = {}
    cur = conn.execute(f"SELECT {col}, game_id, result, sac, exit_velo, launch_angle FROM plate_appearances "
                       "WHERE year = ? AND game_type = ? AND " + col + " IS NOT NULL", (season, reader.REGULAR_SEASON))
    for pid, game, result, sac, ev, la in cur:
        e = _events(result if result is not None else -1, sac)
        c = by.get((pid, game))
        if c is None:
            c = by[(pid, game)] = [0.0] * _NV
        c[_PA] += 1
        c[_AB] += e["ab"]
        c[_H] += e["h"]
        c[_TB] += e["tb"]
        c[_K] += e["k"]
        c[_BB] += e["bb"]
        c[_HBP] += e["hbp"]
        c[_SF] += e["sf"]
        if w is not None:
            act = rs._actual_woba(e, w)
            c[_WNUM] += act
            x = None
            if model is not None and cq.is_batted({"result": result, "sac": sac, "exit_velo": ev, "launch_angle": la}):
                x = model.predict(ev, la)
            c[_XNUM] += act if x is None else x
    out: dict[int, list[list[float]]] = {}
    for (pid, _game), c in by.items():
        out.setdefault(pid, []).append(c)
    return out


def _ratings_columns(conn: sqlite3.Connection) -> set[str]:
    """The ratings columns this league's export carries with at least one value (an older export has the column and no value)."""
    cols = sorted({r[1] for r in conn.execute("PRAGMA table_info(latest_ratings)")} & _COLUMNS)
    if not cols:
        return set()
    row = conn.execute(f"SELECT {', '.join(f'COUNT({c})' for c in cols)} FROM latest_ratings").fetchone()
    return {c for c, n in zip(cols, row) if n}


def _read_ratings(conn: sqlite3.Connection, columns: Sequence[str], scale: str) -> dict[int, dict[str, float]]:
    cols = [c for c in columns if c in _COLUMNS]                  # fixed names only, never the caller's text
    out: dict[int, dict[str, float]] = {}
    for row in conn.execute(f"SELECT player_id, {', '.join(cols)} FROM latest_ratings"):
        vals = {c: norm_continuous(row[i + 1], scale) for i, c in enumerate(cols)}
        out[row[0]] = {c: v for c, v in vals.items() if v is not None}
    return out


@dataclass(frozen=True)
class LeagueFits:
    """Every stat's fit for one side of one league and season (a stat that could not be fitted has the reason instead)."""
    fits: Mapping[str, StatFit]
    why: Mapping[str, str]
    scale: str


def build(conn: sqlite3.Connection, league_dir: Path, season: int, side: str) -> LeagueFits:
    scale = LeagueConfig(base_dir=Path(league_dir)).ratings_scale or "1-100"
    weights = reader.load_league_woba(Path(league_dir))
    contact = reader.league_contact_model(conn, weights, season) if weights is not None else None
    model = contact.model if contact is not None else None
    have = _ratings_columns(conn)
    if not have:                                                  # no ratings at all (or an export with none of these)
        return LeagueFits({}, {key: "missing_ratings" for key in BAND_STATS[side]}, scale)
    clusters = _read_clusters(conn, season, side, weights, model)
    minimum = MIN_PA if side == "batter" else MIN_BF
    ratings = _read_ratings(conn, sorted(have), scale)
    fits: dict[str, StatFit] = {}
    why: dict[str, str] = {}
    for key, (stat, cols, _mult) in BAND_STATS[side].items():
        if stat in ("woba", "xwoba") and weights is None:
            why[key] = "no_weights"
        elif stat == "xwoba" and model is None:
            why[key] = "no_contact_model"
        elif not set(cols) <= have:
            why[key] = "missing_ratings"
        else:
            pool = {pid: ([ratings[pid][c] for c in cols], cl) for pid, cl in clusters.items()
                    if pid in ratings and all(c in ratings[pid] for c in cols) and sum(c[_PA] for c in cl) >= minimum}
            fit = fit_stat(stat, tuple(cols), pool)
            if fit is None:
                why[key] = "no_fit"
            else:
                fits[key] = fit
                if not fit.usable:
                    why[key] = "weak"
    return LeagueFits(fits, why, scale)


# ---------------------------------------------------------------------------------------------------------------------
# cache: like the contact model, one build at a time, a cheap signature when the time is up
# ---------------------------------------------------------------------------------------------------------------------

_CACHE: dict[tuple[Any, ...], tuple[tuple[Any, ...], float, LeagueFits]] = {}
_LOCK = threading.Lock()
_SIZE = 8


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _signature(conn: sqlite3.Connection, season: int, side: str) -> tuple[Any, ...]:
    """New or changed plate appearances or ratings move it. Cheap: counts and sums, no per-row read in Python."""
    pa = conn.execute("SELECT COUNT(*), MAX(pa_id), SUM(result), SUM(sac), SUM(COALESCE(exit_velo, 0)) FROM plate_appearances "
                      "WHERE year = ? AND game_type = ?", (season, reader.REGULAR_SEASON)).fetchone()
    cols = sorted(_ratings_columns(conn))
    sums = ", ".join(f"SUM({c})" for c in cols) or "0"
    rt = conn.execute(f"SELECT COUNT(*), MAX(snapshot_date), {sums} FROM latest_ratings").fetchone()
    return (side, tuple(pa), tuple(rt))


def league_fits(conn: sqlite3.Connection, league_dir: Path, season: int, side: str,
                ttl: float = reader.CONTACT_TTL) -> LeagueFits:
    """The cached fits for a side. Built once per process; after ``ttl`` seconds the signature is read and the fits are
    rebuilt only if the plate appearances or ratings changed. An in-memory database is never cached."""
    path = reader._db_file(conn)
    if path is None:
        return build(conn, league_dir, season, side)
    key = (path, str(league_dir), season, side)
    hit = _CACHE.get(key)
    if hit is not None and reader._now() - hit[1] < ttl:
        return hit[2]
    sig = _signature(conn, season, side)
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None and hit[0] == sig:
            _CACHE[key] = (hit[0], reader._now(), hit[2])
            return hit[2]
        value = build(conn, league_dir, season, side)
        while len(_CACHE) >= _SIZE and key not in _CACHE:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (sig, reader._now(), value)
        return value


# ---------------------------------------------------------------------------------------------------------------------
# the answer for one player, stat and window
# ---------------------------------------------------------------------------------------------------------------------

def _no(reason: str) -> dict[str, Any]:
    return {"shown": False, "reason": reason, "value": None, "low": None, "high": None}


def expected_range(fit: StatFit, ratings: Sequence[float], player_id: int, window: int) -> tuple[float, float]:
    """``(expected, half width)`` in the stat's own units (a fraction for a rate) for a window of ``window`` PA or BF."""
    m = fit.map_for(player_id)
    e = _predict(m.beta, ratings)
    half = math.sqrt(max(m.va + m.vb * e, 1e-9) / (window * fit.per_pa) + m.tau2)
    return e, half


def expectation(conn: sqlite3.Connection, league_dir: Path, player_id: int, side: str, stat: str, window: int,
                season: int) -> dict[str, Any]:
    """``{"shown", "reason", "value", "low", "high"}`` for the panel's own units (a rate in percentage points).

    ``shown`` is False with a ``reason`` (a key of ``REASONS``) when there is no band to draw: the stat has none, the window
    is under MIN_WINDOW, the league's fit is too weak or impossible, or the player has no ratings. Never raises for missing data.
    """
    spec = BAND_STATS.get(side, {}).get(stat)
    if spec is None:
        return _no("not_offered")
    if window < MIN_WINDOW:
        return _no("short_window")
    fits = league_fits(conn, league_dir, season, side)
    if stat in fits.why:                                          # no fit at all, or one under the gate
        return _no(fits.why[stat])
    fit = fits.fits[stat]
    cols = spec[1]
    r = _read_ratings_for(conn, player_id, cols, fits.scale)
    if r is None:
        return _no("no_ratings")
    e, half = expected_range(fit, r, player_id, window)
    mult = spec[2]
    low = max(0.0, e - half)
    return {"shown": True, "reason": None, "value": e * mult, "low": low * mult, "high": (e + half) * mult}


def _read_ratings_for(conn: sqlite3.Connection, player_id: int, cols: Sequence[str], scale: str) -> Optional[list[float]]:
    cols = [c for c in cols if c in _COLUMNS]
    row = conn.execute(f"SELECT {', '.join(cols)} FROM latest_ratings WHERE player_id = ?", (player_id,)).fetchone()
    if row is None:
        return None
    vals = [norm_continuous(v, scale) for v in row]
    return None if any(v is None for v in vals) else [float(v) for v in vals if v is not None]
