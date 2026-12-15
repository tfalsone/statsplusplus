"""The player page's Surplus Projection panel labels (finalization §5t).

- A prospect with an outcome distribution: one "Total" (no "Raw Total" / "Adjusted"), its tooltip says the path is
  averaged over his outcomes and an outcome where he wouldn't stick counts as $0; the header tip reads "Averaged over
  his range of outcomes"; the year column stays "Year (est.)".
- A prospect on the multiplier stack (no distribution): "Raw Total" and "Adjusted", the tooltip naming what
  ``compute_player_value`` applies (development probability, certainty, scarcity, the upside premium, $0 floor).

The macro is rendered on its own from player.html's source (no app import: importing the live app migrates leagues).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web"))

import player_queries  # noqa: E402

_SRC = (ROOT / "web" / "templates" / "player.html").read_text()
_MACRO = re.search(r"\{% macro surplus_panel\(\) %\}.*?\{% endmacro %\}", _SRC, re.S).group(0)


def _render(detail: dict) -> str:
    env = Environment()
    env.filters["money"] = lambda v: f"${(v or 0) / 1e6:.1f}M"
    tpl = env.from_string(_MACRO + "{{ surplus_panel() }}")
    return tpl.render(p={"surplus_detail": detail})


def _path():
    return [SimpleNamespace(season=2036, age=22.0, war=1.2, value=12_000_000, salary=800_000, surplus=9_000_000),
            SimpleNamespace(season=2037, age=23.0, war=2.0, value=20_000_000, salary=800_000, surplus=17_000_000)]


def _detail(has_distribution: bool) -> dict:
    rows = [{"year": y.season, "age": y.age, "war": y.war, "value": y.value, "salary": y.salary, "surplus": y.surplus}
            for y in _path()]
    d = {"rows": rows, "total": {"base": 26_000_000}, "flags": ["ETA: 2036"]}
    d.update(player_queries._prospect_total_labels(has_distribution, _path()))
    return d


def test_distribution_prospect_shows_one_total_averaged_over_his_outcomes():
    html = _render(_detail(True))
    assert "Raw Total" not in html and "Adjusted" not in html
    assert ">Total <span" in html and "$26.0M" in html
    assert ("His value above salary, averaged over his range of outcomes. Outcomes where he wouldn&#39;t stick count "
            "as $0, not as a loss, so a year&#39;s Surplus can differ from Value minus Salary.") in html \
        or ("His value above salary, averaged over his range of outcomes. Outcomes where he wouldn't stick count "
            "as $0, not as a loss, so a year's Surplus can differ from Value minus Salary.") in html
    assert 'title="Averaged over his range of outcomes"' in html
    assert "Year (est.)" in html
    assert "expected over outcome range" not in html


def test_multiplier_stack_prospect_keeps_raw_and_adjusted():
    d = _detail(False)
    assert d["raw_total"] == (12_000_000 - 800_000) + (20_000_000 - 800_000)
    html = _render(d)
    assert "Raw Total" in html and "$30.4M" in html
    assert "Adjusted <span" in html and "$26.0M" in html
    for words in ("development probability", "certainty", "positional scarcity", "upside premium", "never below $0"):
        assert words in html, words
    assert "Year (est.)" in html and "averaged over his range" not in html


def test_established_player_keeps_a_plain_total():
    html = _render({"rows": _detail(True)["rows"], "total": {"base": 5_000_000}, "flags": []})
    assert ">Total</td>" in html and "Raw Total" not in html and "Year (est.)" not in html
