"""Evaluation facade: the single entry point for web and CLI (Phase R, step R3).

``evaluate`` runs the model for a set of players and returns typed
``PlayerEvaluation`` objects (FV grade, outcome odds, surplus, per-year value path).
Inputs are loaded internally through ``data.player_inputs``; nothing else builds
them. The batch (``fv_calc``) calls it for every player and stores the result;
what-if callers pass ``Overrides`` and the result is not stored.

This module is the I/O edge of the otherwise pure ``evaluation`` package: it takes
a database connection and delegates to ``data.evaluation_run``.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.models.player_evaluation import Overrides, PlayerEvaluation, YearValue

__all__ = ["evaluate", "build_env", "Overrides", "PlayerEvaluation", "YearValue"]


def build_env(conn: Any, ctx: EvaluationContext) -> Any:
    """League-wide inputs shared by every ``evaluate`` call; pass it back via ``env=`` when looping."""
    from statsplusplus.data.evaluation_run import build_env as _build_env
    return _build_env(conn, ctx)


def evaluate(
    conn: Any,
    player_ids: Optional[Iterable[int]],
    ctx: EvaluationContext,
    overrides: Optional[Overrides] = None,
    *,
    env: Any = None,
) -> dict[int, PlayerEvaluation]:
    """Evaluate players, keyed by player id.

    Args:
        conn: League database connection.
        player_ids: Players to evaluate; None evaluates every rated player in the
            league's organizations (the batch).
        ctx: League evaluation context (``load_evaluation_context``).
        overrides: What-if inputs for the value pass; None reproduces the stored evaluation.
        env: Optional ``build_env`` result, to avoid reloading league-wide inputs per call.

    Players the model cannot value (foreign leagues, no ratings) are absent from the result.
    """
    from statsplusplus.data.evaluation_run import evaluate_players
    return evaluate_players(conn, ctx, player_ids, overrides, env)
