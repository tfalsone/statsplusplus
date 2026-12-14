"""What the player page's projection views read of one outcome distribution, beyond the FV chart (finalization §6z).

Pure: no I/O, no DB. Computed once by the batch from the same development paths and distribution object the FV grade
and surplus use, stored with the outcome view (``player_outcome_view.detail``, JSON), and read as plain values. The page
never rebuilds a distribution.

Hitters: the distribution is replayed year by year on the player's own path table (the last year IS the stored
distribution), giving the peak-WAR quantiles per age (fan chart), the composite each WAR maps to on the model's own
chain (``outcome_dist.war_to_score``; full closure lands on the stored ceiling), the shared gap-closure share at the
chances the tool view marks, and its survival curve. Pitchers: the same per year on the role's spine, plus each tool's
own progress quantiles and survival curve.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation.facet_runs import saturate_war
from statsplusplus.evaluation.outcome_dist import convolve_residual, score_to_war, unsaturate_war, war_to_score
from statsplusplus.models.outcome import EmpiricalOutcomeDist

QS: tuple[float, ...] = (0.1, 0.25, 0.5, 0.75, 0.9)       # peak-WAR quantiles stored per age
CHANCES: tuple[float, ...] = (0.75, 0.5, 0.25, 0.1)       # chance of reaching: the tool view's four marks
CURVE_STEP = 0.02                                          # share grid of the survival curves
DETAIL_VERSION = 4                                         # 2: pitcher detail carries ``pitches`` (§6z5); 3: hitter detail carries ``tools`` (§6z7); 4: pitcher tool marks carry their own term (§7f)
_POT_SLACK_WAR = 0.25                                      # "all the way" = within a quarter WAR of the ceiling WAR


def _share(war: float, w0: float, w1: float) -> float:
    return max(0.0, min(1.0, (war - w0) / (w1 - w0)))


def year_progress(table: Any, floor: bool, cache: Optional[dict[Any, Any]] = None) -> list[list[tuple[float, ...]]]:
    """Cumulative progress per year, per path, per rating, replayed from the table's drawn rows: ``progress[y][p]`` is the
    path's ``F`` after year ``y`` (limited above at 1, and below at 0 when ``floor``). The last year equals
    ``table.progress``. It depends on the table only, so a run keeps it in ``cache`` (players share tables)."""
    key = (id(table), floor)
    if cache is not None and key in cache and cache[key][0] is table:
        cached: list[list[tuple[float, ...]]] = cache[key][1]
        return cached
    n, k = table.n, table.k
    f = [[0.0] * k for _ in range(n)]
    keep = [[1.0] * k for _ in range(n)]
    out: list[list[tuple[float, ...]]] = []
    for y in range(table.years):
        row_y = table.draws[y]
        for p in range(n):
            row = row_y[p]
            fp, kp = f[p], keep[p]
            for t in range(k):
                g, r = row[2 * t], row[2 * t + 1]
                fp[t] += g * kp[t]
                kp[t] *= 1.0 + r - g
        out.append([tuple(min(1.0, max(0.0, v)) if floor else min(1.0, v) for v in f[p]) for p in range(n)])
    if cache is not None:
        cache[key] = (table, out)          # the table is kept so its id is not reused while the entry lives
    return out


def survival_curve(shares: Sequence[float]) -> list[list[float]]:
    """``[[f, P(share >= f)], ...]`` on the ``CURVE_STEP`` grid over [0, 1] for equal-weight ``shares``."""
    s = sorted(shares)
    n = len(s)
    from bisect import bisect_left
    out = []
    for i in range(int(round(1.0 / CURVE_STEP)) + 1):
        f = min(1.0, i * CURVE_STEP)
        out.append([round(f, 4), round((n - bisect_left(s, f - 1e-12)) / n, 5)])
    return out


class _SortedCol:
    """One tool's sorted progress column with what depends on it alone (survival curve, reach chance per gap and step), kept
    in the run's ``cache`` per table so players that share a table do the sort and the scans once."""

    __slots__ = ("col", "_curve", "_reach")

    def __init__(self, col: list[float]) -> None:
        self.col = col
        self._curve: Optional[list[list[float]]] = None
        self._reach: dict[tuple[float, float], float] = {}

    def curve(self) -> list[list[float]]:
        """A fresh copy of ``survival_curve(col)`` (callers bridge it in place)."""
        if self._curve is None:
            self._curve = survival_curve(self.col)
        return [list(pt) for pt in self._curve]

    def reach(self, gap: float, step: float) -> float:
        from statsplusplus.evaluation import hitter_tool_split as hts
        key = (gap, step)
        got = self._reach.get(key)
        if got is None:
            got = self._reach[key] = hts.reach_chance(self.col, gap, step)
        return got


