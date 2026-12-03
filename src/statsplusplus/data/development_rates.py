"""Measure prospect development rates from a league's own ratings history (report only).

Per league and player type (hitter, pitcher), per age 17-26: how much of the gap between
current and potential closes in a year, how much potential is cut or raised, and how the
two pair up. Nothing in the evaluation reads the result yet (Phase 1 of
``.kiro/specs/evaluation-model-finalization``); ``outcome_validation.run`` writes it to
``config/development_rates.json`` each refresh.

Method (design section 4.1):
  * Whole annual cycles (R-E4): from a snapshot to the first snapshot on or after the same
    game date one year later. Re-grades fall inside cycles and are kept.
  * Every change is relative to the MLB-regular frame: the median change of established
    regulars over the same pair is subtracted, for current and potential separately, so a
    league-wide re-scale that moves everyone is not counted as development.
  * Released players stay in as stalled at their last snapshot (R-C1).
  * Scouting-noise mean correction by gap band from adjacent pairs with ~zero development (R-I1).
  * Top 1% of gainers per age trimmed from means; by-player bootstrap ranges (R-I5).

All inputs arrive as arguments (rating scale, tool-wOBA fit); this module reads no config.
"""

from __future__ import annotations

import logging
import sqlite3
import statistics as st
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.evaluation.constants import REGRADE_MEDIAN_SHIFT
from statsplusplus.evaluation.development import (
    bootstrap_ranges, closure_table, effective_closure, estimate_noise, noise_adjusted_growth, rates_by_age,
    reversal_table, with_ranges,
)
from statsplusplus.models.development import (
    CycleInfo, DevelopmentRates, DevObs, MeasureSpec, NoiseModel, TypeRates,
)

logger = logging.getLogger(__name__)

RATES_VERSION = 1

MAX_CYCLE_YEARS = 1.25           # a cycle longer than this is not a whole annual cycle
NOISE_MIN_DAYS, NOISE_MAX_DAYS = 14, 90
NEAR_ZERO_RATE = 0.035           # |pooled growth or revision per year| of a near-zero-development pair
NOISE_MIN_BAND_N = 100
REGULAR_MIN_COUNT = 40           # a season defines the frame only if this many players qualify
HITTER_REGULAR_PA = 400
PITCHER_REGULAR_IP = 60.0
HITTER_PA_ESTABLISHED = 250      # hitters with this many MLB PA before the cycle are not prospects
REVERSAL_MAX_AGE = 23
REVERSAL_MIN_WINDOW_YEARS = 0.3
DEFAULT_BOOT = 100
CYCLE_CLOSURE_AGES = (17, 19, 21, 23)

_PITCHER_ROLES = (11, 12, 13)

# (current, potential, current in 20-80 points, potential in 20-80 points); for hitters the
# first two are batting-tool wOBA, for pitchers they equal the point values.
_Rating = tuple[float, float, float, float]
_Snaps = dict[str, dict[int, _Rating]]


@dataclass(frozen=True)
class _Kind:
    name: str
    unit: str
    min_gap: float
    noise_edges: tuple[float, ...]


HITTER = _Kind("hitter", "bat_woba", 0.010, (0.025, 0.050))
PITCHER = _Kind("pitcher", "pitch_points", 3.0, (6.0, 10.0))


def _years_between(dob: str, d: str) -> int:
    a, b = date.fromisoformat(dob[:10]), date.fromisoformat(d)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def _plus_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:      # Feb 29
        return d + timedelta(days=365)


def annual_cycles(dates: Sequence[str]) -> list[tuple[str, str]]:
    """Whole annual cycles (R-E4): each snapshot to the first snapshot on or after the same
    date one year later, kept only if that is within ``MAX_CYCLE_YEARS``."""
    ordered = sorted(dates)
    out: list[tuple[str, str]] = []
    for d0 in ordered:
        start = date.fromisoformat(d0)
        target = _plus_year(start).isoformat()
        d1 = next((d for d in ordered if d >= target), None)
        if d1 is not None and (date.fromisoformat(d1) - start).days / 365.25 <= MAX_CYCLE_YEARS:
            out.append((d0, d1))
    return out


