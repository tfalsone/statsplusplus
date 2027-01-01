"""tests/test_zone_field_page.py: the zone field card's files follow the frontend rules and the owner's wording decisions (#145). No browser."""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
STATIC = _ROOT / "web" / "static"
TEMPLATES = _ROOT / "web" / "templates"

# what the owner removed from the field, in the UI's words: nothing here may come back
FORBIDDEN = ("unplaced", "can't be placed", "cannot be placed", "confidence", "too few", "not enough", "minimum", "at least", "pop-up", "pop up",
             "shallow", "deep ", "amber", "violet", "purple", "yellow",
             "shortstop", "third-base", "second-base", "first-base", "or over the infield")     # no fielder words: the owner removed fielder labels


def _words(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S).lower()


def test_no_removed_wording_in_the_card_or_the_toggle():
    js = STATIC.joinpath("zone_field.js").read_text()
    body = re.sub(r"^\s*/\*.*?\*/", "", js, count=1, flags=re.S)          # the file's own header comment says what it does not do
    visible = " ".join(re.findall(r"'([^']*)'", body)).lower() + TEMPLATES.joinpath("_zone_field.html").read_text().lower()
    for word in FORBIDDEN:
        assert word not in visible.replace("each ring is deeper", ""), word
    assert body.count("svgEl('text'") == 1, "the only words on the field are the three thirds: no fielder labels on the lanes, no depth words on the rings"
    assert "more or fewer" in visible and "not better or worse" in visible, "the legend says what red and blue mean here"


def test_the_plate_points_at_the_catcher_and_the_flat_edge_faces_the_pitcher():
    js = STATIC.joinpath("zone_field.js").read_text()
    m = re.search(r"'zf-hp', d: 'M' \+ \(HX - 5\) \+ ',' \+ \(HY - 6\) \+ ' L' \+ \(HX \+ 5\) \+ ',' \+ \(HY - 6\) \+ ' L' \+ \(HX \+ 5\) \+ ',' \+ \(HY - 1\) \+ ' L' \+ HX \+ ',' \+ \(HY \+ 4\)", js)
    assert m, "flat edge at HY - 6 (toward the pitcher, up the page), apex at HY + 4 (toward the catcher, down the page)"


def test_the_colours_are_the_recent_form_panels_red_and_blue():
    css = STATIC.joinpath("zone_field.css").read_text()
    rf = STATIC.joinpath("recent_form.css").read_text()
    for mine, theirs in (("--zf-more", "--rf-hot-line"), ("--zf-fewer", "--rf-cold-line")):
        h, s, l = re.search(re.escape(theirs) + r":\s*hsl\((\d+),\s*(\d+)%,\s*(\d+)%\)", rf).groups()
        assert re.search(re.escape(mine) + rf":\s*{h} {s}% {l}%;", css), (mine, h, s, l)
    assert len(set(re.findall(r"hsl\(var\(--zf-(more|fewer)\)", css))) == 2
    fixed = set(re.findall(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))
    assert fixed == {"#2f6b45", "#9c8457", "#3a6e46", "#fff"}, "the drawing's greens, tan and white only: no other fixed colour"


def test_the_card_follows_the_frontend_rules():
    html = TEMPLATES.joinpath("_zone_field.html").read_text()
    for body in re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>(.*?)</script>", html, re.S):
        assert not body.strip(), "inline executable script"
    assert "style=" not in html and "{{" not in re.sub(r"\{\{\s*url_for\([^}]*\)\s*\}\}", "", re.sub(r"\{#.*?#\}", "", html, flags=re.S))
    assert '_zone_field.html' in TEMPLATES.joinpath("_statcast.html").read_text()
    css = re.sub(r"/\*.*?\*/", "", STATIC.joinpath("zone_field.css").read_text(), flags=re.S)
    for sel in re.findall(r"([^{}]+)\{", css):
        if sel.strip().startswith("@media"):
            continue
        for part in sel.split(","):
            assert part.strip().startswith(".zf"), part
    js = STATIC.joinpath("zone_field.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "{{" not in js and "document.write" not in js and "eval(" not in js
    assert "tabindex" not in js and "keydown" not in js, "hover only: no pin and no arrow-key navigation"


def test_the_toggle_asks_the_route_for_a_hand_and_announces_the_reply():
    js = STATIC.joinpath("batted_balls.js").read_text()
    assert "'hand=' + state.hand" in js and "statcast:data" in js and "vs LHP" in js and "vs RHB" in js
