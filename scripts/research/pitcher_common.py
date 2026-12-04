"""Shared helpers for the pitcher-evaluation research scripts (Phase A, read-only on frozen data).

Frozen leagues come from ``data/baselines/<baseline>/frozen/<league>/league.db`` (opened read-only).
Pure-Python least squares (no numpy on the dev box).
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.ratings import norm_continuous  # noqa: E402

BASELINE = "baseline-s112"
LEAGUES = ("vmlb", "ppl", "emlb")

# League-seasons with a ratings snapshot at the end of the regular season (after the last game, before the
# next development step) and a complete season of MLB stats. PPL 1953 has only an early-season snapshot.
SEASON_SNAPSHOT = {
    ("vmlb", 2033): "2033-10-04", ("vmlb", 2034): "2034-10-07",
    ("ppl", 1954): "1954-11-08", ("ppl", 1955): "1955-10-09",
    ("emlb", 2033): "2033-09-05",
}

PITCH_COLS = ("fst", "snk", "crv", "sld", "chg", "splt", "cutt", "cir_chg", "scr", "frk", "kncrv", "knbl")


def conn_for(league: str, baseline: str = BASELINE) -> sqlite3.Connection:
    p = ROOT / "data" / "baselines" / baseline / "frozen" / league / "league.db"
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def scale_for(league: str, baseline: str = BASELINE) -> str:
    p = ROOT / "data" / "baselines" / baseline / "frozen" / league / "config" / "league_settings.json"
    return str(json.loads(p.read_text()).get("ratings_scale", "1-100"))


def _n(v: Any, scale: str) -> Optional[float]:
    return norm_continuous(v, scale)


def _age_at(dob: Any, d: str) -> Optional[int]:
    if not dob:
        return None
    a, b = str(dob)[:10], d
    y = int(b[:4]) - int(a[:4])
    return y - ((int(b[5:7]), int(b[8:10])) < (int(a[5:7]), int(a[8:10])))


def parse_vel(v: Any) -> Optional[float]:
    """Velocity as stored: a range such as '87-89' (mph) or a number; returns the midpoint."""
    if v is None:
        return None
    s = str(v).replace("mph", "").strip()
    try:
        if "-" in s:
            a, b = s.split("-")[:2]
            return (float(a) + float(b)) / 2
        return float(s)
    except ValueError:
        return None


def pitcher_seasons(league: str, year: int, *, snapshot: Optional[str] = None, min_bf: int = 100,
                    baseline: str = BASELINE) -> list[dict[str, Any]]:
    """MLB pitcher-seasons: summed MLB stats of the year plus the 20-80 ratings of one snapshot."""
    conn = conn_for(league, baseline)
    conn.row_factory = sqlite3.Row
    scale = scale_for(league, baseline)
    snap = snapshot or SEASON_SNAPSHOT[(league, year)]
    stats = {int(r["player_id"]): r for r in conn.execute(
        """SELECT player_id, SUM(outs) outs, SUM(ip) ip, SUM(bf) bf, SUM(k) k, SUM(bb) bb, SUM(hra) hra,
                  SUM(ha) ha, SUM(hp) hp, SUM(ab) ab, SUM(er) er, SUM(r) r, SUM(g) g, SUM(gs) gs, SUM(sv) sv,
                  SUM(gb) gb, SUM(fb) fb, SUM(sf) sf, SUM(war) war, SUM(COALESCE(ra9war, war)) ra9war,
                  SUM(iw) iw
           FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? GROUP BY player_id HAVING SUM(bf) >= ?""",
        (year, min_bf))}
    out: list[dict[str, Any]] = []
    cols = ("stf", "mov", "ctrl", "hra", "pbabip", "vel", "stm", "stf_l", "stf_r", "mov_l", "mov_r",
            "hra_l", "hra_r", "pbabip_l", "pbabip_r", "ctrl_l", "ctrl_r", "hold", "gb", "wrk_ethic", "acc",
            "pot_stf", "pot_mov", "pot_ctrl", "pot_hra", "pot_pbabip") + PITCH_COLS + tuple("pot_" + c for c in PITCH_COLS)
    q = f"""SELECT h.player_id, p.age, p.role, p.date_of_birth, {', '.join('h.' + c for c in cols if c in _H_COLS)}
            FROM ratings_history h JOIN players p USING(player_id) WHERE h.snapshot_date = ?"""
    have = [c for c in cols if c in _H_COLS]
    ratings = {int(r["player_id"]): r for r in conn.execute(q, (snap,))}
    # ratings_history lacks some columns (vel, hold, splits, ...): take those from the latest ratings row if the
    # current snapshot matches. Only the history columns are used here; the extra columns come from a second pass.
    extra_cols = [c for c in cols if c not in _H_COLS]
    extra: dict[int, sqlite3.Row] = {}
    if extra_cols:
        for r in conn.execute(f"SELECT player_id, stf, mov, ctrl, {', '.join(extra_cols)} FROM ratings"):
            extra[int(r["player_id"])] = r
    for pid, s in stats.items():
        r = ratings.get(pid)
        if r is None:
            continue
        row: dict[str, Any] = {"pid": pid, "league": league, "year": year, "age": _age_at(r["date_of_birth"], f"{year}-07-01"), "role": r["role"]}
        for c in have:
            row[c] = _n(r[c], scale) if c not in ("acc",) else r[c]
        e = extra.get(pid)
        # the ratings table holds only the latest snapshot: use its extra columns (velocity, splits, hold) only when
        # the three core tools are unchanged since the season snapshot, so the extras describe the same pitcher state
        same = e is not None and all(_n(e[c], scale) == row[c] for c in ("stf", "mov", "ctrl"))
        for c in extra_cols:
            if not same:
                row[c] = None
            elif c == "acc":
                row[c] = e[c]
            elif c == "vel":
                row[c] = parse_vel(e[c])
            else:
                row[c] = _n(e[c], scale)
        for k in ("outs", "ip", "bf", "k", "bb", "hra", "ha", "hp", "ab", "er", "r", "g", "gs", "sv", "gb", "fb", "sf",
                  "war", "ra9war", "iw"):
            row["s_" + k] = s[k] or 0
        out.append(row)
    conn.close()
    return out


_H_COLS = {"stf", "mov", "ctrl", "stm", "fst", "snk", "crv", "sld", "chg", "splt", "cutt", "cir_chg", "scr", "frk",
           "kncrv", "knbl", "pot_stf", "pot_mov", "pot_ctrl", "pot_fst", "pot_snk", "pot_crv", "pot_sld", "pot_chg",
           "pot_splt", "pot_cutt", "pot_cir_chg", "pot_scr", "pot_frk", "pot_kncrv", "pot_knbl", "hra", "pbabip",
           "pot_hra", "pot_pbabip"}


# ---------------------------------------------------------------------------
# Least squares
# ---------------------------------------------------------------------------

def solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        if abs(m[c][c]) < 1e-12:
            return [0.0] * n
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def wls(xs: Sequence[Sequence[float]], ys: Sequence[float], ws: Optional[Sequence[float]] = None,
        ridge: float = 0.0) -> tuple[list[float], list[float]]:
    """Weighted least squares with intercept. Returns (coefficients incl. intercept first, standard errors)."""
    n, k = len(xs), len(xs[0]) + 1
    ws = ws or [1.0] * n
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for x, y, w in zip(xs, ys, ws):
        v = [1.0] + list(x)
        for i in range(k):
            xty[i] += w * v[i] * y
            for j in range(k):
                xtx[i][j] += w * v[i] * v[j]
    for i in range(1, k):
        xtx[i][i] += ridge
    beta = solve([r[:] for r in xtx], xty)
    # standard errors from the inverse of xtx
    inv = []
    for i in range(k):
        e = [1.0 if j == i else 0.0 for j in range(k)]
        inv.append(solve([r[:] for r in xtx], e))
    resid = [y - (beta[0] + sum(b * v for b, v in zip(beta[1:], x))) for x, y in zip(xs, ys)]
    sw = sum(ws)
    s2 = sum(w * e * e for w, e in zip(ws, resid)) / max(1.0, sw - k) * (sw / n)
    se = [math.sqrt(max(0.0, s2 * inv[i][i])) for i in range(k)]
    return beta, se


def predict(beta: Sequence[float], x: Sequence[float]) -> float:
    return beta[0] + sum(b * v for b, v in zip(beta[1:], x))


def r2(ys: Sequence[float], preds: Sequence[float], ws: Optional[Sequence[float]] = None) -> float:
    ws = ws or [1.0] * len(ys)
    sw = sum(ws)
    my = sum(w * y for w, y in zip(ws, ys)) / sw
    sst = sum(w * (y - my) ** 2 for w, y in zip(ws, ys))
    sse = sum(w * (y - p) ** 2 for w, y, p in zip(ws, ys, preds))
    return 1 - sse / sst if sst > 0 else float("nan")


def corr(a: Sequence[float], b: Sequence[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else float("nan")


def fmt(v: Optional[float], d: int = 3) -> str:
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.{d}f}"
