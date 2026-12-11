"""Phase 5 (finalization STATUS 5a): prospect displays read Bust %, the Upper tail and the upside label, never the stored risk
column. A prospect without a stored distribution shows the refresh note."""
from pathlib import Path

import jinja2

from statsplusplus import presentation as pres

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "web" / "templates"


def _macros():
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)))
    env.globals["pres"] = pres
    return env.get_template("_prospect_macros.html").module


def test_risk_tag_reads_bust_and_the_upside_label():
    m = _macros()
    p = {"fv": 50, "fv_continuous": 50.2, "fv_if_works": 58.0, "bust_pct": 18.0, "risk": "Extreme"}
    word = str(m.risk_tag(p, word=True))
    assert "UT 60" in word and "High" in word and "18% bust" in word
    assert "Extreme" not in word
    assert "18% bust" in str(m.risk_tag(p))


def test_without_a_distribution_the_fallback_is_the_refresh_note_not_the_stored_label():
    m = _macros()
    p = {"fv": 45, "fv_continuous": 45.0, "fv_if_works": None, "bust_pct": None, "risk": "High"}
    for word in (True, False):
        out = str(m.risk_tag(p, word=word))
        assert "Run a refresh to compute odds" in out
        assert ">H<" not in out and "High" not in out


def test_no_web_or_cli_reader_selects_the_stored_risk_column():
    """Phase 5 commit 3: every page, panel, payload and CLI reads Bust %, the Upper tail or the upside label."""
    import re
    pat = re.compile(r"\b(pf|pe|pe2|unified_row|prospect_row|ev|r|p|t|c|pr)\.risk\b|\bpf\.risk\b|\bpe\.risk\b|"
                     r"[\"']risk[\"']\s*:|\[[\"']risk[\"']\]")
    files = [*(ROOT / "web").glob("*.py"), *(ROOT / "web" / "templates").glob("*.html"),
             *[ROOT / "scripts" / f for f in ("trade_calculator.py", "prospect_value.py", "draft_board.py",
                                              "prospect_query.py", "farm_analysis.py", "free_agents.py")],
             ROOT / "src" / "statsplusplus" / "draft" / "board.py"]
    hits = [f"{f.relative_to(ROOT)}:{i}: {line.strip()[:90]}" for f in files for i, line in
            enumerate(f.read_text().splitlines(), 1) if pat.search(line)]
    assert not hits, "\n".join(hits)


def test_fa_cart_reprices_unedited_targets_on_load():
    """Phase 5 commit 6: a stored target the user has not edited takes the board's current AAV / years on load (estimates
    move with refreshes and model changes); one the user edited keeps the user's numbers."""
    src = (TEMPLATES / "offseason.html").read_text()
    i = src.index("(function reprice()")
    block = src[i:src.index("})();", i)]
    assert "if (t.edited) return;" in block
    assert "data-aav" in block and "data-years" in block and "save(targets)" in block
    assert src.index("(function reprice()") < src.index("function render()")


def test_prospect_templates_do_not_read_the_stored_risk():
    assert "p.risk" not in (TEMPLATES / "_prospect_macros.html").read_text()
    league = (TEMPLATES / "league.html").read_text()
    assert "fvBadge(p.fv, p.fv_str, hasDist ? null : p.risk)" not in league
    assert "Bust / Risk" not in league