def _years(d0: str, d1: str) -> float:
    return (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25


class _History:
    """Ratings snapshots of one player type with the lookups the measurement needs."""

    def __init__(self, conn: sqlite3.Connection, kind: _Kind, scale: str,
                 woba_fit: Optional[Sequence[float]]) -> None:
        self.conn, self.kind = conn, kind
        roles = ",".join(str(r) for r in _PITCHER_ROLES)
        cmp = "IN" if kind is PITCHER else "NOT IN"
        self.dob: dict[int, str] = {
            int(r[0]): str(r[1]) for r in conn.execute(
                f"SELECT player_id, date_of_birth FROM players WHERE role {cmp} ({roles}) AND date_of_birth IS NOT NULL")}
        self.snaps: _Snaps = self._load(scale, woba_fit)
        self.dates = sorted(self.snaps)
        self._regular: dict[int, frozenset[int]] = {}
        self._pa: dict[int, dict[int, float]] = {}
        self._frame: dict[tuple[str, str, Optional[int]], tuple[float, float, int]] = {}

    def _load(self, scale: str, fit: Optional[Sequence[float]]) -> _Snaps:
        snaps: _Snaps = {}
        if self.kind is HITTER:
            cols = "h.cntct, h.gap, h.pow, h.eye, h.pot_cntct, h.pot_gap, h.pot_pow, h.pot_eye"
            role = "NOT IN"
            n = 4
        else:
            cols = "h.stf, h.mov, h.ctrl, h.pot_stf, h.pot_mov, h.pot_ctrl"
            role = "IN"
            n = 3
        roles = ",".join(str(r) for r in _PITCHER_ROLES)
        for row in self.conn.execute(
                f"""SELECT h.snapshot_date, h.player_id, {cols} FROM ratings_history h
                    JOIN players p USING(player_id) WHERE p.role {role} ({roles})
                    AND p.date_of_birth IS NOT NULL"""):
            vals = [norm_continuous(x, scale) for x in row[2:]]
            if any(v is None for v in vals):
                continue
            f = [float(v) for v in vals if v is not None]
            cur, pot = f[:n], f[n:]
            if self.kind is HITTER:
                if fit is None:
                    continue
                c = float(fit[0] + sum(a * b for a, b in zip(fit[1:], cur)))
                p = float(fit[0] + sum(a * b for a, b in zip(fit[1:], pot)))
            else:
                c, p = sum(cur) / n, sum(pot) / n
            snaps.setdefault(str(row[0]), {})[int(row[1])] = (c, p, sum(cur) / n, sum(pot) / n)
        return snaps

    # -- re-grades -------------------------------------------------------
    def regrade_pairs(self) -> list[tuple[str, str]]:
        out = []
        for d0, d1 in zip(self.dates, self.dates[1:]):
            a, b = self.snaps[d0], self.snaps[d1]
            dc = [b[p][2] - a[p][2] for p in b if p in a]
            dp = [b[p][3] - a[p][3] for p in b if p in a]
            if dc and max(abs(st.median(dc)), abs(st.median(dp))) >= REGRADE_MEDIAN_SHIFT:
                out.append((d0, d1))
        return out

    # -- frame -----------------------------------------------------------
    def _regulars(self, year: int) -> frozenset[int]:
        """Established regulars of the latest season up to ``year`` with enough qualifiers."""
        if year in self._regular:
            return self._regular[year]
        if self.kind is HITTER:
            sql = """SELECT year, player_id FROM (SELECT player_id, year, SUM(pa) q FROM mlb_batting_stats
                     WHERE split_id=1 GROUP BY player_id, year) WHERE q >= ? AND year <= ?"""
            thr = HITTER_REGULAR_PA
        else:
            sql = """SELECT year, player_id FROM (SELECT player_id, year, SUM(ip) q FROM mlb_pitching_stats
                     WHERE split_id=1 GROUP BY player_id, year) WHERE q >= ? AND year <= ?"""
            thr = int(PITCHER_REGULAR_IP)
        by_year: dict[int, set[int]] = {}
        for y, pid in self.conn.execute(sql, (thr, year)):
            by_year.setdefault(int(y), set()).add(int(pid))
        ok = [y for y, s in by_year.items() if len(s) >= REGULAR_MIN_COUNT]
        self._regular[year] = frozenset(by_year[max(ok)]) if ok else frozenset()
        return self._regular[year]

    def frame(self, d0: str, dx: str, max_age: Optional[int] = None) -> tuple[float, float, int]:
        """Median change in current and potential of the regulars between two snapshots
        (regulars aged at most ``max_age`` at ``d0`` when given)."""
        key = (d0, dx, max_age)
        if key not in self._frame:
            if d0 == dx:
                self._frame[key] = (0.0, 0.0, 0)
            else:
                a, b = self.snaps[d0], self.snaps[dx]
                regs = [p for p in self._regulars(int(d0[:4])) if p in a and p in b
                        and (max_age is None or _years_between(self.dob[p], d0) <= max_age)]
                if regs:
                    self._frame[key] = (st.median(b[p][0] - a[p][0] for p in regs),
                                        st.median(b[p][1] - a[p][1] for p in regs), len(regs))
                else:
                    self._frame[key] = (0.0, 0.0, 0)
        return self._frame[key]

    # -- observations ----------------------------------------------------
    def _pa_before(self, year: int) -> dict[int, float]:
        if year not in self._pa:
            self._pa[year] = {int(r[0]): float(r[1]) for r in self.conn.execute(
                "SELECT player_id, SUM(pa) FROM mlb_batting_stats WHERE split_id=1 AND year<? GROUP BY player_id",
                (year,))}
        return self._pa[year]

    def observations(self, d0: str, d1: str, spec: MeasureSpec, noise: NoiseModel, cycle: int) -> list[DevObs]:
        """Players in the start snapshot with a gap, followed to ``d1`` (or stalled at their last snapshot)."""
        s0, s1 = self.snaps[d0], self.snaps[d1]
        between = [d for d in self.dates if d0 < d < d1]
        pa = self._pa_before(int(d0[:4])) if self.kind is HITTER else {}
        years = _years(d0, d1)
        out: list[DevObs] = []
        for pid, (c0, p0, _, _) in s0.items():
            age = _years_between(self.dob[pid], d0)
            gap = p0 - c0
            if not spec.min_age <= age <= spec.max_age or gap < self.kind.min_gap:
                continue
            if pa.get(pid, 0.0) >= HITTER_PA_ESTABLISHED:
                continue
            released = pid not in s1
            if released and not spec.keep_released:
                continue
            dx: Optional[str] = d1
            if released:       # last snapshot inside the cycle that still has him
                dx = next((d for d in reversed(between) if pid in self.snaps[d]), None)
            if dx is None:
                dc = dp = 0.0
            else:
                c1, p1, _, _ = self.snaps[dx][pid]
                dc, dp = c1 - c0, p1 - p0
                if spec.frame:
                    fc, fp, _ = self.frame(d0, dx, spec.frame_max_age)
                    dc, dp = dc - fc, dp - fp
            if spec.noise:
                dc = noise_adjusted_growth(dc, gap, noise)
            out.append(DevObs(pid, age, gap, dc, dp, years, cycle, released))
        return out

    # -- noise -----------------------------------------------------------
    def noise_model(self, spec: MeasureSpec, regrades: Sequence[tuple[str, str]]) -> NoiseModel:
        """Scouting noise from adjacent pairs with ~zero development (no re-grade, short, flat rates)."""
        raw = MeasureSpec(frame=True, keep_released=False, noise=False, trim_top=0.0,
                          min_age=spec.min_age, max_age=spec.max_age, annualize_quantiles=False)
        rows: list[tuple[float, float, float]] = []
        used: list[str] = []
        for d0, d1 in zip(self.dates, self.dates[1:]):
            days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            if (d0, d1) in regrades or not NOISE_MIN_DAYS <= days <= NOISE_MAX_DAYS:
                continue
            obs = self.observations(d0, d1, raw, NoiseModel.none(), 0)
            gap = sum(x.gap for x in obs)
            if len(obs) < NOISE_MIN_BAND_N or gap <= 0:
                continue
            h = days / 365.25
            if abs(sum(x.grow for x in obs) / gap / h) > NEAR_ZERO_RATE or \
                    abs(sum(x.cut for x in obs) / gap / h) > NEAR_ZERO_RATE:
                continue
            rows.extend((x.gap, x.grow, x.cut) for x in obs)
            used.append(f"{d0} -> {d1}")
        return estimate_noise(rows, self.kind.noise_edges, used, NOISE_MIN_BAND_N)

    # -- reversal --------------------------------------------------------
    def reversal_rows(self, cycles: Sequence[tuple[str, str]], spec: MeasureSpec) -> list[tuple[float, float, float, float, float]]:
        rows: list[tuple[float, float, float, float, float]] = []
        for d0, d1 in cycles:
            total = _years(d0, d1)
            mid = [d for d in self.dates if d0 < d < d1
                   and _years(d0, d) >= REVERSAL_MIN_WINDOW_YEARS and _years(d, d1) >= REVERSAL_MIN_WINDOW_YEARS]
            if not mid:
                continue
            dm = min(mid, key=lambda d: abs(_years(d0, d) - total / 2))
            s0, sm, s1 = self.snaps[d0], self.snaps[dm], self.snaps[d1]
            f1, f2 = self.frame(d0, dm, spec.frame_max_age), self.frame(dm, d1, spec.frame_max_age)
            pa = self._pa_before(int(d0[:4])) if self.kind is HITTER else {}
            h2 = _years(dm, d1)
            for pid, (c0, p0, _, _) in s0.items():
                if pid not in sm or pid not in s1:
                    continue
                age = _years_between(self.dob[pid], d0)
                gap = p0 - c0
                if not spec.min_age <= age <= REVERSAL_MAX_AGE or gap < self.kind.min_gap \
                        or pa.get(pid, 0.0) >= HITTER_PA_ESTABLISHED:
                    continue
                cm, pm = sm[pid][0], sm[pid][1]
                c1, p1 = s1[pid][0], s1[pid][1]
                rows.append((gap, (pm - p0) - f1[1], (p1 - pm) - f2[1], (c1 - cm) - f2[0], h2))
        return rows


def _union_years(cycles: Sequence[tuple[str, str]]) -> float:
    """Total span covered by the cycles, overlaps counted once."""
    spans = sorted((date.fromisoformat(a), date.fromisoformat(b)) for a, b in cycles)
    total = 0
    end: Optional[date] = None
    for a, b in spans:
        if end is None or a > end:
            total += (b - a).days
            end = b
        elif b > end:
            total += (b - end).days
            end = b
    return total / 365.25


def measure_type(conn: sqlite3.Connection, kind: _Kind, *, scale: str,
                 woba_fit: Optional[Sequence[float]] = None,
                 spec: Optional[MeasureSpec] = None,
                 cycles: Optional[Sequence[tuple[str, str]]] = None,
                 n_boot: int = DEFAULT_BOOT, seed: int = 20260101) -> Optional[TypeRates]:
    """Development rates of one player type. ``cycles`` defaults to every whole annual cycle."""
    spec = spec or MeasureSpec()
    hist = _History(conn, kind, scale, woba_fit)
    if len(hist.dates) < 2:
        return None
    regrades = hist.regrade_pairs()
    cyc = list(cycles) if cycles is not None else annual_cycles(hist.dates)
    if not cyc:
        return None
    noise = hist.noise_model(spec, regrades) if spec.noise else NoiseModel.none()
    obs: list[DevObs] = []
    infos: list[CycleInfo] = []
    for i, (d0, d1) in enumerate(cyc):
        o = hist.observations(d0, d1, spec, noise, i)
        fc, fp, nreg = hist.frame(d0, d1, spec.frame_max_age) if spec.frame else (0.0, 0.0, 0)
        cr = rates_by_age(o, spec, noise)
        gr, rv = {a: r.growth for a, r in cr.items()}, {a: r.revision for a, r in cr.items()}
        per_cycle = {a: effective_closure(gr, rv, a, spec.closure_last_age, True) for a in CYCLE_CLOSURE_AGES if a in cr}
        infos.append(CycleInfo(d0, d1, _years(d0, d1), any(d0 <= a and b <= d1 for a, b in regrades), per_cycle,
                               fc, fp, nreg, len(o), sum(x.released for x in o)))
        obs.extend(o)
    ages = rates_by_age(obs, spec, noise)
    closure = closure_table(ages, spec.closure_last_age)
    if n_boot > 0 and ages:
        ages, closure = with_ranges(ages, closure, bootstrap_ranges(obs, spec, n_boot, seed))
    rev, rev_base = reversal_table(hist.reversal_rows(cyc, spec))
    notes: list[str] = []
    if spec.noise and not noise.pairs:
        notes.append("no near-zero-development snapshot pair found; scouting-noise correction not applied")
    return TypeRates(kind.unit, kind.min_gap, _union_years(cyc), tuple(infos), tuple(regrades), noise,
                     ages, tuple(closure), tuple(rev), rev_base, n_boot, tuple(notes))


def measure_league(conn: sqlite3.Connection, *, scale: str, woba_fit: Optional[Sequence[float]],
                   game_date: Optional[str] = None, n_boot: int = DEFAULT_BOOT) -> DevelopmentRates:
    """Hitter and pitcher development rates of one league (hitters need the run-space tool-wOBA fit)."""
    hit = measure_type(conn, HITTER, scale=scale, woba_fit=woba_fit, n_boot=n_boot) if woba_fit else None
    pit = measure_type(conn, PITCHER, scale=scale, n_boot=n_boot)
    return DevelopmentRates(RATES_VERSION, game_date, hit, pit)


def to_json(rates: DevelopmentRates) -> dict[str, Any]:
    """JSON-ready dict (dataclass tree; int age keys become strings on dump)."""
    return asdict(rates)
