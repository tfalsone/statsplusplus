"""
tests/test_player_utils.py — Unit tests for scripts/player_utils.py

Covers: norm(), calc_fv(), peak_war_from_ovr(), aging_mult()
All tests are pure math — no DB or API required.

Note: peak_war_from_ovr() results depend on calibrated model weights loaded
from model_weights.json. Tests use invariant/structural assertions rather than
exact values to remain stable across recalibrations.
"""
import sys

import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _sp():
    return {'Ovr':55,'Pot':70,'Age':21,'_is_pitcher':True,'_bucket':'SP','_norm_age':26,'_level':'aa',
            'PotFst':65,'PotSnk':0,'PotCrv':60,'PotSld':55,'PotChg':50,'PotSplt':0,'PotCutt':0,
            'PotCirChg':0,'PotScr':0,'PotFrk':0,'PotKncrv':0,'PotKnbl':0,
            'PotStf':65,'PotMov':60,'PotCtrl':55,'Stm':55,'WrkEthic':'N','Acc':'A','_mlb_median':50}

def _ss():
    return {'Ovr':50,'Pot':65,'Age':20,'_is_pitcher':False,'_bucket':'SS','_norm_age':24,'_level':'a',
            'PotCntct':60,'PotGap':55,'PotPow':50,'PotEye':55,'PotKs':50,
            'PotSS':60,'SS':45,'WrkEthic':'H','Acc':'A','_mlb_median':48}

def _rp():
    return {'Ovr':48,'Pot':60,'Age':24,'_is_pitcher':True,'_bucket':'RP','_norm_age':26,'_level':'aaa',
            'PotFst':65,'PotSnk':0,'PotCrv':55,'PotSld':60,'PotChg':0,'PotSplt':0,'PotCutt':0,
            'PotCirChg':0,'PotScr':0,'PotFrk':0,'PotKncrv':0,'PotKnbl':0,
            'PotStf':60,'PotMov':55,'PotCtrl':50,'Stm':30,'WrkEthic':'N','Acc':'A','_mlb_median':50}


# ---------------------------------------------------------------------------
# norm()
# ---------------------------------------------------------------------------

def test_norm_100scale_high():
    from statsplusplus.config.ratings import norm
    assert norm(75, "1-100") == 65

def test_norm_100scale_mid():
    from statsplusplus.config.ratings import norm
    assert norm(50, "1-100") == 50

def test_norm_80scale_exact():
    from statsplusplus.config.ratings import norm
    assert norm(65, "20-80") == 65

def test_norm_80scale_rounds():
    from statsplusplus.config.ratings import norm
    assert norm(43, "20-80") == 45

def test_norm_none_returns_none():
    from statsplusplus.config.ratings import norm
    assert norm(None, "1-100") is None

def test_norm_zero_returns_none():
    from statsplusplus.config.ratings import norm
    assert norm(0, "1-100") is None


# ---------------------------------------------------------------------------
# calc_fv()
# ---------------------------------------------------------------------------

def _pitcher_dist(values):
    from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as L
    from statsplusplus.models.outcome import EmpiricalOutcomeDist
    v = tuple(sorted(values))
    return EmpiricalOutcomeDist(v[0], v[-1], v, tuple([1.0 / len(v)] * len(v)), L[40], L[50], L[60])


def test_calc_fv_sp_is_the_ladder_grade_of_the_distribution_mean():
    """Pitchers are graded only from their outcome distribution, on the absolute ladder (step 4)."""
    from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET, calc_fv_from_dict as calc_fv
    from statsplusplus.evaluation.surplus import fv_from_peak_war
    p = _sp()
    p["_pitcher_dist"] = _pitcher_dist([1.0, 2.0, 3.0])
    fv, risk = calc_fv(p)
    assert p["_fv_continuous"] == pytest.approx(fv_from_peak_war(2.0, ABSOLUTE_LADDER_BUCKET, None))
    assert fv == 50 and risk in ("Low", "Medium", "High", "Extreme")


def test_the_sub40_ladder_is_monotone_at_any_floor_and_round_trips():
    """A floor above the FV-25 rung (-1.2) used to run the ladder backwards; the rungs are pushed up in order, so the ladder
    rises with WAR at any floor and the two functions are inverses above the FV-20 rung."""
    from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv
    for floor in (None, -2.4, -1.44, -1.06, -1.0, -0.3, 0.2, 0.9):
        wars = [peak_war_from_fv(float(fv), "SP", None, war_floor=floor) for fv in range(20, 81, 5)]
        assert wars == sorted(wars) and len(set(wars)) == len(wars), floor
        for fv in range(20, 81, 5):
            w = peak_war_from_fv(float(fv), "SP", None, war_floor=floor)
            assert fv_from_peak_war(w, "SP", None, war_floor=floor) == pytest.approx(fv)
        assert fv_from_peak_war(-9.0, "SP", None, war_floor=floor) == 20.0


