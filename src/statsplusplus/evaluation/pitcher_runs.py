"""Pitcher run spine: ratings -> K / BB / HR / BABIP -> runs per 9 -> WAR per 9 IP -> peak WAR. Pure: no I/O.

The pitcher analogue of the hitters' tool -> wOBA -> runs -> WAR spine (design:
``.kiro/specs/pitcher-evaluation/design.md`` section 4):

1. Rate fits per league on MLB pitcher-seasons (weights = batters faced, linear, season fixed effects). A term stays
   only if its slope has the same sign in every fitted season and its pooled |t| exceeds 2.
2. ``xruns9``: FIP weights on the predicted rates (HBP a league constant counted as a walk) plus the BABIP term at
   half weight, centred on the league.
3. ``war9 = c - beta * xruns9 + delta_sp * SP``; innings volume per role from the league mean and the stamina slope.
4. ``linear_war`` is linear in the ratings all the way down (no clamp). ``peak_war`` bends both tails with the
   hitters' ``saturate_war`` and the role's anchors.

Inputs are :class:`~statsplusplus.models.pitcher_runs.PitcherSeason` rows built by ``data.pitcher_spine_data``.
"""

from __future__ import annotations

import json
import logging
import math
import random
from collections import defaultdict
from dataclasses import asdict
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (
    PITCHER_BABIP_WEIGHT, PITCHER_BETA_PRIOR, PITCHER_DELTA_SP_PRIOR, PITCHER_IP_PRIOR, PITCHER_IP_SLOPE_TAU,
    PITCHER_MIN_BF, PITCHER_MIN_SEASON_PITCHERS, PITCHER_RHO_PRIOR, PITCHER_RHO_SE_TARGET, PITCHER_RP_MIN_IP,
    PITCHER_SAT_BOOT_N, PITCHER_SAT_BOOT_RANGE, PITCHER_SAT_BOOT_SEED, PITCHER_SAT_MIN_N, PITCHER_SAT_POOLED,
    PITCHER_SAT_RP_MIN_IP, PITCHER_SAT_SHRINK_K, PITCHER_SAT_SP_MIN_IP, PITCHER_SNAPSHOT_WINDOW_AFTER,
    PITCHER_POOLED_SLOPES, PITCHER_RESPONSE_KNOT, PITCHER_RESPONSE_SLOPE, PITCHER_SNAPSHOT_WINDOW_BEFORE, PITCHER_SP_MIN_GS, PITCHER_SPINE_VERSION,
)
from statsplusplus.evaluation.facet_runs import saturate_war
from statsplusplus.models.pitcher_runs import (
    PitcherRunSpace, PitcherSeason, PitcherWarPath, RateFit, RoleIP, Saturation, TermFit,
)

logger = logging.getLogger(__name__)

T_MIN = 2.0                       # a term needs a pooled |t| above this
MIN_SEASON_N = 30                 # a season needs this many rows to vote on a term's sign
BF_PER_IP_FLOOR = 1e-9

# target -> candidate features (the core term first). Only these are tested; nothing else enters the spine.
CANDIDATES: dict[str, tuple[str, ...]] = {
    "K": ("stuff", "control"),
    "BB": ("control",),
    "HR": ("movement", "control"),
    "BABIP": ("pbabip",),
}

Row = tuple[list[float], float, float]          # (features, y, weight)


# ---------------------------------------------------------------------------
# Least squares (small systems, pure Python)
# ---------------------------------------------------------------------------

