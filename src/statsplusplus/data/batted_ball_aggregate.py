"""Per-season batted-ball aggregates built from ``plate_appearances`` (#145 slice 7, part A).

Read the raw plate appearances of one regular season, once, and write two small tables that the Advanced tab and the
other batted-ball views read: ``batted_ball_season`` (one row per player and side, COUNTS and SUMS so stints and seasons
combine and every rate is recomputed) and ``batted_ball_league_season`` (the league's thresholds for that season and its
own averages, so an old season stays comparable). Display only: nothing here feeds FV, composite or surplus.

Which rows. Regular season only (``game_type`` 0, the rule ``plate_appearance_reader`` uses). A batted ball is what
``contact_quality.is_batted`` says: a ball in play with a stored exit velocity and launch angle, not a sacrifice bunt.
A plate appearance that is not a batted ball counts in ``pa`` and nothing else. A traded player is one row (rows match
on the player, never on the team). A pitcher's row is the balls he allowed; ``side`` is 'batter' or 'pitcher'.

Thresholds, all league-relative or fixed and recorded per season in ``batted_ball_league_season``:
  * hard hit: the exit velocity the harder-hit ``HARD_HIT_SHARE`` (a quarter) of the league's batted balls reach, taken
    as the value at index ``int((1 - share) * n)`` of the ascending exit velocities. A fixed 95 mph would be a different
    share of balls in every league; the quarter is wide enough that a 100-ball hitter has about 25 events. By
    construction the league's own hard-hit rate is that quarter (``lg_hard`` is about 0.25 in every season, so no league
    line should be drawn for it), and the cut is a different exit velocity in each season. A hard-hit share over several
    seasons is therefore relative to each season's league ("Hard-hit (league's top quarter)"), not a common mph cut. The
    league's average exit velocity (stored) is what moves from season to season.
  * sweet spot: launch angles 8 to 32 degrees inclusive. Checked against the league's own result-by-angle curve on the
    result-by-angle curve: the band holds the angles where a batted ball is worth the most wOBA, and a ball inside it is
    worth several times a ball outside it.
  * ground ball / line drive / fly ball / popup: launch angle under 10, 10 to under 25, 25 to under 50, 50 and over.
  * barrel: a batted ball whose (exit velocity, launch angle) bin has an expected wOBA value, from the league's own
    ``contact_quality`` model, at or above the value at index ``int((1 - BARREL_SHARE) * n)`` of the ascending model values
    of the league's batted balls (the top 7%, about the share of batted balls that MLB's barrels are). It is
    deterministic given the season's rows and needs the model: when the gate failed the barrel columns are NULL.
The expected-wOBA sums and the barrel count exist only when ``contact_quality.validate`` passed for the season;
``sum_woba`` (the same balls as they actually scored) needs only the league's wOBA weights. The model is fitted on the
season it scores, so expected wOBA and the barrel cut are in-sample. A later ingest whose gate fails turns ``barrel_n``
and ``sum_xwoba`` of that season back to NULL: a reader summing over seasons divides only over the seasons that have the
column, with the matching denominator (``season_totals`` does this).

A season with fewer than ``MIN_LEAGUE_BIP`` batted balls is not built (a league that has just started to publish), and
is not looked at again until a count query finds it at the minimum.
``build_season`` replaces one season in one transaction and is idempotent. ``refresh`` rebuilds the seasons whose raw rows
changed (the first run, with the tables empty, builds them all). A season is rebuilt when its rows, the league wOBA weights
it used, the constants above or ``BUILDER_VERSION`` differ from what it was built with (``source_sig``) and is called by ``atbats_ingest`` after a pull. Raw
``plate_appearances`` rows are not pruned here.

The one other writer is a read: ``usable_seasons`` calls ``ensure_current``, which rebuilds a season whose aggregate was built in
another exit-velocity unit than the league's current one (the unit can change with no new rows), so a web request can write these
tables. It rebuilds only a season that already has an aggregate, one at a time per process, waits only briefly for the lock and the
database, never raises, and leaves the season hidden when it fails. The signature is taken before the rows are read, so a row that
arrives during a rebuild makes the next ``refresh`` rebuild that season again.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from statsplusplus import contact_quality as cq
from statsplusplus import exit_velo_unit as evu
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.utils.logging import get_logger

log = get_logger(__name__)

HARD_HIT_SHARE = 0.25
BARREL_SHARE = 0.07
SWEET_LOW, SWEET_HIGH = 8, 32
GB_MAX, LD_MAX, FB_MAX = 10, 25, 50          # launch angle upper bounds (exclusive): ground ball, line drive, fly ball
MIN_LEAGUE_BIP = evu.MIN_BALLS               # 300: batted balls a season needs before any threshold is taken from it (also the fewest the
                                              # exit-velocity unit is detected from, so a built season always has a decided unit)

BUILDER_VERSION = 1                           # bump when the builder's output changes for the same rows and constants

_ROW_SQL = ("SELECT batter_id, pitcher_id, date, result, sac, {ev}, launch_angle, sprint_speed "
            "FROM plate_appearances WHERE year = ? AND game_type = ?")


@dataclass(frozen=True)
class Thresholds:
    hard_ev: float
    sweet_lo: int = SWEET_LOW
    sweet_hi: int = SWEET_HIGH
    barrel_cut: Optional[float] = None


@dataclass
class Counts:
    """One player's season on one side: counts and sums, from which every rate is recomputed."""
    pa: int = 0
    bip: int = 0
    sum_ev: float = 0.0
    max_ev: Optional[float] = None
    hard_n: int = 0
    sweet_n: int = 0
    barrel_n: int = 0
    gb_n: int = 0
    ld_n: int = 0
    fb_n: int = 0
    pu_n: int = 0
    sum_xwoba: float = 0.0
    sum_woba: float = 0.0
    sprint_n: int = 0
    sprint_sum: float = 0.0
    sprint_max: Optional[float] = None


