"""The one loader of league-level evaluation inputs.

``load_evaluation_context(league_dir)`` reads ``model_weights.json``,
``tool_weights.json``, ``development_rates.json``, league settings, league
averages and finance settings and returns one immutable ``EvaluationContext``.
No other module opens those weight files (enforced by ``tests/test_architecture.py``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from statsplusplus.config import finance_settings
from statsplusplus.config.league_config import LeagueConfig, dollars_per_war, league_minimum
from statsplusplus.evaluation.constants import ModelWeights
from statsplusplus.models.evaluation import EvaluationContext

MODEL_WEIGHTS = "model_weights.json"
TOOL_WEIGHTS = "tool_weights.json"
DEVELOPMENT_RATES = "development_rates.json"


def _read_json(path: Path) -> Optional[dict[str, Any]]:
    """Parsed JSON object, or None when the file is missing, unreadable or not an object."""
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def load_evaluation_context(league_dir: Path) -> EvaluationContext:
    """Load every league input of the evaluation model from ``league_dir``."""
    league_dir = Path(league_dir)
    cfg_dir = league_dir / "config"
    cfg = LeagueConfig(base_dir=league_dir)
    mw = _read_json(cfg_dir / MODEL_WEIGHTS)
    return EvaluationContext(
        league_dir=league_dir,
        weights=ModelWeights(raw=mw) if mw is not None else ModelWeights(),
        tool_weights=_read_json(cfg_dir / TOOL_WEIGHTS),
        ratings_scale=cfg.ratings_scale,
        dollars_per_war=dollars_per_war(league_dir),
        league_minimum=league_minimum(league_dir),
        perpetual_arb=cfg.perpetual_arb,
        finance=finance_settings.load_settings(league_dir),
        development_rates=_read_json(cfg_dir / DEVELOPMENT_RATES),
    )
