"""Measure prospect development rates from a league's own ratings history (report only).

Per league and player type (hitter, pitcher), per age 17-26: how much of the gap between
current and potential closes in a year, how much potential is cut or raised, and how the
two pair up. Nothing in the evaluation reads the result yet (Phase 1 of
``.kiro/specs/evaluation-model-finalization``); ``outcome_validation.run`` writes it to
``config/development_rates.json`` each refresh.

Method (design section 4.1, revised D3):
  * Annual cycles (revised R-E4): between two snapshots in the league's quiet period (after the
    regular season's last game, before the next season's first game, which is when the spring
    rating update lands), one season apart, so each cycle holds one spring update and one
    summer. A league with no observed quiet period falls back to "first snapshot on or after
    the same date a year later" and the result says so.
  * Cycles that cannot be measured are excluded, not repaired. A cycle that contains an engine
    switch mixes a rescale (which differs by age and level) with development. A snapshot pair of
    at most ``SWITCH_MAX_DAYS`` days whose league-wide median change in any rating group (hitting
    tools; pitcher stuff, movement, control; current or potential) reaches
    ``SWITCH_MIN_RAW_POINTS`` raw rating points on the league's own scale, in either player type,
    is a switch (recorded either way). A cycle with a snapshot gap over ``UNOBSERVABLE_GAP_DAYS``
    could hide a switch, so it is excluded too. A league left with no usable cycle has no learned
    rates and runs on the common prior (R-E3). No MLB-regular frame is applied by default; the
    median change of peak-age regulars is a stored diagnostic.
  * Released players stay in as stalled at their last snapshot (R-C1).
  * Scouting-noise mean correction by gap band from adjacent pairs with ~zero development (R-I1).
  * Top 1% of gainers per age trimmed from means; by-player bootstrap ranges (R-I5).

All inputs arrive as arguments (rating scale, tool-wOBA fit); this module reads no config.
"""

from __future__ import annotations

import logging
import math
import sqlite3
import statistics as st
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from typing import Any, Collection, Mapping, NamedTuple, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous, raw_point_grade
from statsplusplus.evaluation.constants import (
    DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, DEVELOPMENT_PRIOR, PITCHER_JOINT_BANDS,
    PITCHER_JOINT_N, PITCHER_MOVEMENT_TOOLS, PITCHER_TOOLS, SWITCH_MAX_DAYS, SWITCH_MIN_RAW_POINTS,
    UNOBSERVABLE_GAP_DAYS, HITTER_ROW_TOOL,
)
from statsplusplus.evaluation.development_tools import MARGINAL_N, band_label, correlations, joint_sample, weighted_marginal
from statsplusplus.evaluation.development import (
    bootstrap_ranges, closure_table, effective_closure, estimate_noise, noise_adjusted_growth,
    league_rates, rates_by_age, reversal_table, season_age_rates, settings_warnings, with_ranges,
)
from statsplusplus.models.development import (
    CycleInfo, DevelopmentRates, DevObs, ExcludedCycle, JointBand, JointSeason, MeasureSpec, NoiseModel, PerfSeason, Regime,
    SeasonRates, SwitchInfo, ToolMarginal, ToolRates, TypeRates,
)

logger = logging.getLogger(__name__)

RATES_VERSION = 9                # 6: pitcher rates by tool and joint player-year samples; 7: per-tool empirical marginals; 8: per-age marginals;
                                 # 9: pitcher performance-modifier fits. The hitters' bat-tool split (hitter_tools, §6z7; display only)
                                 # is added to a current file by outcome_validation._ensure_hitter_tools, so no version bump
                                 # (a bump re-measures the file and rebuilds the caches the grading reads)

MAX_CYCLE_YEARS = 1.25           # fallback rule: a cycle longer than this is not a whole annual cycle
QUIET_TOLERANCE_DAYS = 60        # quiet-period rule: end snapshot at most this far from one year after the start
QUIET_MIN_SEASON_SHARE = 0.9     # a season is complete if it has this share of the median season's games
NOISE_MIN_DAYS, NOISE_MAX_DAYS = 14, 90
NEAR_ZERO_RATE = 0.035           # |pooled growth or revision per year| of a near-zero-development pair
NOISE_MIN_BAND_N = 100
REGULAR_MIN_COUNT = 40           # a season defines the regulars only if this many players qualify
HITTER_REGULAR_PA = 400
PITCHER_REGULAR_IP = 60.0
HITTER_PA_ESTABLISHED = 250      # hitters with this many MLB PA before the cycle are not prospects
PEAK_AGES = (27, 28)             # diagnostic frame: regulars at their peak, where aging is ~0
REVERSAL_MAX_AGE = 23
REVERSAL_MIN_WINDOW_YEARS = 0.3
DEFAULT_BOOT = 100
CYCLE_CLOSURE_AGES = tuple(range(17, 27))

_PITCHER_ROLES = (11, 12, 13)


class _R(NamedTuple):
    """One snapshot of one player. ``c`` / ``p`` are the type's unit (batting-tool wOBA for
    hitters, mean 20-80 points for pitchers); ``gc`` / ``gp`` are the rating-group means in
    20-80 points (hitting tools: one group; pitchers: stuff, movement, control)."""

    c: float
    p: float
    gc: tuple[float, ...]
    gp: tuple[float, ...]


_Snaps = dict[str, dict[int, _R]]


@dataclass(frozen=True)
class _Kind:
    name: str
    unit: str
    min_gap: float
    noise_edges: tuple[float, ...]
    groups: tuple[str, ...]


HITTER = _Kind("hitter", "bat_woba", 0.010, (0.025, 0.050), ("hitting",))
PITCHER = _Kind("pitcher", "pitch_points", 3.0, (6.0, 10.0), ("stuff", "movement", "control"))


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


