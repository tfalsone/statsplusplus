"""Every inline <script> block in the web templates parses as JavaScript.

A single syntax error (for example an apostrophe inside a single-quoted
string) stops the whole block, so the page renders but nothing the script
builds appears. Jinja tags are stripped first: ``{{ ... }}`` becomes ``0``,
``{% ... %}`` and ``{# ... #}`` are removed. Skipped when node is not
installed.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from _pytest.mark.structures import ParameterSet

TEMPLATES = Path(__file__).resolve().parents[2] / "web" / "templates"
NODE = shutil.which("node")

_SCRIPT = re.compile(
    r"<script(?![^>]*\bsrc=)(?![^>]*\btype\s*=\s*['\"]application/json['\"])[^>]*>(.*?)</script>",
    re.S | re.I,
)


def _extract_blocks(html: str) -> list[str]:
    out: list[str] = []
    for m in _SCRIPT.finditer(html):
        js = re.sub(r"\{%.*?%\}|\{#.*?#\}", "", m.group(1), flags=re.S)
        js = re.sub(r"\{\{.*?\}\}", "0", js, flags=re.S)
        out.append(js)
    return out


def _blocks() -> list[ParameterSet]:
    out: list[ParameterSet] = []
    for path in sorted(TEMPLATES.glob("*.html")):
        for i, js in enumerate(_extract_blocks(path.read_text())):
            out.append(pytest.param(path.name, i, js, id=f"{path.stem}-{i}"))
    return out


def test_application_json_data_island_excluded() -> None:
    sample = (
        '<script type="application/json" id="cfg">{"dev_mode": false}</script>'
        "<script type='application/json'>{\"a\": 1}</script>"
        '<script src="/static/dev_feedback.js" defer></script>'
        "<script>const x = 1;</script>"
    )
    blocks = _extract_blocks(sample)
    assert len(blocks) == 1
    assert "const x = 1;" in blocks[0]


@pytest.mark.skipif(NODE is None, reason="node not installed")
@pytest.mark.parametrize("name,index,js", _blocks())
def test_inline_script_parses(name: str, index: int, js: str, tmp_path: Path) -> None:
    assert NODE is not None
    f = tmp_path / f"{name}.{index}.js"
    f.write_text(js)
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"{name} script {index}: {r.stderr[:500]}"
