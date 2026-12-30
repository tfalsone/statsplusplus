"""League-internal contact quality: expected wOBA of a batted ball from exit velocity and launch angle (#145 slice 4).

Pure: no database, files or global state. Display only; nothing here feeds FV, composite or surplus.

``fit(rows, weights)`` bins the league's own batted balls by exit velocity (5 mph) and launch angle (6 degrees) and takes
each bin's mean wOBA value (a single 0.9, a home run 2.0 ... the league's own linear weights, as in ``rolling_stats``).
A bin keeps n / (n + K) of its own mean (K fixed below) and takes the rest from a prior: the mean of its eight
neighbouring bins, itself shrunk toward the league mean by the same K (so a lone ball next door is one ball, not a
trend). With no neighbours the prior is the league mean. ``validate`` is the gate: it fits on the earlier part of the
season by date and checks that the later part's wOBA on contact is predicted better than the league mean. It is a
guardrail, not proof: a constant baseline cannot tell a right result-code mapping from a wrong one that happens to keep
the same ranking. Nothing is tuned to maximize it: the bin sizes, K and the split are fixed here, and R-squared and
bias are only reported.

Sprint speed is not used: see ``docs/client_reference.md`` for the check that decided it. Rows are mappings with
``exit_velo``, ``launch_angle``, ``result``, ``sac`` and ``date`` (the ``plate_appearances`` columns).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

from statsplusplus.rolling_stats import RESULT_CODES

EV_BIN = 5.0                  # mph
LA_BIN = 6.0                  # degrees
EV_RANGE = (40.0, 120.0)      # exit velocities outside are counted in the end bins
LA_LIMIT = 90.0
K = 20                        # shrinkage: a bin with n balls keeps n / (n + K) of its own mean, and so does a prior
TRAIN_FRACTION = 0.6          # share of the season's batted balls, by whole dates, used to fit in the gate
MIN_TRAIN, MIN_TEST = 1000, 300
# outcome codes that put the ball in play (at-bat outcomes that are not strikeouts), from the one result table
IN_PLAY = frozenset(c for c, e in RESULT_CODES.items() if e["ab"] and not e["k"])

Bin = tuple[int, int]


def is_batted(row: Mapping[str, Any]) -> bool:
    """A ball in play with a stored velocity and angle. A sacrifice hit (a flagged ground out) is a bunt and is not."""
    ev, la = row.get("exit_velo"), row.get("launch_angle")
    if row.get("result") not in IN_PLAY or not isinstance(ev, (int, float)) or ev <= 0 or la is None:
        return False
    return not (row.get("sac") and row.get("result") == 4)


def woba_value(row: Mapping[str, Any], weights: Mapping[str, float]) -> Optional[float]:
    """The wOBA value of a batted ball (its linear weight; an out is 0), or None when it is not one."""
    if not is_batted(row):
        return None
    key = RESULT_CODES[row["result"]]["w"]
    return float(weights[key]) if key else 0.0


def bin_of(exit_velo: float, launch_angle: float) -> Bin:
    ev = min(max(exit_velo, EV_RANGE[0]), EV_RANGE[1] - 1e-9)
    la = min(max(launch_angle, -LA_LIMIT), LA_LIMIT)
    return int(ev // EV_BIN), int(la // LA_BIN)


@dataclass
class ContactModel:
    league_mean: float
    n: int
    cells: dict[Bin, tuple[int, float]]          # bin -> (balls, summed wOBA value)

    def _prior(self, b: Bin) -> float:
        """The neighbours' mean, shrunk toward the league mean by K (no neighbours: the league mean)."""
        n, total = 0, 0.0
        for de in (-1, 0, 1):
            for dl in (-1, 0, 1):
                if (de or dl) and (b[0] + de, b[1] + dl) in self.cells:
                    c = self.cells[(b[0] + de, b[1] + dl)]
                    n, total = n + c[0], total + c[1]
        return (total + K * self.league_mean) / (n + K)

    def _value(self, b: Bin) -> float:
        n, total = self.cells.get(b, (0, 0.0))
        return (total + K * self._prior(b)) / (n + K)

    def bin_value(self, b: Bin) -> float:
        """The model's expected wOBA value of a ball in bin ``b`` (shrunk toward its neighbours), for readers that draw the bins."""
        return self._value(b)

    def bin_counts(self) -> dict[Bin, int]:
        """The league's balls in each bin the model was fit on (a copy)."""
        return {b: n for b, (n, _) in self.cells.items()}

    def predict(self, exit_velo: float, launch_angle: float) -> float:
        """Expected wOBA value of a ball hit this hard at this angle."""
        return self._value(bin_of(exit_velo, launch_angle))

    def total_actual(self) -> float:
        """The summed wOBA value of the balls the model was fit on, as they were actually worth."""
        return sum(total for _, total in self.cells.values())

    def total_expected(self) -> float:
        """The same balls summed at the model's value for each: what the league reference of a contact-quality figure
        swaps in for ``total_actual``. It differs from it because a bin's value is shrunk toward its neighbours."""
        return sum(n * self._value(b) for b, (n, _) in self.cells.items())


