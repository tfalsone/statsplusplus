"""Synthetic MLB pitcher-seasons with known rate slopes, and the run spine fitted on them (shared by the spine tests and
the synthetic leagues that need a calibrated ``pitcher_run_space``)."""
from __future__ import annotations

import random
from typing import Optional

from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.models.pitcher_runs import PitcherSeason

K_STUFF, K_CTRL = 0.0045, 0.0009
BB_CTRL = -0.0027
HR_MOV = -0.0009
BABIP_PB = -0.0018


def season(rng: random.Random, pid: int, year: int, *, pbabip: bool = True, hr_ctrl: float = 0.0, k_ctrl: float = K_CTRL,
           sp: Optional[bool] = None) -> PitcherSeason:
    is_sp = rng.random() < 0.4 if sp is None else sp
    stuff, mov, ctrl = (min(75.0, max(25.0, rng.gauss(50, 8))) for _ in range(3))
    pb = min(75.0, max(25.0, rng.gauss(50, 8)))
    stamina = min(75.0, max(25.0, rng.gauss(55 if is_sp else 40, 6)))
    ip = (150 + 0.9 * (stamina - 55) + rng.gauss(0, 8)) if is_sp else (60 + 0.6 * (stamina - 40) + rng.gauss(0, 5))
    bf = ip * 4.3
    k = (-0.05 + K_STUFF * stuff + k_ctrl * ctrl) * bf
    bb = (0.22 + BB_CTRL * ctrl) * bf
    hr = (0.07 + HR_MOV * mov + hr_ctrl * ctrl + rng.gauss(0, 0.004)) * bf
    hbp = 0.01 * bf
    ab = bf - bb - hbp
    babip = 0.39 + (BABIP_PB * pb if pbabip else 0.0) - 0.0 + rng.gauss(0, 0.01)
    bip = ab - k - hr
    hits = hr + babip * bip
    fip9 = (13 * hr + 3 * (bb + hbp) - 2 * k) / ip
    war = ip / 9 * (0.10 - 0.12 * (fip9 - 0.7) + (0.05 if is_sp else 0.0)) + rng.gauss(0, 0.2)
    return PitcherSeason(pid, year, is_sp, stuff, mov, ctrl, pb if pbabip else None, stamina, bf, ip, k, bb, hbp, hr,
                         hits, ab, 0.0, fip9 * ip / 9 + (babip - 0.30) * bip * 0.5, 30.0 if is_sp else 2.0, 30.0 if is_sp else 40.0, war)


def league(n: int = 250, years: tuple[int, ...] = (2033, 2034), **kw: object) -> list[PitcherSeason]:
    rng = random.Random(7)
    return [season(rng, i, y, **kw) for y in years for i in range(n)]  # type: ignore[arg-type]


def synthetic_space(movement_tool: str = "hra", has_pbabip: bool = True) -> pr.PitcherRunSpace:
    """The spine fitted on ``league()`` (movement tool and PBABIP as given)."""
    s = pr.fit_pitcher_run_space(league(pbabip=has_pbabip), movement_tool=movement_tool, has_pbabip=has_pbabip)
    assert s is not None
    return s