def _sorted_col(cache: Optional[dict[Any, Any]], key: Any, table: Any, build: Callable[[], list[float]]) -> _SortedCol:
    """The ``_SortedCol`` of ``build()`` kept in ``cache`` under ``key`` (the table is kept with it so its id is not reused)."""
    hit = cache.get(key) if cache is not None else None
    if hit is not None and hit[0] is table:
        got: _SortedCol = hit[1]
        return got
    entry = _SortedCol(sorted(build()))
    if cache is not None:
        cache[key] = (table, entry)
    return entry


def _dist_curve(dist: Any, w0: float, w1: float) -> list[list[float]]:
    """``[[f, P(share >= f)], ...]`` on the ``CURVE_STEP`` grid for the shared gap-closure share of ``dist``: the share is
    (WAR - w0) / (w1 - w0) limited to [0, 1], so P(share >= f) = P(WAR >= w0 + f (w1 - w0)) for f > 0."""
    out = []
    for i in range(int(round(1.0 / CURVE_STEP)) + 1):
        f = min(1.0, i * CURVE_STEP)
        p = 1.0 if f <= 0.0 else float(dist.p_at_least(w0 + f * (w1 - w0) - 1e-12))
        out.append([round(f, 4), round(p, 5)])
    return out


def _bend(anchor: Mapping[str, float]) -> Callable[[float], float]:
    """``facet_runs.saturate_war`` for one anchor (the closure ``pitcher_dist._saturator``, identical arithmetic)."""
    if all(anchor.get(k) is not None for k in ("sat_bot", "sat_mid", "sat_top")):
        from statsplusplus.evaluation.pitcher_dist import _saturator
        return _saturator(anchor)
    a = dict(anchor)
    return lambda x: saturate_war(x, a)


def _linear_comp(w0: float, c0: float, w1: float, c1: float) -> Callable[[float], float]:
    """War -> composite through the two stored points (today, scouted potential), extended with the same slope."""
    slope = (c1 - c0) / (w1 - w0) if w1 > w0 else 0.0
    return lambda war: c0 + slope * (war - w0)


