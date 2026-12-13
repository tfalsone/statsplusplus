"""Pitcher performance modifier (pure; no I/O). Pitcher-evaluation step 6, design 5.3, decision P4 (D8 for pitchers).

A pitcher prospect's FIP at the level he pitched most in the prior season, relative to that level's environment, says a
little about how his ratings will move next: Phase A found growth and potential revision both rise by about .04 of the
gap per run of FIP better than his current ratings predict (linear, symmetric, no age shaping). The modifier:

    perf  = -(FIP - environment FIP)                                    runs per 9, positive = better
    resid = perf - (a + b * xperf)                                      xperf: the spine's FIP from his current ratings
    resid clamped to +-PERF_CLAMP
    shift = beta * resid * IP / (IP + PERF_IP0) * (1 - stat confidence) per coordinate (growth, revision), +-PERF_SHIFT_MAX

FIP here is the core ``(13 HR + 3 (BB + HBP) - 2 K) / IP`` (no constant; it cancels in the difference). ``a`` and ``b``
are an ordinary least-squares fit of perf on xperf over the league's population of that season, so the residual is
what the ratings do not explain. The league's beta blends its own measured seasons with the pooled prior using the
development rates' shrinkage.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (
    PERF_BETA_PRIOR, PERF_CLAMP, PERF_IP0, PERF_MIN_SEASON_N, PERF_SHIFT_MAX,
)
from statsplusplus.evaluation.pitcher_runs import predict_rate, respond_tools
from statsplusplus.models.pitcher_runs import PitcherRunSpace

COORDS = ("growth", "revision")


def fip_core(hr: float, bb: float, hbp: float, k: float, ip: float) -> float:
    """FIP without its constant, per 9 innings: ``(13 HR + 3 (BB + HBP) - 2 K) / IP`` (``ip`` > 0)."""
    return (13.0 * hr + 3.0 * (bb + hbp) - 2.0 * k) / ip


def expected_fip_core(space: PitcherRunSpace, tools: Mapping[str, Optional[float]]) -> float:
    """The spine's FIP core from ratings: its predicted K / BB / HR rates per batter (HBP the league constant) per IP.
    Read through the spine's response (``respond_tools``: control and movement bent above 60), as the spine itself does."""
    tools = respond_tools(tools)
    k = predict_rate(space.rates["K"], tools)
    bb = predict_rate(space.rates["BB"], tools)
    hr = predict_rate(space.rates["HR"], tools)
    return (13.0 * hr + 3.0 * (bb + space.hbp_rate) - 2.0 * k) * space.bf_per_ip


def ols(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    """Intercept and slope of ``y`` on ``x`` (slope 0 when ``x`` does not vary)."""
    n = len(xs)
    if n == 0:
        return 0.0, 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return my, 0.0
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def residuals(perf: Sequence[float], xperf: Sequence[float]) -> tuple[list[float], tuple[float, float]]:
    """``perf`` minus its fit on ``xperf`` (the population's), and the fit ``(a, b)``."""
    a, b = ols(xperf, perf)
    return [p - (a + b * x) for p, x in zip(perf, xperf)], (a, b)


def wls(x: Sequence[Sequence[float]], y: Sequence[float]) -> tuple[list[float], list[float]]:
    """Least squares with an intercept: coefficients and standard errors (intercept first). Pure Python, small k."""
    rows = [[1.0, *r] for r in x]
    k = len(rows[0])
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(k)] for i in range(k)]
    xty = [sum(r[i] * v for r, v in zip(rows, y)) for i in range(k)]
    inv = _inverse(xtx)
    beta = [sum(inv[i][j] * xty[j] for j in range(k)) for i in range(k)]
    res = [v - sum(b * c for b, c in zip(beta, r)) for r, v in zip(rows, y)]
    dof = max(1, len(rows) - k)
    s2 = sum(e * e for e in res) / dof
    return beta, [math.sqrt(max(0.0, s2 * inv[i][i])) for i in range(k)]


def _inverse(a: list[list[float]]) -> list[list[float]]:
    n = len(a)
    m = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        piv = m[c][c] or 1e-12
        m[c] = [v / piv for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [v - f * w for v, w in zip(m[r], m[c])]
    return [row[n:] for row in m]


@dataclass(frozen=True)
class PerfBeta:
    """The league's modifier coefficients per run of FIP: own seasons blended with the prior by ``w``."""

    growth: float
    revision: float
    w: float
    seasons: int
    source: str          # "prior" | "blend"


def blend_beta(seasons: Sequence[Mapping[str, float]], s0: float,
               prior: Mapping[str, float] = PERF_BETA_PRIOR) -> PerfBeta:
    """The league's beta: the inverse-variance pool of its own seasons (each with ``n >= PERF_MIN_SEASON_N``) mixed with
    the prior by ``w = s / (s + s0)``, ``s`` the number of such seasons (the development rates' shrinkage)."""
    use = [s for s in seasons if int(s.get("n", 0)) >= PERF_MIN_SEASON_N]
    if not use:
        return PerfBeta(prior["growth"], prior["revision"], 0.0, 0, "prior")
    out: dict[str, float] = {}
    s = len(use)
    w = s / (s + s0)
    for c in COORDS:
        ws = [1.0 / max(1e-6, float(x[f"se_{c}"])) ** 2 for x in use]
        own = sum(wt * float(x[f"beta_{c}"]) for wt, x in zip(ws, use)) / sum(ws)
        out[c] = w * own + (1.0 - w) * prior[c]
    return PerfBeta(out["growth"], out["revision"], w, s, "blend")


def clamp_resid(resid: float) -> float:
    return min(PERF_CLAMP, max(-PERF_CLAMP, resid))


def perf_shift(resid: float, ip: float, stat_confidence: float, beta: PerfBeta) -> tuple[float, float]:
    """``(growth shift, revision shift)`` per year of a pitcher with residual ``resid`` over ``ip`` innings."""
    scale = clamp_resid(resid) * ip / (ip + PERF_IP0) * (1.0 - min(1.0, max(0.0, stat_confidence)))

    def b(v: float) -> float:
        return min(PERF_SHIFT_MAX, max(-PERF_SHIFT_MAX, v))
    return b(beta.growth * scale), b(beta.revision * scale)
