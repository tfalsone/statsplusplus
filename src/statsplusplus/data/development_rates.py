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
  * Engine switches are neutralized. A snapshot pair of at most ``SWITCH_MAX_DAYS`` days whose
    league-wide median change in any rating group (hitting tools; pitcher stuff, movement,
    control; current or potential) reaches ``SWITCH_MIN_RAW_POINTS`` raw rating points on the
    league's own scale, for either player type, is an OOTP rescale, not development: it counts
    as zero development for every player, and the cycle is chained through the remaining pairs,
    each measured against its own gap. A longer pair with such a shift cannot be told apart
    from real development, so cycles containing it are excluded. No MLB-regular frame is
    applied by default; a peak-age-regular frame is a diagnostic.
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
from typing import Any, Collection, NamedTuple, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous, raw_point_grade
from statsplusplus.evaluation.constants import SWITCH_MAX_DAYS, SWITCH_MIN_RAW_POINTS
from statsplusplus.evaluation.development import (
    bootstrap_ranges, closure_table, effective_closure, estimate_noise, noise_adjusted_growth,
    rates_by_age, reversal_table, with_ranges,
)
from statsplusplus.models.development import (
    CycleInfo, DevelopmentRates, DevObs, MeasureSpec, NoiseModel, SwitchInfo, TypeRates,
)

logger = logging.getLogger(__name__)

