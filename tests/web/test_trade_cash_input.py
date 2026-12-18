"""Trade tab package panel: cash input step follows the league money unit, and the label is associated (#66).

The panel is rendered from its partial on its own (no app import: importing the live app migrates leagues).
"""
from __future__ import annotations

import re
from pathlib import Path

import jinja2

TEMPLATES = Path(__file__).resolve().parents[2] / "web" / "templates"
CSS = (Path(__file__).resolve().parents[2] / "web" / "static" / "style.css").read_text()


def _render(money_unit: str, side: str = "a") -> str:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)))
    return env.get_template("_trade_package.html").render(side=side, money_unit=money_unit)


def _cash_input(html: str) -> str:
    return re.search(r'<input[^>]*id="cash-a"[^>]*>', html, re.S).group(0)


def test_thousands_league_steps_by_one_thousand():
    assert 'step="1000"' in _cash_input(_render("K"))


def test_millions_league_keeps_existing_step():
    assert 'step="100000"' in _cash_input(_render("M"))


def test_cash_label_is_associated_with_input():
    for side in ("a", "b"):
        html = _render("M", side)
        assert f'<label for="cash-{side}"' in html and f'id="cash-{side}"' in html


def test_cards_scroll_but_total_and_cash_do_not():
    html = _render("M")
    cards = html.index('id="cards-a"')
    assert html.index('id="total-a"') > cards and html.index('id="cash-a"') > cards
    # the scrolling element is .trade-cards; the cards div must close before the total
    assert re.search(r'id="cards-a"></div>\s*<div class="trade-side-total"', html)


def test_package_height_cap_is_viewport_relative():
    rule = re.search(r"\.trade-package \{[^}]*\}", CSS).group(0)
    assert "max-height: 70vh" in rule and "min-height: 180px" in rule and "280px" not in rule
    assert "overflow-y: auto" not in rule
    assert "overflow-y: auto" in re.search(r"\.trade-cards \{[^}]*\}", CSS).group(0)
