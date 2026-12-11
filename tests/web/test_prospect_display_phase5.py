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


def test_prospect_templates_do_not_read_the_stored_risk():
    assert "p.risk" not in (TEMPLATES / "_prospect_macros.html").read_text()
    league = (TEMPLATES / "league.html").read_text()
    assert "fvBadge(p.fv, p.fv_str, hasDist ? null : p.risk)" not in league
    assert "Bust / Risk" not in league