def cut_at(ascending: Sequence[float], share: float) -> float:
    """The value the top ``share`` of the list reaches: index ``int((1 - share) * n)`` of the ascending values."""
    return ascending[min(len(ascending) - 1, int((1 - share) * len(ascending)))]


def launch_class(angle: float) -> str:
    return "gb" if angle < GB_MAX else "ld" if angle < LD_MAX else "fb" if angle < FB_MAX else "pu"


def is_sweet(angle: float, thr: Thresholds) -> bool:
    return thr.sweet_lo <= angle <= thr.sweet_hi


def league_thresholds(batted: Sequence[Mapping[str, Any]]) -> Thresholds:
    """The exit-velocity cut from the league's own batted balls (the barrel cut is added when a model exists)."""
    return Thresholds(hard_ev=float(cut_at(sorted(r["exit_velo"] for r in batted), HARD_HIT_SHARE)))


def aggregate(rows: Iterable[Mapping[str, Any]], thr: Thresholds, model: Optional[cq.ContactModel],
              weights: Optional[Mapping[str, float]]) -> dict[tuple[int, str], Counts]:
    """Counts per (player, side) for the rows of one season. ``model`` None means no expected-wOBA or barrel columns."""
    out: dict[tuple[int, str], Counts] = {}

    def at(pid: Any, side: str) -> Optional[Counts]:
        return out.setdefault((pid, side), Counts()) if pid is not None else None

    for r in rows:
        batter, pitcher = at(r.get("batter_id"), "batter"), at(r.get("pitcher_id"), "pitcher")
        if batter is not None:
            batter.pa += 1
        if pitcher is not None:
            pitcher.pa += 1
        if not cq.is_batted(r):
            continue
        ev, la = float(r["exit_velo"]), float(r["launch_angle"])        # a ball is worked out once, then added to both sides
        hard, sweet, klass = ev >= thr.hard_ev, is_sweet(la, thr), launch_class(la) + "_n"
        expected = (r["_x"] if "_x" in r else model.predict(ev, la)) if model is not None else None
        barrel = expected is not None and thr.barrel_cut is not None and expected >= thr.barrel_cut
        actual = (cq.woba_value(r, weights) or 0.0) if weights is not None else 0.0
        sprint = r.get("sprint_speed")
        for c, is_batter in ((batter, True), (pitcher, False)):
            if c is None:
                continue
            c.bip += 1
            c.sum_ev += ev
            c.max_ev = ev if c.max_ev is None else max(c.max_ev, ev)
            c.hard_n += hard
            c.sweet_n += sweet
            setattr(c, klass, getattr(c, klass) + 1)
            if expected is not None:
                c.sum_xwoba += expected
                c.barrel_n += barrel
            c.sum_woba += actual
            if is_batter and isinstance(sprint, (int, float)) and sprint > 0:
                c.sprint_n += 1
                c.sprint_sum += float(sprint)
                c.sprint_max = float(sprint) if c.sprint_max is None else max(c.sprint_max, float(sprint))
    return out


