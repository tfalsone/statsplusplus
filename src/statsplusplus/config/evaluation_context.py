"""The one loader of league-level evaluation inputs.

``load_evaluation_context(league_dir)`` reads ``model_weights.json``,
``tool_weights.json``, ``development_rates.json``, league settings, league
averages and finance settings and returns one immutable ``EvaluationContext``.
No other module opens those weight files (enforced by ``tests/test_architecture.py``).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from statsplusplus.config import finance_settings
from statsplusplus.config.league_config import LeagueConfig, dollars_per_war, league_minimum
from statsplusplus.evaluation.constants import ModelWeights
from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.utils.fileio import atomic_write_text

logger = logging.getLogger(__name__)

MODEL_WEIGHTS = "model_weights.json"
TOOL_WEIGHTS = "tool_weights.json"
DEVELOPMENT_RATES = "development_rates.json"


def _read_json(path: Path) -> Optional[dict[str, Any]]:
    """Parsed JSON object, or None when the file is missing, unreadable or not an object."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("%s exists but cannot be read (%s): the evaluation falls back to its defaults", path, e)
        return None
    if not isinstance(data, dict):
        logger.warning("%s is not a JSON object: the evaluation falls back to its defaults", path)
        return None
    return data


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
        experimental_development=cfg.experimental_development,
    )


# Writers: calibration and the validation report produce these files; they go through
# here so this module stays the only one that names them.

def save_model_weights(league_dir: Path, weights: dict[str, Any]) -> Path:
    """Write ``config/model_weights.json`` (calibration output)."""
    path = Path(league_dir) / "config" / MODEL_WEIGHTS
    atomic_write_text(path, json.dumps(weights, indent=2))
    return path


def save_tool_weights(league_dir: Path, tool_weights: dict[str, Any]) -> Path:
    """Write ``config/tool_weights.json`` (calibration output)."""
    path = Path(league_dir) / "config" / TOOL_WEIGHTS
    atomic_write_text(path, json.dumps(tool_weights, indent=2))
    return path


def save_development_rates(league_dir: Path, rates: dict[str, Any]) -> Path:
    """Write ``config/development_rates.json`` (measured by ``data.development_rates``)."""
    path = Path(league_dir) / "config" / DEVELOPMENT_RATES
    atomic_write_text(path, json.dumps(rates, indent=1))
    return path
