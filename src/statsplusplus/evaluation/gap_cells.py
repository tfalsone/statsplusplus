"""Development rows conditioned on age band x gap tercile (arm G, finalization STATUS 3ss / 3yy): pure computation.

Every prospect's growth and potential-revision shares are drawn from the cell of his age band (``PITCHER_JOINT_BANDS``) and
the tercile of his remaining gap, at the drawn row's rank. Ratings: the hitters' bat unit, banded by the composite gap at the
cycle start (``ceiling_score - composite_score``); the pitchers' stuff, movement tool and control, each banded by its own
gap in rating points. The tercile edges and each band's representative gap are fixed for every league: the tertiles and
medians of the pooled vMLB + PPL starting gaps (``development_prior_cells.GAP_CELL_PRIOR``).

A cell's marginal (``build_cells``) is the gap-weighted mixture of the league's own observations (weight
``w = S / (S + DEVELOPMENT_BLEND_S0)``, S = the league's measured seasons of the type, D1) and the stored observations of the
prior's source leagues other than this league (weight ``1 - w``). A source with fewer than ``DEVELOPMENT_MIN_PLAYERS``
distinct players in the cell is dropped from the mixture; with neither, the cell is absent and the age-only row is drawn.
Stored as ``GAP_CELL_N_Q`` equally spaced quantiles (the shape ``pitcher_dist.gap_revision_tables`` reads).

No I/O: the observations come from ``data.gap_cells``.
"""

from __future__ import annotations

import base64
import struct
import zlib
from collections import defaultdict
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (
    DEVELOPMENT_BLEND_S0, DEVELOPMENT_MIN_PLAYERS, GAP_CELL_N_Q, GAP_CELL_TRIM, PITCHER_JOINT_BANDS,
)
from statsplusplus.evaluation.development import gap_band

# (pid, age, band gap, revision share, weight gap, growth share): one player-year of one rating.
Obs = tuple[int, int, float, float, float, float]
KINDS: tuple[tuple[str, tuple[str, ...]], ...] = (("hitter", ("bat",)), ("pitcher", ("stuff", "movement", "control")))
_REC = struct.Struct("<ibdddd")


def trim(rows: Sequence[tuple[int, int, float, float, float, float]]) -> list[Obs]:
    """``rows``: (pid, age, band gap, revision share, growth share, weight gap). Drops the top ``GAP_CELL_TRIM`` of growth
    shares per age (as the rows do) and returns ``Obs`` (growth share last)."""
    by: dict[int, list[Any]] = defaultdict(list)
    for r in rows:
        by[r[1]].append(r)
    out: list[Obs] = []
    for xs in by.values():
        xs.sort(key=lambda r: r[4])
        k = int(len(xs) * GAP_CELL_TRIM)
        out += [(r[0], r[1], r[2], r[3], r[5], r[4]) for r in (xs[: len(xs) - k] if k else xs)]
    return out


def weighted_quantiles(pts: Sequence[tuple[float, float]], n: int) -> list[float]:
    """``n`` equally spaced quantiles (mid-levels) of weighted values ``(value, weight)``."""
    s = sorted(pts)
    tot = sum(w for _, w in s)
    out, acc, i = [], 0.0, 0
    for k in range(n):
        lvl = (k + 0.5) / n * tot
        while i < len(s) - 1 and acc + s[i][1] < lvl:
            acc += s[i][1]
            i += 1
        out.append(round(s[i][0], 6))
    return out


def build_cells(own: Optional[Sequence[Obs]], prior: Sequence[Obs], edges: Sequence[float], w: float,
                bands: Sequence[tuple[int, int]] = PITCHER_JOINT_BANDS, val: int = 3) -> dict[str, list[float]]:
    """The cells of one rating: key ``"<lo>-<hi>|<gap band>"`` -> quantiles of value ``val`` (3 revision, 5 growth)."""
    cells: dict[str, list[float]] = {}
    for lo, hi in bands:
        for b in range(len(edges) + 1):
            sel_o = [x for x in (own or []) if lo <= x[1] <= hi and gap_band(x[2], edges) == b]
            sel_p = [x for x in prior if lo <= x[1] <= hi and gap_band(x[2], edges) == b]
            no, np_ = len({x[0] for x in sel_o}), len({x[0] for x in sel_p})
            wo = w if no >= DEVELOPMENT_MIN_PLAYERS else 0.0
            wp = 1.0 - wo if np_ >= DEVELOPMENT_MIN_PLAYERS else 0.0
            if no >= DEVELOPMENT_MIN_PLAYERS and np_ < DEVELOPMENT_MIN_PLAYERS:
                wo = 1.0
            if wo + wp <= 0:
                continue
            pts: list[tuple[float, float]] = []
            for sel, ww in ((sel_o, wo), (sel_p, wp)):
                if ww <= 0:
                    continue
                tg = sum(x[4] for x in sel)
                pts += [(x[val], ww * x[4] / tg) for x in sel]
            cells[f"{lo}-{hi}|{b}"] = weighted_quantiles(pts, GAP_CELL_N_Q)
    return cells


def pack_obs(obs: Sequence[Obs]) -> str:
    """Observations as a compressed base64 string (the stored prior's format; exact doubles)."""
    return base64.b64encode(zlib.compress(b"".join(_REC.pack(*x) for x in obs), 9)).decode("ascii")


def unpack_obs(s: str) -> list[Obs]:
    raw = zlib.decompress(base64.b64decode(s))
    return [(int(p), int(a), g, r, w, gr) for p, a, g, r, w, gr in _REC.iter_unpack(raw)]


def prior_obs(prior: Mapping[str, Any], leagues: Sequence[str], slot: str) -> list[Obs]:
    """The stored observations of ``slot`` of the named source leagues, in that order."""
    out: list[Obs] = []
    for lg in leagues:
        s = (prior["obs"].get(lg) or {}).get(slot)
        if s:
            out += unpack_obs(s)
    return out


def gap_cells_node(own: Mapping[str, Sequence[Obs]], seasons: Mapping[str, int], prior: Mapping[str, Any],
                   source: Optional[str]) -> dict[str, Any]:
    """The league's ``gap_revision`` node (per type: edges, representative gaps, revision and growth cells, own weight).

    ``own``: the league's trimmed observations per rating (``data.gap_cells.measure_obs``); ``seasons``: its measured
    seasons per type; ``source``: the prior's source league this league is (its own observations are then not in the
    prior: leave-one-out), or None (every source league is the prior)."""
    others = [s["league"] for s in prior["leagues"] if s["league"] != source]
    node: dict[str, Any] = {}
    for kind, slots in KINDS:
        S = int(seasons.get(kind, 0))
        w = S / (S + DEVELOPMENT_BLEND_S0) if S else 0.0
        cells, gcells = [], []
        for s in slots:
            p = prior_obs(prior, others, s)
            cells.append(build_cells(own.get(s), p, prior["edges"][s], w))
            gcells.append(build_cells(own.get(s), p, prior["edges"][s], w, val=5))
        node[kind] = {"edges": [list(prior["edges"][s]) for s in slots], "rep": [list(prior["rep"][s]) for s in slots],
                      "cells": cells, "growth_cells": gcells,
                      "units": "composite points" if kind == "hitter" else "rating points (20-80)", "w_own": w}
    node["prior_version"] = int(prior["version"])
    node["source"] = source
    return node
