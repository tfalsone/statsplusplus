"""draft_value adds no risk or Acc=L penalty on top of FV (both are inside FV; Phase R step R7)."""
from statsplusplus.draft.board import draft_value

_BASE = {
    "fv": 45, "true_ceiling": 55, "bucket": "SP", "stm": 60, "acc": "A", "risk": "Low", "bust_pct": None,
    "pot_cntct": 0, "pot_pow": 0, "pot_eye": 0, "pot_ctrl": 55, "age": 19, "level": "0",
    "wrk_ethic": "N", "int_": "N", "lead": "N",
}


def _v(**kw):
    return draft_value({**_BASE, **kw})


def test_pitcher_risk_label_and_acc_l_do_not_move_the_value():
    base = _v()
    assert _v(risk="Extreme") == _v(risk="High") == base
    assert _v(acc="L") == base


def test_hitter_with_and_without_distribution_treated_alike():
    h = dict(bucket="SS", pot_ctrl=0)
    assert _v(**h, risk="Extreme", acc="L") == _v(**h) == _v(**h, bust_pct=70.0, risk="Extreme", acc="L")


def test_acc_vl_keeps_its_penalty():
    assert _v(acc="VL") == _v() - 4
