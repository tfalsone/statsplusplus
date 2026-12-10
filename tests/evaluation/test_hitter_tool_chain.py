"""Item 1 (finalization STATUS 3ww): established hitters' tool WAR on the anchor chain at their current tool ratings.

The value path prices a hitter's tool WAR from his current tool-only score through the league's anchor chain
(``outcome_dist.score_to_war``: the mapping FV and the outcome points use). The survivor-fitted COMPOSITE_TO_WAR table is
calibrate report output only: nothing on the valuation path reads it. A league without the run-space calibration falls
back to the OVR -> WAR table.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from statsplusplus.data.evaluation_run import chain_score_war
from statsplusplus.evaluation.constants import ModelWeights
from statsplusplus.evaluation.outcome_dist import score_to_war
from statsplusplus.evaluation.player_value import compute_player_value
from statsplusplus.evaluation.war import peak_war_from_score

from .test_outcome_dist import ANCHOR, MAPPING

ROOT = Path(__file__).resolve().parents[2]
_KW = dict(fv_continuous=0.0, age=29, level="MLB", career_pa=2500, dpw=7_000_000, min_sal=840_000, years_control=3)


def _chain(bucket: str = "SS"):
    return lambda s: float(score_to_war(float(s), bucket, MAPPING, ANCHOR))


def _absurd_table() -> ModelWeights:
    """Weights carrying a COMPOSITE_TO_WAR table no projection should ever produce (99 WAR at every score)."""
    return ModelWeights(raw={"COMPOSITE_TO_WAR": {b: {str(s): 99.0 for s in range(20, 81, 5)}
                                                  for b in ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "COF", "DH")}})


@pytest.mark.parametrize("tool,composite", ((52.0, 55), (60.0, 58), (41.0, 45)))
def test_established_hitter_tool_war_is_the_chain_at_current_tool_ratings(tool, composite):
    r = compute_player_value(bucket="SS", composite=composite, ceiling=composite, score_war=_chain(), tool_score=tool,
                             weights=ModelWeights(), **_KW)
    assert r["tool_war"] == pytest.approx(score_to_war(tool, "SS", MAPPING, ANCHOR), abs=0.006)
    # the stored composite does not enter the tool WAR when the tool score is given
    other = compute_player_value(bucket="SS", composite=composite + 5, ceiling=composite + 5, score_war=_chain(),
                                 tool_score=tool, weights=ModelWeights(), **_KW)
    assert other["tool_war"] == r["tool_war"]


def test_chain_score_war_is_the_anchor_chain_and_none_without_run_space():
    ctx = SimpleNamespace(run_space={"comp_mapping": MAPPING, "anchor": ANCHOR})
    f = chain_score_war(ctx, "CF")   # type: ignore[arg-type]
    assert f is not None and f(55.0) == pytest.approx(score_to_war(55.0, "CF", MAPPING, ANCHOR))
    assert chain_score_war(SimpleNamespace(run_space=None), "CF") is None   # type: ignore[arg-type]
    assert chain_score_war(SimpleNamespace(run_space={"anchor": ANCHOR}), "CF") is None   # type: ignore[arg-type]


@pytest.mark.parametrize("bucket", ("SS", "CF", "1B"))
def test_the_valuation_path_never_reads_composite_to_war(bucket):
    kw = dict(bucket=bucket, composite=55, ceiling=60, **{**_KW, "age": 24, "career_pa": 400, "fv_continuous": 52.0})
    for extra in ({}, {"score_war": _chain(bucket), "tool_score": 53.0}):
        plain = compute_player_value(weights=ModelWeights(), **kw, **extra)
        table = compute_player_value(weights=_absurd_table(), **kw, **extra)
        assert table["tool_war"] == plain["tool_war"]
        assert table["peak_war"] == plain["peak_war"]
        assert [y["war"] for y in table["path"]] == [y["war"] for y in plain["path"]]
        assert table["surplus"] == plain["surplus"]


def test_no_run_space_fallback_is_the_ovr_table():
    r = compute_player_value(bucket="SS", composite=55, ceiling=55, weights=_absurd_table(), **_KW)
    assert r["tool_war"] == pytest.approx(peak_war_from_score(55, "SS", None), abs=0.006)
    assert 0.0 < r["tool_war"] < 10.0 and r["surplus"] == r["surplus"]


def test_no_module_outside_research_and_calibrate_reads_the_table():
    """COMPOSITE_TO_WAR is written by calibrate and read only by the research tier (and war.py behind its switch)."""
    allowed = {ROOT / "src/statsplusplus/evaluation/constants.py", ROOT / "src/statsplusplus/evaluation/war.py",
               ROOT / "src/statsplusplus/data/calibrate.py"}
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "web").rglob("*.py"), *(ROOT / "scripts").glob("*.py")]
    access = re.compile(r"\.composite_to_war\b|\[\s*[\"']COMPOSITE_TO_WAR[\"']\s*\]|get\(\s*[\"']COMPOSITE_TO_WAR[\"']")
    readers = [p for p in files if p not in allowed and access.search(p.read_text())]
    assert readers == [], readers
    # every valuation-path call of peak_war_from_score turns the table off
    pv = (ROOT / "src/statsplusplus/evaluation/player_value.py").read_text()
    calls = re.findall(r"peak_war_from_score\(([^)]*)\)", pv)
    assert calls and all("composite_table=False" in c for c in calls), calls
