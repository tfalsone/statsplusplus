"""Shared loading and small maths for the "expected from his ratings" investigation (#145). Research only.

Reads a SNAPSHOT copy of a league (see snapshot.py), never live data. Pure Python (the box has no numpy).
Everything is league-internal: the wOBA weights come from the league's own calibration, the ratings->rate maps are fitted
on the league's own players, nothing is external.
"""
from __future__ import annotations

import math
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus import contact_quality as cq  # noqa: E402
from statsplusplus import rolling_stats as rs  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader  # noqa: E402

PITCHER_ROLES = (11, 12, 13)
# One plate appearance as a tuple, in this order (cumulative sums make any window a subtraction).
FIELDS = ("pa", "ab", "h", "tb", "k", "bb", "hbp", "sf", "hr", "wnum", "den", "xnum")
IX = {k: i for i, k in enumerate(FIELDS)}
HITTER_TOOLS = ("cntct", "gap", "pow", "eye", "ks", "babip", "speed")
PITCHER_TOOLS = ("stf", "mov", "ctrl", "hra", "pbabip", "stm")


class League:
    def __init__(self, ldir: Path):
        import json
        self.dir = Path(ldir)
        self.conn = sqlite3.connect(f"file:{self.dir / 'league.db'}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row
        settings = json.loads((self.dir / "config" / "league_settings.json").read_text())
        self.scale = settings.get("ratings_scale", "1-100")
        self.weights = reader.load_league_woba(self.dir)
        assert self.weights is not None
        self.year = self.conn.execute("SELECT max(year) FROM plate_appearances").fetchone()[0]
        fit = json.loads((self.dir / "config" / "tool_weights.json").read_text())["run_space"]["tool_woba_fit"]
        self.project_fit = fit                       # the existing contact/gap/power/eye -> wOBA fit
        self.first_date, self.last_date = self.conn.execute(
            "SELECT min(date), max(date) FROM plate_appearances WHERE year=? AND game_type=0", (self.year,)).fetchone()

    def pa_series(self, side: str) -> dict[int, list[tuple]]:
        """player_id -> that player's regular-season PAs in order, each ``(date, game_id, fields...)``."""
        col = "batter_id" if side == "batter" else "pitcher_id"
        w = self.weights.weights
        lc = reader.league_contact_model(self.conn, self.weights, self.year)
        model = lc.model if lc is not None and lc.usable else None
        self.contact_usable = model is not None
        out: dict[int, list] = defaultdict(list)
        cur = self.conn.execute(
            f"SELECT {col} AS pid, date, time, game_id, inning, outs, pa_id, result, sac, exit_velo, launch_angle FROM plate_appearances "
            "WHERE year=? AND game_type=0 ORDER BY date, time, game_id, inning, outs, pa_id", (self.year,))
        for r in cur:
            e = rs._events({"result": r["result"], "sac": r["sac"]})
            den = e["ab"] + e["bb"] + e["hbp"] + e["sf"]
            act = rs._actual_woba(e, w)
            xv = model.predict(r["exit_velo"], r["launch_angle"]) if model is not None and cq.is_batted(dict(r)) else None
            xnum = act if xv is None else xv
            out[r["pid"]].append((r["date"], r["game_id"], e["pa"], e["ab"], e["h"], e["tb"], e["k"], e["bb"], e["hbp"],
                                  e["sf"], e["hr"], act, den, xnum))
        return out

    def ratings(self, tools: Sequence[str]) -> dict[int, dict[str, list[tuple[str, float]]]]:
        """player_id -> tool -> [(snapshot date, 20-80 continuous grade)] for snapshots from 40 days before the first PA of the
        season to the end of it. The snapshot just before the season is the 'preseason' value."""
        lo = self.conn.execute("SELECT date(?, '-40 day')", (self.first_date,)).fetchone()[0]
        out: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
        cols = ", ".join(tools)
        for r in self.conn.execute(f"SELECT player_id, snapshot_date, {cols} FROM ratings_history "
                                   "WHERE snapshot_date>=? AND snapshot_date<=? ORDER BY snapshot_date", (lo, self.last_date)):
            for t in tools:
                v = norm_continuous(r[t], self.scale)
                if v is not None:
                    out[r["player_id"]][t].append((r["snapshot_date"], v))
        return out

    def available(self, tools: Sequence[str]) -> tuple[str, ...]:
        """The tools this league's ratings export actually carries (an older export has no babip / hra / pbabip)."""
        return tuple(t for t in tools if self.conn.execute(f"SELECT count({t}) FROM ratings_history").fetchone()[0] > 0)

    def roles(self) -> dict[int, dict[str, Any]]:
        return {r["player_id"]: dict(r) for r in self.conn.execute("SELECT player_id, role, pos, age FROM players")}


def totals(rows: Sequence[tuple], lo: int = 0, hi: Optional[int] = None) -> list[float]:
    hi = len(rows) if hi is None else hi
    t = [0.0] * len(FIELDS)
    for r in rows[lo:hi]:
        for i in range(len(FIELDS)):
            t[i] += r[2 + i]
    return t


def stat_value(stat: str, t: Sequence[float]) -> Optional[float]:
    """A stat from summed fields. Rates are fractions (not percent). ``fipc`` is FIP's core per batter faced."""
    g = lambda k: t[IX[k]]          # noqa: E731
    if stat == "woba":
        return g("wnum") / g("den") if g("den") else None
    if stat == "xwoba":
        return g("xnum") / g("den") if g("den") else None
    if stat == "k":
        return g("k") / g("pa") if g("pa") else None
    if stat == "bb":
        return g("bb") / g("pa") if g("pa") else None
    if stat == "hr":
        return g("hr") / g("pa") if g("pa") else None
    if stat == "kbb":
        return (g("k") - g("bb")) / g("pa") if g("pa") else None
    if stat == "ops":
        d1 = g("ab") + g("bb") + g("hbp") + g("sf")
        if not g("ab") or not d1:
            return None
        return (g("h") + g("bb") + g("hbp")) / d1 + g("tb") / g("ab")
    if stat == "babip":
        d = g("ab") - g("k") - g("hr") + g("sf")
        return (g("h") - g("hr")) / d if d > 0 else None
    if stat == "fipc":
        return (13 * g("hr") + 3 * (g("bb") + g("hbp")) - 2 * g("k")) / g("pa") if g("pa") else None
    raise KeyError(stat)


def denom_of(stat: str, t: Sequence[float]) -> float:
    return t[IX["den"]] if stat in ("woba", "xwoba") else t[IX["pa"]]


# ---- small linear algebra -------------------------------------------------------------------------------------------

def solve(A: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        if abs(piv) < 1e-12:
            raise ValueError("singular")
        for r in range(n):
            if r != c:
                f = M[r][c] / piv
                if f:
                    for k in range(c, n + 1):
                        M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def wls(X: Sequence[Sequence[float]], y: Sequence[float], w: Sequence[float], ridge: float = 0.0) -> list[float]:
    """Weighted least squares with an intercept first; features are centred inside, ``ridge`` shrinks the slopes."""
    p = len(X[0])
    sw = sum(w)
    mx = [sum(wi * x[j] for wi, x in zip(w, X)) / sw for j in range(p)]
    my = sum(wi * yi for wi, yi in zip(w, y)) / sw
    A = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    for wi, x, yi in zip(w, X, y):
        xc = [x[j] - mx[j] for j in range(p)]
        for i in range(p):
            b[i] += wi * xc[i] * (yi - my)
            for j in range(p):
                A[i][j] += wi * xc[i] * xc[j]
    for i in range(p):
        A[i][i] += ridge * sw
    beta = solve(A, b)
    return [my - sum(beta[j] * mx[j] for j in range(p))] + beta


def predict(beta: Sequence[float], x: Sequence[float]) -> float:
    return beta[0] + sum(b * v for b, v in zip(beta[1:], x))


def mean_w(xs: Sequence[float], w: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(xs, w)) / sum(w)


def corr(a: Sequence[float], b: Sequence[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa and sbb else float("nan")


def folds(keys: Sequence[int], k: int = 5, seed: int = 145) -> dict[int, int]:
    ks = sorted(keys)
    random.Random(seed).shuffle(ks)
    return {p: i % k for i, p in enumerate(ks)}


def _num_den(stat: str, r: Sequence[float]):
    """One PA's (numerator, denominator) of the stat as a ratio; ``r`` is the field tuple (without date and game).
    OPS is two ratios, handled in ``se2``."""
    g = lambda k: r[IX[k]]          # noqa: E731
    if stat == "woba":
        return g("wnum"), g("den")
    if stat == "xwoba":
        return g("xnum"), g("den")
    if stat in ("k", "bb", "hr"):
        return g(stat), g("pa")
    if stat == "kbb":
        return g("k") - g("bb"), g("pa")
    if stat == "fipc":
        return 13 * g("hr") + 3 * (g("bb") + g("hbp")) - 2 * g("k"), g("pa")
    if stat == "babip":
        return g("h") - g("hr"), g("ab") - g("k") - g("hr") + g("sf")
    raise KeyError(stat)


def se2(stat: str, rows: Sequence[tuple], cluster: bool = True) -> Optional[float]:
    """Sampling variance of the stat over these rows by the delta method. With ``cluster`` (the default) the plate appearances of one
    game are one draw (they share the opposing pitcher or lineup and the park), which is what the data shows: treating every PA as
    independent understates a window's spread by about a quarter (see report). OPS is the linearised variance of obp + slg."""
    if not rows:
        return None
    if stat == "ops":
        d1 = sum(r[2 + IX["ab"]] + r[2 + IX["bb"]] + r[2 + IX["hbp"]] + r[2 + IX["sf"]] for r in rows)
        ab = sum(r[2 + IX["ab"]] for r in rows)
        if not d1 or not ab:
            return None
        o = sum(r[2 + IX["h"]] + r[2 + IX["bb"]] + r[2 + IX["hbp"]] for r in rows) / d1
        sl = sum(r[2 + IX["tb"]] for r in rows) / ab
        zs = []
        for r in rows:
            f = r[2:]
            zs.append((r[1], (f[IX["h"]] + f[IX["bb"]] + f[IX["hbp"]] - o * (f[IX["ab"]] + f[IX["bb"]] + f[IX["hbp"]] + f[IX["sf"]])) / d1
                       + (f[IX["tb"]] - sl * f[IX["ab"]]) / ab))
        return _clustered(zs, cluster)
    nd = [_num_den(stat, r[2:]) for r in rows]
    D = sum(d for _, d in nd)
    if not D:
        return None
    R = sum(n for n, _ in nd) / D
    return _clustered([(r[1], (n - R * d) / D) for r, (n, d) in zip(rows, nd)], cluster)


def _clustered(zs: Sequence[tuple], cluster: bool) -> float:
    if not cluster:
        return sum(z * z for _, z in zs)
    by: dict = {}
    for g, z in zs:
        by[g] = by.get(g, 0.0) + z
    return sum(v * v for v in by.values())