def _config_sig(weights: Optional[Mapping[str, float]], unit: str = "mph") -> str:
    """A short hash of everything besides the raw rows that decides what a season's rows are: the wOBA weights used,
    the thresholds and minimums, the contact model's bin sizes and shrinkage, the builder version, and the exit-velocity unit
    of the stored values (named only when it is not mph, so an mph league's signature is the one it always had)."""
    parts: dict[str, Any] = {"v": BUILDER_VERSION, "w": dict(sorted(weights.items())) if weights is not None else None,
             "c": [HARD_HIT_SHARE, BARREL_SHARE, SWEET_LOW, SWEET_HIGH, GB_MAX, LD_MAX, FB_MAX, MIN_LEAGUE_BIP,
                   cq.K, cq.EV_BIN, cq.LA_BIN, list(cq.EV_RANGE)]}
    if unit != "mph":
        parts["u"] = unit
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]


def _source_sig(conn: sqlite3.Connection, year: int, weights: Optional[Mapping[str, float]]) -> str:
    """A cheap fingerprint of a season: the count and sums of every stored column the aggregate reads (an in-place
    upsert that changes one moves a sum), then the hash of the weights and constants (``_config_sig``)."""
    n, ev, la, res, sac, sprint, bat, pit, day = conn.execute(
        "SELECT COUNT(*), TOTAL(exit_velo), TOTAL(launch_angle), TOTAL(result), TOTAL(sac), TOTAL(sprint_speed), "
        "TOTAL(batter_id), TOTAL(pitcher_id), TOTAL(CAST(REPLACE(date, '-', '') AS INTEGER)) FROM plate_appearances "
        "WHERE year = ? AND game_type = ?", (year, reader.REGULAR_SEASON)).fetchone()
    unit = reader.league_ev_unit(conn)
    return (f"{n}:{ev:.1f}:{la:.0f}:{res:.0f}:{sac:.0f}:{sprint:.1f}:{bat:.0f}:{pit:.0f}:{day:.0f}:{_config_sig(weights, unit)}"
            + (f":{unit}" if unit != evu.MPH else ""))


def built_unit(source_sig: Optional[str]) -> str:
    """The exit-velocity unit a season's aggregate was built from (its raw values were in this unit before conversion): ``kmh`` when the
    ``source_sig`` ends ``:kmh``, else ``mph`` (an mph league's signature carries no unit, and neither does one built before the unit existed)."""
    return evu.KMH if isinstance(source_sig, str) and source_sig.endswith(":" + evu.KMH) else evu.MPH