def quiet_cycles(conn: sqlite3.Connection, dates: Sequence[str]) -> list[tuple[str, str]]:
    """Cycles between quiet-period snapshots one season apart (revised R-E4).

    A season's quiet period runs from its last regular-season game to the next season's first
    game (the spring rating update lands in that gap), so a cycle from one quiet period to the
    next holds exactly one spring update and one summer. Only complete seasons count (an
    in-progress season has too few games). Each start snapshot pairs with the next quiet period's
    snapshot nearest one year later, within ``QUIET_TOLERANCE_DAYS``. Returns [] when the
    ``games`` table is missing or no two consecutive quiet periods hold a snapshot.
    """
    try:
        rows = conn.execute("""SELECT CAST(substr(date, 1, 4) AS INTEGER), MIN(date), MAX(date), COUNT(*)
                               FROM games WHERE game_type = 0 AND played = 1 GROUP BY 1""").fetchall()
    except sqlite3.Error:
        return []
    seasons = {int(y): (str(first), str(last), int(n)) for y, first, last, n in rows if y}
    if not seasons:
        return []
    full = st.median(n for _, _, n in seasons.values()) * QUIET_MIN_SEASON_SHARE
    quiet: dict[int, list[str]] = {}
    for y, (_, last, n) in seasons.items():
        if n < full:
            continue
        end = seasons[y + 1][0] if y + 1 in seasons else "9999-12-31"
        snaps = [d for d in dates if last < d < end]
        if snaps:
            quiet[y] = snaps
    out: set[tuple[str, str]] = set()
    for y, starts in quiet.items():
        for d0 in starts:
            target = _plus_year(date.fromisoformat(d0))
            for d1 in [min(quiet.get(y + 1, []), key=lambda e: abs((date.fromisoformat(e) - target).days), default="")]:
                if d1 and abs((date.fromisoformat(d1) - target).days) <= QUIET_TOLERANCE_DAYS:
                    out.add((d0, d1))
    return sorted(out)


