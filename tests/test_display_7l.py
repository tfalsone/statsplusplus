"""§7l display fixes: league-scale money units, the fan's minimum span, the no-development rails and the rail wording."""
from __future__ import annotations

import re

import pytest

from statsplusplus.evaluation import player_views as pv
from statsplusplus.utils import formatting as fmt


# ── money units ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("minimum, unit", [
    (825_000, "M"), (500_000, "M"), (100_000, "M"), (99_999, "K"), (10_000, "K"), (7_000, "K"), (5_200, "K"),
    (None, "M"), (0, "M")])
def test_money_unit_from_the_league_minimum(minimum, unit):
    assert fmt.money_unit(minimum) == unit


def test_millions_read_as_the_pages_always_did():
    assert fmt.fmt_surplus(47_200_000) == "$47.2M"
    assert fmt.fmt_surplus(-1_540_000) == "$-1.5M"
    assert fmt.fmt_surplus(0) == "$0.0M"
    assert fmt.fmt_surplus(40_450_000, "M") == "$40.5M"
    assert fmt.fmt_surplus_num(112_900_000) == "112.9"
    assert fmt.fmt_surplus(None) == "—"


def test_small_leagues_read_in_thousands_or_dollars():
    assert fmt.fmt_surplus(42_500, "K") == "$42.5K"
    assert fmt.fmt_surplus(-3_040, "K") == "$-3,040"
    assert fmt.fmt_surplus(690_000, "K") == "$690.0K"
    assert fmt.fmt_surplus(825, "K") == "$825"
    assert fmt.fmt_surplus(8_250, "K") == "$8,250"
    assert fmt.fmt_surplus(10_000, "K") == "$10.0K"
    assert fmt.fmt_surplus_num(42_500, "K") == "42.5"
    assert fmt.fmt_surplus_num(825, "K") == "0.8"
    assert fmt.fmt_surplus_or_dash(20, "K") == "$20" and fmt.fmt_surplus_or_dash(0, "K") == "—"
    assert fmt.fmt_surplus_or_dash(20_000, "M") == "—" and fmt.fmt_surplus_or_dash(None) == "—"


def test_money_filter_and_surplus_filter_in_the_app():
    from app import app as flask_app
    env = flask_app.jinja_env
    t = env.from_string("{{ x|surplus }} {{ x|surplus_n }}")
    assert t.render(x=42_500, money_unit="K") == "$42.5K 42.5"
    assert t.render(x=47_200_000, money_unit="M") == "$47.2M 47.2"
    assert t.render(x=825, money_unit="K") == "$825 0.8"
    assert t.render(x=47_200_000) == "$47.2M 47.2"               # no unit in the context: millions


def test_one_money_formatter_in_the_app():
    from app import app as flask_app
    assert flask_app.jinja_env.filters["money"] is fmt.fmt_money


def _node(js: str) -> str:
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "web" / "static" / "money.js").read_text()
    out = subprocess.run([node, "-e", "global.window = global;" + src + js], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def test_js_formatter_matches_the_python_one():
    cases = [(47_200_000, "M"), (42_500, "K"), (825, "K"), (690_000, "K"), (-3_040, "K"), (1_500_000, "M")]
    js = ";".join(f"window.MONEY_UNIT={u!r};console.log(spFmtUnit({v}))" for v, u in cases)
    assert _node(js).splitlines() == ["$47.2M", "$42.5K", "$825", "$690.0K", "$-3,040", "$1.5M"]
    assert _node("window.MONEY_UNIT='K';console.log(spFmtSigned(42500), spFmtSigned(-42500))") == "+$42.5K -$42.5K"
    assert _node("window.MONEY_UNIT='M';console.log(spFmtSigned(1250000), spFmtSigned(-2500000))") == "+$1.3M -$2.5M"
    assert _node("window.MONEY_UNIT='K';console.log(spFmtDraft(42500), spFmtDraft(0))") == "$42.5K —"
    assert _node("window.MONEY_UNIT='M';console.log(spFmtDraft(2500000), spFmtDraft(450000), spFmtDraft(5000))") == "$2.5M $450K $5.0K"
    assert _node("console.log(spFmtMoney(135000), spFmtMoney(2500000), spFmtMoney(825))") == "$135K $2.5M $825"


# ── fan minimum span ───────────────────────────────────────────────────────

def test_fan_axis_spans_at_least_twenty_points_centred_on_the_data():
    assert pv._fan_axis(48, 52) == pytest.approx((40.0, 60.0))
    y0, y1 = pv._fan_axis(30, 45)                      # wide enough: the data with its pad
    assert (y0, y1) == (27.0, 48.0)
    assert pv._fan_axis(21, 22) == (20.0, 40.0)        # centring would push below 20
    assert pv._fan_axis(78, 79) == (60.0, 80.0)        # ... or above 80


def _grid(svg: str) -> list[int]:
    return [int(v) for v in re.findall(r'text-anchor="end">(\d+)</text>', svg)]


@pytest.mark.parametrize("now, pot", [(56.0, 56.0), (20.0, 22.0), (-5.5, 3.0)])
def test_flat_or_off_scale_pitcher_fan_still_has_a_twenty_point_axis(now, pot):
    detail = {"years": [{"age": 25.0, "comp": [now] * 5}, {"age": 26.0, "comp": [now] * 5}]}
    f = pv.fan_chart([], age=24, now=now, bucket="SP", pos_avg=50.0, detail=detail, potential=pot)
    grid = _grid(f["svg"])
    assert grid and grid == sorted(grid) and all(g % 10 == 0 for g in grid)
    assert grid[-1] - grid[0] >= 10 and min(grid) >= 20 and max(grid) <= 80
    assert "-5" not in f["svg"].split("</svg>")[0].replace("-5.5", "")      # nothing is drawn off the 20-80 scale


def test_aging_fan_axis_has_the_minimum_span_too():
    f = pv.fan_chart([{"age": 29.5, "comp": 50, "cur": True}], age=30, now=50, bucket="SS", pos_avg=50.0,
                     aging=[(31, 50), (32, 49.5)])
    grid = _grid(f["svg"])
    assert grid == [40, 50]                      # the axis is 39.75..59.75: a line at every 10 inside it


# ── no development projected ──────────────────────────────────────────────

def test_no_development_rails_when_every_tool_is_at_potential():
    tools = {"stuff": (60, 60), "movement": (55, 55), "control": (50, 51), "pitch:sf": (50, 55)}
    rails = pv.no_development_rails(tools)
    assert set(rails) == set(tools)
    assert all('"no development projected"' in r["hover"] and r["segments"] == [] for r in rails.values())


def test_a_tool_gap_keeps_the_plain_bars():
    assert pv.no_development_rails({"stuff": (60, 65), "pitch:sf": (50, 50)}) == {}
    assert pv.no_development_rails({"pitch:sf": (50, 55)}) == {}          # pitches alone do not decide
    assert pv.no_development_rails({}) == {}


# ── rail wording ──────────────────────────────────────────────────────────

def test_rail_hover_words():
    geom = {"lo": 40, "hi": 70, "a": 45, "b": 55, "c": 65, "n": 50, "mid": True}
    t = [z[2] for z in pv.rail_hover(geom)]
    joined = "\n".join(t)
    assert "median outcome" in joined and "within the middle 50% of outcomes" in joined
    assert "short of the middle 50% of outcomes" in joined and "beyond the middle 50% of outcomes (upside, to 1 in 10)" in joined
    assert "1 in 10 gets this far" in joined
    assert "his middle" not in joined