def test_calc_fv_pitcher_counts_a_bust_as_replacement_and_penalties_move_below_35():
    """FV is the grade of the mean of max(point, 0): a pitcher whose points all sit below replacement grades 35, and the
    documented penalty moves him below 35 through the ladder. No clamp at the league floor."""
    from statsplusplus.evaluation.fv import calc_fv_with_dist
    grades = []
    for mean in (-1.3, -1.05, -0.8, 0.0):
        _, _, fvc, _ = calc_fv_with_dist(48, 55, 21, "RP", 26, is_pitcher=True, run_anchor={"sat_bot": -1.0},
                                         pitcher_dist=_pitcher_dist([mean - 0.01, mean, mean + 0.01]))
        grades.append(fvc)
    assert grades[:3] == [35.0, 35.0, 35.0] and grades == sorted(grades)
    _, _, pen, _ = calc_fv_with_dist(48, 55, 21, "RP", 26, is_pitcher=True, run_anchor={"sat_bot": -1.0},
                                     stuff_l=20, stuff_r=40,   # weak platoon split -5
                                     pitcher_dist=_pitcher_dist([-1.1, -1.0, -0.9]))
    assert pen == pytest.approx(30.0)


def test_calc_fv_pitcher_without_a_distribution_is_refused():
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    with pytest.raises(ValueError):
        calc_fv(_sp())

def test_calc_fv_ss():
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    fv, risk = calc_fv(_ss())
    assert fv == 60
    assert risk in ("Low", "Medium", "High", "Extreme")

def test_calc_fv_rp_reads_the_same_ladder_with_no_cap():
    """No RP cap and no RP potential discount: a reliever with a starter's distribution gets the starter's FV."""
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    sp, rp = _sp(), _rp()
    big = _pitcher_dist([4.0, 5.0, 6.0])
    sp["_pitcher_dist"] = rp["_pitcher_dist"] = big
    rp["Acc"] = sp["Acc"] = "A"
    fv_sp, _ = calc_fv(sp)
    fv_rp, _ = calc_fv(rp)
    assert fv_rp == fv_sp and fv_rp > 55


def test_calc_fv_pitcher_penalty_lowers_the_grade_by_its_points():
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    a, b, c = _sp(), _sp(), _sp()
    a["_pitcher_dist"] = b["_pitcher_dist"] = c["_pitcher_dist"] = _pitcher_dist([1.5, 2.5, 3.5])
    b["Stf_L"], b["Stf_R"] = 1, 80          # weak platoon split (stuff), 20-80 after normalisation
    c["Acc"] = "L"                          # scouting accuracy carries no penalty (finalization §5h)
    calc_fv(a)
    calc_fv(b)
    calc_fv(c)
    assert b["_fv_continuous"] == pytest.approx(a["_fv_continuous"] - 5.0) and b["_fv_penalty"] == 5.0
    assert c["_fv_continuous"] == a["_fv_continuous"] and c["_fv_penalty"] == a["_fv_penalty"] == 0.0


# ---------------------------------------------------------------------------
# peak_war_from_ovr()
# ---------------------------------------------------------------------------

def test_peak_war_sp():
    """SP at OVR 60 should produce reasonable WAR (2-4 range)."""
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr
    war = peak_war_from_ovr(60, 'SP')
    assert 2.0 <= war <= 4.0

def test_peak_war_rp():
    """RP at OVR 55 should produce lower WAR than SP (RP cap)."""
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr
    war = peak_war_from_ovr(55, 'RP')
    assert 0.5 <= war <= 1.5

def test_peak_war_ss():
    """SS at OVR 65 should produce premium-position WAR."""
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr
    war = peak_war_from_ovr(65, 'SS')
    assert 4.0 <= war <= 7.0

def test_peak_war_cof():
    """COF at OVR 55 should produce moderate WAR."""
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr
    war = peak_war_from_ovr(55, 'COF')
    assert 2.0 <= war <= 4.0

def test_peak_war_monotonic():
    """Higher Ovr should always produce higher WAR for the same bucket."""
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr
    for bucket in ('SP', 'RP', 'SS', 'COF'):
        wars = [peak_war_from_ovr(ovr, bucket) for ovr in range(40, 85, 5)]
        assert wars == sorted(wars), f"{bucket} WAR not monotonic: {wars}"


# ---------------------------------------------------------------------------
# aging_mult()
# ---------------------------------------------------------------------------

def test_aging_sp_at_peak():
    from statsplusplus.evaluation.war import aging_mult
    assert aging_mult(28, 'SP') == 1.0

def test_aging_hitter_at_peak():
    from statsplusplus.evaluation.war import aging_mult
    assert aging_mult(28, 'SS') == 1.0

def test_aging_sp_decline():
    from statsplusplus.evaluation.war import aging_mult
    assert round(aging_mult(33, 'SP'), 4) == 0.6600

def test_aging_hitter_decline():
    from statsplusplus.evaluation.war import aging_mult
    assert round(aging_mult(30, 'SS'), 4) == 0.9200

def test_aging_rp_late():
    from statsplusplus.evaluation.war import aging_mult
    assert round(aging_mult(35, 'RP'), 4) == 0.4300

def test_aging_monotonic_decline():
    """Aging multiplier should be non-increasing from peak age onward."""
    from statsplusplus.evaluation.war import aging_mult
    for bucket in ('SP', 'SS'):
        mults = [aging_mult(age, bucket) for age in range(28, 41)]
        assert mults == sorted(mults, reverse=True), f"{bucket} aging not monotonic"
