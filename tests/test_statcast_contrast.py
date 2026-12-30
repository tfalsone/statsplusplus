"""tests/test_statcast_contrast.py: the Statcast tab's colours read well on the card's dark surface and are the owner's palette (#145).

Pure: reads the colours from web/static/statcast.css and style.css. WCAG 2.1: a graphic needed to read the map is 3:1 against what it sits on
(1.4.11); text is 4.5:1 (1.4.3). The class colours are opaque, so what is checked is what is drawn.
"""

from __future__ import annotations

import colorsys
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


def hls(h: str) -> tuple[float, float, float]:
    """(hue in degrees, lightness, saturation) of a colour."""
    hh, ll, ss = colorsys.rgb_to_hls(*rgb(h))
    return hh * 360, ll, ss


SURFACE = var(STYLE, "--surface")
BG = var(STYLE, "--bg")
TEXT = var(STYLE, "--text")
TEXT_DIM = var(STYLE, "--text-dim")
CARD = (STATIC / "batted_balls.css").read_text()
CLASSES = {n: var(CSS, f"--sc-c{i}") for i, n in enumerate(("barrel", "solid", "flare", "topped", "under", "weak")) if i}
CLASSES = {"barrel": var(CARD, "--bbc-class-barrel"), **CLASSES}          # the Barrel red is one token, written in the card's stylesheet
INK = var(CSS, "--sc-ink")
HITS = {n: var(CSS, f"--sc-o-{k}") for n, k in (("single", "s"), ("double", "d"), ("triple", "t"), ("home run", "h"))}
OUT, OUT_LINE = var(CSS, "--sc-o-o"), var(CSS, "--sc-o-oline")


@pytest.mark.parametrize("name", list(CLASSES))
def test_every_class_colour_is_3_7_to_1_or_better_against_the_card_surface(name):
    assert ratio(CLASSES[name], SURFACE) >= 3.7, (name, ratio(CLASSES[name], SURFACE))          # the least is Barrel's 3.73


# The owner's words for the six colours: Barrel bright red, Solid contact orange/pink, Flares and burners light orange/yellow, Topped light
# blue, Under medium blue, Weak beige/tan. Hue in degrees, lightness 0 to 1, saturation 0 to 1.
FAMILIES = {
    "barrel": {"hue": (350, 12), "light": (0.45, 0.65), "sat": (0.7, 1.0)},         # bright, saturated red
    "solid": {"hue": (0, 25), "light": (0.6, 0.75), "sat": (0.6, 1.0)},              # orange-pink: a salmon
    "flare": {"hue": (38, 52), "light": (0.6, 0.75), "sat": (0.8, 1.0)},             # light orange-yellow
    "topped": {"hue": (195, 215), "light": (0.75, 0.85), "sat": (0.5, 1.0)},         # light blue
    "under": {"hue": (205, 225), "light": (0.4, 0.6), "sat": (0.4, 0.7)},            # medium blue
    "weak": {"hue": (35, 50), "light": (0.7, 0.8), "sat": (0.3, 0.6)},               # beige-tan: pale and muted
}


@pytest.mark.parametrize("name", list(CLASSES))
def test_each_class_colour_is_in_the_owners_colour_family(name):
    hue, light, sat = hls(CLASSES[name])
    f = FAMILIES[name]
    lo, hi = f["hue"]
    in_hue = (lo <= hue <= hi) if lo <= hi else (hue >= lo or hue <= hi)
    assert in_hue and f["light"][0] <= light <= f["light"][1] and f["sat"][0] <= sat <= f["sat"][1], (name, CLASSES[name], round(hue), round(light, 2), round(sat, 2))


def test_the_six_class_colours_are_told_apart_from_each_other():
    names = list(CLASSES)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert math.dist(lab(CLASSES[a]), lab(CLASSES[b])) >= 20, (a, b)


@pytest.mark.parametrize("name", list(CLASSES))
def test_the_dots_dark_outline_is_4_4_to_1_or_better_against_every_class_colour(name):
    assert ratio(INK, CLASSES[name]) >= 4.4, (name, ratio(INK, CLASSES[name]))          # the least is Barrel's 4.44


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


@pytest.mark.parametrize("name", list(CLASSES))
def test_an_out_is_3_to_1_against_every_class_colour_by_its_dark_fill_and_has_a_pale_outline(name):
    assert ratio(OUT, CLASSES[name]) >= 3.0, (name, ratio(OUT, CLASSES[name]))
    assert ratio(OUT_LINE, OUT) >= 3.0


def test_the_text_on_the_card_is_4_5_to_1_on_its_surface_and_the_dim_text_too():
    assert ratio(TEXT, SURFACE) >= 4.5 and ratio(TEXT_DIM, SURFACE) >= 4.5
    assert ratio(TEXT, BG) >= 4.5 and ratio(TEXT_DIM, BG) >= 4.5      # the key's buttons sit on --bg


def test_the_map_has_no_text_over_a_class_colour():
    """The map's three words sit outside the disc, on the surface: their positions are outside the half disc's box."""
    js = (STATIC / "statcast_map.js").read_text()
    assert "CX = 30, CY = 131, R = 122" in js
    assert "['in the air', CX, -4" in js and "['on the ground', CX, CY + R + 14" in js and "pt(MAXV, 0)[0] + 4" in js


def test_the_map_and_the_ribbons_strip_share_the_one_barrel_token():
    assert re.search(r"--sc-c0:\s*var\(--bbc-class-barrel\)", CSS) and "e8322c" not in CSS.lower()
    assert re.search(r"\.bbc svg \.bbc-barrel \{ fill: var\(--bbc-class-barrel\); \}", CARD)


def test_a_white_home_run_on_topped_is_read_by_its_dark_outline_which_the_stylesheet_gives_every_dot():
    assert ratio(HITS["home run"], CLASSES["topped"]) < 2.0                 # the fill alone does not carry it (1.6:1)
    assert ratio(INK, CLASSES["topped"]) >= 4.4                              # the outline does
    assert re.search(r"\.sc-dot \{ stroke: var\(--sc-ink\); stroke-width: \.8; \}", CSS) and re.search(r"\.sc-dot\.many \{ stroke-width: \.5; \}", CSS)