_HEAL_LOCK = threading.Lock()                                 # one rebuild at a time per process; the rest wait, then find nothing stale
_HEAL_FAILED: dict[tuple[str, int, str], float] = {}          # (database file, season, unit) -> when its rebuild failed
HEAL_RETRY_SECONDS = 300.0                                    # a failed rebuild is not tried again for this long (no rebuild storm)
HEAL_LOCK_WAIT_SECONDS = 2.0                                  # a reader that cannot take the rebuild lock in this time returns without healing
HEAL_BUSY_MS = 2000                                           # the database lock wait on this path (the connection's own default is 30 s)


def _is_busy(e: sqlite3.OperationalError) -> bool:
    msg = str(e).lower()
    return "locked" in msg or "busy" in msg


def clear_heal_state() -> None:
    """Forget remembered rebuild failures (tests, and a deliberate retry)."""
    with _HEAL_LOCK:
        _HEAL_FAILED.clear()


def _stale_seasons(conn: sqlite3.Connection, unit: str) -> list[int]:
    """Seasons whose aggregate was built in another unit than ``unit``, by one read of the small league table."""
    return [y for y, sig in conn.execute("SELECT year, source_sig FROM batted_ball_league_season ORDER BY year") if built_unit(sig) != unit]


def ensure_current(conn: sqlite3.Connection, league_dir: Optional[Path] = None) -> list[int]:
    """Rebuild, from the raw plate appearances, every season whose aggregate was built in another unit than the league's current one.

    Needed because the unit can change with no new rows: a league built before the unit existed (its aggregate is labelled mph
    but the values are km/h) or an edited ``exit_velo_unit``. Waiting for the next at-bat pull would leave the Statcast views empty
    until a new game is played or 24 hours pass. Only seasons that already have an aggregate are rebuilt (the first build of a season
    stays the ingest's job). Safe to call from any reader:
      * a league whose aggregate is in step costs one read of ``batted_ball_league_season`` and no lock;
      * one rebuild at a time per process (a lock), the state is re-read inside it, so concurrent callers rebuild a season once;
      * a failure is logged, remembered for ``HEAL_RETRY_SECONDS`` and leaves the season hidden; nothing is raised;
      * an in-memory database (no league directory) is never rebuilt.
    Returns the seasons rebuilt by this call."""
    try:
        unit = reader.league_ev_unit(conn)
        if not _stale_seasons(conn, unit):
            return []
        path = reader._db_file(conn)
        if league_dir is None and path is not None:
            league_dir = Path(path).parent
        if league_dir is None or path is None:
            return []
        done: list[int] = []
        if not _HEAL_LOCK.acquire(timeout=HEAL_LOCK_WAIT_SECONDS):       # another request is rebuilding: do not queue behind it, and do not memo
            return []
        try:
            old_busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
            conn.execute(f"PRAGMA busy_timeout = {int(HEAL_BUSY_MS)}")  # a page read never waits the connection's long default on a write lock
            try:
                for year in _stale_seasons(conn, unit):                   # re-read: another caller may have rebuilt it while this one waited
                    key = (path, year, unit)
                    if time.monotonic() - _HEAL_FAILED.get(key, -HEAL_RETRY_SECONDS * 2) < HEAL_RETRY_SECONDS:
                        continue
                    try:
                        if build_season(conn, league_dir, year) is not None:   # None: under the minimum, nothing was built
                            done.append(year)
                    except sqlite3.OperationalError as e:
                        if _is_busy(e):                                   # a transient lock: hidden for now, tried again on the next read, no memo
                            log.info("batted-ball aggregate rebuild for season %s skipped, database busy: %s", year, e)
                            break
                        _HEAL_FAILED[key] = time.monotonic()
                        log.warning("batted-ball aggregate for season %s could not be rebuilt for exit-velocity unit %s: %s", year, unit, e)
                    except Exception as e:                                # the season stays hidden; the page never sees this
                        _HEAL_FAILED[key] = time.monotonic()
                        log.warning("batted-ball aggregate for season %s could not be rebuilt for exit-velocity unit %s: %s", year, unit, e)
            finally:
                conn.execute(f"PRAGMA busy_timeout = {int(old_busy)}")
        finally:
            _HEAL_LOCK.release()
        return done
    except Exception as e:
        log.warning("batted-ball aggregate unit check failed (non-fatal): %s", e)
        return []