RATES_VERSION = 3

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
        self.switch_pairs = {(s.start, s.end) for s in self.switches if s.neutralized}   # zeroed
        self.long_pairs = {(s.start, s.end) for s in self.switches if not s.neutralized}   # cycles excluded
        self.shifted_pairs = self.switch_pairs | self.long_pairs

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
            flagged = (d0, d1) in forced if forced is not None \
                else max(abs(v) for v in shifts.values()) >= threshold - 1e-9
            if flagged:
                days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
                out.append(SwitchInfo(d0, d1, days, days <= SWITCH_MAX_DAYS, shifts,
                                      st.median(b[p].c - a[p].c for p in both),
                                      st.median(b[p].p - a[p].p for p in both)))
        return out

    def contains_switch(self, d0: str, d1: str) -> bool:
        """A neutralized switch pair lies inside the cycle."""
        return any(d0 <= a and b <= d1 for a, b in self.switch_pairs)

    def contains_long_shift(self, d0: str, d1: str) -> bool:
        """A pair longer than ``SWITCH_MAX_DAYS`` with a rescale-sized shift lies inside the cycle."""
        return any(d0 <= a and b <= d1 for a, b in self.long_pairs)

    def _walk(self, pid: int, d0: str, d1: str) -> tuple[float, float, float, float, bool]:
        """Follow a player from ``d0`` to ``d1`` through the snapshots that have him.

        Returns ``(growth_share, revision_share, abs_growth, abs_revision, reached_end)``.
        Each step's change is measured against the player's own gap at the start of that step,
        weighted by the share of the original gap still open (so with no switch the shares
        telescope to the plain change over the starting gap). A step that is exactly a switch
        pair counts as zero development; a step that bridges one (player missing from a
        snapshot) has the switch's league median removed.
        """
        present = [d for d in self.dates if d0 <= d <= d1 and pid in self.snaps[d]]
        open_frac = 1.0
        gs = ps = adc = adp = 0.0
        for x, y in zip(present, present[1:]):
            if (x, y) in self.switch_pairs:
                continue
            rx, ry = self.snaps[x][pid], self.snaps[y][pid]
            dc, dp = ry.c - rx.c, ry.p - rx.p
            for s in self.switches:
                if s.neutralized and x <= s.start and s.end <= y:
                    dc, dp = dc - s.unit_current, dp - s.unit_potential
            adc += dc
            adp += dp
            gap = rx.p - rx.c
            if gap > 0:
                gs += dc * open_frac / gap
                ps += dp * open_frac / gap
                open_frac *= max(0.0, (gap + dp - dc) / gap)
        return gs, ps, adc, adp, bool(present) and present[-1] == d1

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
        at ``d0`` between two snapshots, engine switches neutralized."""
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
                    _, _, dc, dp, _ = self._walk(p, d0, dx)
                    changes.append((dc, dp))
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
        chained = spec.neutralize and self.contains_switch(d0, d1)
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
            if chained or released:
                gs, ps, _, _, _ = self._walk(pid, d0, d1)
                dc, dp = gs * gap, ps * gap
                dx = d1
            else:
                dx = d1
                dc, dp = s1[pid].c - r0.c, s1[pid].p - r0.p
            if spec.frame:
                fc, fp, _ = self.frame(d0, dx, spec.frame_min_age, spec.frame_max_age)
                dc, dp = dc - fc, dp - fp
            if spec.noise:
                dc = noise_adjusted_growth(dc, gap, noise)
            out.append(DevObs(pid, age, gap, dc, dp, years, cycle, released))
        return out

    # -- noise -----------------------------------------------------------
    def noise_model(self, spec: MeasureSpec) -> NoiseModel:
        """Scouting noise from adjacent pairs with ~zero development (no switch, short, flat rates)."""
        raw = MeasureSpec(neutralize=False, keep_released=False, noise=False, trim_top=0.0,
                          min_age=spec.min_age, max_age=spec.max_age, annualize_quantiles=False)
        rows: list[tuple[float, float, float]] = []
        used: list[str] = []
        for d0, d1 in zip(self.dates, self.dates[1:]):
            days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            if (d0, d1) in self.shifted_pairs or not NOISE_MIN_DAYS <= days <= NOISE_MAX_DAYS:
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
                _, _, c1, p1, _ = self._walk(pid, d0, dm)
                _, _, c2, p2, _ = self._walk(pid, dm, d1)
                if spec.neutralize:
                    w1c, w1p, w2c, w2p = c1, p1, c2, p2
                else:
                    w1c, w1p = sm[pid].c - r0.c, sm[pid].p - r0.p
                    w2c, w2p = s1[pid].c - sm[pid].c, s1[pid].p - sm[pid].p
                rows.append((gap, w1p, w2p, w2c, h2))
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
                 exclude_switch_cycles: bool = False,
                 switch_pairs: Optional[Collection[tuple[str, str]]] = None,
                 n_boot: int = DEFAULT_BOOT, seed: int = 20260101) -> Optional[TypeRates]:
    """Development rates of one player type.

    ``cycles`` defaults to the quiet-period cycles (falling back to the anniversary rule when the
    league has no observed quiet period). ``switch_pairs`` is the league-wide set of shifted
    pairs (see ``league_switch_pairs``); by default the type detects its own. Cycles containing a
    shifted pair longer than ``SWITCH_MAX_DAYS`` are excluded. ``exclude_switch_cycles`` also drops
    the cycles that contain a neutralized switch (sensitivity).
    """
    spec = spec or MeasureSpec()
    hist = _History(conn, kind, scale, woba_fit, switch_pairs)
    if len(hist.dates) < 2:
        return None
    notes: list[str] = []
    if cycles is not None:
        cyc, rule = list(cycles), "explicit"
    else:
        cyc, rule = quiet_cycles(conn, hist.dates), "quiet_period"
        if not cyc:
            cyc, rule = annual_cycles(hist.dates), "anniversary_fallback"
            notes.append("no observed quiet period (no two consecutive complete seasons with a snapshot "
                         "after the last game): cycles use the anniversary rule and may hold two spring updates")
    excluded = tuple(c for c in cyc if spec.neutralize and hist.contains_long_shift(*c))
    cyc = [c for c in cyc if c not in excluded]
    if exclude_switch_cycles:
        cyc = [c for c in cyc if not hist.contains_switch(*c)]
    if not cyc:
        return None
    noise = hist.noise_model(spec) if spec.noise else NoiseModel.none()
    obs: list[DevObs] = []
    infos: list[CycleInfo] = []
    for i, (d0, d1) in enumerate(cyc):
        o = hist.observations(d0, d1, spec, noise, i)
        pc, pp, npk = hist.frame(d0, d1, PEAK_AGES[0], PEAK_AGES[1])
        cr = rates_by_age(o, spec, noise)
        gr, rv = {a: r.growth for a, r in cr.items()}, {a: r.revision for a, r in cr.items()}
        per_cycle = {a: effective_closure(gr, rv, a, spec.closure_last_age, True) for a in CYCLE_CLOSURE_AGES if a in cr}
        infos.append(CycleInfo(d0, d1, _years(d0, d1), hist.contains_switch(d0, d1), per_cycle,
                               pc, pp, npk, len(o), sum(x.released for x in o)))
        obs.extend(o)
    ages = rates_by_age(obs, spec, noise)
    closure = closure_table(ages, spec.closure_last_age)
    if n_boot > 0 and ages:
        ages, closure = with_ranges(ages, closure, bootstrap_ranges(obs, spec, n_boot, seed))
    rev, rev_base = reversal_table(hist.reversal_rows(cyc, spec))
    if spec.noise and not noise.pairs:
        notes.append("no near-zero-development snapshot pair found; scouting-noise correction not applied")
    return TypeRates(kind.unit, kind.min_gap, _union_years(cyc), rule, tuple(infos), excluded, tuple(hist.switches), noise,
                     ages, tuple(closure), tuple(rev), rev_base, n_boot, tuple(notes))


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
                   game_date: Optional[str] = None, n_boot: int = DEFAULT_BOOT) -> DevelopmentRates:
    """Hitter and pitcher development rates of one league (hitters need the run-space tool-wOBA fit)."""
    pairs = league_switch_pairs(conn, scale=scale, woba_fit=woba_fit)
    hit = measure_type(conn, HITTER, scale=scale, woba_fit=woba_fit, switch_pairs=pairs, n_boot=n_boot) if woba_fit else None
    pit = measure_type(conn, PITCHER, scale=scale, switch_pairs=pairs, n_boot=n_boot)
    return DevelopmentRates(RATES_VERSION, game_date, hit, pit)


def to_json(rates: DevelopmentRates) -> dict[str, Any]:
    """JSON-ready dict (dataclass tree; int age keys become strings on dump)."""
    return asdict(rates)