def solve_linear(a: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    """Solve ``a @ x = b`` via Gaussian elimination with partial pivoting (pure Python, small systems)."""
    n = len(b)
    m = [list(row) + [b[i]] for i, row in enumerate(a)]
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


def invert_matrix(
    a: Sequence[Sequence[float]],
    *,
    pivot_floor: Optional[float] = None,
) -> list[list[float]]:
    """Invert a small square matrix.

    By default delegates each unit-vector column to ``solve_linear`` (returning
    zeros for singular systems). When ``pivot_floor`` is set (e.g. ``1e-12`` for
    OLS with potentially collinear control columns), runs Gauss-Jordan with
    ``m[c][c] or pivot_floor`` so non-collinear regressors keep their fit.
    """
    n = len(a)
    if pivot_floor is None:
        cols = [solve_linear(a, [1.0 if j == i else 0.0 for j in range(n)]) for i in range(n)]
        return [[cols[j][i] for j in range(n)] for i in range(n)]
    m = [list(row) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        piv = m[c][c] or pivot_floor
        m[c] = [v / piv for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [v - f * w for v, w in zip(m[r], m[c])]
    return [row[n:] for row in m]


_solve = solve_linear
_inverse = invert_matrix


def _pooled_ols(groups: Sequence[Sequence[Row]]) -> Optional[tuple[list[float], list[float], float, float, int]]:
    """Weighted slopes with a fixed effect per group (season).

    Returns ``(slopes, standard errors, intercept, weighted r2, n)`` where the intercept is for the overall weighted
    means (the fit for a typical season), or None when the data cannot be fitted.
    """
    k = len(groups[0][0][0]) if groups and groups[0] else 0
    n = sum(len(g) for g in groups)
    if k == 0 or n <= k + len(groups):
        return None
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    sw = swy = 0.0
    swx = [0.0] * k
    for g in groups:
        gw = sum(r[2] for r in g)
        if gw <= 0:
            continue
        gy = sum(r[2] * r[1] for r in g) / gw
        gx = [sum(r[2] * r[0][j] for r in g) / gw for j in range(k)]
        for x, y, w in g:
            dx = [x[j] - gx[j] for j in range(k)]
            dy = y - gy
            for i in range(k):
                xty[i] += w * dx[i] * dy
                for j in range(k):
                    xtx[i][j] += w * dx[i] * dx[j]
            sw += w
            swy += w * y
            for j in range(k):
                swx[j] += w * x[j]
    beta = _solve([r[:] for r in xtx], xty)
    mean_x = [v / sw for v in swx]
    intercept = swy / sw - sum(b * m for b, m in zip(beta, mean_x))
    sse = sst = 0.0
    my = swy / sw
    for g in groups:
        for x, y, w in g:
            fit = intercept + sum(b * v for b, v in zip(beta, x))
            sse += w * (y - fit) ** 2
            sst += w * (y - my) ** 2
    # weighted residual variance with within-group centering (df = n - k - groups)
    sse_w = 0.0
    for g in groups:
        gw = sum(r[2] for r in g)
        if gw <= 0:
            continue
        gy = sum(r[2] * r[1] for r in g) / gw
        gx = [sum(r[2] * r[0][j] for r in g) / gw for j in range(k)]
        for x, y, w in g:
            e = (y - gy) - sum(b * (x[j] - gx[j]) for j, b in enumerate(beta))
            sse_w += w * e * e
    s2 = sse_w / max(1, n - k - len(groups))
    inv = _inverse(xtx)
    se = [math.sqrt(max(0.0, s2 * inv[i][i])) for i in range(k)]
    r2 = 1 - sse / sst if sst > 0 else float("nan")
    return beta, se, intercept, r2, n


# ---------------------------------------------------------------------------
# Per-row quantities
# ---------------------------------------------------------------------------

def _rating(s: PitcherSeason, feature: str) -> Optional[float]:
    if feature == "stuff":
        return s.stuff
    if feature == "movement":
        return s.movement
    if feature == "control":
        return s.control
    return s.pbabip


def _target(s: PitcherSeason, target: str) -> Optional[tuple[float, float]]:
    """Observed rate and its weight, or None."""
    if target == "BABIP":
        bip = s.bip
        return ((s.hits - s.hr) / bip, bip) if bip > 0 else None
    num = {"K": s.k, "BB": s.bb, "HR": s.hr}[target]
    return (num / s.bf, s.bf) if s.bf > 0 else None


def usable(seasons: Sequence[PitcherSeason]) -> dict[int, list[PitcherSeason]]:
    """Seasons with enough pitchers (BF >= the floor), keyed by season."""
    by: dict[int, list[PitcherSeason]] = defaultdict(list)
    for s in seasons:
        if s.bf >= PITCHER_MIN_BF and s.ip > 0:
            by[s.season].append(s)
    return {y: v for y, v in sorted(by.items()) if len(v) >= PITCHER_MIN_SEASON_PITCHERS}


# ---------------------------------------------------------------------------
# Rate fits with the sign / t rule
# ---------------------------------------------------------------------------

def fit_rate(by_season: Mapping[int, Sequence[PitcherSeason]], target: str, *, has_pbabip: bool = True) -> RateFit:
    """Fit one rate on its candidate ratings, dropping terms that fail the sign / |t| rule (weakest first)."""
    feats = [f for f in CANDIDATES[target] if f != "pbabip" or has_pbabip]
    dropped: list[str] = []

    def groups_for(fs: Sequence[str]) -> list[list[Row]]:
        out: list[list[Row]] = []
        for rows in by_season.values():
            g: list[Row] = []
            for s in rows:
                t = _target(s, target)
                xs = [_rating(s, f) for f in fs]
                if t is None or any(x is None for x in xs):
                    continue
                g.append(([float(x) for x in xs if x is not None], t[0], t[1]))
            out.append(g)
        return [g for g in out if g]

    while feats:
        groups = groups_for(feats)
        res = _pooled_ols(groups) if groups else None
        if res is None:
            dropped += feats
            feats = []
            break
        beta, se, _, _, _ = res
        season_betas: list[list[float]] = []
        for g in groups:
            if len(g) >= MIN_SEASON_N:
                r1 = _pooled_ols([g])
                if r1 is not None:
                    season_betas.append(r1[0])
        fails: list[tuple[float, int]] = []
        for j, f in enumerate(feats):
            t = abs(beta[j] / se[j]) if se[j] > 0 else 0.0
            same_sign = all(b[j] * beta[j] > 0 for b in season_betas)
            if t <= T_MIN or not same_sign:
                fails.append((t, j))
        if not fails:
            break
        _, worst = min(fails)
        dropped.append(feats.pop(worst))
    groups = groups_for(feats)
    if not feats:                      # every term failed: the rate is the league mean
        obs = [tv for rows in by_season.values() for s in rows if (tv := _target(s, target)) is not None]
        sw = sum(w for _, w in obs)
        return RateFit(target, sum(r * w for r, w in obs) / sw if sw > 0 else 0.0, (), tuple(dropped), len(obs), 0.0, {})
    res = _pooled_ols(groups)
    assert res is not None
    beta, se, intercept, r2, n = res
    season_coefs = _season_slopes(groups, len(feats))
    terms = tuple(TermFit(f, beta[j], se[j], beta[j] / se[j] if se[j] > 0 else 0.0, tuple(c[j] for c in season_coefs))
                  for j, f in enumerate(feats))
    sw = sum(r[2] for g in groups for r in g)
    means = {f: sum(r[2] * r[0][j] for g in groups for r in g) / sw for j, f in enumerate(feats)}
    return RateFit(target, intercept, terms, tuple(dropped), n, r2, means)


def pooled_rate(by_season: Mapping[int, Sequence[PitcherSeason]], target: str, *, movement_tool: str,
                has_pbabip: bool) -> RateFit:
    """A rate with the pooled slopes (``PITCHER_POOLED_SLOPES``) and the league's own level: the intercept makes the
    weighted mean prediction equal the weighted mean observed rate. Used when no season matches a ratings snapshot."""
    slopes = PITCHER_POOLED_SLOPES["HR_" + movement_tool if target == "HR" else target]
    feats = [f for f in slopes if f != "pbabip" or has_pbabip]
    obs: list[tuple[list[float], float, float]] = []
    for rows in by_season.values():
        for s in rows:
            t = _target(s, target)
            xs = [_rating(s, f) for f in feats]
            if t is not None and all(x is not None for x in xs):
                obs.append(([float(x) for x in xs if x is not None], t[0], t[1]))
    sw = sum(w for _, _, w in obs)
    if not obs or sw <= 0:
        return RateFit(target, 0.0, (), (), 0, 0.0, {})
    means = {f: sum(w * x[j] for x, _, w in obs) / sw for j, f in enumerate(feats)}
    ybar = sum(y * w for _, y, w in obs) / sw
    intercept = ybar - sum(slopes[f] * means[f] for f in feats)
    return RateFit(target, intercept, tuple(TermFit(f, slopes[f], 0.0, 0.0, ()) for f in feats), (), len(obs), 0.0, means)


def _season_slopes(groups: Sequence[Sequence[Row]], k: int) -> list[list[float]]:
    out: list[list[float]] = []
    for g in groups:
        if len(g) >= MIN_SEASON_N:
            r1 = _pooled_ols([g])
            if r1 is not None and len(r1[0]) == k:
                out.append(r1[0])
    return out


def predict_rate(fit: RateFit, tools: Mapping[str, Optional[float]]) -> float:
    """Predicted rate; a missing rating counts as the league mean of that term. Not clamped (the spine stays linear)."""
    v = fit.intercept
    for t in fit.terms:
        x = tools.get(t.feature)
        v += t.coef * (fit.means[t.feature] if x is None else x)
    return v


# ---------------------------------------------------------------------------
# The spine
# ---------------------------------------------------------------------------

def tools_of(s: PitcherSeason) -> dict[str, Optional[float]]:
    return {"stuff": s.stuff, "movement": s.movement, "control": s.control, "pbabip": s.pbabip}


RESPONSE_TOOLS = ("control", "movement")


def respond(x: float) -> float:
    """Effective rating of a control or movement/HRA rating: identity up to the knot, a reduced slope above it."""
    if x <= PITCHER_RESPONSE_KNOT:
        return x
    return PITCHER_RESPONSE_KNOT + PITCHER_RESPONSE_SLOPE * (x - PITCHER_RESPONSE_KNOT)


def respond_tools(tools: Mapping[str, Optional[float]]) -> dict[str, Optional[float]]:
    """``tools`` with control and movement replaced by their effective ratings (stuff and PBABIP stay linear)."""
    out = dict(tools)
    for t in RESPONSE_TOOLS:
        v = out.get(t)
        if v is not None:
            out[t] = respond(float(v))
    return out


def raw_runs9(space: PitcherRunSpace, tools: Mapping[str, Optional[float]], effective: bool = False) -> float:
    """Predicted runs per 9 before centring: FIP weights on the predicted rates plus the BABIP term at half weight.

    ``tools`` are the 20-80 ratings; ``effective=True`` says control and movement are already effective ratings."""
    if not effective:
        tools = respond_tools(tools)
    k = predict_rate(space.rates["K"], tools)
    bb = predict_rate(space.rates["BB"], tools)
    hr = predict_rate(space.rates["HR"], tools)
    babip = predict_rate(space.rates["BABIP"], tools)
    fip9 = (13.0 * hr + 3.0 * (bb + space.hbp_rate) - 2.0 * k) * space.bf_per_ip
    babip9 = space.rho * 9.0 * space.bip_per_ip * (babip - space.babip_lg)
    return fip9 + PITCHER_BABIP_WEIGHT * babip9


def xruns9(space: PitcherRunSpace, tools: Mapping[str, Optional[float]], effective: bool = False) -> float:
    """Predicted runs per 9 above the league's average predicted pitcher (positive = worse)."""
    return raw_runs9(space, tools, effective) - space.xruns_mean


def war9(space: PitcherRunSpace, tools: Mapping[str, Optional[float]], sp: bool, effective: bool = False) -> float:
    """Predicted WAR per 9 innings in the role."""
    return space.intercept - space.beta * xruns9(space, tools, effective) + (space.delta_sp if sp else 0.0)


def expected_ip(space: PitcherRunSpace, sp: bool, stamina: Optional[float]) -> float:
    """League role mean innings adjusted by the measured stamina slope (current stamina; no quality term)."""
    r = space.ip["SP" if sp else "RP"]
    adj = r.stamina_slope * (stamina - r.mean_stamina) if stamina is not None else 0.0
    return max(0.0, r.mean_ip + adj)


def linear_war(space: PitcherRunSpace, tools: Mapping[str, Optional[float]], sp: bool, stamina: Optional[float],
               effective: bool = False) -> float:
    """Season WAR on the spine before the role's bend. Linear in the effective ratings (control and movement are bent
    above the knot by ``respond``; stuff is linear)."""
    return war9(space, tools, sp, effective) * expected_ip(space, sp, stamina) / 9.0


LINEAR_TOOLS = ("stuff", "movement", "control")


def linear_form(space: PitcherRunSpace, sp: bool, stamina: Optional[float],
                pbabip: Optional[float] = None) -> tuple[float, dict[str, float]]:
    """``linear_war`` as ``const + sum(coef[tool] * e[tool])`` for a role, stamina and (fixed) PBABIP.

    The spine is exactly linear in the effective ratings ``e`` (``respond`` of control and movement, the rating itself
    for stuff), so the form is read off by finite differences; the caller passes effective ratings. It lets a
    distribution of many paths price each path with three multiply-adds instead of a full spine evaluation.
    """
    base = {"stuff": 50.0, "movement": 50.0, "control": 50.0, "pbabip": pbabip}
    const = linear_war(space, base, sp, stamina, True)        # linear in the effective rating: the caller applies ``respond``
    coef = {t: linear_war(space, {**base, t: 51.0}, sp, stamina, True) - const for t in LINEAR_TOOLS}
    const -= sum(c * 50.0 for c in coef.values())
    return const, coef


def anchor_of(space: PitcherRunSpace, sp: bool, bottom: str = "shrunk") -> dict[str, float]:
    """``saturate_war`` anchor of a role. The bottom anchor is the one shrunk toward the pooled value (the evaluation's,
    decided at the step 4 gate); ``bottom="league"`` reads the league's own p02, kept in the spine for reports."""
    a = space.sat["SP" if sp else "RP"]
    return {"sat_bot": a.sat_bot_shrunk if bottom == "shrunk" else a.sat_bot, "sat_mid": a.sat_mid, "sat_top": a.sat_top}


def peak_war(space: PitcherRunSpace, tools: Mapping[str, Optional[float]], sp: bool, stamina: Optional[float],
             bottom: str = "shrunk") -> float:
    """Season WAR with both value tails bent by the hitters' ``saturate_war`` (centre and slope preserved)."""
    return saturate_war(linear_war(space, tools, sp, stamina), anchor_of(space, sp, bottom))


DEV_TOOLS = ("stuff", "movement", "control")


def war_path(space: PitcherRunSpace, *, cur: Mapping[str, float], pot: Mapping[str, float], pbabip: Optional[float],
             sp: bool, stamina: Optional[float], age: int, tool_ages: Mapping[str, Mapping[int, Any]],
             years: int = 15, bottom: str = "shrunk") -> PitcherWarPath:
    """An established pitcher's spine WAR now and at each later age (step 7: spine ``tool_war`` plus per-tool young
    development). At age ``a`` each tool is ``cur + max(0, pot - cur) * closure_between(tool_ages[tool], age, a)``
    (bounded to 80), with PBABIP fixed; the WAR is ``peak_war`` in the role (no clamp; both tails bent). ``tool_ages`` are
    the league's blended per-age rates of each tool (``development_tools.pitcher_tool_ages``)."""
    from statsplusplus.evaluation.development import closure_between

    def war(tools: Mapping[str, float]) -> float:
        return peak_war(space, {**tools, "pbabip": pbabip}, sp, stamina, bottom)

    gaps = {t: max(0.0, float(pot[t]) - float(cur[t])) for t in DEV_TOOLS}
    by_age: dict[int, float] = {}
    for a in range(age + 1, age + years + 1):
        tools = {t: min(80.0, float(cur[t]) + gaps[t] * closure_between(tool_ages[t], age, a)) if t in tool_ages
                 else float(cur[t]) for t in DEV_TOOLS}
        by_age[a] = war(tools)
    return PitcherWarPath(age, war({t: float(cur[t]) for t in DEV_TOOLS}), sum(gaps.values()) / 3.0, by_age)


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------

def _quantile_anchor(wars: Sequence[float]) -> tuple[float, float, float]:
    w = sorted(wars)
    n = len(w)
    mid = (w[n // 2] + w[(n - 1) // 2]) / 2
    return round(w[int(0.02 * n)], 2), round(mid, 2), round(w[min(n - 1, int(0.98 * n))], 2)


Range = tuple[float, float]


def _boot_ranges(wars: Sequence[float], role: str) -> tuple[Range, Range, Range]:
    """Bootstrap 5-95 % ranges of (p02, median, p98); deterministic per role."""
    rng = random.Random(PITCHER_SAT_BOOT_SEED + (0 if role == "SP" else 1))
    n = len(wars)
    draws = [_quantile_anchor([wars[rng.randrange(n)] for _ in range(n)]) for _ in range(PITCHER_SAT_BOOT_N)]
    lo_f, hi_f = PITCHER_SAT_BOOT_RANGE
    out: list[Range] = []
    for k in range(3):
        v = sorted(d[k] for d in draws)
        out.append((v[int(lo_f * (len(v) - 1))], v[int(hi_f * (len(v) - 1))]))
    return out[0], out[1], out[2]


def fit_saturation(seasons: Sequence[PitcherSeason],
                   top_wars_by_role: Optional[Mapping[str, Sequence[float]]] = None) -> dict[str, Saturation]:
    """Anchors per role from full-time pitcher-seasons (the hitter anchors' p02 / median / p98).

    Below ``PITCHER_SAT_MIN_N`` pitcher-seasons the pooled values stand in. The bottom anchor is also reported shrunk
    toward the pooled value (``w = n / (n + k)``); both versions are kept, with bootstrap ranges on each anchor.
    ``top_wars_by_role`` is the documented population of the top anchor (full-time role seasons over the calibration
    years, stats only); the bottom and the median stay on the fitted seasons.
    """
    out: dict[str, Saturation] = {}
    for role in ("SP", "RP"):
        if role == "SP":
            wars = [s.war for s in seasons if s.sp and s.ip >= PITCHER_SAT_SP_MIN_IP]
        else:
            wars = [s.war for s in seasons if not s.sp and s.ip >= PITCHER_SAT_RP_MIN_IP]
        pooled = PITCHER_SAT_POOLED[role]
        if len(wars) >= PITCHER_SAT_MIN_N:
            bot, mid, top = _quantile_anchor(wars)
            w = len(wars) / (len(wars) + PITCHER_SAT_SHRINK_K)
            br, mr, tr = _boot_ranges(wars, role)
            tw = list(top_wars_by_role.get(role, ())) if top_wars_by_role is not None else []
            if len(tw) >= PITCHER_SAT_MIN_N:
                top = _quantile_anchor(tw)[2]
                tr = _boot_ranges(tw, role)[2]
            out[role] = Saturation(bot, mid, top, len(wars), "league", round(w * bot + (1 - w) * pooled["sat_bot"], 2),
                                   round(w, 3), pooled["sat_bot"], br, mr, tr)
        else:
            out[role] = Saturation(pooled["sat_bot"], pooled["sat_mid"], pooled["sat_top"], len(wars), "prior",
                                   pooled["sat_bot"], 0.0, pooled["sat_bot"])
    return out


def _fit_ip(by_season: Mapping[int, Sequence[PitcherSeason]]) -> dict[str, RoleIP]:
    out: dict[str, RoleIP] = {}
    for role in ("SP", "RP"):
        prior = PITCHER_IP_PRIOR[role]
        groups: list[list[Row]] = []
        rows_all: list[PitcherSeason] = []
        for rows in by_season.values():
            if role == "SP":
                sel = [s for s in rows if s.sp and s.gs >= PITCHER_SP_MIN_GS and s.stamina is not None]
            else:
                sel = [s for s in rows if not s.sp and s.ip >= PITCHER_RP_MIN_IP and s.stamina is not None]
            rows_all += sel
            if sel:
                groups.append([([float(s.stamina)], s.ip, 1.0) for s in sel if s.stamina is not None])
        n = len(rows_all)
        if n < 20:
            out[role] = RoleIP(prior["mean_ip"], prior["slope"], 0.0, 50.0, n)
            continue
        mean_ip = sum(s.ip for s in rows_all) / n
        mean_st = sum(float(s.stamina) for s in rows_all if s.stamina is not None) / n
        res = _pooled_ols(groups)
        if res is None:
            out[role] = RoleIP(mean_ip, prior["slope"], 0.0, mean_st, n)
            continue
        slope, se = res[0][0], res[1][0]
        w = 1.0 / (1.0 + (se / PITCHER_IP_SLOPE_TAU) ** 2)
        out[role] = RoleIP(mean_ip, w * slope + (1 - w) * prior["slope"], se, mean_st, n)
    return out


def _pooled_sat() -> dict[str, Saturation]:
    return {r: Saturation(v["sat_bot"], v["sat_mid"], v["sat_top"], 0, "prior", v["sat_bot"], 0.0, v["sat_bot"])
            for r, v in PITCHER_SAT_POOLED.items()}


def fit_pitcher_run_space(seasons: Sequence[PitcherSeason], *, movement_tool: str,
                          has_pbabip: bool, pooled: bool = False,
                          sat_wars: Optional[Mapping[str, Sequence[float]]] = None) -> Optional[PitcherRunSpace]:
    """Calibrate one league's spine from MLB pitcher-seasons. None when no season has enough pitchers.

    ``pooled=True`` is the fallback for a league with no complete season matched to a ratings snapshot: the seasons are
    the league's latest stats joined to its CURRENT ratings, the rate slopes, rho, beta, delta_sp, innings volume and
    saturation anchors are the pooled values, and only the league's level (rate intercepts, run environment, WAR map
    intercept) is taken from its own data.

    ``sat_wars`` (WAR of the full-time seasons of each role over the calibration years, ``full_time_pitcher_wars``) is the
    population of the top saturation anchor; None reads the fitted seasons themselves.
    """
    by = usable(seasons)
    if not by:
        return None
    rows = [s for v in by.values() for s in v]
    notes: list[str] = []
    if pooled:
        rates = {t: pooled_rate(by, t, movement_tool=movement_tool, has_pbabip=has_pbabip) for t in CANDIDATES}
        notes.append("pooled spine: no complete season matched to a ratings snapshot; slopes, rho, beta, delta_sp and saturation "
                     "anchors are pooled values, innings volume and the league's level come from its own stats and current ratings")
    else:
        rates = {t: fit_rate(by, t, has_pbabip=has_pbabip) for t in CANDIDATES}
    for t, f in rates.items():
        if f.dropped:
            notes.append(f"{t}: dropped {', '.join(f.dropped)} (sign / |t| rule)")
    if not has_pbabip:
        notes.append("no PBABIP rating: BABIP term dropped")
    if movement_tool != "hra":
        notes.append("movement rating used as the movement tool (no HRA rating)")
    sbf = sum(s.bf for s in rows)
    sip = sum(s.ip for s in rows)
    hbp_rate = sum(s.hbp for s in rows) / sbf
    bf_per_ip = sbf / max(BF_PER_IP_FLOOR, sip)
    bip_per_ip = sum(s.bip for s in rows) / sip
    babip_lg = sum(s.hits - s.hr for s in rows) / sum(s.bip for s in rows)

    # rho: runs per hit on a ball in play, from RA9 on realized FIP and realized hits on balls in play (per 9)
    groups: list[list[Row]] = []
    for v in by.values():
        g = [([(13 * s.hr + 3 * (s.bb + s.hbp) - 2 * s.k) / s.ip, 9.0 * (s.hits - s.hr) / s.ip], 9.0 * s.runs / s.ip, s.ip)
             for s in v if s.ip >= PITCHER_RP_MIN_IP]
        if g:
            groups.append(g)
    res = None if pooled else _pooled_ols(groups)
    if pooled:
        rho, rho_se = PITCHER_RHO_PRIOR, 0.0
    elif res is not None:
        rho_hat, rho_se = res[0][1], res[1][1]
        w = min(1.0, (PITCHER_RHO_SE_TARGET / rho_se) ** 2) if rho_se > 0 else 1.0
        rho = w * rho_hat + (1 - w) * PITCHER_RHO_PRIOR
    else:
        rho, rho_se = PITCHER_RHO_PRIOR, 0.0
        notes.append("rho: not fitted, prior used")

    space = PitcherRunSpace(
        version=PITCHER_SPINE_VERSION, movement_tool=movement_tool, has_pbabip=has_pbabip, seasons=tuple(by),
        n_seasons_pitchers=len(rows), rates=rates, hbp_rate=hbp_rate, bf_per_ip=bf_per_ip, bip_per_ip=bip_per_ip,
        babip_lg=babip_lg, rho=rho, rho_se=rho_se, xruns_mean=0.0, beta=PITCHER_BETA_PRIOR, beta_se=0.0,
        delta_sp=PITCHER_DELTA_SP_PRIOR, delta_sp_se=0.0, intercept=0.0, ip={}, sat={}, notes=())
    sip_w = sum(s.ip for s in rows)
    xr = {id(s): raw_runs9(space, tools_of(s)) for s in rows}
    xruns_mean = sum(xr[id(s)] * s.ip for s in rows) / sip_w

    # WAR per 9 IP on the predicted centred runs and the role flag, season fixed effects, weights = IP
    wgroups: list[list[Row]] = []
    for v in by.values():
        g = [([xr[id(s)] - xruns_mean, 1.0 if s.sp else 0.0], 9.0 * s.war / s.ip, s.ip) for s in v if s.ip >= PITCHER_RP_MIN_IP]
        if g:
            wgroups.append(g)
    wres = None if pooled else _pooled_ols(wgroups)
    beta, beta_se, delta, delta_se = PITCHER_BETA_PRIOR, 0.0, PITCHER_DELTA_SP_PRIOR, 0.0
    if wres is not None:
        b_hat, d_hat = -wres[0][0], wres[0][1]
        beta_se, delta_se = wres[1][0], wres[1][1]
        wt = min(1.0, len(by) / 2.0)          # one season of evidence: halfway to the pooled value
        beta = wt * b_hat + (1 - wt) * PITCHER_BETA_PRIOR
        delta = wt * d_hat + (1 - wt) * PITCHER_DELTA_SP_PRIOR
        if wt < 1.0:
            notes.append("one season: beta and delta_sp shrunk halfway toward the pooled values")
    elif not pooled:
        notes.append("war map not fitted, pooled values used")
    # intercept so the IP-weighted mean WAR per 9 of the fitted pitchers is reproduced
    q = [s for s in rows if s.ip >= PITCHER_RP_MIN_IP]
    qw = sum(s.ip for s in q)
    mean_war9 = sum(9.0 * s.war for s in q) / qw
    mean_x = sum((xr[id(s)] - xruns_mean) * s.ip for s in q) / qw
    mean_sp = sum((1.0 if s.sp else 0.0) * s.ip for s in q) / qw
    intercept = mean_war9 + beta * mean_x - delta * mean_sp
    return PitcherRunSpace(
        version=PITCHER_SPINE_VERSION, movement_tool=movement_tool, has_pbabip=has_pbabip, seasons=tuple(by),
        n_seasons_pitchers=len(rows), rates=rates, hbp_rate=hbp_rate, bf_per_ip=bf_per_ip, bip_per_ip=bip_per_ip,
        babip_lg=babip_lg, rho=rho, rho_se=rho_se, xruns_mean=xruns_mean, beta=beta, beta_se=beta_se, delta_sp=delta,
        delta_sp_se=delta_se, intercept=intercept, ip=_fit_ip(by),
        sat=_pooled_sat() if pooled else fit_saturation(rows, sat_wars), notes=tuple(notes), pooled=pooled)


# ---------------------------------------------------------------------------
# Season-end snapshot choice (pure)
# ---------------------------------------------------------------------------

def season_snapshots(seasons: Mapping[int, tuple[str, str, int]], dates: Sequence[str],
                     switches: Sequence[tuple[str, str]], min_share: float = 0.9) -> dict[int, str]:
    """The ratings snapshot that matches each complete season's stats.

    ``seasons`` maps a year to (first game date, last game date, games played). A season is complete with at least
    ``min_share`` of the median season's games. The snapshot nearest the last game within the configured window is
    taken; an engine-switch pair (a, b) that straddles the last game means the stats were produced under the ratings
    before the switch, so the pair's start ``a`` is used (when inside the window). Seasons without a matching snapshot
    are left out.
    """
    if not seasons:
        return {}
    counts = sorted(n for _, _, n in seasons.values())
    full = counts[len(counts) // 2] * min_share
    out: dict[int, str] = {}
    for y, (_, last, n) in seasons.items():
        if n < full:
            continue
        last_d = date.fromisoformat(last)

        def offset(d: str) -> int:
            return (date.fromisoformat(d) - last_d).days

        window = [d for d in dates if -PITCHER_SNAPSHOT_WINDOW_BEFORE <= offset(d) <= PITCHER_SNAPSHOT_WINDOW_AFTER]
        straddle = [(a, b) for a, b in switches if a <= last < b]
        if straddle:
            window = [d for d in window if d <= straddle[0][0]]
        elif any(a > last for a, _ in switches):
            # a switch after the season but inside the window: stay on the pre-switch side
            first_after = min(a for a, _ in switches if a > last)
            window = [d for d in window if d <= first_after]
        if window:
            out[y] = min(window, key=lambda d: (abs(offset(d)), d))
    return out


# ---------------------------------------------------------------------------
# JSON (tool_weights.json -> pitcher_run_space)
# ---------------------------------------------------------------------------

def space_to_json(space: PitcherRunSpace) -> dict[str, Any]:
    """Plain-dict form written under ``pitcher_run_space`` (tuples become lists)."""
    out: dict[str, Any] = json.loads(json.dumps(asdict(space)))
    return out


def _rng(v: Any) -> Optional[tuple[float, float]]:
    return None if v is None else (float(v[0]), float(v[1]))


def space_from_json(raw: Optional[Mapping[str, Any]]) -> Optional[PitcherRunSpace]:
    """Inverse of :func:`space_to_json`; None for a missing, malformed or other-version entry."""
    if not raw:
        return None
    if raw.get("version") != PITCHER_SPINE_VERSION:
        logger.warning("stored pitcher spine is version %s, this code needs %s: pitcher prospects get no distribution "
                       "until the next calibrate", raw.get("version"), PITCHER_SPINE_VERSION)
        return None
    try:
        rates = {
            k: RateFit(v["target"], float(v["intercept"]),
                       tuple(TermFit(t["feature"], float(t["coef"]), float(t["se"]), float(t["t"]),
                                     tuple(float(x) for x in t["season_coefs"])) for t in v["terms"]),
                       tuple(v["dropped"]), int(v["n"]), float(v["r2"]), {a: float(b) for a, b in v["means"].items()})
            for k, v in raw["rates"].items()}
        return PitcherRunSpace(
            version=int(raw["version"]), movement_tool=str(raw["movement_tool"]), has_pbabip=bool(raw["has_pbabip"]),
            seasons=tuple(int(x) for x in raw["seasons"]), n_seasons_pitchers=int(raw["n_seasons_pitchers"]),
            rates=rates, hbp_rate=float(raw["hbp_rate"]), bf_per_ip=float(raw["bf_per_ip"]),
            bip_per_ip=float(raw["bip_per_ip"]), babip_lg=float(raw["babip_lg"]), rho=float(raw["rho"]),
            rho_se=float(raw["rho_se"]), xruns_mean=float(raw["xruns_mean"]), beta=float(raw["beta"]),
            beta_se=float(raw["beta_se"]), delta_sp=float(raw["delta_sp"]), delta_sp_se=float(raw["delta_sp_se"]),
            intercept=float(raw["intercept"]),
            ip={k: RoleIP(float(v["mean_ip"]), float(v["stamina_slope"]), float(v["stamina_slope_se"]),
                          float(v["mean_stamina"]), int(v["n"])) for k, v in raw["ip"].items()},
            sat={k: Saturation(float(v["sat_bot"]), float(v["sat_mid"]), float(v["sat_top"]), int(v["n"]), str(v["source"]),
                               float(v["sat_bot_shrunk"]), float(v["sat_bot_w"]), float(v["sat_bot_pooled"]),
                               _rng(v.get("bot_range")), _rng(v.get("mid_range")), _rng(v.get("top_range")))
                 for k, v in raw["sat"].items()},
            notes=tuple(str(x) for x in raw.get("notes", ())), pooled=bool(raw.get("pooled", False)))
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        logger.warning("stored pitcher spine is malformed (%s: %s): pitcher prospects get no distribution until the next "
                       "calibrate", type(e).__name__, e)
        return None
