"""Measurement of the gap-cell observations (arm G, finalization STATUS 3ss / 3yy) and the league's stored cells.

``measure_obs`` reads the league's ``ratings_history`` over the clean cycles its development rates use: per player-year of
each rating the annual growth and potential-revision shares of the gap (``grow / gap / years``, ``cut / gap / years``), the
gap the cell bands on and the gap the mixture weighs by. ``ensure_gap_cells`` builds the league's ``gap_revision`` node
(``evaluation.gap_cells.gap_cells_node``) and stores it in ``development_rates.json`` when it is missing or stale; the
validation step calls it after the rates (as ``_ensure_pitcher_rows``), so ``fv_calc`` reads stored cells.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.data import development_rates as dr
from statsplusplus.evaluation.development import source_league
from statsplusplus.evaluation.gap_cells import Obs, gap_cells_node, trim
from statsplusplus.models.development import MeasureSpec


def movement_tool_of(tool_weights: Optional[Mapping[str, Any]]) -> str:
    """The league's pitcher movement tool as the cells name it (``hra`` or ``movement``)."""
    space = (tool_weights or {}).get("pitcher_run_space") or {}
    mt = space.get("movement_tool")
    return str(mt) if mt in ("hra", "movement") else "movement"


def measure_obs(conn: sqlite3.Connection, raw: Mapping[str, Any], *, scale: str, woba_fit: Optional[Sequence[float]],
                movement_tool: str) -> tuple[dict[str, list[Obs]], dict[str, int]]:
    """Per rating (``bat``, ``stuff``, ``movement``, ``control``) the league's trimmed observations, and the measured
    seasons per type (``hitter``, ``pitcher``). A type whose stored rates are not learned contributes nothing."""
    pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=woba_fit)
    out: dict[str, list[Obs]] = {}
    seasons: dict[str, int] = {}
    spec = MeasureSpec()
    hn = raw.get("hitters") or {}
    if hn.get("status") == "learned":
        cycles = [(c["start"], c["end"]) for c in hn["cycles"]]
        c = dr.collect(conn, dr.HITTER, scale=scale, woba_fit=woba_fit, spec=spec, cycles=cycles, switch_pairs=pairs)
        comp: dict[str, dict[int, Optional[float]]] = {}
        rows = []
        for x in c.obs:
            d0 = c.cycles[x.cycle][0]
            if d0 not in comp:
                comp[d0] = {int(p): (None if cs is None or cl is None else float(cl) - float(cs)) for p, cs, cl in conn.execute(
                    "SELECT player_id, composite_score, ceiling_score FROM ratings_history WHERE snapshot_date=?", (d0,))}
            g = comp[d0].get(x.pid)
            if g is None or x.gap <= 0:
                continue
            rows.append((x.pid, x.age, max(0.0, g), x.cut / x.gap / x.years, x.grow / x.gap / x.years, x.gap))
        out["bat"] = trim(rows)
        seasons["hitter"] = len(set(c.seasons))
    pn = raw.get("pitchers") or {}
    if pn.get("status") == "learned":
        c = dr.collect(conn, dr.PITCHER, scale=scale, spec=spec, switch_pairs=pairs)
        for slot, tool in (("stuff", "stuff"), ("movement", movement_tool), ("control", "control")):
            obs, _ = dr.collect_tool(conn, tool, scale=scale, cycles=c.cycles, switch_pairs=pairs, spec=spec)
            out[slot] = trim([(x.pid, x.age, x.gap, x.cut / x.gap / x.years, x.grow / x.gap / x.years, x.gap)
                              for x in obs if x.gap > 0])
        seasons["pitcher"] = len(set(c.seasons))
    return out, seasons


def prior_source(raw: Mapping[str, Any], prior: Mapping[str, Any]) -> Optional[str]:
    """The prior's source league this league is (matched by the stored hitter, else pitcher, cycles), or None."""
    for kind, key in (("hitter", "hitters"), ("pitcher", "pitchers")):
        src = source_league(raw.get(key) or {}, {"sources": [{"league": s["league"], "cycles": s["cycles"][kind]}
                                                             for s in prior["leagues"]]})
        if src:
            return src
    return None


def cells_fingerprint(raw: Mapping[str, Any], prior: Mapping[str, Any], *, scale: str,
                      woba_fit: Optional[Sequence[float]], movement_tool: str) -> str:
    """What the stored cells depend on: the rates' cycles and status per type, the prior's version, the scale, the
    tool -> wOBA fit and the movement tool."""
    key: dict[str, Any] = {k: {"status": (raw.get(k) or {}).get("status"), "cycles": (raw.get(k) or {}).get("cycles")}
           for k in ("hitters", "pitchers")}
    key.update(prior_version=prior["version"], scale=scale, woba_fit=list(woba_fit) if woba_fit else None,
               movement_tool=movement_tool, rates_version=raw.get("rates_version"))
    return hashlib.sha256(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()[:16]


def gap_cells(conn: sqlite3.Connection, raw: Mapping[str, Any], *, scale: str, woba_fit: Optional[Sequence[float]],
              tool_weights: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """The league's ``gap_revision`` node, measured now (with its fingerprint)."""
    from statsplusplus.evaluation.development_prior_cells import GAP_CELL_PRIOR
    mt = movement_tool_of(tool_weights)
    own, seasons = measure_obs(conn, raw, scale=scale, woba_fit=woba_fit, movement_tool=mt)
    node = gap_cells_node(own, seasons, GAP_CELL_PRIOR, prior_source(raw, GAP_CELL_PRIOR))
    node["fingerprint"] = cells_fingerprint(raw, GAP_CELL_PRIOR, scale=scale, woba_fit=woba_fit, movement_tool=mt)
    return node


def cells_current(raw: Mapping[str, Any], *, scale: str, woba_fit: Optional[Sequence[float]],
                  tool_weights: Optional[Mapping[str, Any]]) -> bool:
    """True when the stored ``gap_revision`` node was built from the inputs the league has now."""
    from statsplusplus.evaluation.development_prior_cells import GAP_CELL_PRIOR
    node = raw.get("gap_revision")
    return isinstance(node, dict) and node.get("fingerprint") == cells_fingerprint(
        raw, GAP_CELL_PRIOR, scale=scale, woba_fit=woba_fit, movement_tool=movement_tool_of(tool_weights))
