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
    # §5c (commit 8): every production CLI (top-level scripts/, not the research tier) and the package's web / CLI layers.
    pkg = ROOT / "src" / "statsplusplus"
    files = [*(ROOT / "web").glob("*.py"), *(ROOT / "web" / "templates").glob("*.html"),
             *(ROOT / "scripts").glob("*.py"), *(pkg / "cli").glob("*.py"), *(pkg / "web").rglob("*.py"),
             *(pkg / "draft").glob("*.py")]
    pat_sql = re.compile(r"SELECT[^\n]*\brisk\b", re.I)
    hits = [f"{f.relative_to(ROOT)}:{i}: {line.strip()[:90]}" for f in files for i, line in
            enumerate(f.read_text().splitlines(), 1) if pat.search(line) or pat_sql.search(line)]
    assert not hits, "\n".join(hits)


def test_the_batch_no_longer_writes_the_stored_risk():
    """§5c commit 8: ``player_evaluation.risk`` stays as a column but every new row stores NULL."""
    from statsplusplus.data import evaluation_run
    src = Path(evaluation_run.__file__).read_text()
    assert "risk = pf[6]" not in src
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import fv_calc
    from statsplusplus.data.db import get_connection
    ld = build_fixture("_risk_retired_test", True)
    try:
        fv_calc.run(ld)
        conn = get_connection(ld)
        n_fv, n_risk = conn.execute("SELECT COUNT(fv), COUNT(risk) FROM player_evaluation").fetchone()
        conn.close()
        assert n_fv > 0 and n_risk == 0
    finally:
        remove_fixture("_risk_retired_test")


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