def usable_seasons(conn: sqlite3.Connection) -> list[int]:
    """The seasons with an aggregate that is consistent with the league's CURRENT unit, newest first. The aggregate is stored in mph,
    converted when it was built; the live reads (class counts, the Statcast map's balls, the contact model) convert with the current unit.
    A season built in another unit is first rebuilt (``ensure_current``); one that could not be rebuilt is left out here and every reader
    of the aggregate shows nothing for it, never a mixed card. Raises ``sqlite3.OperationalError`` when the table does not exist, as a plain read would."""
    unit = reader.league_ev_unit(conn)
    if _stale_seasons(conn, unit):
        ensure_current(conn)
    return [y for y, sig in conn.execute("SELECT year, source_sig FROM batted_ball_league_season ORDER BY year DESC")
            if built_unit(sig) == unit]


def _enough_batted_balls(conn: sqlite3.Connection, year: int) -> bool:
    """Whether a season has ``MIN_LEAGUE_BIP`` batted balls (the same rule as ``contact_quality.is_batted``), by one count."""
    codes = ",".join(str(c) for c in sorted(cq.IN_PLAY))
    n = conn.execute(
        f"SELECT COUNT(*) FROM plate_appearances WHERE year = ? AND game_type = ? AND exit_velo > 0 AND launch_angle IS NOT NULL "
        f"AND result IN ({codes}) AND NOT (COALESCE(sac, 0) <> 0 AND result = 4)", (year, reader.REGULAR_SEASON)).fetchone()[0]
    return bool(n >= MIN_LEAGUE_BIP)


_PLAYER_COLS = ("year", "player_id", "side", "pa", "bip", "sum_ev", "max_ev", "hard_n", "sweet_n", "barrel_n", "gb_n", "ld_n",
                "fb_n", "pu_n", "sum_xwoba", "sum_woba", "sprint_n", "sprint_sum", "sprint_max")


def _player_row(year: int, pid: int, side: str, c: Counts, have_model: bool, have_weights: bool) -> tuple[Any, ...]:
    batter = side == "batter"
    return (year, pid, side, c.pa, c.bip, c.sum_ev, c.max_ev, c.hard_n, c.sweet_n, c.barrel_n if have_model else None,
            c.gb_n, c.ld_n, c.fb_n, c.pu_n, c.sum_xwoba if have_model else None, c.sum_woba if have_weights else None,
            c.sprint_n if batter else None, c.sprint_sum if batter else None, c.sprint_max if batter else None)