def _same_progress(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> bool:
    return len(a) == len(b) and all(tuple(x) == tuple(y) for x, y in zip(a, b))


def hitter_detail(dist: Any, floor_score: float, ceiling_score: float, age: float, bucket: str, paths: Mapping[int, Any],
                  comp_mapping: Mapping[str, Any], run_anchor: Mapping[str, float],
                  residual_sd: float, cache: Optional[dict[Any, Any]] = None,
                  tools: Optional[Mapping[str, tuple[float, float]]] = None, split: Optional[Mapping[str, float]] = None,
                  step: float = 5.0) -> Optional[dict[str, Any]]:
    """The projection view of a hitter prospect's distribution ``dist`` (built from ``paths`` at the player's age and gap
    with talent residual ``residual_sd``), or None for a point mass or when the replay does not end on ``dist``'s paths.

    Each year before the last is the paths' progress to that year through the same chain and residual as ``dist``; the
    last year is ``dist`` itself (its paths' progress is checked to equal the replay's).

    ``tools`` (bat tool -> (today, potential) on the 20-80 scale, keys ``evaluation.hitter_tool_split.TOOLS``) adds each tool's
    own progress (``hitter_tool_detail``; display only, the unit and ``dist`` are unchanged)."""
    from statsplusplus.evaluation.pitcher_dist import table_for
    w0 = score_to_war(floor_score, bucket, comp_mapping, run_anchor)
    w1 = score_to_war(ceiling_score, bucket, comp_mapping, run_anchor)
    if dist.is_point_mass or w1 <= w0:
        return None
    table = table_for(paths, int(age), (max(0.0, float(ceiling_score) - float(floor_score)),))
    prog_years = year_progress(table, floor=False, cache=cache)
    if not prog_years or not _same_progress(prog_years[-1], table.progress):
        return None                                  # the replay must end on the stored distribution's paths
    anchor = dict(run_anchor)
    bend = _bend(anchor)
    ladder = (dist.war_contributor, dist.war_regular, dist.war_star)

    def comp(war: float) -> float:
        return war_to_score(war, bucket, comp_mapping, run_anchor)
    years: list[dict[str, Any]] = []
    for y, prog in enumerate(prog_years):
        if y == len(prog_years) - 1:
            e: Any = dist
        else:
            bent = [w0 + p[0] * (w1 - w0) for p in prog]
            vals, wts = convolve_residual([unsaturate_war(v, anchor) for v in bent], residual_sd, bend)
            e = EmpiricalOutcomeDist(w0, w1, vals, wts, *ladder)
        war = [float(e.quantile(q)) for q in QS]
        years.append({"age": int(age) + y + 1, "war": war, "comp": [round(comp(v), 3) for v in war]})
    peak_war = years[-1]["war"]
    f_at = [_share(float(dist.quantile(1.0 - c)), w0, w1) for c in CHANCES]
    # Survival of the shared share on the stored distribution, with one change above the 1-in-10 point: a linear bridge so
    # the value at "all the way" is the stored potential odds (``p_at_least(ceiling WAR - a quarter WAR)``).
    curve = _dist_curve(dist, w0, w1)
    pot_odds = float(dist.p_at_least(w1 - _POT_SLACK_WAR))
    f10 = f_at[-1]
    delta = pot_odds - curve[-1][1]
    if f10 < 1.0:
        for pt in curve:
            if pt[0] > f10:
                pt[1] = round(max(0.0, min(1.0, pt[1] + delta * (pt[0] - f10) / (1.0 - f10))), 5)
    out: dict[str, Any] = {
        "v": DETAIL_VERSION, "kind": "hitter", "age": int(age), "peak_age": years[-1]["age"],
        "w0": w0, "w1": w1, "now_comp": round(comp(w0), 3), "pot_comp": round(comp(w1), 3), "pot_odds": pot_odds,
        "qs": list(QS), "chances": list(CHANCES), "peak_war": peak_war, "peak_comp": years[-1]["comp"],
        "share_at": f_at, "share_curve": curve, "years": years}
    if tools:
        out["tools"] = hitter_tool_detail(table, tools, split, step, cache)
    return out


def hitter_tool_detail(table: Any, tools: Mapping[str, tuple[float, float]], split: Optional[Mapping[str, float]],
                       step: float, cache: Optional[dict[Any, Any]] = None) -> dict[str, dict[str, Any]]:
    """Each bat tool's own development (finalization §6z7; display only). The tool takes the unit's drawn row plus its own
    term (``hitter_tool_split.tool_paths``; the common prior without a league ``split``), so its marks differ from the
    unit's: stored per tool with a gap are ``share_at`` and ``v`` (the share of the gap and the rating at the chances the tool
    view marks), ``share_curve`` (survival of the share, bridged from the 1-in-10 point to the chance of reaching
    potential), and ``p_reach``, the chance the rating shown on the league's grid ends within a point of potential (a small
    gap needs one step, so it is likelier than a large one). The mean of the five tools' shares is the unit's."""
    from statsplusplus.evaluation import hitter_tool_split as hts
    sp = dict(split) if split else hts.prior_split()
    key = ("hitter_tools", id(table), tuple(sorted(sp.items())))
    hit = cache.get(key) if cache is not None else None
    if hit is not None and hit[0] is table:
        paths = hit[1]
    else:
        paths = hts.tool_paths(table, sp)
        if cache is not None:
            cache[key] = (table, paths)
    out: dict[str, dict[str, Any]] = {}
    for name, (cur, pot) in tools.items():
        gap = float(pot) - float(cur)
        if gap < 1e-9 or name not in hts.TOOLS:
            continue
        ti = hts.TOOLS.index(name)
        sc = _sorted_col(cache, ("hitter_col", id(table), tuple(sorted(sp.items())), ti), table,
                         lambda: [max(0.0, v) for v in paths[ti]])
        col = sc.col
        n = len(col)
        at = [col[min(n - 1, int(n * (1.0 - c)))] for c in CHANCES]
        reach = sc.reach(gap, step)
        curve = sc.curve()
        f10 = at[-1]
        delta = reach - curve[-1][1]
        if f10 < 1.0:
            for pt in curve:
                if pt[0] > f10:
                    pt[1] = round(max(0.0, min(1.0, pt[1] + delta * (pt[0] - f10) / (1.0 - f10))), 5)
        out[name] = {"cur": round(float(cur), 3), "pot": round(float(pot), 3), "share_at": [round(x, 4) for x in at],
                     "v": [round(cur + x * gap, 3) for x in at], "share_curve": curve, "p_reach": round(reach, 6)}
    return out


def _pitcher_tool_paths(table: Any, split: Optional[Mapping[str, float]], cache: Optional[dict[Any, Any]]) -> list[list[float]]:
    """The three tools' progress on ``table``'s paths and tool-term draws (``pitcher_tool_split.tool_paths``), kept in
    ``cache`` per table and split."""
    from statsplusplus.evaluation import pitcher_tool_split as pts
    sp = dict(split) if split else pts.prior_split()
    key = ("pitcher_tools", id(table), tuple(sorted(sp.items())))
    hit = cache.get(key) if cache is not None else None
    if hit is not None and hit[0] is table:
        got: list[list[float]] = hit[1]
        return got
    paths = pts.tool_paths(table, sp)
    if cache is not None:
        cache[key] = (table, paths)
    return paths


def _tool_marks(sc: _SortedCol, cur: float, pot: float, step: float) -> dict[str, Any]:
    """One rated tool's stored marks from its sorted progress ``sc``: the shares at the chances the tool view marks, the
    survival curve bridged from the 1-in-10 point to the chance the rating shown on the grid ends within a point of
    potential (``hitter_tool_split.reach_chance``), as ``hitter_tool_detail``."""
    col = sc.col
    n = len(col)
    at = [col[min(n - 1, int(n * (1.0 - c)))] for c in CHANCES]
    reach = sc.reach(pot - cur, step)
    curve = sc.curve()
    f10 = at[-1]
    delta = reach - curve[-1][1]
    if f10 < 1.0:
        for pt in curve:
            if pt[0] > f10:
                pt[1] = round(max(0.0, min(1.0, pt[1] + delta * (pt[0] - f10) / (1.0 - f10))), 5)
    return {"cur": cur, "pot": pot, "share_at": at, "share_curve": curve, "p_reach": reach}


def pitch_detail(pitches: Mapping[str, tuple[float, float]], age: int, sets: Mapping[str, Any],
                 cache: Optional[dict[Any, Any]] = None) -> dict[str, dict[str, Any]]:
    """Each pitch's development marks (finalization §6z5; display only, no pitch feeds WAR, FV or surplus).

    ``pitches`` maps a pitch column (``fst``, ``snk``, ...) to its (current, potential) on the 20-80 scale; ``sets`` are the
    league's pitch row mixtures (``development_pitches.row_sets``). Each pitch is simulated from ``age`` to the end of age 25
    on its own kind's rows (fastball, or all other pitches pooled; paths are shared by every pitch of a kind and age, so
    ``cache`` keeps them). Stored per pitch: ``share`` and ``v``, the share of the gap closed and the rating reached at
    ``development_pitches.CHANCES`` (3 in 4 and 1 in 4 bound the middle half, 1 in 10 the outer mark), non-decreasing and
    never above potential, and ``share50`` / ``v50`` at 1 in 2 (the median path; the rail's notch, §6z8). A pitch rated
    25 or less (being learned), with potential under 40 or a gap under 3 has none."""
    from statsplusplus.evaluation import development_pitches as dp
    out: dict[str, dict[str, Any]] = {}
    for col, (cur, pot) in pitches.items():
        gap = pot - cur
        if cur <= dp.PITCH_MIN_CUR or pot < dp.PITCH_MIN_POT or gap < 3.0:
            continue
        kind = "fastball" if col == "fst" else "other"
        key = ("pitch", kind, int(age))
        got = cache.get(key) if cache is not None else None
        if got is None:
            sim = dp.simulate_shares(sets[kind], int(age), 20261213 + 7 * int(age) + (kind == "other"))
            got = (dp.marks(sim), float(sim[min(len(sim) - 1, len(sim) // 2)]))
            if cache is not None:
                cache[key] = got
        shares, s50 = got
        out[col] = {"cur": round(float(cur), 3), "pot": round(float(pot), 3), "share": [round(s, 4) for s in shares],
                    "v": [round(cur + s * gap, 3) for s in shares], "share50": round(s50, 4),
                    "v50": round(cur + s50 * gap, 3)}
    return out


def pitcher_detail(space: Any, table: Any, *, sp: bool, stamina: Optional[float], cur: Mapping[str, float],
                   pot: Mapping[str, float], pbabip: Optional[float], residual_scale: float, now_comp: float,
                   pot_comp: float, age: int, dist: Any, cache: Optional[dict[Any, Any]] = None,
                   split: Optional[Mapping[str, float]] = None, step: float = 5.0) -> Optional[dict[str, Any]]:
    """The projection view of a pitcher prospect's distribution: per-year peak-WAR quantiles (composite through the line
    between today's and potential's stored composite; the last year is ``dist`` itself), each tool's progress at the
    chances the tool view marks, its survival curve and the chance it reaches potential. None for a point mass or when
    the replay does not end on ``dist``'s paths.

    The tools' marks are display only (§7f): each takes the replayed row's share plus its own term
    (``pitcher_tool_split``; the common prior without a league ``split``), curve and ``p_reach`` as ``hitter_tool_detail``
    (``step`` is the league's rating grid). The distribution, WAR, FV and surplus read the rows, not these paths."""
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation.development_paths import RATING_MAX, PathTable
    if dist.is_point_mass or dist.ceiling_war <= dist.floor_war:
        return None
    prog_years = year_progress(table, floor=True, cache=cache)
    if not prog_years or not _same_progress(prog_years[-1], table.progress):
        return None
    comp = _linear_comp(dist.floor_war, now_comp, dist.ceiling_war, pot_comp)
    years: list[dict[str, Any]] = []
    for y, prog in enumerate(prog_years):
        if y == len(prog_years) - 1:
            e: Any = dist
        else:
            sub = PathTable(table.start_age, table.last_age, table.k, (), (), tuple(prog), ())
            e = pdist.pitcher_outcome(space, sub, sp=sp, stamina=stamina, cur=dict(cur), pot=dict(pot), pbabip=pbabip,
                                      bottom="shrunk", residual_scale=residual_scale)
        war = [float(e.quantile(q)) for q in QS]
        years.append({"age": int(age) + y + 1, "war": war, "comp": [round(comp(v), 3) for v in war]})
    tools: dict[str, Any] = {}
    n = table.n
    own = _pitcher_tool_paths(table, split, cache)
    from statsplusplus.evaluation import pitcher_tool_split as pts
    sp_key = tuple(sorted((dict(split) if split else pts.prior_split()).items()))
    for k, t in enumerate(pdist.TOOLS):
        c0, p0 = float(cur[t]), float(max(cur[t], min(RATING_MAX, pot[t])))
        if p0 - c0 >= 1e-9:                  # §7f: the row's share plus the tool's own term, as the hitters' tools
            sc = _sorted_col(cache, ("pitcher_col", id(table), sp_key, k), table, lambda k=k: list(own[k]))
            tools[t] = _tool_marks(sc, c0, p0, step)
            continue
        col = sorted(pr[k] for pr in table.progress)         # no gap left: the row's own progress, as before
        at = [col[min(n - 1, int(n * (1.0 - c)))] for c in CHANCES]
        tools[t] = {"cur": c0, "pot": p0, "share_at": at,
                    "share_curve": survival_curve(col), "p_reach": sum(1 for v in col if v >= 1.0 - 1e-9) / n}
    return {"v": DETAIL_VERSION, "kind": "pitcher", "age": int(age), "peak_age": years[-1]["age"],
            "w0": float(dist.floor_war), "w1": float(dist.ceiling_war), "now_comp": round(now_comp, 3),
            "pot_comp": round(pot_comp, 3), "pot_odds": float(dist.p_at_least(dist.ceiling_war - _POT_SLACK_WAR)),
            "qs": list(QS), "chances": list(CHANCES), "peak_war": years[-1]["war"], "peak_comp": years[-1]["comp"],
            "tools": tools, "years": years}