def _years(d0: str, d1: str) -> float:
    return (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25


class _History:
    """Ratings snapshots of one player type with the lookups the measurement needs."""

    def __init__(self, conn: sqlite3.Connection, kind: _Kind, scale: str,
                 woba_fit: Optional[Sequence[float]],
                 switch_pairs: Optional[Collection[tuple[str, str]]] = None) -> None:
        self.conn, self.kind, self.scale = conn, kind, scale
        roles = ",".join(str(r) for r in _PITCHER_ROLES)
        cmp = "IN" if kind is PITCHER else "NOT IN"
        self.dob: dict[int, str] = {
            int(r[0]): str(r[1]) for r in conn.execute(
                f"SELECT player_id, date_of_birth FROM players WHERE role {cmp} ({roles}) AND date_of_birth IS NOT NULL")}
        self.snaps: _Snaps = self._load(scale, woba_fit)
        self.dates = sorted(self.snaps)
        self._regular: dict[int, frozenset[int]] = {}
        self._pa: dict[int, dict[int, float]] = {}
        self._frame: dict[tuple[str, str, Optional[int], Optional[int]], tuple[float, float, int]] = {}
        self.switches: list[SwitchInfo] = self._detect_switches(switch_pairs)
        self.switch_pairs = {(s.start, s.end) for s in self.switches}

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
            gc: tuple[float, ...]
            gp: tuple[float, ...]
            if self.kind is HITTER:
                if fit is None:
                    continue
                c = float(fit[0] + sum(a * b for a, b in zip(fit[1:], cur)))
                p = float(fit[0] + sum(a * b for a, b in zip(fit[1:], pot)))
                gc, gp = (sum(cur) / n,), (sum(pot) / n,)
            else:
                c, p = sum(cur) / n, sum(pot) / n
                gc, gp = tuple(cur), tuple(pot)
            snaps.setdefault(str(row[0]), {})[int(row[1])] = _R(c, p, gc, gp)
        return snaps

    # -- engine switches -------------------------------------------------
    def _detect_switches(self, forced: Optional[Collection[tuple[str, str]]] = None) -> list[SwitchInfo]:
        """Adjacent pairs where any rating group's league-wide median change, current or potential,
        reaches ``SWITCH_MIN_RAW_POINTS`` raw rating points of the league's scale. ``forced`` replaces
        detection with a given set of pairs (a league-wide switch seen in the other player type)."""
        threshold = SWITCH_MIN_RAW_POINTS * raw_point_grade(self.scale)
        out: list[SwitchInfo] = []
        for d0, d1 in zip(self.dates, self.dates[1:]):
            a, b = self.snaps[d0], self.snaps[d1]
            both = [p for p in b if p in a]
            if not both:
                continue
            shifts: dict[str, float] = {}
            for i, g in enumerate(self.kind.groups):
                shifts[f"{g}_current"] = st.median(b[p].gc[i] - a[p].gc[i] for p in both)
                shifts[f"{g}_potential"] = st.median(b[p].gp[i] - a[p].gp[i] for p in both)
            days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            flagged = (d0, d1) in forced if forced is not None \
                else days <= SWITCH_MAX_DAYS and max(abs(v) for v in shifts.values()) >= threshold - 1e-9
            if flagged:
                out.append(SwitchInfo(d0, d1, days, shifts,
                                      st.median(b[p].c - a[p].c for p in both),
                                      st.median(b[p].p - a[p].p for p in both)))
        return out

    def contains_switch(self, d0: str, d1: str) -> bool:
        """An engine-switch pair lies inside the cycle."""
        return any(d0 <= a and b <= d1 for a, b in self.switch_pairs)

    def max_gap_days(self, d0: str, d1: str) -> tuple[int, str, str]:
        """Longest gap between adjacent snapshots inside the cycle, with its two dates."""
        inside = [d for d in self.dates if d0 <= d <= d1]
        return max(((date.fromisoformat(b) - date.fromisoformat(a)).days, a, b) for a, b in zip(inside, inside[1:]))

    def exclusion_reason(self, d0: str, d1: str) -> Optional[str]:
        """Why the cycle cannot be measured, or None. A cycle that contains an engine switch mixes a
        rescale (which differs by age and level) with development; a snapshot gap longer than
        ``UNOBSERVABLE_GAP_DAYS`` could hide a switch we cannot detect."""
        sw = [(a, b) for a, b in sorted(self.switch_pairs) if d0 <= a and b <= d1]
        if sw:
            return "contains engine switch " + ", ".join(f"{a} -> {b}" for a, b in sw)
        days, a, b = self.max_gap_days(d0, d1)
        if days > UNOBSERVABLE_GAP_DAYS:
            return f"snapshot gap of {days} days ({a} -> {b}): a switch cannot be detected inside it"
        return None

    # -- regular frame (diagnostic) -------------------------------------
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

    def frame(self, d0: str, dx: str, min_age: Optional[int] = None,
              max_age: Optional[int] = None) -> tuple[float, float, int]:
        """Median change in current and potential of the regulars aged ``min_age``-``max_age``
        at ``d0`` between two snapshots."""
        key = (d0, dx, min_age, max_age)
        if key not in self._frame:
            changes: list[tuple[float, float]] = []
            if d0 != dx:
                for p in self._regulars(int(d0[:4])):
                    if p not in self.snaps[d0] or p not in self.snaps[dx]:
                        continue
                    age = _years_between(self.dob[p], d0)
                    if (min_age is not None and age < min_age) or (max_age is not None and age > max_age):
                        continue
                    changes.append((self.snaps[dx][p].c - self.snaps[d0][p].c,
                                    self.snaps[dx][p].p - self.snaps[d0][p].p))
            self._frame[key] = (st.median(c for c, _ in changes), st.median(q for _, q in changes), len(changes)) \
                if changes else (0.0, 0.0, 0)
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
        pa = self._pa_before(int(d0[:4])) if self.kind is HITTER else {}
        years = _years(d0, d1)
        between = [d for d in self.dates if d0 < d < d1]
        out: list[DevObs] = []
        for pid, r0 in s0.items():
            age = _years_between(self.dob[pid], d0)
            gap = r0.p - r0.c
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
                dc, dp = self.snaps[dx][pid].c - r0.c, self.snaps[dx][pid].p - r0.p
            if spec.frame:
                fc, fp, _ = self.frame(d0, dx or d0, spec.frame_min_age, spec.frame_max_age)
                dc, dp = dc - fc, dp - fp
            if spec.noise:
                dc = noise_adjusted_growth(dc, gap, noise)
            out.append(DevObs(pid, age, gap, dc, dp, years, cycle, released))
        return out

    # -- noise -----------------------------------------------------------
    def noise_model(self, spec: MeasureSpec) -> NoiseModel:
        """Scouting noise from adjacent pairs with ~zero development (no switch, short, flat rates)."""
        raw = MeasureSpec(keep_released=False, noise=False, trim_top=0.0,
                          min_age=spec.min_age, max_age=spec.max_age, annualize_quantiles=False)
        rows: list[tuple[float, float, float]] = []
        used: list[str] = []
        for d0, d1 in zip(self.dates, self.dates[1:]):
            days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            if (d0, d1) in self.switch_pairs or not NOISE_MIN_DAYS <= days <= NOISE_MAX_DAYS:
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
            pa = self._pa_before(int(d0[:4])) if self.kind is HITTER else {}
            h2 = _years(dm, d1)
            for pid, r0 in s0.items():
                if pid not in sm or pid not in s1:
                    continue
                age = _years_between(self.dob[pid], d0)
                gap = r0.p - r0.c
                if not spec.min_age <= age <= REVERSAL_MAX_AGE or gap < self.kind.min_gap \
                        or pa.get(pid, 0.0) >= HITTER_PA_ESTABLISHED:
                    continue
                rows.append((gap, sm[pid].p - r0.p, s1[pid].p - sm[pid].p, s1[pid].c - sm[pid].c, h2))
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


def _empty(kind: _Kind, status: str, reason: str, rule: str, excluded: Sequence[ExcludedCycle],
           switches: Sequence[SwitchInfo], notes: Sequence[str]) -> TypeRates:
    return TypeRates(kind.unit, kind.min_gap, 0.0, status, reason, rule, (), tuple(excluded), tuple(switches),
                     NoiseModel.none(), {}, (), (), 0.0, 0, tuple(notes))


def cycle_season(conn: sqlite3.Connection, d0: str, d1: str) -> int:
    """The season a cycle holds: the year with the most regular-season games played inside it.

    Overlapping cycles of the same season (vMLB has two) get the same label, so they count once as
    evidence (Phase 2). Without a ``games`` table the cycle's midpoint year is used.
    """
    try:
        row = conn.execute(
            """SELECT CAST(substr(date, 1, 4) AS INTEGER) y, COUNT(*) FROM games
               WHERE game_type = 0 AND played = 1 AND date > ? AND date <= ? GROUP BY y ORDER BY 2 DESC, 1 DESC""",
            (d0, d1)).fetchone()
    except sqlite3.Error:
        row = None
    if row and row[0]:
        return int(row[0])
    return (date.fromisoformat(d0) + (date.fromisoformat(d1) - date.fromisoformat(d0)) / 2).year


@dataclass
class Collected:
    """The measured cycles of one player type: observations before they become rates."""

    hist: Optional[_History]
    rule: str
    cycles: list[tuple[str, str]]          # usable cycles; DevObs.cycle indexes this list
    seasons: list[int]                     # season label of each usable cycle
    excluded: list[ExcludedCycle]
    noise: NoiseModel
    obs: list[DevObs]
    infos: list[CycleInfo]
    notes: list[str]
    empty: Optional[TypeRates] = None      # set when nothing is measurable (the league runs on the prior)


def collect(conn: sqlite3.Connection, kind: _Kind, *, scale: str,
            woba_fit: Optional[Sequence[float]] = None,
            spec: Optional[MeasureSpec] = None,
            cycles: Optional[Sequence[tuple[str, str]]] = None,
            switch_pairs: Optional[Collection[tuple[str, str]]] = None,
            min_start: Optional[str] = None) -> Collected:
    """Usable cycles and their observations (no rates yet).

    ``cycles`` defaults to the quiet-period cycles (anniversary rule when the league has no observed
    quiet period). Cycles that contain an engine switch, or a snapshot gap longer than
    ``UNOBSERVABLE_GAP_DAYS``, are excluded with the reason; so are cycles that start before
    ``min_start`` (the learned history restarts at an experimental-settings change). When nothing is
    left, ``empty`` holds the ``no_usable_cycle`` result.
    """
    spec = spec or MeasureSpec()
    hist = _History(conn, kind, scale, woba_fit, switch_pairs)
    if len(hist.dates) < 2:
        empty = _empty(kind, "no_history", "fewer than two ratings snapshots", "none", (), (), ())
        return Collected(None, "none", [], [], [], NoiseModel.none(), [], [], [], empty)
    notes: list[str] = []
    if cycles is not None:
        cyc, rule = list(cycles), "explicit"
    else:
        cyc, rule = quiet_cycles(conn, hist.dates), "quiet_period"
        if not cyc:
            cyc, rule = annual_cycles(hist.dates), "anniversary_fallback"
            notes.append("no observed quiet period (no two consecutive complete seasons with a snapshot "
                         "after the last game): cycles use the anniversary rule and may hold two spring updates")
    excluded: list[ExcludedCycle] = []
    if spec.exclude_unobservable:
        for c in cyc:
            why = hist.exclusion_reason(*c)
            if why:
                excluded.append(ExcludedCycle(c[0], c[1], why))
    if min_start is not None:
        done = {(e.start, e.end) for e in excluded}
        excluded += [ExcludedCycle(c[0], c[1], f"starts before the settings change on {min_start}")
                     for c in cyc if c[0] < min_start and c not in done]
    skip = {(e.start, e.end) for e in excluded}
    kept = [c for c in cyc if c not in skip]
    if not kept:
        sw = sum(e.reason.startswith("contains engine switch") for e in excluded)
        gap = sum(e.reason.startswith("snapshot gap") for e in excluded)
        late = len(excluded) - sw - gap
        reason = (f"all {len(cyc)} cycles are unusable: {sw} contain an engine switch, "
                  f"{gap} have a snapshot gap over {UNOBSERVABLE_GAP_DAYS} days"
                  + (f", {late} start before the settings change on {min_start}" if late else "")
                  if cyc else "no whole annual cycle in the ratings history")
        empty = _empty(kind, "no_usable_cycle", reason, rule, excluded, hist.switches, notes)
        return Collected(hist, rule, [], [], excluded, NoiseModel.none(), [], [], notes, empty)
    noise = hist.noise_model(spec) if spec.noise else NoiseModel.none()
    obs: list[DevObs] = []
    infos: list[CycleInfo] = []
    for i, (d0, d1) in enumerate(kept):
        o = hist.observations(d0, d1, spec, noise, i)
        pc, pp, npk = hist.frame(d0, d1, PEAK_AGES[0], PEAK_AGES[1])
        cr = rates_by_age(o, spec, noise)
        gr, rv = {a: r.growth for a, r in cr.items()}, {a: r.revision for a, r in cr.items()}
        per_cycle = {a: effective_closure(gr, rv, a, spec.closure_last_age, True) for a in CYCLE_CLOSURE_AGES if a in cr}
        infos.append(CycleInfo(d0, d1, _years(d0, d1), per_cycle, pc, pp, npk, len(o), sum(x.released for x in o)))
        obs.extend(o)
    return Collected(hist, rule, kept, [cycle_season(conn, *c) for c in kept], excluded, noise, obs, infos, notes)


def measure_type(conn: sqlite3.Connection, kind: _Kind, *, scale: str,
                 woba_fit: Optional[Sequence[float]] = None,
                 spec: Optional[MeasureSpec] = None,
                 cycles: Optional[Sequence[tuple[str, str]]] = None,
                 switch_pairs: Optional[Collection[tuple[str, str]]] = None,
                 min_start: Optional[str] = None,
                 n_boot: int = DEFAULT_BOOT, seed: int = 20260101) -> TypeRates:
    """Development rates of one player type (see ``collect`` for the cycle rules).

    When no cycle is left the result has ``status = "no_usable_cycle"`` and no rates: the league runs
    on the common prior (R-E3). ``seasons`` holds the rates of each distinct season of the usable
    cycles (overlapping cycles of one season pooled), the unit of evidence for the prior and the blend.
    """
    spec = spec or MeasureSpec()
    c = collect(conn, kind, scale=scale, woba_fit=woba_fit, spec=spec, cycles=cycles,
                switch_pairs=switch_pairs, min_start=min_start)
    if c.empty is not None or c.hist is None:
        assert c.empty is not None
        return c.empty
    notes = list(c.notes)
    ages = rates_by_age(c.obs, spec, c.noise)
    closure = closure_table(ages, spec.closure_last_age)
    if n_boot > 0 and ages:
        ages, closure = with_ranges(ages, closure, bootstrap_ranges(c.obs, spec, n_boot, seed))
    rev, rev_base = reversal_table(c.hist.reversal_rows(c.cycles, spec))
    if spec.noise and not c.noise.pairs:
        notes.append("no near-zero-development snapshot pair found; scouting-noise correction not applied")
    seasons = []
    for season in sorted(set(c.seasons)):
        idx = {i for i, s in enumerate(c.seasons) if s == season}
        so = [x for x in c.obs if x.cycle in idx]
        seasons.append(SeasonRates(season, tuple(c.cycles[i] for i in sorted(idx)), len(so),
                                   season_age_rates(so, spec, c.noise)))
    return TypeRates(kind.unit, kind.min_gap, _union_years(c.cycles), "learned", "", c.rule, tuple(c.infos),
                     tuple(c.excluded), tuple(c.hist.switches), c.noise, ages, tuple(closure), tuple(rev),
                     rev_base, n_boot, tuple(notes), tuple(seasons))


# ---------------------------------------------------------------------------
# Pitcher rates by tool (step 2 of the pitcher-evaluation spec)
# ---------------------------------------------------------------------------

TOOL_COLUMNS = {"stuff": "stf", "movement": "mov", "hra": "hra", "control": "ctrl"}
TOOL = _Kind("tool", "rating_points", 3.0, (5.0, 10.0), ("rating",))


class _ToolHistory(_History):
    """Snapshots of ONE pitcher rating (current and potential) with the lookups the measurement needs.

    The snapshot, cycle, switch and observation rules are ``_History``'s: only the loader differs. A tool the league
    does not rate (HRA in eMLB) has no snapshots and no dates.
    """

    def __init__(self, conn: sqlite3.Connection, tool: str, scale: str,
                 switch_pairs: Optional[Collection[tuple[str, str]]] = None) -> None:
        self.conn, self.kind, self.scale = conn, TOOL, scale
        roles = ",".join(str(r) for r in _PITCHER_ROLES)
        self.dob = {int(r[0]): str(r[1]) for r in conn.execute(
            f"SELECT player_id, date_of_birth FROM players WHERE role IN ({roles}) AND date_of_birth IS NOT NULL")}
        col = TOOL_COLUMNS[tool]
        self.snaps: _Snaps = {}
        try:
            rows = conn.execute(
                f"""SELECT h.snapshot_date, h.player_id, h.{col}, h.pot_{col} FROM ratings_history h
                    JOIN players p USING(player_id) WHERE p.role IN ({roles}) AND p.date_of_birth IS NOT NULL""").fetchall()
        except sqlite3.OperationalError:       # a history table without this rating's columns: the league does not rate it
            rows = []
        for d, pid, cur, pot in rows:
            c, p = norm_continuous(cur, scale), norm_continuous(pot, scale)
            if c is not None and p is not None:
                self.snaps.setdefault(str(d), {})[int(pid)] = _R(c, p, (c,), (p,))
        self.dates = sorted(self.snaps)
        self._regular, self._pa, self._frame = {}, {}, {}
        self.switches = self._detect_switches(switch_pairs) if len(self.dates) >= 2 else []
        self.switch_pairs = {(s.start, s.end) for s in self.switches}


def collect_tool(conn: sqlite3.Connection, tool: str, *, scale: str, cycles: Sequence[tuple[str, str]],
                 switch_pairs: Optional[Collection[tuple[str, str]]], spec: Optional[MeasureSpec] = None
                 ) -> tuple[list[DevObs], NoiseModel]:
    """One tool's observations over the given (usable) cycles, and its scouting-noise model. Empty when the league does
    not rate the tool."""
    spec = spec or MeasureSpec()
    hist = _ToolHistory(conn, tool, scale, switch_pairs)
    if len(hist.dates) < 2:
        return [], NoiseModel.none()
    noise = hist.noise_model(spec) if spec.noise else NoiseModel.none()
    obs: list[DevObs] = []
    for i, (d0, d1) in enumerate(cycles):
        if d0 in hist.snaps and d1 in hist.snaps:
            obs += hist.observations(d0, d1, spec, noise, i)
    return obs, noise


def joint_rows(*ratings: Sequence[DevObs]) -> list[tuple[int, int, int, tuple[float, ...]]]:
    """Player-years present in every rating: ``(pid, cycle, age, (g_1, r_1, ..., g_k, r_k))`` (pitchers: stuff, movement,
    control; hitters: the one bat unit).

    Shares are annual shares of each rating's own gap. A player-year enters only when every rating had a gap of at least the
    minimum (a rating with no gap has no share), so the sample describes players still developing in all of them.
    """
    idx = [{(x.pid, x.cycle): x for x in obs} for obs in ratings]
    out: list[tuple[int, int, int, tuple[float, ...]]] = []
    for key, s in idx[0].items():
        xs = [s] + [d.get(key) for d in idx[1:]]
        if any(x is None for x in xs):
            continue
        row: list[float] = []
        for x in xs:
            assert x is not None
            row += [x.grow / x.gap / x.years, x.cut / x.gap / x.years]
        out.append((s.pid, s.cycle, s.age, tuple(row)))
    return out


def measure_pitcher_tools(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                          switch_pairs: Optional[Collection[tuple[str, str]]],
                          spec: Optional[MeasureSpec] = None) -> tuple[dict[str, ToolRates], tuple[JointBand, ...]]:
    """Per-tool rates and joint samples of the pitchers over the usable cycles of the unit measurement.

    ``cycles`` are the cycles the unit measurement kept (quiet-period, no engine switch, no long gap), so every tool uses
    the same cycles and seasons. Returns the four tools' ``ToolRates`` (``status = "absent"`` for a rating the league does
    not carry) and the joint samples of every age band for each movement definition that has data for all three tools.
    """
    spec = spec or MeasureSpec()
    seasons_of = [cycle_season(conn, *c) for c in cycles]
    obs: dict[str, list[DevObs]] = {}
    noises: dict[str, NoiseModel] = {}
    for tool in PITCHER_TOOLS:
        obs[tool], noises[tool] = collect_tool(conn, tool, scale=scale, cycles=cycles, switch_pairs=switch_pairs, spec=spec)
    return tool_rates_from_obs(obs, noises, cycles, seasons_of, spec)


def hitter_rows(conn: sqlite3.Connection, *, scale: str, woba_fit: Optional[Sequence[float]],
                cycles: Sequence[tuple[str, str]], switch_pairs: Optional[Collection[tuple[str, str]]],
                spec: Optional[MeasureSpec] = None) -> tuple[dict[str, ToolRates], tuple[JointBand, ...]]:
    """The hitters' per-year rows on the pitchers' machinery: the bat unit's observations over the usable cycles, as one
    rating ``bat`` (per-season rates and empirical marginals per age band and age, joint samples of (g, r) per band)."""
    spec = spec or MeasureSpec()
    c = collect(conn, HITTER, scale=scale, woba_fit=woba_fit, spec=spec, cycles=cycles, switch_pairs=switch_pairs)
    seasons_of = [cycle_season(conn, *cy) for cy in c.cycles]
    return tool_rates_from_obs({HITTER_ROW_TOOL: c.obs}, {HITTER_ROW_TOOL: c.noise}, c.cycles, seasons_of, spec,
                               tools_list=(HITTER_ROW_TOOL,), joint_defs=HITTER_JOINT_DEFS)


def season_marginals(obs: Sequence[DevObs], season: int, spec: MeasureSpec) -> list[ToolMarginal]:
    """Empirical marginals of one season's observations of one tool, per age band (rates version 7) and per age (8).

    The population is the stored per-tool rates' one: per age, the top ``spec.trim_top`` of growth shares are dropped
    (``rates_by_age``'s trim); the band pools its ages. Values are annual shares, weighted by the observation's gap, so the
    marginal's mean is the band's (age's) gap-weighted rate. An age gets its own marginal only with at least
    ``DEVELOPMENT_MIN_PLAYERS`` kept observations; otherwise the reader uses the band's.
    """
    def marginal(kept: Sequence[DevObs], band: str, age: Optional[int]) -> ToolMarginal:
        g = weighted_marginal([(x.grow / x.gap / x.years, x.gap) for x in kept], MARGINAL_N)
        r = weighted_marginal([(x.cut / x.gap / x.years, x.gap) for x in kept], MARGINAL_N)
        return ToolMarginal(season, band, len(kept), g, r, age)

    out: list[ToolMarginal] = []
    for lo, hi in PITCHER_JOINT_BANDS:
        label = band_label(lo, hi)
        kept: list[DevObs] = []
        per_age: list[ToolMarginal] = []
        for a in range(lo, hi + 1):
            sel = sorted((x for x in obs if x.age == a and x.gap > 0), key=lambda x: x.grow / x.gap / x.years)
            ka = sel[: len(sel) - int(len(sel) * spec.trim_top)]
            kept += ka
            if len(ka) >= DEVELOPMENT_MIN_PLAYERS:
                per_age.append(marginal(ka, label, a))
        if len(kept) < DEVELOPMENT_MIN_PLAYERS:
            continue
        out.append(marginal(kept, label, None))
        out += per_age
    return out


def _pitcher_joint_defs() -> dict[str, tuple[str, ...]]:
    return {mt: ("stuff", mt, "control") for mt in PITCHER_MOVEMENT_TOOLS}


HITTER_JOINT_DEFS: dict[str, tuple[str, ...]] = {HITTER_ROW_TOOL: (HITTER_ROW_TOOL,)}


def tool_rates_from_obs(obs: Mapping[str, Sequence[DevObs]], noises: Mapping[str, NoiseModel],
                        cycles: Sequence[tuple[str, str]], seasons_of: Sequence[int],
                        spec: MeasureSpec, *, tools_list: Sequence[str] = PITCHER_TOOLS,
                        joint_defs: Optional[Mapping[str, Sequence[str]]] = None,
                        ) -> tuple[dict[str, ToolRates], tuple[JointBand, ...]]:
    """Per-rating rates and joint samples from observations already collected (``DevObs.cycle`` indexes ``cycles``).

    Split out of ``measure_pitcher_tools`` so the validation can rebuild the stored shape from a subset of the
    observations (one season, one half of the players) without a database. ``tools_list`` / ``joint_defs`` name the ratings
    and, per joint key, the ratings of its rows (pitchers by default: each movement definition with stuff and control;
    hitters: ``tools_list = ("bat",)``, ``joint_defs = HITTER_JOINT_DEFS``).
    """
    defs = dict(joint_defs) if joint_defs is not None else _pitcher_joint_defs()
    tools: dict[str, ToolRates] = {}
    for tool in tools_list:
        o, noise = list(obs.get(tool, ())), noises.get(tool, NoiseModel.none())
        if not o:
            tools[tool] = ToolRates(tool, "absent", 0, NoiseModel.none(), {}, ())
            continue
        by_season = []
        margs: list[ToolMarginal] = []
        for season in sorted(set(seasons_of)):
            idx = {i for i, s in enumerate(seasons_of) if s == season}
            so = [x for x in o if x.cycle in idx]
            if so:
                by_season.append(SeasonRates(season, tuple(cycles[i] for i in sorted(idx)), len(so),
                                             season_age_rates(so, spec, noise)))
                margs += season_marginals(so, season, spec)
        tools[tool] = ToolRates(tool, "learned", len(o), noise, rates_by_age(o, spec, noise), tuple(by_season), tuple(margs))
    joint: list[JointBand] = []
    for mt, members in defs.items():
        if not all(obs.get(t) for t in members):
            continue
        rows = joint_rows(*(obs[t] for t in members))
        for lo, hi in PITCHER_JOINT_BANDS:
            sel = [r for r in rows if lo <= r[2] <= hi]
            if len(sel) < DEVELOPMENT_MIN_PLAYERS:
                continue
            cg, cr = correlations([r[3] for r in sel])
            per_season = []
            for season in sorted(set(seasons_of)):
                idx = {i for i, s in enumerate(seasons_of) if s == season}
                pts = [r[3] for r in sel if r[1] in idx]
                if pts:
                    per_season.append(JointSeason(season, len(pts), joint_sample(pts, PITCHER_JOINT_N)))
            joint.append(JointBand(band_label(lo, hi), mt, len(sel), len({r[0] for r in sel}), cg, cr, tuple(per_season)))
    return tools, tuple(joint)


def _history_ratings(conn: sqlite3.Connection, d: str, movement_tool: str, scale: str) -> dict[int, dict[str, Any]]:
    """20-80 current stuff / movement tool / control of every pitcher in snapshot ``d`` (``ratings_history``)."""
    mcol = TOOL_COLUMNS[movement_tool]
    out: dict[int, dict[str, Any]] = {}
    try:
        rows = conn.execute(f"SELECT player_id, stf, {mcol}, ctrl FROM ratings_history WHERE snapshot_date = ?", (d,))
    except sqlite3.OperationalError:
        return out
    for pid, s, m, c in rows:
        v = [norm_continuous(x, scale) if x is not None else None for x in (s, m, c)]
        if None not in v:
            out[int(pid)] = {"stuff": v[0], "movement": v[1], "control": v[2]}
    return out


def measure_pitcher_performance(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                                obs: Mapping[str, Sequence[DevObs]], space: Any, levels: Mapping[int, int]
                                ) -> tuple[PerfSeason, ...]:
    """Fits of the performance modifier, one per season (design 5.3; Phase A's ``pitcher_performance.py`` method).

    For each season with a usable cycle (the cycle with the most pitchers when two hold the same season), the prior
    season's lines (``pitcher_perf_data.performance_population`` on the ratings at the cycle start) are joined to the
    cycle's observations of all three tools. Sample: ages ``PERF_SAMPLE_AGES``, mean gap at least
    ``PERF_SAMPLE_MIN_GAP``. Outcomes: the cycle's growth and potential change over the summed gap, per year. Least
    squares on (age, gap / 10, current / 10, young-for-level, resid); the resid coefficient and its standard error.
    """
    from statsplusplus.data.pitcher_perf_data import performance_population
    from statsplusplus.evaluation.constants import PERF_SAMPLE_AGES, PERF_SAMPLE_MIN_GAP
    from statsplusplus.evaluation.pitcher_perf import wls
    from statsplusplus.utils.positions import LEVEL_KEY_MAP, LEVEL_NORM_AGE

    mt = space.movement_tool
    if not (obs.get("stuff") and obs.get(mt) and obs.get("control")):
        return ()
    by_season: dict[int, list[int]] = {}
    for i, c in enumerate(cycles):
        by_season.setdefault(cycle_season(conn, *c), []).append(i)
    out: list[PerfSeason] = []
    for season, idx in sorted(by_season.items()):
        per_cycle = {i: [{(x.pid): x for x in obs[t] if x.cycle == i} for t in ("stuff", mt, "control")] for i in idx}
        i = max(idx, key=lambda j: len(per_cycle[j][0]))
        d0, d1 = cycles[i]
        ratings = _history_ratings(conn, d0, mt, scale)
        pop = performance_population(conn, season - 1, levels, space, ratings)
        x: list[list[float]] = []
        yg: list[float] = []
        yr: list[float] = []
        for pid, po in pop.items():
            ob = [m.get(pid) for m in per_cycle[i]]
            if any(o is None for o in ob) or pid not in ratings:
                continue
            gap = sum(o.gap for o in ob if o is not None)
            age = ob[0].age if ob[0] is not None else 0
            yrs = ob[0].years if ob[0] is not None else 1.0
            if gap / 3 < PERF_SAMPLE_MIN_GAP or not PERF_SAMPLE_AGES[0] <= age <= PERF_SAMPLE_AGES[1] or yrs <= 0:
                continue
            key = LEVEL_KEY_MAP.get(po.level)
            if key not in LEVEL_NORM_AGE:
                continue
            cur = sum(ratings[pid].values()) / 3
            x.append([age, gap / 30, cur / 10, LEVEL_NORM_AGE[key] - age, po.resid])
            yg.append(sum(o.grow for o in ob if o is not None) / gap / yrs)
            yr.append(sum(o.cut for o in ob if o is not None) / gap / yrs)
        if len(x) < 10:
            continue
        bg, sg = wls(x, yg)
        br, sr = wls(x, yr)
        rs = [r[4] for r in x]
        m = sum(rs) / len(rs)
        out.append(PerfSeason(season - 1, d0, d1, len(x), round(bg[5], 5), round(sg[5], 5), round(br[5], 5),
                              round(sr[5], 5), round(math.sqrt(sum((v - m) ** 2 for v in rs) / len(rs)), 4)))
    return tuple(out)


def league_switch_pairs(conn: sqlite3.Connection, *, scale: str,
                        woba_fit: Optional[Sequence[float]]) -> frozenset[tuple[str, str]]:
    """Pairs that are a rescale for either player type: the engine switches the whole league shares."""
    pairs: set[tuple[str, str]] = set()
    for kind, fit in ((HITTER, woba_fit), (PITCHER, None)):
        if kind is HITTER and fit is None:
            continue
        pairs |= {(s.start, s.end) for s in _History(conn, kind, scale, fit).switches}
    return frozenset(pairs)


def measure_league(conn: sqlite3.Connection, *, scale: str, woba_fit: Optional[Sequence[float]],
                   game_date: Optional[str] = None, n_boot: int = DEFAULT_BOOT,
                   regime: Optional[Regime] = None, pitcher_space: Any = None,
                   milb_levels: Optional[Mapping[int, int]] = None) -> DevelopmentRates:
    """Hitter and pitcher development rates of one league (hitters need the run-space tool-wOBA fit).

    ``regime`` carries the experimental settings and the date the learned history restarts at. The
    result also holds the league's blended rates (common prior + own seasons) as of this measurement.
    With the league's pitcher run spine and MiLB levels, the pitchers also carry the performance-modifier fits
    (``measure_pitcher_performance``, rates version 9).
    """
    regime = regime or Regime({})
    pairs = league_switch_pairs(conn, scale=scale, woba_fit=woba_fit)
    hit = measure_type(conn, HITTER, scale=scale, woba_fit=woba_fit, switch_pairs=pairs, n_boot=n_boot,
                       min_start=regime.since) if woba_fit else None
    if hit is not None and hit.status == "learned":
        h_tools, h_joint = hitter_rows(conn, scale=scale, woba_fit=woba_fit, cycles=[(c.start, c.end) for c in hit.cycles],
                                       switch_pairs=pairs)
        cyc = [(c.start, c.end) for c in hit.cycles]
        from statsplusplus.data.hitter_tool_development import measure_hitter_tools
        hit = replace(hit, tools=h_tools, joint=h_joint)
        hit = replace(hit, hitter_tools=measure_hitter_tools(
            conn, scale=scale, cycles=cyc, seasons=[cycle_season(conn, *c) for c in cyc], rates_raw={"hitters": asdict(hit)}))
    pit = measure_type(conn, PITCHER, scale=scale, switch_pairs=pairs, n_boot=n_boot, min_start=regime.since)
    if pit.status == "learned":
        cycles = [(c.start, c.end) for c in pit.cycles]
        spec = MeasureSpec()
        obs: dict[str, list[DevObs]] = {}
        noises: dict[str, NoiseModel] = {}
        for tool in PITCHER_TOOLS:
            obs[tool], noises[tool] = collect_tool(conn, tool, scale=scale, cycles=cycles, switch_pairs=pairs, spec=spec)
        tools, joint = tool_rates_from_obs(obs, noises, cycles, [cycle_season(conn, *c) for c in cycles], spec)
        perf: tuple[PerfSeason, ...] = ()
        if pitcher_space is not None and milb_levels:
            perf = measure_pitcher_performance(conn, scale=scale, cycles=cycles, obs=obs, space=pitcher_space,
                                               levels=milb_levels)
        from statsplusplus.data.pitch_development import measure_pitches
        pit = replace(pit, tools=tools, joint=joint, performance=perf,
                      pitches=measure_pitches(conn, scale=scale, cycles=cycles, switch_pairs=pairs))
    raw = {"hitters": asdict(hit) if hit else None, "pitchers": asdict(pit)}
    blend = {kind: league_rates(raw, kind, DEVELOPMENT_PRIOR, s0=DEVELOPMENT_BLEND_S0,
                                min_players=DEVELOPMENT_MIN_PLAYERS, break_sds=DEVELOPMENT_BREAK_SDS)
             for kind in ("hitter", "pitcher") if raw["hitters" if kind == "hitter" else "pitchers"]}
    return DevelopmentRates(RATES_VERSION, game_date, hit, pit, regime, blend,
                            settings_warnings(regime.settings, DEVELOPMENT_PRIOR.get("source_settings")))


def candidate_cycles(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Whole cycles the ratings history currently holds (before any exclusion), by the same rule as ``collect``."""
    dates = [str(r[0]) for r in conn.execute("SELECT DISTINCT snapshot_date FROM ratings_history ORDER BY 1")]
    return quiet_cycles(conn, dates) or annual_cycles(dates)


def recorded_cycles(raw: Mapping[str, Any]) -> set[tuple[str, str]]:
    """Cycles a stored ``development_rates.json`` already accounts for (usable or excluded), either player type."""
    out: set[tuple[str, str]] = set()
    for key in ("hitters", "pitchers"):
        node = raw.get(key) or {}
        out |= {(c["start"], c["end"]) for c in node.get("cycles") or []}
        out |= {(c["start"], c["end"]) for c in node.get("excluded_cycles") or []}
    return out


def is_current(conn: sqlite3.Connection, stored: Optional[Mapping[str, Any]], regime: Regime) -> bool:
    """True when the stored rates need no update: once per completed season, not per refresh.

    The file is current when it is the same rates version and prior version, was measured under the
    same regime, and accounts for every whole cycle the history holds (a completed season adds one).
    """
    if not stored or stored.get("rates_version") != RATES_VERSION:
        return False
    if (stored.get("regime") or {}) != asdict(regime):
        return False
    pit = stored.get("pitchers") or {}
    if pit.get("status") == "learned" and "pitches" not in pit:      # the pitch rows (§6z5) were added to the file later
        return False
    blend = stored.get("blend") or {}
    if any(b.get("prior_version") != DEVELOPMENT_PRIOR["version"] for b in blend.values()):
        return False
    return set(candidate_cycles(conn)) <= recorded_cycles(stored)


def to_json(rates: DevelopmentRates) -> dict[str, Any]:
    """JSON-ready dict (dataclass tree; int age keys become strings on dump)."""
    return asdict(rates)