def build_season(conn: sqlite3.Connection, league_dir: Path, year: int) -> Optional[dict[str, Any]]:
    """Recompute one season and replace its rows in one transaction. None (and no rows) below ``MIN_LEAGUE_BIP``."""
    started = time.perf_counter()
    weights = reader.load_league_woba(league_dir)
    w = weights.weights if weights is not None else None
    sig = _source_sig(conn, year, w)             # taken BEFORE the rows are read: a row that lands in between makes the next refresh rebuild, never a stale sig on newer rows
    cur = conn.execute(_ROW_SQL.format(ev=reader.ev_select(conn)), (year, reader.REGULAR_SEASON))
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    batted = [r for r in rows if cq.is_batted(r)]
    if len(batted) < MIN_LEAGUE_BIP:
        with conn:
            conn.execute("DELETE FROM batted_ball_season WHERE year = ?", (year,))
            conn.execute("DELETE FROM batted_ball_league_season WHERE year = ?", (year,))
        return None
    thr = league_thresholds(batted)
    model: Optional[cq.ContactModel] = None
    gate_ok, gate_reason, n_train, n_test, r2 = False, "no league wOBA weights", None, None, None
    if w is not None:
        gate = cq.validate(batted, w)
        gate_ok, gate_reason, n_train, n_test, r2 = gate.passed, gate.reason, gate.n_train, gate.n_test, gate.r2
        if gate_ok:
            model = cq.fit(batted, w)
            for r in batted:                                    # the model's value of each ball, worked out once
                r["_x"] = model.predict(r["exit_velo"], r["launch_angle"])
            thr = Thresholds(hard_ev=thr.hard_ev, barrel_cut=float(cut_at(sorted(r["_x"] for r in batted), BARREL_SHARE)))
    counts = aggregate(rows, thr, model, w)
    batter_side = [c for (pid, side), c in counts.items() if side == "batter"]
    bip = sum(c.bip for c in batter_side)
    pa = sum(c.pa for c in batter_side)

    def rate(total: float) -> Optional[float]:
        return total / bip if bip else None

    sprint_n = sum(c.sprint_n for c in batter_side)
    league = (year, pa, bip, thr.hard_ev, HARD_HIT_SHARE, thr.sweet_lo, thr.sweet_hi, GB_MAX, LD_MAX, FB_MAX,
              thr.barrel_cut, BARREL_SHARE if model is not None else None, int(gate_ok), gate_reason, n_train, n_test, r2,
              rate(sum(c.sum_ev for c in batter_side)), rate(sum(c.hard_n for c in batter_side)),
              rate(sum(c.sweet_n for c in batter_side)), rate(sum(c.barrel_n for c in batter_side)) if model else None,
              rate(sum(c.gb_n for c in batter_side)), rate(sum(c.ld_n for c in batter_side)),
              rate(sum(c.fb_n for c in batter_side)), rate(sum(c.pu_n for c in batter_side)),
              rate(sum(c.sum_xwoba for c in batter_side)) if model else None,
              rate(sum(c.sum_woba for c in batter_side)) if w is not None else None,
              sum(c.sprint_sum for c in batter_side) / sprint_n if sprint_n else None,
              sig, datetime.now(timezone.utc).isoformat())
    with conn:                                   # one transaction: a reader never sees half a season
        conn.execute("DELETE FROM batted_ball_season WHERE year = ?", (year,))
        conn.execute("DELETE FROM batted_ball_league_season WHERE year = ?", (year,))
        conn.executemany(f"INSERT INTO batted_ball_season ({', '.join(_PLAYER_COLS)}) VALUES ({', '.join('?' * len(_PLAYER_COLS))})",
                         [_player_row(year, pid, side, c, model is not None, w is not None) for (pid, side), c in counts.items()])
        conn.execute(f"INSERT INTO batted_ball_league_season ({', '.join(LEAGUE_COLS)}) VALUES ({', '.join('?' * len(LEAGUE_COLS))})", league)
    summary = {"year": year, "pa": pa, "bip": bip, "players": len(counts), "gate_passed": gate_ok,
               "seconds": round(time.perf_counter() - started, 2)}
    log.info("batted-ball aggregate %s", summary)
    return summary


LEAGUE_COLS = ("year", "pa", "bip", "hard_ev_cut", "hard_share", "sweet_lo", "sweet_hi", "gb_max", "ld_max", "fb_max",
               "barrel_value_cut", "barrel_share", "gate_passed", "gate_reason", "gate_n_train", "gate_n_test", "gate_r2",
               "lg_ev", "lg_hard", "lg_sweet", "lg_barrel", "lg_gb", "lg_ld", "lg_fb", "lg_pu", "lg_xwoba_con", "lg_woba_con",
               "lg_sprint", "source_sig", "built_at")


