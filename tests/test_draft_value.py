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


def test_the_continuous_fv_orders_prospects_the_rounded_grade_ties():
    """Below the 35 grade many prospects share one rounded FV; the value reads the continuous FV when the row has it."""
    assert _v(fv=35, fv_continuous=34.0) < _v(fv=35, fv_continuous=36.5)
    assert _v(fv=35, fv_continuous=36.5) - _v(fv=35, fv_continuous=34.0) == 2.5
    assert _v(fv=35) == _v(fv=35, fv_continuous=None)      # a row without it falls back to the grade


def test_acc_vl_keeps_its_penalty():
    assert _v(acc="VL") == _v() - 4


def test_relievers_get_no_role_discount():
    """Pitcher evaluation step 4: a reliever's FV is on the absolute ladder, so the board adds no -5 / -2 discount."""
    rp = dict(bucket="RP", stm=30)
    assert _v(**rp) == _v(bucket="RP", stm=40)          # no stamina "tweener" test either
    assert _v(**rp) == 45                               # FV only


def test_no_ceiling_bonus_and_no_sp_control_floor():
    """Phase 5: FV is ceiling-anchored and the spine prices control, so neither moves the value."""
    assert _v(true_ceiling=75) == _v(true_ceiling=40) == _v()
    assert _v(pot_ctrl=30) == _v(pot_ctrl=55) == _v()
    assert _v() == 45
    from statsplusplus.config.draft_settings import map_to_params
    assert "ceiling_weight" not in map_to_params({"upside": 1.0})
    assert draft_value(_BASE, params={**map_to_params({"upside": 1.0}), "need_scale": 0}) == \
        draft_value(_BASE, params={**map_to_params({"upside": 0.0}), "need_scale": 0})


def test_a_settings_file_with_the_old_reliever_slider_still_loads(tmp_path):
    import json
    from statsplusplus.config.draft_settings import SETTING_KEYS, load_settings, resolve_for_round
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "draft_settings.json").write_text(json.dumps({"version": 1, "round_groups": [
        {"start": 1, "end": None, "settings": {"upside": 0.75, "rp_discount": 0.0}}]}))
    s = load_settings(tmp_path)
    assert "rp_discount" not in SETTING_KEYS and "rp_discount" not in s["round_groups"][0]["settings"]
    assert s["round_groups"][0]["settings"]["upside"] == 0.75
    assert "rp_discount_scale" not in resolve_for_round(s, 1)
