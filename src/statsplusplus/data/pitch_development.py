"""Pitch development rows of one league (finalization §6z5), measured from its ``ratings_history``.

Display only: pitches never feed WAR, FV or surplus. Same cycles, noise correction and exclusions as the tool rows
(``data.development_rates``: quiet-period cycles, no engine switch, released players kept as stalled), applied to each pitch
on its own: a pitch counts when its potential is at least ``PITCH_MIN_POT`` and its current rating is above
``PITCH_MIN_CUR`` (a pitch being learned has no development signal). One cycle per player-season (the earliest) so a player's
overlapping cycles are not counted twice; the top 1 % of growth shares per age band are dropped. Two row sets per band:
the fastball and all other pitches pooled; each row is one pitch-year's (growth share, revision share) of its gap per year.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Collection, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data.development_rates import _PITCHER_ROLES, _History, _Kind, _R, cycle_season
from statsplusplus.evaluation.development_pitches import (
    PITCH_BANDS, PITCH_MIN_CUR, PITCH_MIN_POT, band_index, band_label, thin_rows,
)
from statsplusplus.models.development import DevObs, MeasureSpec

PITCH_COLUMNS = ("fst", "snk", "sld", "crv", "chg", "splt", "cutt", "cir_chg", "scr", "frk", "kncrv", "knbl")
PITCH_ROWS_VERSION = 1
_PITCH = _Kind("pitch", "rating_points", 3.0, (6.0, 10.0), ("rating",))
_SPEC = MeasureSpec(min_n=15, trim_top=0.01, closure_last_age=26)


class _PitchHistory(_History):
    """Snapshots of ONE pitch (current and potential; a pitch a pitcher does not throw reads 20) of the pitchers."""

    def __init__(self, conn: sqlite3.Connection, col: str, scale: str,
                 switch_pairs: Optional[Collection[tuple[str, str]]] = None) -> None:
        self.conn, self.kind, self.scale = conn, _PITCH, scale
        roles = ",".join(str(r) for r in _PITCHER_ROLES)
        self.dob = {int(r[0]): str(r[1]) for r in conn.execute(
            f"SELECT player_id, date_of_birth FROM players WHERE role IN ({roles}) AND date_of_birth IS NOT NULL")}
        self.snaps = {}
        try:
            rows = conn.execute(
                f"""SELECT h.snapshot_date, h.player_id, h.{col}, h.pot_{col} FROM ratings_history h
                    JOIN players p USING(player_id) WHERE p.role IN ({roles}) AND p.date_of_birth IS NOT NULL""").fetchall()
        except sqlite3.OperationalError:       # a history without this pitch's columns
            rows = []
        for d, pid, cur, pot in rows:
            c = norm_continuous(cur, scale) or 20.0
            p = norm_continuous(pot, scale) or 20.0
            self.snaps.setdefault(str(d), {})[int(pid)] = _R(c, p, (c,), (p,))
        self.dates = sorted(self.snaps)
        self._regular, self._pa, self._frame = {}, {}, {}
        self.switches = self._detect_switches(switch_pairs) if len(self.dates) >= 2 else []
        self.switch_pairs = {(s.start, s.end) for s in self.switches}


def _pitch_years(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                 switch_pairs: Optional[Collection[tuple[str, str]]]) -> list[tuple[str, int, float, float]]:
    """``(column, age, growth share, revision share)`` of every kept pitch-year (annual shares of the pitch's own gap)."""
    seasons = [cycle_season(conn, *c) for c in cycles]
    order = sorted(range(len(cycles)), key=lambda i: cycles[i][0])
    out: list[tuple[str, int, float, float]] = []
    for col in PITCH_COLUMNS:
        hist = _PitchHistory(conn, col, scale, switch_pairs)
        if len(hist.dates) < 2:
            continue
        noise = hist.noise_model(_SPEC)
        keep: dict[tuple[int, int], int] = {}
        for i in order:
            for pid in hist.snaps.get(cycles[i][0], {}):
                keep.setdefault((pid, seasons[i]), i)
        for i, (d0, d1) in enumerate(cycles):
            if d0 not in hist.snaps or d1 not in hist.snaps:
                continue
            s0 = hist.snaps[d0]
            obs: list[DevObs] = hist.observations(d0, d1, _SPEC, noise, i)
            for x in obs:
                r0 = s0[x.pid]
                if (not 17 <= x.age <= 25 or r0.p < PITCH_MIN_POT or r0.c <= PITCH_MIN_CUR or x.gap <= 0
                        or keep.get((x.pid, seasons[i])) != i):
                    continue
                out.append((col, x.age, x.grow / x.gap / x.years, x.cut / x.gap / x.years))
    return out


def measure_pitches(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                    switch_pairs: Optional[Collection[tuple[str, str]]]) -> dict[str, Any]:
    """The league's pitch rows over the usable ``cycles`` of the pitcher measurement: ``{"version", "bands": {"17-19":
    {"n", "fastball": {"n", "rows"}, "other": {"n", "rows"}}, ...}}``; ``n`` counts pitch-years. Empty ``bands`` without
    usable history."""
    years = _pitch_years(conn, scale=scale, cycles=cycles, switch_pairs=switch_pairs)
    bands: dict[str, Any] = {}
    for b in range(len(PITCH_BANDS)):
        sel = sorted((y for y in years if band_index(y[1]) == b), key=lambda y: y[2])
        sel = sel[: len(sel) - int(len(sel) * _SPEC.trim_top)]            # top 1 % of growth shares dropped
        if not sel:
            continue
        node: dict[str, Any] = {"n": len(sel)}
        for kind, fast in (("fastball", True), ("other", False)):
            pairs = [(y[2], y[3]) for y in sel if (y[0] == "fst") == fast]
            node[kind] = {"n": len(pairs), "rows": thin_rows(pairs)}
        bands[band_label(b)] = node
    return {"version": PITCH_ROWS_VERSION, "bands": bands}