def fit(rows: Iterable[Mapping[str, Any]], weights: Mapping[str, float]) -> ContactModel:
    cells: dict[Bin, tuple[int, float]] = {}
    n, grand = 0, 0.0
    for r in rows:
        v = woba_value(r, weights)
        if v is None:
            continue
        b = bin_of(r["exit_velo"], r["launch_angle"])
        c = cells.get(b, (0, 0.0))
        cells[b] = (c[0] + 1, c[1] + v)
        n, grand = n + 1, grand + v
    return ContactModel(league_mean=grand / n if n else 0.0, n=n, cells=cells)


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reason: str
    n_train: int
    n_test: int
    mse_model: Optional[float]
    mse_baseline: Optional[float]    # the league mean of the training part as the predictor
    r2: Optional[float]              # 1 - SSE / total variation of the later part
    bias: Optional[float]            # mean(predicted - actual) on the later part


def split_by_date(rows: Iterable[Mapping[str, Any]], fraction: float = TRAIN_FRACTION):
    """(earlier, later): whole dates, the earlier part holding about ``fraction`` of the rows."""
    ordered = sorted(rows, key=lambda r: r["date"])
    target, cut = fraction * len(ordered), 0
    while cut < len(ordered) and (cut < target or (cut > 0 and ordered[cut]["date"] == ordered[cut - 1]["date"])):
        cut += 1
    return ordered[:cut], ordered[cut:]


def validate(rows: Iterable[Mapping[str, Any]], weights: Mapping[str, float]) -> GateResult:
    """The gate: a model fitted on the earlier part of the season must beat the league mean on the later part."""
    train, test = split_by_date(r for r in rows if is_batted(r))
    if len(train) < MIN_TRAIN or len(test) < MIN_TEST:
        return GateResult(False, f"too few batted balls to validate ({len(train)} to fit, {len(test)} to test)",
                          len(train), len(test), None, None, None, None)
    model = fit(train, weights)
    actual = [woba_value(r, weights) or 0.0 for r in test]
    pred = [model.predict(r["exit_velo"], r["launch_angle"]) for r in test]
    mean = sum(actual) / len(actual)
    sse = sum((p - a) ** 2 for p, a in zip(pred, actual))
    sse0 = sum((model.league_mean - a) ** 2 for a in actual)
    sst = sum((a - mean) ** 2 for a in actual)
    ok = sse < sse0
    return GateResult(ok, "ok" if ok else "model does not beat the league mean", len(train), len(test),
                      sse / len(test), sse0 / len(test), 1 - sse / sst if sst else None,
                      sum(p - a for p, a in zip(pred, actual)) / len(test))