def seasons_to_build(conn: sqlite3.Connection, league_dir: Path) -> list[int]:
    """Seasons with regular-season rows whose aggregate is missing or was built from other rows, weights or constants.
    A season still under the minimum with no aggregate is skipped after one count."""
    have = dict(conn.execute("SELECT year, source_sig FROM batted_ball_league_season").fetchall())
    seasons = [r[0] for r in conn.execute(
        "SELECT DISTINCT year FROM plate_appearances WHERE game_type = ? AND year IS NOT NULL ORDER BY year",
        (reader.REGULAR_SEASON,))]
    league = reader.load_league_woba(league_dir)
    w = league.weights if league is not None else None
    return [y for y in seasons if (y in have or _enough_batted_balls(conn, y)) and have.get(y) != _source_sig(conn, y, w)]


def refresh(conn: sqlite3.Connection, league_dir: Path) -> list[int]:
    """Rebuild the seasons that changed; returns the seasons that were built (a first run builds every one)."""
    built = []
    for year in seasons_to_build(conn, league_dir):
        try:
            if build_season(conn, league_dir, year) is not None:
                built.append(year)
        except Exception as e:                      # one bad season does not block the later ones; it is retried on the next call
            log.warning("batted-ball aggregate for season %s failed (will retry): %s", year, e)
    return built


_SUM_COLS = ("pa", "bip", "sum_ev", "hard_n", "sweet_n", "gb_n", "ld_n", "fb_n", "pu_n", "sprint_n", "sprint_sum")


def season_totals(conn: sqlite3.Connection, player_id: int, side: str, years: Optional[Sequence[int]] = None) -> dict[str, Any]:
    """One player's rows summed over seasons, with the denominators the NULL columns need.

    ``bip`` covers every season. ``xwoba_bip`` and ``barrel_bip`` are the batted balls of only the seasons whose model
    columns are present (their gate passed), and ``woba_bip`` of the seasons that have ``sum_woba``: divide
    ``sum_xwoba`` and ``barrel_n`` by those, never by ``bip``. A column with no season present is None.
    """
    where, args = _totals_where(side, years)
    row = conn.execute(f"SELECT {_TOTALS_SELECT} FROM batted_ball_season WHERE player_id = ? AND {where}", [player_id, *args]).fetchone()
    return dict(zip(_TOTALS_KEYS, row))


def season_totals_by_player(conn: sqlite3.Connection, side: str, years: Optional[Sequence[int]] = None,
                            min_bip: int = 0) -> dict[int, dict[str, Any]]:
    """``season_totals`` for every player on one side in a single query (``{player_id: totals}``), players under ``min_bip`` left out."""
    where, args = _totals_where(side, years)
    rows = conn.execute(f"SELECT player_id, {_TOTALS_SELECT} FROM batted_ball_season WHERE {where} "
                        f"GROUP BY player_id HAVING SUM(bip) >= ?", [*args, min_bip]).fetchall()
    return {r[0]: dict(zip(_TOTALS_KEYS, r[1:])) for r in rows}


_TOTALS_KEYS = [*_SUM_COLS, "sum_xwoba", "xwoba_bip", "barrel_n", "barrel_bip", "sum_woba", "woba_bip", "max_ev"]
_TOTALS_SELECT = (", ".join(f"SUM({c}) AS {c}" for c in _SUM_COLS)
                  + ", SUM(sum_xwoba) AS sum_xwoba, SUM(CASE WHEN sum_xwoba IS NOT NULL THEN bip END) AS xwoba_bip, "
                  "SUM(barrel_n) AS barrel_n, SUM(CASE WHEN barrel_n IS NOT NULL THEN bip END) AS barrel_bip, "
                  "SUM(sum_woba) AS sum_woba, SUM(CASE WHEN sum_woba IS NOT NULL THEN bip END) AS woba_bip, MAX(max_ev) AS max_ev")


def _totals_where(side: str, years: Optional[Sequence[int]]) -> tuple[str, list[Any]]:
    """``years`` None is every season; an empty list is no season (so no row)."""
    where = "side = ?"
    args: list[Any] = [side]
    if years is not None:
        where += f" AND year IN ({','.join('?' * len(years))})"
        args += list(years)
    return where, args
