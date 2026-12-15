"""The presentation adapter: display thresholds shared by templates and CLI tools."""
from statsplusplus import presentation as pres


def test_bust_flag_needs_both_the_bust_odds_and_the_grade():
    assert pres.bust_flag(60, 40)
    assert not pres.bust_flag(59.9, 50)
    assert not pres.bust_flag(80, 35)      # low-graded prospects are expected to bust; no flag
    assert not pres.bust_flag(None, 50)
    assert not pres.bust_flag(80, None)


def test_bust_color_bands():
    assert [pres.bust_color(b) for b in (0, 19.9, 20, 39.9, 40, 59.9, 60, 100)] == [
        "#4caf50", "#4caf50", "#ffc107", "#ffc107", "#ff9800", "#ff9800", "#f44336", "#f44336"]


def test_risk_color():
    assert pres.risk_color("Low") == "#4caf50"
    assert pres.risk_color("High") == "#ff9800"
    assert pres.risk_color("Extreme") == pres.risk_color(None) == "#f44336"
