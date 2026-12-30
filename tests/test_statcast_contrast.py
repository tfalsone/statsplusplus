"""tests/test_statcast_contrast.py: the Statcast tab's colours read well on the card's dark surface (#145 Statcast slice 2).

Pure: reads the colours from web/static/statcast.css and style.css. WCAG 2.1: a graphic needed to read the map is 3:1 against what it sits on
(1.4.11); text is 4.5:1 (1.4.3). The class colours are opaque, so what is checked is what is drawn.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "web" / "static"
CSS = (STATIC / "statcast.css").read_text()
STYLE = (STATIC / "style.css").read_text()


def var(css: str, name: str) -> str:
    m = re.search(rf"{re.escape(name)}:\s*(#[0-9a-fA-F]{{6}})", css)
    assert m, name
    return m.group(1)


def rgb(h: str) -> list[float]:
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def lin(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def lum(h: str) -> float:
    r, g, b = (lin(v) for v in rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a: str, b: str) -> float:
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def lab(h: str) -> tuple[float, float, float]:
    r, g, b = (lin(v) for v in rgb(h))
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


SURFACE = var(STYLE, "--surface")
BG = var(STYLE, "--bg")
TEXT = var(STYLE, "--text")
TEXT_DIM = var(STYLE, "--text-dim")
CLASSES = {n: var(CSS, f"--sc-c{i}") for i, n in enumerate(("barrel", "solid", "flare", "topped", "under", "weak"))}
INK = var(CSS, "--sc-ink")
HITS = {n: var(CSS, f"--sc-o-{k}") for n, k in (("single", "s"), ("double", "d"), ("triple", "t"), ("home run", "h"))}


@pytest.mark.parametrize("name", list(CLASSES))
def test_every_class_colour_is_3_to_1_against_the_card_surface(name):
    assert ratio(CLASSES[name], SURFACE) >= 3.0, (name, ratio(CLASSES[name], SURFACE))


@pytest.mark.parametrize("name", list(CLASSES))
def test_the_dots_dark_outline_is_3_to_1_against_every_class_colour(name):
    assert ratio(INK, CLASSES[name]) >= 3.0, (name, ratio(INK, CLASSES[name]))


@pytest.mark.parametrize("hit", list(HITS))
@pytest.mark.parametrize("name", list(CLASSES))
def test_a_hit_is_told_from_every_class_colour_by_a_delta_e_of_25_or_more(hit, name):
    assert math.dist(lab(HITS[hit]), lab(CLASSES[name])) >= 25, (hit, name)


@pytest.mark.parametrize("hit", list(HITS))
def test_a_hit_colour_is_3_to_1_against_its_dark_outline(hit):
    assert ratio(HITS[hit], INK) >= 3.0


def test_the_hits_are_told_from_one_another():
    names = list(HITS)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert math.dist(lab(HITS[a]), lab(HITS[b])) >= 25, (a, b)


def test_the_text_on_the_card_is_4_5_to_1_on_its_surface_and_the_dim_text_too():
    assert ratio(TEXT, SURFACE) >= 4.5 and ratio(TEXT_DIM, SURFACE) >= 4.5
    assert ratio(TEXT, BG) >= 4.5 and ratio(TEXT_DIM, BG) >= 4.5      # the key's buttons sit on --bg


def test_the_map_has_no_text_over_a_class_colour():
    """The map's three words sit outside the disc, on the surface: their positions are outside the half disc's box."""
    js = (STATIC / "statcast_map.js").read_text()
    assert "CX = 30, CY = 131, R = 122" in js
    assert "['in the air', CX, -4" in js and "['on the ground', CX, CY + R + 14" in js and "pt(MAXV, 0)[0] + 4" in js


def test_the_ribbons_barrel_strip_is_the_barrel_class_colour():
    assert re.search(r"\.sc-page \.bbc svg \.bbc-barrel \{ fill: var\(--sc-c0\); \}", CSS)
