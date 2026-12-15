"""Pitch development (finalization §6z5): the rows a league's pitches draw and the share of the gap one pitch closes by the
end of age 25. Display only: pitches never feed WAR, FV or surplus.

Two row sets per age band (17-19, 20-22, 23-25): the fastball and all other pitches pooled. A row is the (growth share,
revision share) of one pitch-year, as the tool rows are (``development_paths``: ``F += g * keep``, ``keep *= 1 + r - g``).
A league's rows come from its own history (``data.pitch_development``), shrunk to the pooled pitches where a set is thin
(the own set is drawn with weight ``n / (n + PITCH_BLEND_N0)``), and a band the league has too little history for reads the
common prior (``development_prior_pitches``). Pure: no I/O, no DB.
"""

from __future__ import annotations

import random
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.evaluation.development_prior_pitches import PITCH_PRIOR

PITCH_BANDS: tuple[tuple[int, int], ...] = ((17, 19), (20, 22), (23, 25))
PITCH_KINDS: tuple[str, ...] = ("fastball", "other")
PITCH_LAST_AGE = 25              # growth years run through age 25, the oldest measured band
PITCH_MIN_CUR = 25.0             # a pitch rated 25 or less is being learned, not developed: no projection
PITCH_MIN_POT = 40.0             # a pitch counts when its potential is at least this
PITCH_MIN_BAND_N = 60            # pitch-years a league needs in a band (all pitches) before its rows replace the prior
PITCH_BLEND_N0 = 50.0            # pitch-years at which a set's own rows weigh as much as the pooled pitches'
PITCH_MAX_ROWS = 100             # rows stored per set (evenly spaced order statistics of the growth share)
PITCH_DRAWS = 4000
CHANCES: tuple[float, ...] = (0.75, 0.25, 0.1)   # the stored marks: 3 in 4 and 1 in 4 (the middle half), 1 in 10

Rows = tuple[tuple[float, float], ...]


def band_label(i: int) -> str:
    lo, hi = PITCH_BANDS[i]
    return f"{lo}-{hi}"


def band_index(age: int) -> int:
    """The band of an age (below 17 reads the first band)."""
    for i, (lo, hi) in enumerate(PITCH_BANDS):
        if age <= hi:
            return i
    return len(PITCH_BANDS) - 1


def thin_rows(pairs: Sequence[tuple[float, float]], m: int = PITCH_MAX_ROWS) -> list[list[float]]:
    """``m`` evenly spaced order statistics of the pairs by growth share (all of them when there are fewer)."""
    s = sorted(pairs)
    n = len(s)
    if n <= m:
        return [[round(g, 4), round(r, 4)] for g, r in s]
    return [[round(s[int((i + 0.5) * n / m)][0], 4), round(s[int((i + 0.5) * n / m)][1], 4)] for i in range(m)]


def row_sets(raw: Optional[Mapping[str, Any]]) -> dict[str, list[list[tuple[Rows, float]]]]:
    """The weighted row mixture of each kind and band: ``{kind: [[(rows, weight), ...] per band]}`` from the league's stored
    pitch rows (``development_rates.json`` ``pitchers.pitches``), or the common prior for a band without enough of its own
    history (and for everything when the league has none). A mixture is a list of (rows, weight) parts drawn by weight."""
    node = (((raw or {}).get("pitchers") or {}).get("pitches") or {}).get("bands") or {}
    parts: dict[str, list[list[tuple[Rows, float]]]] = {k: [] for k in PITCH_KINDS}
    for i in range(len(PITCH_BANDS)):
        label = band_label(i)
        b = node.get(label) or {}
        own = {k: b.get(k) or {} for k in PITCH_KINDS}
        n_all = sum(int(own[k].get("n") or 0) for k in PITCH_KINDS)
        if n_all < PITCH_MIN_BAND_N:
            for k in PITCH_KINDS:
                parts[k].append([(tuple((float(g), float(r)) for g, r in PITCH_PRIOR[label][k][1]), 1.0)])
            continue
        pooled: Rows = tuple((float(g), float(r)) for k in PITCH_KINDS for g, r in (own[k].get("rows") or ()))
        for k in PITCH_KINDS:
            rows_k: Rows = tuple((float(g), float(r)) for g, r in (own[k].get("rows") or ()))
            n_k = int(own[k].get("n") or 0)
            w = n_k / (n_k + PITCH_BLEND_N0) if rows_k else 0.0
            mix = ([(rows_k, w)] if w > 0 else []) + [(pooled, 1.0 - w)]
            parts[k].append(mix)
    return parts


def simulate_shares(sets: Sequence[Sequence[tuple[Rows, float]]], age: int, seed: int, n: int = PITCH_DRAWS) -> list[float]:
    """Sorted shares of the starting gap closed by the end of age ``PITCH_LAST_AGE`` for ``n`` paths of one kind's mixtures
    (``row_sets(raw)[kind]``): each year a row is drawn from the age's band (the engine rule ``F += g keep; keep *= 1 + r - g``).
    A pitcher older than 25 has no development left: every share is 0."""
    if age > PITCH_LAST_AGE:
        return [0.0] * n
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(n):
        f, keep = 0.0, 1.0
        for a in range(max(age, PITCH_BANDS[0][0]), PITCH_LAST_AGE + 1):
            mix = sets[band_index(a)]
            if len(mix) == 1:
                rows = mix[0][0]
            else:
                rows = mix[0][0] if rng.random() < mix[0][1] / (mix[0][1] + mix[1][1]) else mix[1][0]
            g, r = rows[int(rng.random() * len(rows))]
            f += g * keep
            keep *= 1.0 + r - g
        out.append(min(1.0, max(0.0, f)))
    out.sort()
    return out


def marks(shares: Sequence[float]) -> list[float]:
    """The share reached at each of ``CHANCES`` (chance of getting at least this far), non-decreasing as the chance falls."""
    n = len(shares)
    return [float(shares[min(n - 1, int(n * (1.0 - c)))]) for c in CHANCES]
