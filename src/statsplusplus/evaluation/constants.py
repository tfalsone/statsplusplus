"""Model constants and calibrated weight loading.

All valuation model constants live here. Calibrated values come from
model_weights.json, read only by ``config.evaluation_context.load_evaluation_context``,
which hands them to callers as ``EvaluationContext.weights``. No I/O in this module.

Design: this module provides:
  - Default constant values (always available, no I/O)
  - A `ModelWeights` dataclass that bundles all calibrated tables together
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Model epoch (history version stamp)
# ---------------------------------------------------------------------------
# Bump on every model change that moves stored grades (FV, composite, surplus). fv_calc stamps it on every
# player_evaluation row (model_epoch); the farm report stamps it on each history/prospects.json entry and the
# roster-note guide on each history/roster_notes.json note. Deltas compare entries of one epoch only; across a
# boundary they read "model change (epoch a -> b)". Unstamped rows and entries are epoch 0 (before the stamp).
MODEL_EPOCH: int = 1


# ---------------------------------------------------------------------------
# wOBA (offensive tool-weight target)
# ---------------------------------------------------------------------------
# The offensive hitter tools (contact/gap/power/eye) are regressed against
# per-player wOBA rather than total WAR. WAR bundles defense/baserunning/
# positional value, which contaminates the offensive tool weights (gap ends
# up dominant because gap-hitters sit at premium defensive positions). wOBA is
# a plate-production-only measure (baserunning excluded by construction), so it
# isolates offensive value.
#
# OOTP exposes wOBA only at the TEAM level, not per player, so we compute
# per-player wOBA from raw counting stats using linear weights derived per
# league/year from the run environment (see woba_weights_from_run_env). The
# canonical FanGraphs 2013 shape below is the fixed weight *structure*; the
# derivation scales it so that our league wOBA matches OOTP's stored league
# wOBA for that season. When the anchor season is too small (early in a
# league's life / an in-progress season), we fall back to this canonical set.

# Hybrid runs->composite mapping: target composite points per 1 WAR of value.
# The runs->composite slope = COMPOSITE_PTS_PER_WAR / league runs_per_win. This
# anchors the composite SPREAD to WAR (one win ~ 4 grade points) instead of the
# old self-referential comp_sd = pstdev(prior composites) loop, which re-froze
# whatever compression already existed (a ~1 WAR gap read as only ~2 pts).
COMPOSITE_PTS_PER_WAR: float = 4.0

# Canonical wOBA linear weights (FanGraphs 2013). Used as the fixed shape that
# gets run-environment-scaled, and as the small-sample fallback.
CANONICAL_WOBA_WEIGHTS: dict[str, float] = {
    "ubb": 0.690,   # unintentional walk
    "hbp": 0.722,   # hit by pitch
    "b1":  0.888,   # single
    "b2":  1.271,   # double
    "b3":  1.616,   # triple
    "hr":  2.101,   # home run
}

# Sample-size guards for deriving per-league/year wOBA weights from the run
# environment. Below these thresholds the OOTP league-wOBA anchor is unreliable
# (thin or in-progress season) and we fall back to CANONICAL_WOBA_WEIGHTS.
# Configurable — raise MIN_PA_PER_TEAM toward a full season (~6000) to only
# ever derive from a near-complete season, at the cost of falling back to
# canonical more often early in a league's life.
WOBA_MIN_TEAM_SEASONS: int = 8
WOBA_MIN_PA_PER_TEAM: int = 3000  # ~half a season

# ---------------------------------------------------------------------------
# Aging curves
# ---------------------------------------------------------------------------

AGING_HITTER: dict[int, float] = {
    27: 1.00, 28: 1.00, 29: 0.97, 30: 0.92, 31: 0.84,
    32: 0.76, 33: 0.68, 34: 0.60, 35: 0.51, 36: 0.42,
    37: 0.34, 38: 0.25, 39: 0.17, 40: 0.10, 42: 0.04,
}

AGING_PITCHER: dict[int, float] = {
    27: 1.00, 28: 1.00, 29: 0.97, 30: 0.93, 31: 0.85,
    32: 0.76, 33: 0.66, 34: 0.54, 35: 0.43, 36: 0.33,
    37: 0.24, 38: 0.16, 39: 0.10, 40: 0.05,
}

# ---------------------------------------------------------------------------
# OVR → WAR fallback table (used when no calibrated tables exist)
# ---------------------------------------------------------------------------

OVR_TO_WAR_DEFAULT: list[tuple[int, float, float, float]] = [
    # (Ovr, hitter_WAR, SP_WAR, RP_WAR)
    (80, 9.0, 8.0, 2.5),
    (75, 7.5, 6.5, 2.0),
    (70, 6.0, 5.5, 1.5),
    (65, 4.5, 4.0, 1.2),
    (60, 3.2, 2.8, 1.0),
    (55, 2.2, 1.9, 0.7),
    (50, 2.0, 1.7, 0.5),
    (45, 1.0, 0.8, 0.3),
    (40, 0.2, 0.2, 0.1),
]

# ---------------------------------------------------------------------------
# FV → peak WAR tables (defaults, overridden by calibration)
# ---------------------------------------------------------------------------

FV_TO_PEAK_WAR_DEFAULT: dict[int, float] = {
    80: 10.0, 70: 7.0, 65: 5.5, 60: 4.2, 55: 2.9, 50: 2.0, 45: 1.2, 40: 0.5,
}

# Sub-40 role ladder (industry 20-80 role scale): 40 = bench/depth, 35 = up/down
# AAAA, 30 = organizational, 25/20 = fringe/won't-reach-MLB. Used by the ceiling-
# anchored FV to grade below-replacement talent (a bad bat or miscast glove whose
# projected peak WAR is sub-replacement) instead of flooring everyone at FV 40.
# The 20-floor WAR is overridden per-league by the run-space saturation bottom cap
# (anchor.sat_bot) when available. These are TALENT grades; a prospect's surplus keeps its $0
# floor separately (he can be released at no cost), while an established player owes his guaranteed money (can be < 0).
# FV is the ladder grade of the mean of max(peak WAR, REPLACEMENT_WAR) over a prospect's outcomes: a bust below replacement
# counts as replacement, as surplus already prices it (Session 122, finalization step 2b).
REPLACEMENT_WAR: float = 0.0

FV_SUB40_WAR_LADDER: dict[int, float] = {
    35: 0.0, 30: -0.6, 25: -1.2, 20: -2.0,
}

# ---------------------------------------------------------------------------
# Outcome-distribution prior (hitters) -- PROVISIONAL
# ---------------------------------------------------------------------------
# Parameters of the shared peak-WAR outcome distribution
# (evaluation/outcome_dist.py). PROVISIONAL: development rates cannot be
# identified from the ratings history stored so far (< 2.6 years; design
# outcome-distribution §9.8), so these are a documented prior, not a fit. The
# per-refresh validation report (data/outcome_validation.py) checks them against
# population flow and rating transitions but never fits them. Revisit once 3-4
# full seasons of ratings_history exist. Per-league override: ``OUTCOME_PRIOR``
# key in model_weights.json (shallow-merged; ``bust_base`` merged per level).
OUTCOME_PRIOR: dict[str, Any] = {
    # Beta concentration of the realized share of the floor->ceiling gap.
    "kappa": 4.0,
    # P(bust: stall at the floor) by level, before age / gap / stat adjustments.
    "bust_base": {
        "draft": 0.225, "rookie": 0.225, "usl": 0.225, "dsl": 0.225, "intl": 0.25,
        "a-short": 0.20, "a": 0.175, "aa": 0.125, "aaa": 0.075, "mlb": 0.025,
    },
    "bust_base_default": 0.20,       # level not in bust_base
    "bust_age_slope": 0.015,         # per year relative to LEVEL_NORM_AGE (signed)
    "bust_max": 0.425,               # clamp of the age-adjusted base
    "bust_gap_full": 15.0,           # score gap at which the full bust rate applies
    "gap_point_mass": 2.0,           # ceiling - floor score gap at or below this: no gap
    "closure_cap": 0.98,             # cap on the Beta mean (gap-closure rate)
    "closure_floor": 0.02,           # floor on the Beta mean
    # The Beta mean (share of the gap closed, given no stall) is no longer a table here: it is the
    # league's measured effective closure by 27 divided by (1 - p_bust), so the distribution's expected
    # share equals the measured one (Phase 3; ``evaluation.development.closure_by_age``). The former
    # ``closure_cap_by_age`` (eMLB-sourced 23+ caps) is retired.
}

# ---------------------------------------------------------------------------
# Development-rate measurement (report only until Phase 2)
# ---------------------------------------------------------------------------
# A consecutive snapshot pair whose median change in the four current (or
# potential) hitting tools reaches this many 20-80 grade points is a league-wide
# re-grade (the game re-scaled every rating), not development. Used by the
# outcome-validation transitions and the development-rate measurement.
REGRADE_MEDIAN_SHIFT: float = 0.5

# Engine switches in the development-rate measurement (revised D3 / R-E4): a snapshot pair
# of at most SWITCH_MAX_DAYS days whose league-wide median change in any rating group is at
# least SWITCH_MIN_RAW_POINTS RAW rating points on the league's own scale is a rescale (not
# development). A cycle that contains one is excluded, as is a cycle with a snapshot gap longer
# than UNOBSERVABLE_GAP_DAYS (a switch could hide inside it).
SWITCH_MIN_RAW_POINTS: int = 2
SWITCH_MAX_DAYS: int = 90
UNOBSERVABLE_GAP_DAYS: int = 180

# Per-league blend of the common development prior with the league's own measured seasons
# (evaluation-model-finalization Phase 2, D1): w = S / (S + S0), S = distinct seasons of usable
# cycles. An age whose own evidence is below DEVELOPMENT_MIN_PLAYERS distinct players (summed
# over seasons) keeps the prior. Season-to-season spread bands group the ages 17-26.
DEVELOPMENT_BLEND_S0: float = 2.0
DEVELOPMENT_MIN_PLAYERS: int = 40
DEVELOPMENT_AGE_BANDS: tuple[tuple[int, int], ...] = ((17, 19), (20, 22), (23, 26))
# Pitcher per-tool development (pitcher-evaluation step 2). Bands of the joint (stuff, movement, control) player-year
# samples: finer than the rate bands because the tools' growth differs most between 17-19, 20-22 and 23-24, and age 25-26
# is the potential-convergence step (design.md section 2.4).
PITCHER_JOINT_BANDS: tuple[tuple[int, int], ...] = ((17, 19), (20, 22), (23, 24), (25, 26))
PITCHER_JOINT_N: int = 128             # rows kept per season and band (evenly spaced by rank of summed growth); design says at most 256
PITCHER_JOINT_MIN_OBS: int = 40        # a band needs this many player-years of the league to use its own sample
PITCHER_TOOLS: tuple[str, ...] = ("stuff", "movement", "hra", "control")
PITCHER_MOVEMENT_TOOLS: tuple[str, ...] = ("hra", "movement")
# Pitcher performance modifier (pitcher-evaluation step 6, design 5.3, decision P4 / D8). perf = -(FIP - the level's
# environment FIP) in runs per 9 at the level pitched most in the prior season (at least PERF_MIN_IP), residualized on the
# spine's FIP from the current ratings and clamped to +-PERF_CLAMP. Each year's growth and revision shares of every tool
# shift by beta * resid * IP / (IP + PERF_IP0) * (1 - MLB stat confidence), bounded to +-PERF_SHIFT_MAX.
PERF_MIN_IP: float = 40.0
PERF_CLAMP: float = 2.5
PERF_IP0: float = 60.0
PERF_SHIFT_MAX: float = 0.15
# Pooled prior per run of FIP (Phase A, design 2.5: vMLB 2033, PPL 1953 / 1954); a league's own seasons blend in with the
# development rates' shrinkage, w = seasons / (seasons + DEVELOPMENT_BLEND_S0).
PERF_BETA_PRIOR: dict[str, float] = {"growth": 0.04, "revision": 0.04}
# Measurement sample (Phase A): prospects 17-25 at the cycle start, mean gap of the three tools >= 3, under 50 MLB IP.
PERF_SAMPLE_AGES: tuple[int, int] = (17, 25)
PERF_SAMPLE_MIN_GAP: float = 3.0
PERF_SAMPLE_MAX_MLB_IP: float = 50.0
PERF_MIN_SEASON_N: int = 60            # a season's fit needs this many prospects to count as a league season
# Hitters' MiLB panel line (display only, pitcher evaluation step 8 review): OPS above the level's environment at the
# level batted most in the prior season (at least HITTER_PERF_MIN_PA), residualized on the ratings' projected wOBA.
# The MLB-PA cap is the rookie line (130), as PERF_SAMPLE_MAX_MLB_IP is the pitchers' 50 IP.
HITTER_PERF_MIN_PA: float = 150.0
HITTER_PERF_SAMPLE_MAX_MLB_PA: float = 130.0
# HELD (step 6 review): the modifier failed V-D1 held out by league, so no evaluation applies the shift; the fit is
# measured each season and reported (scripts/research/pitcher_step6_report.py). If it is enabled later, a player's
# shifted paths are an exact per-player rebuild of his path table, not an interpolation grid.
# Experimental, hidden league settings (D2): the OOTP development settings a commissioner may know.
# Regime markers only (a change restarts the learned history) and a divergence warning; never
# applied as rate multipliers.
EXPERIMENTAL_DEVELOPMENT_KEYS: tuple[str, ...] = (
    "batter_development_speed", "pitcher_development_speed", "aging_speed", "talent_change_randomness",
)
# End of development (R-I4): the first age from which the league's blended growth stays below this
# share of the gap per year (hitters 25 on the shipped prior; a type still growing at the last measured
# age 26 ends at 27, the horizon of the measurement). Player projection and the aging hand-off use it.
DEVELOPMENT_END_GROWTH: float = 0.02
DEVELOPMENT_LAST_AGE: int = 26         # last age the rates measure; closure is "by 27"
# The legacy risk label (dev_confidence thresholds .40 / .25) was set when the gap-closure tables ran
# near .85. Measured closure includes stalls and runs about half of that, so the label's closure term is
# scaled by this factor to keep the labels' meaning until risk labels are retired (Phase 5).
RISK_CLOSURE_SCALE: float = 2.0
DEVELOPMENT_BREAK_SDS: float = 2.0     # a season this many between-season sds from its reference is flagged
# BEGIN DEVELOPMENT_PRIOR (generated by scripts/research/development_rates_report.py prior; do not edit by hand)
DEVELOPMENT_PRIOR: dict[str, Any] = {
    "version": 2,
    "method": "Per-season trimmed-mean rates (top 1% of gainers per age dropped, scouting-noise corrected, released players stalled) of whole quiet-period cycles with no engine switch and no snapshot gap over 180 days, pooled with equal weight per season (a season is the unit of evidence); overlapping cycles that hold one season count once. Quantiles are the equal-weight mean of the seasons' quantiles. Spread is the between-season sd pooled over the ages of each band and over leagues with two or more seasons.",
    "sources": (
        {"league": "vMLB", "baseline": "baseline-s112", "seasons": (2034,), "cycles": {2034: ['2033-10-04 -> 2034-10-07', '2033-11-13 -> 2034-11-04']}},
        {"league": "PPL", "baseline": "baseline-s112", "seasons": (1954, 1955), "cycles": {1954: ['1954-02-08 -> 1955-02-24', '1954-03-08 -> 1955-03-07'], 1955: ['1954-11-08 -> 1955-11-19', '1954-12-05 -> 1955-11-19']}},
    ),
    "source_settings": None,   # the source leagues' OOTP development settings are unknown
    "hitters": {
        "ages": {
            17: {"growth": 0.0088, "revision": -0.0501, "n_seasons": 3, "n_obs": 3731, "n_players": 2027,
                "growth_q": {"p05": -0.0885, "p10": -0.0564, "p25": -0.0020, "p50": -0.0019, "p75": 0.0292, "p90": 0.0896, "p95": 0.1210},
                "revision_q": {"p05": -0.2076, "p10": -0.1593, "p25": -0.0977, "p50": -0.0264, "p75": 0.0000, "p90": 0.0560, "p95": 0.0936}},
            18: {"growth": 0.0450, "revision": -0.0745, "n_seasons": 3, "n_obs": 2910, "n_players": 1583,
                "growth_q": {"p05": -0.0826, "p10": -0.0505, "p25": -0.0020, "p50": 0.0181, "p75": 0.1019, "p90": 0.1800, "p95": 0.2215},
                "revision_q": {"p05": -0.2770, "p10": -0.2137, "p25": -0.1272, "p50": -0.0567, "p75": 0.0000, "p90": 0.0373, "p95": 0.0966}},
            19: {"growth": 0.1026, "revision": -0.0883, "n_seasons": 3, "n_obs": 2732, "n_players": 1499,
                "growth_q": {"p05": -0.0299, "p10": -0.0020, "p25": -0.0019, "p50": 0.0886, "p75": 0.1828, "p90": 0.2748, "p95": 0.3340},
                "revision_q": {"p05": -0.3254, "p10": -0.2658, "p25": -0.1602, "p50": -0.0681, "p75": 0.0000, "p90": 0.0463, "p95": 0.1065}},
            20: {"growth": 0.1409, "revision": -0.0789, "n_seasons": 3, "n_obs": 2957, "n_players": 1623,
                "growth_q": {"p05": -0.0378, "p10": -0.0020, "p25": 0.0086, "p50": 0.1353, "p75": 0.2461, "p90": 0.3525, "p95": 0.4280},
                "revision_q": {"p05": -0.3334, "p10": -0.2552, "p25": -0.1505, "p50": -0.0532, "p75": 0.0000, "p90": 0.0589, "p95": 0.1411}},
            21: {"growth": 0.1491, "revision": -0.0807, "n_seasons": 3, "n_obs": 3164, "n_players": 1724,
                "growth_q": {"p05": -0.0927, "p10": -0.0175, "p25": -0.0006, "p50": 0.1381, "p75": 0.2752, "p90": 0.4241, "p95": 0.5248},
                "revision_q": {"p05": -0.5010, "p10": -0.3530, "p25": -0.1850, "p50": -0.0381, "p75": 0.0000, "p90": 0.1560, "p95": 0.2416}},
            22: {"growth": 0.1507, "revision": -0.0978, "n_seasons": 3, "n_obs": 2754, "n_players": 1515,
                "growth_q": {"p05": -0.1885, "p10": -0.0511, "p25": -0.0021, "p50": 0.0961, "p75": 0.3022, "p90": 0.5134, "p95": 0.6981},
                "revision_q": {"p05": -0.7269, "p10": -0.4929, "p25": -0.2501, "p50": -0.0484, "p75": 0.0000, "p90": 0.2128, "p95": 0.4356}},
            23: {"growth": 0.1201, "revision": -0.1006, "n_seasons": 3, "n_obs": 2084, "n_players": 1151,
                "growth_q": {"p05": -0.3124, "p10": -0.1664, "p25": -0.0022, "p50": 0.0101, "p75": 0.2607, "p90": 0.5589, "p95": 0.7481},
                "revision_q": {"p05": -0.8414, "p10": -0.6337, "p25": -0.2564, "p50": -0.0239, "p75": 0.0000, "p90": 0.2455, "p95": 0.4513}},
            24: {"growth": 0.0463, "revision": -0.1213, "n_seasons": 3, "n_obs": 1715, "n_players": 952,
                "growth_q": {"p05": -0.6103, "p10": -0.2630, "p25": -0.0024, "p50": -0.0020, "p75": 0.1074, "p90": 0.4316, "p95": 0.7385},
                "revision_q": {"p05": -1.0104, "p10": -0.7582, "p25": -0.3028, "p50": -0.0179, "p75": 0.0000, "p90": 0.2125, "p95": 0.4403}},
            25: {"growth": -0.0174, "revision": -0.2931, "n_seasons": 3, "n_obs": 1496, "n_players": 858,
                "growth_q": {"p05": -0.6859, "p10": -0.4296, "p25": -0.0024, "p50": -0.0021, "p75": 0.0008, "p90": 0.2490, "p95": 0.4705},
                "revision_q": {"p05": -1.0253, "p10": -0.9168, "p25": -0.6143, "p50": -0.2395, "p75": 0.0000, "p90": 0.0000, "p95": 0.1480}},
            26: {"growth": -0.0273, "revision": -0.3326, "n_seasons": 3, "n_obs": 1085, "n_players": 627,
                "growth_q": {"p05": -0.7266, "p10": -0.5731, "p25": -0.0024, "p50": -0.0022, "p75": 0.0008, "p90": 0.2740, "p95": 0.4922},
                "revision_q": {"p05": -1.1680, "p10": -1.0104, "p25": -0.6954, "p50": -0.2256, "p75": 0.0000, "p90": 0.0000, "p95": 0.1978}},
        },
        "spread": {
            "17-19": {"growth_sd": 0.0068, "revision_sd": 0.0213, "dof": 3},
            "20-22": {"growth_sd": 0.0340, "revision_sd": 0.0187, "dof": 3},
            "23-26": {"growth_sd": 0.0259, "revision_sd": 0.0503, "dof": 4},
        },
    },
    "pitchers": {
        "ages": {
            17: {"growth": 0.0126, "revision": -0.0524, "n_seasons": 3, "n_obs": 3275, "n_players": 1776,
                "growth_q": {"p05": -0.1311, "p10": -0.0965, "p25": -0.0017, "p50": -0.0016, "p75": 0.0722, "p90": 0.1131, "p95": 0.1525},
                "revision_q": {"p05": -0.2845, "p10": -0.2281, "p25": -0.1200, "p50": 0.0000, "p75": 0.0000, "p90": 0.1273, "p95": 0.1896}},
            18: {"growth": 0.0476, "revision": -0.0594, "n_seasons": 3, "n_obs": 2811, "n_players": 1523,
                "growth_q": {"p05": -0.1190, "p10": -0.0575, "p25": -0.0017, "p50": -0.0016, "p75": 0.1028, "p90": 0.1872, "p95": 0.2393},
                "revision_q": {"p05": -0.2905, "p10": -0.2443, "p25": -0.1315, "p50": 0.0000, "p75": 0.0000, "p90": 0.1212, "p95": 0.1780}},
            19: {"growth": 0.0896, "revision": -0.0560, "n_seasons": 3, "n_obs": 2404, "n_players": 1315,
                "growth_q": {"p05": -0.0435, "p10": -0.0017, "p25": -0.0016, "p50": 0.0660, "p75": 0.1667, "p90": 0.2489, "p95": 0.3034},
                "revision_q": {"p05": -0.3221, "p10": -0.2498, "p25": -0.1468, "p50": -0.0266, "p75": 0.0000, "p90": 0.1428, "p95": 0.2018}},
            20: {"growth": 0.1079, "revision": -0.0592, "n_seasons": 3, "n_obs": 2434, "n_players": 1335,
                "growth_q": {"p05": -0.0935, "p10": -0.0240, "p25": -0.0016, "p50": 0.1056, "p75": 0.2095, "p90": 0.3085, "p95": 0.4090},
                "revision_q": {"p05": -0.3651, "p10": -0.2988, "p25": -0.1662, "p50": 0.0000, "p75": 0.0246, "p90": 0.1887, "p95": 0.3065}},
            21: {"growth": 0.1167, "revision": -0.0575, "n_seasons": 3, "n_obs": 2523, "n_players": 1382,
                "growth_q": {"p05": -0.1396, "p10": -0.0473, "p25": -0.0016, "p50": 0.1169, "p75": 0.2284, "p90": 0.4083, "p95": 0.5449},
                "revision_q": {"p05": -0.4540, "p10": -0.3470, "p25": -0.2007, "p50": 0.0000, "p75": 0.0581, "p90": 0.3215, "p95": 0.5199}},
            22: {"growth": 0.1421, "revision": -0.0048, "n_seasons": 3, "n_obs": 2026, "n_players": 1113,
                "growth_q": {"p05": -0.2388, "p10": -0.0574, "p25": -0.0015, "p50": 0.1036, "p75": 0.2892, "p90": 0.4724, "p95": 0.5574},
                "revision_q": {"p05": -0.4996, "p10": -0.3650, "p25": -0.1791, "p50": 0.0000, "p75": 0.1999, "p90": 0.4276, "p95": 0.5660}},
            23: {"growth": 0.1081, "revision": -0.0535, "n_seasons": 3, "n_obs": 1404, "n_players": 775,
                "growth_q": {"p05": -0.1939, "p10": -0.0852, "p25": -0.0015, "p50": 0.0396, "p75": 0.2807, "p90": 0.4535, "p95": 0.5708},
                "revision_q": {"p05": -0.5280, "p10": -0.4233, "p25": -0.2134, "p50": 0.0000, "p75": 0.0570, "p90": 0.3368, "p95": 0.4996}},
            24: {"growth": 0.1032, "revision": -0.0392, "n_seasons": 3, "n_obs": 1078, "n_players": 592,
                "growth_q": {"p05": -0.3897, "p10": -0.1391, "p25": -0.0014, "p50": 0.0034, "p75": 0.2761, "p90": 0.4618, "p95": 0.6870},
                "revision_q": {"p05": -0.6669, "p10": -0.5127, "p25": -0.2526, "p50": 0.0000, "p75": 0.1571, "p90": 0.4388, "p95": 0.5541}},
            25: {"growth": 0.0812, "revision": -0.2756, "n_seasons": 3, "n_obs": 729, "n_players": 413,
                "growth_q": {"p05": -0.4456, "p10": -0.2373, "p25": -0.0015, "p50": 0.0032, "p75": 0.3029, "p90": 0.5086, "p95": 0.6760},
                "revision_q": {"p05": -0.9891, "p10": -0.7801, "p25": -0.5336, "p50": -0.2865, "p75": 0.0000, "p90": 0.1619, "p95": 0.5045}},
            26: {"growth": 0.0314, "revision": -0.2974, "n_seasons": 3, "n_obs": 363, "n_players": 213,
                "growth_q": {"p05": -0.6616, "p10": -0.4115, "p25": -0.0013, "p50": 0.0032, "p75": 0.1848, "p90": 0.4477, "p95": 0.6684},
                "revision_q": {"p05": -1.0253, "p10": -0.7904, "p25": -0.5405, "p50": -0.2501, "p75": 0.0000, "p90": 0.0000, "p95": 0.4109}},
        },
        "spread": {
            "17-19": {"growth_sd": 0.0157, "revision_sd": 0.0108, "dof": 3},
            "20-22": {"growth_sd": 0.0387, "revision_sd": 0.0146, "dof": 3},
            "23-26": {"growth_sd": 0.0523, "revision_sd": 0.0818, "dof": 4},
        },
    },
    # A source league blends against the prior built without its own seasons (leave-one-out).
    "leave_one_out": {
        "vMLB": {
            "hitters": {"ages": {
                17: {"growth": 0.0083, "revision": -0.0425, "n_seasons": 2, "n_obs": 2228, "n_players": 1194,
                    "growth_q": {"p05": -0.0782, "p10": -0.0489, "p25": -0.0028, "p50": -0.0027, "p75": 0.0299, "p90": 0.0865, "p95": 0.1175},
                    "revision_q": {"p05": -0.1877, "p10": -0.1416, "p25": -0.0810, "p50": -0.0169, "p75": 0.0000, "p90": 0.0461, "p95": 0.0837}},
                18: {"growth": 0.0478, "revision": -0.0632, "n_seasons": 2, "n_obs": 1916, "n_players": 1027,
                    "growth_q": {"p05": -0.0678, "p10": -0.0397, "p25": -0.0028, "p50": 0.0274, "p75": 0.1000, "p90": 0.1708, "p95": 0.2087},
                    "revision_q": {"p05": -0.2607, "p10": -0.1938, "p25": -0.1086, "p50": -0.0388, "p75": 0.0000, "p90": 0.0409, "p95": 0.0929}},
                19: {"growth": 0.0906, "revision": -0.0810, "n_seasons": 2, "n_obs": 1729, "n_players": 942,
                    "growth_q": {"p05": -0.0246, "p10": -0.0028, "p25": -0.0027, "p50": 0.0756, "p75": 0.1570, "p90": 0.2312, "p95": 0.2774},
                    "revision_q": {"p05": -0.2929, "p10": -0.2417, "p25": -0.1423, "p50": -0.0634, "p75": 0.0000, "p90": 0.0407, "p95": 0.0813}},
                20: {"growth": 0.1257, "revision": -0.0775, "n_seasons": 2, "n_obs": 1509, "n_players": 821,
                    "growth_q": {"p05": -0.0548, "p10": -0.0028, "p25": 0.0000, "p50": 0.1228, "p75": 0.2235, "p90": 0.3101, "p95": 0.3858},
                    "revision_q": {"p05": -0.3306, "p10": -0.2525, "p25": -0.1419, "p50": -0.0567, "p75": 0.0000, "p90": 0.0589, "p95": 0.1278}},
                21: {"growth": 0.1320, "revision": -0.0853, "n_seasons": 2, "n_obs": 1419, "n_players": 760,
                    "growth_q": {"p05": -0.1110, "p10": -0.0260, "p25": -0.0007, "p50": 0.1151, "p75": 0.2487, "p90": 0.3800, "p95": 0.4733},
                    "revision_q": {"p05": -0.5006, "p10": -0.3415, "p25": -0.1838, "p50": -0.0572, "p75": 0.0000, "p90": 0.1520, "p95": 0.2354}},
                22: {"growth": 0.1358, "revision": -0.0947, "n_seasons": 2, "n_obs": 1398, "n_players": 750,
                    "growth_q": {"p05": -0.1674, "p10": -0.0448, "p25": -0.0028, "p50": 0.1040, "p75": 0.2738, "p90": 0.4407, "p95": 0.5512},
                    "revision_q": {"p05": -0.5941, "p10": -0.4298, "p25": -0.2405, "p50": -0.0727, "p75": 0.0000, "p90": 0.2042, "p95": 0.3626}},
                23: {"growth": 0.1163, "revision": -0.0940, "n_seasons": 2, "n_obs": 1259, "n_players": 683,
                    "growth_q": {"p05": -0.2375, "p10": -0.1343, "p25": -0.0030, "p50": 0.0153, "p75": 0.2539, "p90": 0.4575, "p95": 0.6094},
                    "revision_q": {"p05": -0.7491, "p10": -0.5268, "p25": -0.2453, "p50": -0.0358, "p75": 0.0000, "p90": 0.2548, "p95": 0.4470}},
                24: {"growth": 0.0491, "revision": -0.1112, "n_seasons": 2, "n_obs": 1069, "n_players": 584,
                    "growth_q": {"p05": -0.4773, "p10": -0.2531, "p25": -0.0032, "p50": -0.0027, "p75": 0.1270, "p90": 0.3911, "p95": 0.6119},
                    "revision_q": {"p05": -1.0026, "p10": -0.6410, "p25": -0.2745, "p50": -0.0268, "p75": 0.0000, "p90": 0.2108, "p95": 0.4075}},
                25: {"growth": -0.0114, "revision": -0.2841, "n_seasons": 2, "n_obs": 943, "n_players": 519,
                    "growth_q": {"p05": -0.5907, "p10": -0.3805, "p25": -0.0032, "p50": -0.0028, "p75": 0.0014, "p90": 0.2773, "p95": 0.4866},
                    "revision_q": {"p05": -1.0250, "p10": -0.8789, "p25": -0.5401, "p50": -0.2766, "p75": 0.0000, "p90": 0.0000, "p95": 0.1141}},
                26: {"growth": -0.0162, "revision": -0.2800, "n_seasons": 2, "n_obs": 709, "n_players": 399,
                    "growth_q": {"p05": -0.6305, "p10": -0.4357, "p25": -0.0032, "p50": -0.0029, "p75": 0.0014, "p90": 0.3149, "p95": 0.6198},
                    "revision_q": {"p05": -1.1311, "p10": -1.0026, "p25": -0.5468, "p50": -0.1302, "p75": 0.0000, "p90": 0.0000, "p95": 0.2017}},
            }},
            "pitchers": {"ages": {
                17: {"growth": 0.0123, "revision": -0.0567, "n_seasons": 2, "n_obs": 1783, "n_players": 959,
                    "growth_q": {"p05": -0.1230, "p10": -0.0893, "p25": -0.0022, "p50": -0.0020, "p75": 0.0672, "p90": 0.1059, "p95": 0.1464},
                    "revision_q": {"p05": -0.2849, "p10": -0.2322, "p25": -0.1139, "p50": 0.0000, "p75": 0.0000, "p90": 0.1083, "p95": 0.1818}},
                18: {"growth": 0.0442, "revision": -0.0640, "n_seasons": 2, "n_obs": 1667, "n_players": 892,
                    "growth_q": {"p05": -0.1230, "p10": -0.0859, "p25": -0.0022, "p50": -0.0020, "p75": 0.0975, "p90": 0.1819, "p95": 0.2352},
                    "revision_q": {"p05": -0.2939, "p10": -0.2423, "p25": -0.1311, "p50": 0.0000, "p75": 0.0000, "p90": 0.1109, "p95": 0.1644}},
                19: {"growth": 0.0753, "revision": -0.0588, "n_seasons": 2, "n_obs": 1318, "n_players": 721,
                    "growth_q": {"p05": -0.0649, "p10": -0.0022, "p25": -0.0021, "p50": 0.0423, "p75": 0.1478, "p90": 0.2248, "p95": 0.2749},
                    "revision_q": {"p05": -0.3178, "p10": -0.2507, "p25": -0.1493, "p50": -0.0399, "p75": 0.0000, "p90": 0.1409, "p95": 0.2034}},
                20: {"growth": 0.0913, "revision": -0.0719, "n_seasons": 2, "n_obs": 1053, "n_players": 574,
                    "growth_q": {"p05": -0.1399, "p10": -0.0356, "p25": -0.0021, "p50": 0.0946, "p75": 0.1863, "p90": 0.2918, "p95": 0.3933},
                    "revision_q": {"p05": -0.4010, "p10": -0.3342, "p25": -0.1784, "p50": 0.0000, "p75": 0.0369, "p90": 0.1975, "p95": 0.3315}},
                21: {"growth": 0.1179, "revision": -0.0741, "n_seasons": 2, "n_obs": 1037, "n_players": 554,
                    "growth_q": {"p05": -0.2090, "p10": -0.0706, "p25": -0.0020, "p50": 0.1206, "p75": 0.2403, "p90": 0.4418, "p95": 0.6050},
                    "revision_q": {"p05": -0.4825, "p10": -0.3787, "p25": -0.2278, "p50": 0.0000, "p75": 0.0872, "p90": 0.3541, "p95": 0.5747}},
                22: {"growth": 0.1384, "revision": -0.0098, "n_seasons": 2, "n_obs": 1030, "n_players": 555,
                    "growth_q": {"p05": -0.2553, "p10": -0.0858, "p25": -0.0019, "p50": 0.0824, "p75": 0.2923, "p90": 0.4606, "p95": 0.5798},
                    "revision_q": {"p05": -0.5013, "p10": -0.3766, "p25": -0.1831, "p50": 0.0000, "p75": 0.2005, "p90": 0.4490, "p95": 0.5925}},
                23: {"growth": 0.0909, "revision": -0.0806, "n_seasons": 2, "n_obs": 831, "n_players": 452,
                    "growth_q": {"p05": -0.2906, "p10": -0.1274, "p25": -0.0020, "p50": 0.0595, "p75": 0.2559, "p90": 0.4241, "p95": 0.5143},
                    "revision_q": {"p05": -0.5355, "p10": -0.4639, "p25": -0.2469, "p50": 0.0000, "p75": 0.0000, "p90": 0.3342, "p95": 0.5013}},
                24: {"growth": 0.0923, "revision": -0.0428, "n_seasons": 2, "n_obs": 599, "n_players": 323,
                    "growth_q": {"p05": -0.3364, "p10": -0.2083, "p25": -0.0017, "p50": 0.0052, "p75": 0.2489, "p90": 0.4363, "p95": 0.6886},
                    "revision_q": {"p05": -0.6583, "p10": -0.5125, "p25": -0.2507, "p50": 0.0000, "p75": 0.1529, "p90": 0.4101, "p95": 0.5747}},
                25: {"growth": 0.0586, "revision": -0.2720, "n_seasons": 2, "n_obs": 443, "n_players": 243,
                    "growth_q": {"p05": -0.4200, "p10": -0.2702, "p25": -0.0019, "p50": 0.0050, "p75": 0.2834, "p90": 0.5065, "p95": 0.5178},
                    "revision_q": {"p05": -0.9874, "p10": -0.8282, "p25": -0.5439, "p50": -0.2644, "p75": 0.0000, "p90": 0.2429, "p95": 0.5086}},
                26: {"growth": -0.0085, "revision": -0.3241, "n_seasons": 2, "n_obs": 251, "n_players": 147,
                    "growth_q": {"p05": -0.7358, "p10": -0.4886, "p25": -0.0018, "p50": 0.0050, "p75": 0.1063, "p90": 0.4152, "p95": 0.5065},
                    "revision_q": {"p05": -1.0250, "p10": -0.8436, "p25": -0.5627, "p50": -0.3751, "p75": 0.0000, "p90": 0.0000, "p95": 0.3683}},
            }},
        },
        "PPL": {
            "hitters": {"ages": {
                17: {"growth": 0.0100, "revision": -0.0655, "n_seasons": 1, "n_obs": 1503, "n_players": 833,
                    "growth_q": {"p05": -0.1091, "p10": -0.0713, "p25": -0.0004, "p50": -0.0004, "p75": 0.0277, "p90": 0.0957, "p95": 0.1281},
                    "revision_q": {"p05": -0.2474, "p10": -0.1946, "p25": -0.1310, "p50": -0.0455, "p75": 0.0000, "p90": 0.0757, "p95": 0.1134}},
                18: {"growth": 0.0395, "revision": -0.0971, "n_seasons": 1, "n_obs": 994, "n_players": 556,
                    "growth_q": {"p05": -0.1122, "p10": -0.0719, "p25": -0.0004, "p50": -0.0004, "p75": 0.1057, "p90": 0.1985, "p95": 0.2470},
                    "revision_q": {"p05": -0.3097, "p10": -0.2535, "p25": -0.1645, "p50": -0.0924, "p75": 0.0000, "p90": 0.0301, "p95": 0.1041}},
                19: {"growth": 0.1266, "revision": -0.1029, "n_seasons": 1, "n_obs": 1003, "n_players": 557,
                    "growth_q": {"p05": -0.0406, "p10": -0.0004, "p25": -0.0004, "p50": 0.1146, "p75": 0.2344, "p90": 0.3620, "p95": 0.4471},
                    "revision_q": {"p05": -0.3905, "p10": -0.3140, "p25": -0.1961, "p50": -0.0774, "p75": 0.0000, "p90": 0.0573, "p95": 0.1569}},
                20: {"growth": 0.1713, "revision": -0.0818, "n_seasons": 1, "n_obs": 1448, "n_players": 802,
                    "growth_q": {"p05": -0.0038, "p10": -0.0004, "p25": 0.0258, "p50": 0.1604, "p75": 0.2914, "p90": 0.4374, "p95": 0.5123},
                    "revision_q": {"p05": -0.3388, "p10": -0.2607, "p25": -0.1677, "p50": -0.0460, "p75": 0.0000, "p90": 0.0589, "p95": 0.1676}},
                21: {"growth": 0.1832, "revision": -0.0716, "n_seasons": 1, "n_obs": 1745, "n_players": 964,
                    "growth_q": {"p05": -0.0560, "p10": -0.0004, "p25": -0.0004, "p50": 0.1840, "p75": 0.3281, "p90": 0.5123, "p95": 0.6280},
                    "revision_q": {"p05": -0.5019, "p10": -0.3759, "p25": -0.1874, "p50": 0.0000, "p75": 0.0000, "p90": 0.1642, "p95": 0.2541}},
                22: {"growth": 0.1805, "revision": -0.1040, "n_seasons": 1, "n_obs": 1356, "n_players": 765,
                    "growth_q": {"p05": -0.2307, "p10": -0.0638, "p25": -0.0006, "p50": 0.0802, "p75": 0.3591, "p90": 0.6589, "p95": 0.9919},
                    "revision_q": {"p05": -0.9925, "p10": -0.6191, "p25": -0.2693, "p50": 0.0000, "p75": 0.0000, "p90": 0.2300, "p95": 0.5816}},
                23: {"growth": 0.1277, "revision": -0.1140, "n_seasons": 1, "n_obs": 825, "n_players": 468,
                    "growth_q": {"p05": -0.4622, "p10": -0.2307, "p25": -0.0007, "p50": -0.0004, "p75": 0.2742, "p90": 0.7619, "p95": 1.0253},
                    "revision_q": {"p05": -1.0260, "p10": -0.8476, "p25": -0.2787, "p50": 0.0000, "p75": 0.0000, "p90": 0.2269, "p95": 0.4597}},
                24: {"growth": 0.0408, "revision": -0.1415, "n_seasons": 1, "n_obs": 646, "n_players": 368,
                    "growth_q": {"p05": -0.8764, "p10": -0.2828, "p25": -0.0007, "p50": -0.0006, "p75": 0.0682, "p90": 0.5126, "p95": 0.9919},
                    "revision_q": {"p05": -1.0260, "p10": -0.9925, "p25": -0.3595, "p50": 0.0000, "p75": 0.0000, "p90": 0.2160, "p95": 0.5061}},
                25: {"growth": -0.0294, "revision": -0.3110, "n_seasons": 1, "n_obs": 553, "n_players": 339,
                    "growth_q": {"p05": -0.8764, "p10": -0.5277, "p25": -0.0007, "p50": -0.0006, "p75": -0.0004, "p90": 0.1924, "p95": 0.4383},
                    "revision_q": {"p05": -1.0260, "p10": -0.9925, "p25": -0.7626, "p50": -0.1655, "p75": 0.0000, "p90": 0.0000, "p95": 0.2160}},
                26: {"growth": -0.0493, "revision": -0.4379, "n_seasons": 1, "n_obs": 376, "n_players": 228,
                    "growth_q": {"p05": -0.9187, "p10": -0.8478, "p25": -0.0007, "p50": -0.0006, "p75": -0.0004, "p90": 0.1924, "p95": 0.2371},
                    "revision_q": {"p05": -1.2420, "p10": -1.0260, "p25": -0.9925, "p50": -0.4165, "p75": 0.0000, "p90": 0.0000, "p95": 0.1900}},
            }},
            "pitchers": {"ages": {
                17: {"growth": 0.0130, "revision": -0.0438, "n_seasons": 1, "n_obs": 1492, "n_players": 817,
                    "growth_q": {"p05": -0.1472, "p10": -0.1109, "p25": -0.0006, "p50": -0.0006, "p75": 0.0821, "p90": 0.1276, "p95": 0.1648},
                    "revision_q": {"p05": -0.2836, "p10": -0.2199, "p25": -0.1323, "p50": 0.0000, "p75": 0.0000, "p90": 0.1654, "p95": 0.2052}},
                18: {"growth": 0.0543, "revision": -0.0501, "n_seasons": 1, "n_obs": 1144, "n_players": 631,
                    "growth_q": {"p05": -0.1109, "p10": -0.0007, "p25": -0.0006, "p50": -0.0006, "p75": 0.1134, "p90": 0.1978, "p95": 0.2475},
                    "revision_q": {"p05": -0.2836, "p10": -0.2481, "p25": -0.1323, "p50": 0.0000, "p75": 0.0000, "p90": 0.1418, "p95": 0.2052}},
                19: {"growth": 0.1182, "revision": -0.0504, "n_seasons": 1, "n_obs": 1086, "n_players": 594,
                    "growth_q": {"p05": -0.0007, "p10": -0.0007, "p25": -0.0006, "p50": 0.1134, "p75": 0.2046, "p90": 0.2971, "p95": 0.3603},
                    "revision_q": {"p05": -0.3308, "p10": -0.2481, "p25": -0.1418, "p50": 0.0000, "p75": 0.0000, "p90": 0.1466, "p95": 0.1985}},
                20: {"growth": 0.1411, "revision": -0.0337, "n_seasons": 1, "n_obs": 1381, "n_players": 761,
                    "growth_q": {"p05": -0.0007, "p10": -0.0007, "p25": -0.0006, "p50": 0.1276, "p75": 0.2558, "p90": 0.3417, "p95": 0.4405},
                    "revision_q": {"p05": -0.2931, "p10": -0.2280, "p25": -0.1418, "p50": 0.0000, "p75": 0.0000, "p90": 0.1710, "p95": 0.2565}},
                21: {"growth": 0.1143, "revision": -0.0243, "n_seasons": 1, "n_obs": 1486, "n_players": 828,
                    "growth_q": {"p05": -0.0007, "p10": -0.0007, "p25": -0.0006, "p50": 0.1097, "p75": 0.2045, "p90": 0.3414, "p95": 0.4248},
                    "revision_q": {"p05": -0.3970, "p10": -0.2836, "p25": -0.1466, "p50": 0.0000, "p75": 0.0000, "p90": 0.2565, "p95": 0.4104}},
                22: {"growth": 0.1493, "revision": 0.0050, "n_seasons": 1, "n_obs": 996, "n_players": 558,
                    "growth_q": {"p05": -0.2059, "p10": -0.0007, "p25": -0.0006, "p50": 0.1459, "p75": 0.2830, "p90": 0.4960, "p95": 0.5127},
                    "revision_q": {"p05": -0.4963, "p10": -0.3420, "p25": -0.1710, "p50": 0.0000, "p75": 0.1985, "p90": 0.3847, "p95": 0.5130}},
                23: {"growth": 0.1424, "revision": 0.0006, "n_seasons": 1, "n_obs": 573, "n_players": 323,
                    "growth_q": {"p05": -0.0007, "p10": -0.0007, "p25": -0.0006, "p50": -0.0003, "p75": 0.3302, "p90": 0.5123, "p95": 0.6837},
                    "revision_q": {"p05": -0.5130, "p10": -0.3420, "p25": -0.1466, "p50": 0.0000, "p75": 0.1710, "p90": 0.3420, "p95": 0.4963}},
                24: {"growth": 0.1250, "revision": -0.0320, "n_seasons": 1, "n_obs": 479, "n_players": 269,
                    "growth_q": {"p05": -0.4965, "p10": -0.0007, "p25": -0.0007, "p50": -0.0003, "p75": 0.3306, "p90": 0.5127, "p95": 0.6837},
                    "revision_q": {"p05": -0.6840, "p10": -0.5130, "p25": -0.2565, "p50": 0.0000, "p75": 0.1654, "p90": 0.4963, "p95": 0.5130}},
                25: {"growth": 0.1262, "revision": -0.2828, "n_seasons": 1, "n_obs": 286, "n_players": 170,
                    "growth_q": {"p05": -0.4970, "p10": -0.1716, "p25": -0.0006, "p50": -0.0003, "p75": 0.3417, "p90": 0.5127, "p95": 0.9923},
                    "revision_q": {"p05": -0.9925, "p10": -0.6840, "p25": -0.5130, "p50": -0.3308, "p75": 0.0000, "p90": 0.0000, "p95": 0.4963}},
                26: {"growth": 0.1113, "revision": -0.2439, "n_seasons": 1, "n_obs": 112, "n_players": 66,
                    "growth_q": {"p05": -0.5133, "p10": -0.2572, "p25": -0.0003, "p50": -0.0003, "p75": 0.3417, "p90": 0.5127, "p95": 0.9923},
                    "revision_q": {"p05": -1.0260, "p10": -0.6840, "p25": -0.4963, "p50": 0.0000, "p75": 0.0000, "p90": 0.0000, "p95": 0.4963}},
            }},
        },
    },
}
# END DEVELOPMENT_PRIOR

# ---------------------------------------------------------------------------
# Prospect surplus model defaults
# ---------------------------------------------------------------------------

ARB_PCT_DEFAULT: dict[int, float] = {1: 0.20, 2: 0.22, 3: 0.33}

PROSPECT_DISCOUNT_RATE: float = 0.05
LEVEL_AGE_DISCOUNT_RATE: float = 0.04


NO_TRACK_RECORD_DISCOUNT: float = 0.50

SCARCITY_MULT_DEFAULT: dict[int, float] = {
    40: 0.0, 42: 0.03, 44: 0.10, 46: 0.20, 48: 0.32, 50: 0.50,
    52: 0.65, 54: 0.80, 56: 0.88, 58: 0.95, 60: 1.0, 80: 1.0,
}


_SCARCITY_INT_KEY_RE = re.compile(r"-?[0-9]+", re.ASCII)


def parse_scarcity_table(raw: Any) -> Optional[dict[int, float]]:
    """Parse and validate a scarcity multiplier table on the 20-80 ceiling scale.

    Accepts only a Mapping with integer (or strict ASCII int-string) keys in
    [20, 80] and finite numeric values in [0.0, 1.0] (rejecting bool keys/values
    and overflow). Enforces non-degeneracy and domain coverage: >= 3 points,
    20 <= min_key <= 45, 55 <= max_key <= 80, monotonically non-decreasing
    values, min(values) < 0.50, and non-anchor (k < 80) span >= 0.25. Returns a
    sorted dict[int, float] or None without raising.
    """
    if not isinstance(raw, Mapping):
        return None
    parsed: dict[int, float] = {}
    for k, v in raw.items():
        if isinstance(k, bool) or isinstance(v, bool):
            return None
        if isinstance(k, int):
            ik = k
        elif isinstance(k, str):
            if _SCARCITY_INT_KEY_RE.fullmatch(k) is None:
                return None
            ik = int(k)
        else:
            return None
        if ik in parsed or not isinstance(v, (int, float)):
            return None
        try:
            fv = float(v)
        except (OverflowError, TypeError, ValueError):
            return None
        if not math.isfinite(fv) or fv < 0.0 or fv > 1.0:
            return None
        parsed[ik] = fv
    if len(parsed) < 3:
        return None
    pts = sorted(parsed)
    if not (20 <= pts[0] <= 45) or not (55 <= pts[-1] <= 80):
        return None
    prev = -1.0
    for k in pts:
        val = parsed[k]
        if val < prev:
            return None
        prev = val
    min_v = parsed[pts[0]]
    max_v = parsed[pts[-1]]
    if min_v >= 0.50 or (max_v - min_v) < 0.25:
        return None
    non_anchor = [k for k in pts if k < 80]
    if not non_anchor or (parsed[non_anchor[-1]] - parsed[non_anchor[0]]) < 0.25:
        return None
    return {k: parsed[k] for k in pts}


def is_valid_scarcity_table(table: Any) -> bool:
    """Return True iff ``table`` parses as a valid non-degenerate scarcity curve."""
    return parse_scarcity_table(table) is not None

# ---------------------------------------------------------------------------
# MLB contract surplus model defaults
# ---------------------------------------------------------------------------

DEFAULT_MINIMUM_SALARY: int = 825_000
DEFAULT_DOLLARS_PER_WAR: int = 9_000_000

MLB_SCARCITY: dict[str, float] = {
    "SS": 1.10, "CF": 1.06, "SP": 1.06, "C": 1.03, "2B": 1.03, "3B": 1.03,
    "COF": 0.94, "RP": 0.94, "1B": 0.91,
}

# Arb salary model constants
ARB_HITTER_BASE: int = 318_400
ARB_HITTER_EXP: float = 0.0495
ARB_RP_BASE: int = 566_254
ARB_RP_EXP: float = 0.0294
ARB_RAISE_INTERCEPT: int = -2_500_000
ARB_RAISE_SLOPE: int = 110_000
ARB_RAISE_MIN: int = 1_000_000
ARB_DEEP_SALARY_THRESHOLD: int = 5_500_000
# Pitcher arbitration salaries (pitcher evaluation step 7 review, C; data/arb_fit.py): ln(salary / minimum) =
# a + b * record WAR + c * (arbitration year - 1), pooled across roles. The reliever term changes sign between leagues
# (vMLB -0.43, t -3.4; eMLB +0.22, t 1.5), so it is not used. The prior is the pooled vMLB + eMLB fit on the frozen
# leagues (n 212, R^2 .39; scripts/research/pitcher_arb_fit.py); a league's own fit shrinks toward it by
# n / (n + ARB_FIT_SHRINK_K). Hitters keep ARB_HITTER_*; perpetual arbitration keeps arb_salary_perpetual.
# Pitcher prospects' stored outcome distribution (step 8): this many equal-weight mid-quantiles of the full (smoothed)
# distribution (finalization §5k: 64 -> 256, so the stored points resolve the residual-smoothed distribution; the
# points' share below a line is within 0.5 / 256 of the distribution's; the panel shows the stored Bust / Star %).
OUTCOME_POINTS_N: int = 256
# Talent residual (finalization STATUS 5f / 5i; measured with the research scripts of wip/smooth-outcomes 6fa5791,
# residual_5f.py / tail_calib_5i.py): the SD of a player's true talent around what his ratings say, measured on
# established players' ratings -> WAR residual with the season-to-season noise removed, as a RATE pooled over vMLB and
# PPL, starters and relievers together (a reliever-only rate failed the split rule): hitters WAR per 600 PA (the
# chain's peak-WAR basis, applied as is), pitchers WAR per 9 IP (scaled to the role's expected innings,
# pitcher_runs.expected_ip). Every outcome distribution carries it as OUTCOME_RESIDUAL_K equal-weight normal offsets
# (mean zero, unit variance) added in unbent WAR, BEFORE the saturation bend; the replacement floor is applied last (FV
# and surplus read mean_war_floored). A player with an MLB record keeps only the (1 - stat-WAR weight) share
# (outcome_dist.residual_scale). One distribution feeds FV, surplus and the odds display. 0 = off.
OUTCOME_RESIDUAL_SD: dict[str, float] = {"hitter": 0.73, "pitcher": 0.050}
OUTCOME_RESIDUAL_K: int = 32
OUTCOME_RESIDUAL_BIN: float = 0.125    # raw outcomes merged into bins of this x SD before the offsets (speed; mean exact)
PITCHER_ARB_PRIOR: dict[str, float] = {"a": 0.7199, "b": 0.3822, "c": 0.4058}
# Hitter arbitration salaries (finalization Phase 4; data/arb_fit.py): the same form, ln(salary / minimum) = a + b * record WAR +
# c * (arbitration year - 1), fitted per league and shrunk toward this pooled vMLB + eMLB prior by n / (n + ARB_FIT_SHRINK_K), k = 40
# (a league with 40 arbitration hitters weighs its own fit half). Pooled fit on the frozen leagues (n 202, R^2 .59;
# scripts/research/hitter_arb_fit.py). No position term: up the middle is -0.18 in vMLB and +0.06 in eMLB, first base +0.19 / +0.33
# (pooled |t| 1.4 and 1.6), so neither passes the sign / |t| rule. The smearing prior is the mean of the two leagues' Duan factors on
# their own fits (1.059 and 1.159). Perpetual arbitration keeps arb_salary_perpetual.
HITTER_ARB_PRIOR: dict[str, float] = {"a": 0.6433, "b": 0.4085, "c": 0.4131}
HITTER_ARB_SMEAR_PRIOR: float = 1.109

# Usage factor of the value path (finalization Phase 4, playing time; data/usage_factor.py): the expected usage of an ex-ante
# regular, zero seasons included, over the priced basis, capped at 1, per role. Shrunk toward the pooled prior below by
# n / (n + USAGE_SHRINK_K), n = regular seasons counted (a league's 8 seasons give n of 500-1,500, so w = .6-.8 and a league
# with a short history leans on the prior). The prior is the mean of the three frozen leagues' (vMLB, eMLB, PPL) own values.
USAGE_SHRINK_K: float = 300.0
USAGE_YEARS: int = 8                  # complete seasons measured
USAGE_MIN_N: int = 30                 # regular seasons a role needs before its own value counts at all
USAGE_REGULAR_PA: float = 450.0       # an ex-ante regular hitter: this many PA in the prior season
# Raw values (vMLB / eMLB / PPL): hitters .911 / .964 / .944, starters .871 / .878 / .828, relievers .909 / .912 / 1.000 (capped).
USAGE_PRIOR: dict[str, float] = {"H": 0.94, "SP": 0.86, "RP": 0.94}
# Roles the factor is applied to. Hitters only: the pitchers' priced basis (starters with 10+ GS, relievers with 20+ IP) already averages
# pitchers who pitched, and in the zero-season scorecard section the pitcher results are mixed (PPL SP R2 -.035, eMLB partial season
# distorting zero seasons). The pitchers' u is still measured and stored as evidence; revisit with the residual-hitter diagnostic.
USAGE_APPLIED: tuple[str, ...] = ("H",)
# Retransformation (step 8 review, fix a): Duan's smearing factor, the mean of exp(residual) of a league's contracts on its
# fit, multiplies the fitted salary. One factor per league unless both roles have ARB_FIT_MIN_N contracts and their residual
# variances differ by more than ARB_SMEAR_ROLE_VAR_RATIO (either way); then one per role. A league under ARB_FIT_MIN_N
# takes the pooled factor (vMLB + eMLB contracts on their own fits, golden-pe13n: 1.316 and 1.075, n 96 and 117).
PITCHER_ARB_SMEAR_PRIOR: float = 1.184
ARB_SMEAR_ROLE_VAR_RATIO: float = 1.5
ARB_FIT_SHRINK_K: float = 40.0           # contracts: a league with 40 arbitration pitchers weighs its own fit half
ARB_FIT_MIN_N: int = 20                  # fewer arbitration pitchers than this: the prior alone
ARB_FIT_MIN_SEASON_CONTRACTS: int = 50   # the contract season is the newest with this many one-year major deals

# ---------------------------------------------------------------------------
# Service time
# ---------------------------------------------------------------------------

# Real MLB/OOTP rule: a full year of service = 172 days on the active roster
# (or MLB IL). The StatsPlus API's `mlb_service_days` field is the *cumulative
# total* days of MLB service (confirmed against league data — e.g. an 18-year
# veteran carries ~3183 days). Completed full years = floor(days / 172), and
# free agency is reached at 6 completed years. See docs/ootp/financial_model.md.
SERVICE_DAYS_PER_YEAR: int = 172
FREE_AGENCY_SERVICE_YEARS: int = 6
# Completed MLB service years at which a player becomes arbitration-eligible (OOTP: 3-5 years; Super Two not modeled).
ARB_ELIGIBILITY_SERVICE_YEARS: int = 3

SERVICE_GAMES_HITTER: int = 162
SERVICE_STARTS_SP: int = 32
SERVICE_GAMES_RP: int = 65

# ---------------------------------------------------------------------------
# Calibration settings
# ---------------------------------------------------------------------------

MIN_REGRESSION_N: int = 40
CALIBRATION_YEARS: int = 3
SAT_FULL_TIME_PA: int = 500           # a full-time hitter season for the TOP saturation anchor (stints summed; ~ the qualified 3.1 PA per game); a survivor population, not used for the bottom

# ---------------------------------------------------------------------------
# Tool transform constants
# ---------------------------------------------------------------------------

TOOL_TRANSFORM_LOW_THRESHOLD: float = 40.0
TOOL_TRANSFORM_HIGH_THRESHOLD: float = 60.0
TOOL_TRANSFORM_LOW_PENALTY: float = 1.5
TOOL_TRANSFORM_HIGH_BONUS: float = 1.3
MLB_TOOL_FLOOR: int = 35
FLOOR_PENALTY_RATE: float = 0.25

# ---------------------------------------------------------------------------
# Per-tool, per-league transform curves
# ---------------------------------------------------------------------------
# Rating anchors (20-80 scale) at which a tool's effective-value curve is
# defined. The curve maps each anchor rating to an *effective* rating; between
# anchors the transform interpolates linearly. Anchor 50 is pinned to a 0
# delta (an average tool is worth an average value). These are the band
# midpoints used during calibration.
TOOL_TRANSFORM_ANCHORS: tuple[float, ...] = (28.0, 40.0, 50.0, 60.0, 72.0)

# Maximum effective-rating delta (points above/below the raw rating) at any
# anchor, to keep curves on-scale and prevent noisy bands from exploding.
TOOL_TRANSFORM_MAX_DELTA: float = 15.0

# Per-tool PRIOR curves: effective-rating delta at each of TOOL_TRANSFORM_ANCHORS.
# Encodes the baseball prior that standout skills are disproportionately
# valuable (convex top end) while deficiencies are penalized — with the
# convexity varying by tool (contact/power/stuff steep; gap/speed shallow).
# Calibration shrinks the data-derived curve toward these by sample size.
TOOL_TRANSFORM_PRIOR: dict[str, list[float]] = {
    "contact":  [-9.0, -4.0, 0.0, 5.0, 12.0],
    "power":    [-9.0, -4.0, 0.0, 5.0, 11.0],
    "eye":      [-6.0, -3.0, 0.0, 3.0, 7.0],
    "gap":      [-3.0, -1.0, 0.0, 1.0, 3.0],
    "speed":    [-3.0, -1.0, 0.0, 1.0, 3.0],
    "stuff":    [-9.0, -4.0, 0.0, 5.0, 12.0],
    "movement": [-6.0, -3.0, 0.0, 3.0, 7.0],
    "control":  [-6.0, -3.0, 0.0, 3.0, 7.0],
}
# Default (fallback) prior for any tool without a specific entry — the shape of
# the current global tool_transform (mild convex).
TOOL_TRANSFORM_DEFAULT_PRIOR: list[float] = [-6.0, -3.0, 0.0, 3.0, 7.0]

# Reference WAR-per-rating-point used to convert residualized marginal-WAR band
# deltas into rating-equivalent deltas. A single shared scale (rather than each
# tool's own regression slope) keeps low-signal tools from exploding.
TOOL_TRANSFORM_WAR_PER_POINT: float = 0.08

# Shrinkage of the data-derived curve toward the prior. lambda (prior weight)
# per anchor scales with that band's sample size; floors at TRANSFORM_MIN_LAMBDA
# even at full sample so the baseball prior always tempers noise.
TOOL_TRANSFORM_N_FULL: int = 200
TOOL_TRANSFORM_MIN_LAMBDA: float = 0.30


# ---------------------------------------------------------------------------
# Composite imbalance penalty parameters
# ---------------------------------------------------------------------------

# Hitter: penalizes one-tool profiles (e.g., elite power + poor everything else)
HITTER_IMBALANCE_SPREAD_THRESHOLD: int = 25
HITTER_IMBALANCE_SPREAD_RATE: float = 0.15
HITTER_IMBALANCE_WEAKNESS_THRESHOLD: int = 45
HITTER_IMBALANCE_WEAKNESS_RATE: float = 0.12

# Pitcher: penalizes one-dimensional pitchers (e.g., elite stuff + poor control)
PITCHER_IMBALANCE_SPREAD_THRESHOLD: int = 20
PITCHER_IMBALANCE_SPREAD_RATE: float = 0.20
PITCHER_IMBALANCE_WEAKNESS_THRESHOLD: int = 50
PITCHER_IMBALANCE_WEAKNESS_RATE: float = 0.15

# ---------------------------------------------------------------------------
# Stat confidence curve parameters
# ---------------------------------------------------------------------------

STAT_CONFIDENCE_PA_FULL: float = 400.0
STAT_CONFIDENCE_IP_FULL: float = 120.0
STAT_CONFIDENCE_PA_MIN: int = 50
STAT_CONFIDENCE_IP_MIN: float = 15.0
STAT_CONFIDENCE_EXPONENT: float = 1.4
# The app's prospect: graded (an FV), stat confidence below 0.5 and at most this age. The ``prospect_fv`` view
# (``data/db.py``) and ``evaluation_store.get_prospect_row`` use the same cut in SQL.
PROSPECT_STAT_CONFIDENCE: float = 0.5
PROSPECT_MAX_AGE: int = 25

# Development projection hand-off (``compute_player_value`` Step 5): the year path grows a player toward his ceiling
# only with some MLB stat evidence. The switch sits at stat confidence 0.1 (~77 PA / ~23 IP) and is a linear ramp over
# a window, not a step (finalization STATUS 3zz, the graduation cliff). The window is not fitted: it opens where stat
# confidence first registers (the minimum-signal sample, ``STAT_CONFIDENCE_PA_MIN`` / ``_IP_MIN``: 0.054) and closes
# the same distance above the switch (0.146, ~105 PA / ~32 IP), so the ramp is centred on the old switch.
DEVELOPMENT_ROOM_SC: float = 0.1
DEVELOPMENT_ROOM_SC_LO: float = (STAT_CONFIDENCE_PA_MIN / STAT_CONFIDENCE_PA_FULL) ** STAT_CONFIDENCE_EXPONENT
DEVELOPMENT_ROOM_SC_HI: float = 2.0 * DEVELOPMENT_ROOM_SC - DEVELOPMENT_ROOM_SC_LO

# Stat-WAR BLEND weight — how much an MLB WAR sample overrides the tool-based
# projection in `compute_player_value` Step 2 (DISTINCT from STAT_CONFIDENCE
# above, which still fades prospect discounts / tool-projection 0→1 for
# established players). The old code reused the 0→1 confidence here, hitting
# full weight at 400 PA — but a hold-out (predict next-season WAR) showed the
# tool projection beats the WAR sample at every sample size, and the optimal
# stat weight asymptotes to ~0.25-0.30, NEVER 1.0 (even 900+ PA prefers ~0.25).
# 333 PA of noise was getting 0.77 weight and halving good players' peak_war
# (the Jim Dunn case). This ramp is slow and CAPPED: ~0.12 at 333 PA, ~0.25 at
# 600 PA, plateauing at 0.30. See docs/task_list.md (stat_confidence spike) and
# the Session-108 investigation.
STAT_WAR_WEIGHT_PA_FULL: float = 700.0
STAT_WAR_WEIGHT_IP_FULL: float = 210.0   # ~1.2 full SP seasons
STAT_WAR_WEIGHT_EXPONENT: float = 1.2
STAT_WAR_WEIGHT_CAP: float = 0.30        # hitters + starting pitchers
# Relievers get a LOWER cap than starters. Pitcher evaluation step 7 review (R5): with the tool WAR from the run spine,
# a next-season hold-out per league (scripts/research/pitcher_step7_holdout.py, spine fitted without the target season)
# put the pooled vMLB + PPL best reliever cap at 0.35. Each league loses at most .009 R^2 there against its own best
# (vMLB 0.45, PPL 0.20), inside the .02 adoption rule. Starters keep 0.30: the pooled best 0.60 costs vMLB .037.
STAT_WAR_WEIGHT_CAP_RP: float = 0.35
STAT_WAR_WEIGHT_PA_MIN: int = 50
STAT_WAR_WEIGHT_IP_MIN: float = 15.0

# ---------------------------------------------------------------------------
# Player value model parameters
# ---------------------------------------------------------------------------

# Near-maxed prospect blend: fades FV-based projection when a player has
# nearly reached their ceiling (prevents inflation for average established players)
NEAR_MAXED_REALIZATION_THRESHOLD: float = 0.7
NEAR_MAXED_DENOMINATOR: float = 0.3

# Option value: premium for young, high-ceiling prospects with unrealized upside
OPTION_VALUE_FV_FLOOR: float = 45.0      # No option value below this FV
OPTION_VALUE_FV_FULL: float = 55.0       # Full option value above this FV
OPTION_VALUE_GAP_DIVISOR: float = 25.0   # Normalizes ceiling-composite gap
OPTION_VALUE_YOUTH_PIVOT: int = 22       # Age at which youth factor starts fading
OPTION_VALUE_YOUTH_RANGE: float = 5.0    # Age range over which youth fades
OPTION_VALUE_MULTIPLIER: float = 0.30    # Max upside premium (30%)

# No RP surplus discount (removed at the pitcher evaluation step 5 review): a reliever's WAR already carries the role.

# ---------------------------------------------------------------------------
# Calibrated model weights container
# ---------------------------------------------------------------------------


@dataclass
class ModelWeights:
    """Container for all league-calibrated model weights.

    Loaded from model_weights.json. Provides typed access to calibrated
    tables with fallback to defaults when keys are missing.
    """

    raw: dict[str, Any] = field(default_factory=dict)

    # Cached parsed tables
    _ovr_to_war: Optional[dict[str, dict[int, float]]] = field(default=None, repr=False)
    _composite_to_war: Optional[dict[str, dict[int, float]]] = field(default=None, repr=False)
    _fv_to_peak_war: Optional[dict[int, float]] = field(default=None, repr=False)
    _fv_to_peak_war_by_pos: Optional[dict[str, dict[int, float]]] = field(default=None, repr=False)
    _arb_pct: Optional[dict[int, float]] = field(default=None, repr=False)
    _scarcity_mult: Optional[dict[int, float]] = field(default=None, repr=False)
    _years_to_mlb: Optional[dict[str, float]] = field(default=None, repr=False)

    def get(self, key: str, default: object = None) -> object:
        """Get a raw value from the weights dict with fallback."""
        return self.raw.get(key, default)

    @property
    def ovr_to_war(self) -> Optional[dict[str, dict[int, float]]]:
        """Position-specific OVR_TO_WAR tables."""
        if self._ovr_to_war is None:
            raw = self.raw.get("OVR_TO_WAR")
            if raw and isinstance(raw, dict):
                self._ovr_to_war = {
                    bucket: {int(k): v for k, v in tbl.items()}
                    for bucket, tbl in raw.items() if isinstance(tbl, dict)
                }
        return self._ovr_to_war

    @property
    def composite_to_war(self) -> Optional[dict[str, dict[int, float]]]:
        """Position-specific COMPOSITE_TO_WAR tables (hitter buckets; the SP / RP tables are retired since pitcher
        evaluation step 8: pitchers price on the run spine, and an older file's SP / RP tables are ignored)."""
        if self._composite_to_war is None:
            raw = self.raw.get("COMPOSITE_TO_WAR")
            if raw and isinstance(raw, dict):
                self._composite_to_war = {
                    bucket: {int(k): v for k, v in tbl.items()}
                    for bucket, tbl in raw.items() if isinstance(tbl, dict) and bucket not in ("SP", "RP")
                }
        return self._composite_to_war

    @property
    def fv_to_peak_war(self) -> dict[int, float]:
        """FV → peak WAR table (hitter default)."""
        if self._fv_to_peak_war is None:
            raw = self.raw.get("FV_TO_PEAK_WAR")
            if raw and isinstance(raw, dict):
                self._fv_to_peak_war = {int(k): v for k, v in raw.items()}
            else:
                self._fv_to_peak_war = dict(FV_TO_PEAK_WAR_DEFAULT)
        return self._fv_to_peak_war

    @property
    def fv_to_peak_war_by_pos(self) -> Optional[dict[str, dict[int, float]]]:
        """Per-position hitter FV → peak WAR tables."""
        if self._fv_to_peak_war_by_pos is None:
            raw = self.raw.get("FV_TO_PEAK_WAR_BY_POS")
            if raw and isinstance(raw, dict):
                self._fv_to_peak_war_by_pos = {
                    bucket: {int(k): v for k, v in tbl.items()}
                    for bucket, tbl in raw.items() if isinstance(tbl, dict)
                }
        return self._fv_to_peak_war_by_pos

    @property
    def arb_pct(self) -> dict[int, float]:
        """Arb salary as % of market value by year."""
        if self._arb_pct is None:
            raw = self.raw.get("ARB_PCT")
            if raw and isinstance(raw, dict):
                self._arb_pct = {int(k): v for k, v in raw.items()}
            else:
                self._arb_pct = dict(ARB_PCT_DEFAULT)
        return self._arb_pct

    @property
    def scarcity_mult(self) -> dict[int, float]:
        """Scarcity multiplier by ceiling tier."""
        if self._scarcity_mult is None:
            parsed = parse_scarcity_table(self.raw.get("SCARCITY_MULT"))
            self._scarcity_mult = parsed if parsed is not None else dict(SCARCITY_MULT_DEFAULT)
        return self._scarcity_mult

    @property
    def years_to_mlb(self) -> dict[str, float]:
        """Years to MLB by level."""
        if self._years_to_mlb is None:
            from statsplusplus.utils.positions import YEARS_TO_MLB as _default
            raw = self.raw.get("YEARS_TO_MLB")
            if raw and isinstance(raw, dict):
                self._years_to_mlb = dict(raw)
            else:
                self._years_to_mlb = dict(_default)
        return self._years_to_mlb

    @property
    def outcome_prior(self) -> dict[str, Any]:
        """Outcome-distribution prior: OUTCOME_PRIOR with per-league overrides."""
        prior: dict[str, Any] = {**OUTCOME_PRIOR, "bust_base": dict(OUTCOME_PRIOR["bust_base"])}
        raw = self.raw.get("OUTCOME_PRIOR")
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k == "bust_base" and isinstance(v, dict):
                    prior["bust_base"].update({str(lv).lower(): float(x) for lv, x in v.items()})
                elif k in prior and k != "bust_base":
                    prior[k] = v
        return prior

    @property
    def aging_curve_hitter(self) -> dict[int, float]:
        """League-specific hitter aging curve. Calibrated or default."""
        raw = self.raw.get("AGING_CURVE_HITTER")
        if raw and isinstance(raw, dict):
            return {int(k): v for k, v in raw.items()}
        return dict(AGING_HITTER)

    @property
    def aging_curve_pitcher(self) -> dict[int, float]:
        """League-specific pitcher aging curve. Calibrated or default."""
        raw = self.raw.get("AGING_CURVE_PITCHER")
        if raw and isinstance(raw, dict):
            return {int(k): v for k, v in raw.items()}
        return dict(AGING_PITCHER)

    def get_param(self, key: str, default: float) -> float:
        """Get a tuning parameter: league-calibrated if available, else default.

        Tuning parameters are stored in model_weights.json under a
        "MODEL_PARAMS" dict. This provides a single override path for all
        parameters that may vary by league (aging, imbalance rates, stat
        confidence curve, etc.).

        Args:
            key: Parameter name (matches the constant name in constants.py).
            default: Fallback value if not calibrated for this league.

        Returns:
            Float parameter value.
        """
        params = self.raw.get("MODEL_PARAMS")
        if params and isinstance(params, dict) and key in params:
            return float(params[key])
        return default


# ---------------------------------------------------------------------------
# Defensive weights per positional bucket
# ---------------------------------------------------------------------------

DEFENSIVE_WEIGHTS: dict[str, dict[str, float]] = {
    "C":      {"CFrm": 0.45, "CBlk": 0.35, "CArm": 0.20},
    "SS":     {"IFR": 0.40, "IFE": 0.20, "IFA": 0.20, "TDP": 0.20},
    "2B":     {"IFR": 0.35, "TDP": 0.30, "IFE": 0.20, "IFA": 0.15},
    "3B":     {"IFA": 0.35, "IFE": 0.30, "IFR": 0.25, "TDP": 0.10},
    "CF":     {"OFR": 0.55, "OFE": 0.25, "OFA": 0.20},
    "COF_LF": {"OFR": 0.50, "OFE": 0.30, "OFA": 0.20},
    "COF_RF": {"OFR": 0.40, "OFA": 0.35, "OFE": 0.25},
}

# ---------------------------------------------------------------------------
# Pitcher run spine (design: .kiro/specs/pitcher-evaluation/design.md section 4)
# Pooled Phase A values (vMLB 2033-34, PPL 1954-55, eMLB 2033; scripts/research/pitcher_spine.py).
# Used as shrinkage targets and as the fallback when a league cannot fit a role.
# ---------------------------------------------------------------------------

PITCHER_SPINE_VERSION: int = 3              # 3: control and movement/HRA effective rating bent above PITCHER_RESPONSE_KNOT
# Finalization §6h, pooled vMLB + PPL (by-player hold-out and forward split): control and movement/HRA respond
# linearly up to the knot (20-80 scale) and at PITCHER_RESPONSE_SLOPE of the slope above it. Provisional; re-measure
# as ratings history grows. Not refit per league. Stuff stays linear.
PITCHER_RESPONSE_KNOT: float = 60.0
PITCHER_RESPONSE_SLOPE: float = 0.31
PITCHER_BETA_PRIOR: float = 0.115            # WAR per 9 IP per run per 9 (Phase A .109-.127)
PITCHER_DELTA_SP_PRIOR: float = 0.053        # starter WAR/9 offset at equal runs (Phase A .046-.057)
PITCHER_RHO_PRIOR: float = 0.52              # runs per hit on a ball in play (Phase A .48-.57)
PITCHER_RHO_SE_TARGET: float = 0.05          # rho is shrunk toward the prior when its standard error exceeds this
PITCHER_BABIP_WEIGHT: float = 0.5            # the app's WAR is the mean of war (FIP-based) and ra9war (RA9-based)
PITCHER_MIN_BF: int = 100                    # a pitcher-season enters the fit with at least this many batters faced
PITCHER_MIN_SEASON_PITCHERS: int = 60        # a league-season needs this many fitted pitchers to count
PITCHER_SP_MIN_GS: int = 10                  # IP-volume sample: starters with at least this many starts
PITCHER_RP_MIN_IP: float = 20.0              # IP-volume sample: relievers with at least this many innings
PITCHER_IP_PRIOR: dict[str, dict[str, float]] = {
    "SP": {"mean_ip": 165.0, "slope": 0.9},  # IP per stamina point (Phase A SP +.57 to +1.85)
    "RP": {"mean_ip": 62.0, "slope": 0.7},   # (Phase A RP +.54 to +.87)
}
PITCHER_IP_SLOPE_TAU: float = 0.5            # slope shrinkage: weight on the fit = 1 / (1 + (se / tau)^2)
PITCHER_SAT_MIN_N: int = 40                  # a role needs this many full-time pitcher-seasons for its own anchors
PITCHER_SAT_SP_MIN_IP: float = 100.0         # full-time starter: usage SP with at least this many innings
PITCHER_SAT_RP_MIN_IP: float = 40.0          # full-time reliever
# Pooled anchors: p02 / median / p98 of blended WAR over ALL full-time pitcher-seasons of the role in the five Phase A
# league-seasons (vMLB 2033-34, PPL 1954-55, eMLB 2033; SP n 514, RP n 684; scripts/research/pitcher_spine_report.py).
# They are the fallback below PITCHER_SAT_MIN_N and the shrinkage target of each league's sat_bot. The pool contains the
# league's own seasons; leaving the league out moves the pooled sat_bot by at most .07 (SP) / .14 (RP).
PITCHER_SAT_POOLED: dict[str, dict[str, float]] = {
    "SP": {"sat_bot": -0.34, "sat_mid": 2.55, "sat_top": 8.05},
    "RP": {"sat_bot": -1.40, "sat_mid": 0.53, "sat_top": 2.84},
}
# sat_bot_shrunk = w * league + (1 - w) * pooled, w = n_role / (n_role + k). k = 200: the bootstrap spread of each
# league's p02 (sd .19 / .87 / .37 for SP, .25 / .28 / .16 for RP) is as large as the spread between leagues, so the data
# would justify near-full pooling; w stays between .35 and .65 at the observed role samples (n 108-372). The p02 rests
# on 2-7 pitchers, so the plain n is a generous measure of the evidence.
PITCHER_SAT_SHRINK_K: float = 200.0
# Pooled rate slopes for a league with no complete season matched to a ratings snapshot (a first refresh holds one
# snapshot): mean of the three calibrated leagues' fits (vMLB, PPL, eMLB; K and BB over all three, HR by movement tool,
# BABIP over the two leagues that have PBABIP; the HR control term is the mean of the two HRA leagues, PPL's dropped = 0).
# Only the slopes are pooled; the fallback re-centres every intercept and league constant on the league's own current
# ratings and stats (evaluation.pitcher_runs.fit_pitcher_run_space(pooled=True)). The HR slopes of the movement tool
# rest on one league (eMLB).
PITCHER_POOLED_SLOPES: dict[str, dict[str, float]] = {
    "K": {"stuff": 0.00395, "control": 0.00076},
    "BB": {"control": -0.00250},
    "HR_hra": {"movement": -0.00079, "control": 0.00010},
    "HR_movement": {"movement": -0.00109, "control": 0.00031},
    "BABIP": {"pbabip": -0.00138},
}
PITCHER_SAT_BOOT_N: int = 400                # bootstrap resamples for the range reported on each anchor
PITCHER_SAT_BOOT_SEED: int = 20261204
PITCHER_SAT_BOOT_RANGE: tuple[float, float] = (0.05, 0.95)

# Pitcher evaluation role (design §7.2, step 4): usage, else the game label, else the listed position; never stamina.
PITCHER_USAGE_MIN_IP: float = 20.0           # MLB innings in the current or prior season for usage to decide the role
PITCHER_USAGE_SP_SHARE: float = 0.5          # starter usage: GS >= this share of G
PITCHER_SNAPSHOT_WINDOW_BEFORE: int = 35     # season-end snapshot: this many days before the last game ...
PITCHER_SNAPSHOT_WINDOW_AFTER: int = 75      # ... to this many days after it
PITCHER_SEASON_MIN_SHARE: float = 0.9        # a season is complete with this share of the median season's games


# "Upper tail" (stored as fv_if_works; R-C3 closed, finalization STATUS 3uu / 3yy): the ladder grade of this quantile of the
# outcome distribution's peak WAR, floored at the player's fv_continuous. A stated definition, not fitted.
FV_IF_WORKS_QUANTILE: float = 0.90

# Arm G (finalization STATUS 3ss / 3yy): development rows conditioned on age band x gap tercile, stored per league in
# development_rates.json "gap_revision" (data.gap_cells). Each cell is stored as GAP_CELL_N_Q equally spaced quantiles of
# the gap-weighted shares; the top GAP_CELL_TRIM of growth shares per age is dropped, as the rows do.
GAP_CELL_N_Q: int = 64
GAP_CELL_TRIM: float = 0.01

# Hitters' one development rating on the shared row machinery (finalization STATUS 3dd / 3yy): the bat unit, the wOBA of
# the four hitting tools through the league's tool -> wOBA fit.
HITTER_ROW_TOOL: str = "bat"

# Per-tool hitter development (finalization §6z7; display only: the five tools' mean progress equals the bat unit's, so no
# WAR, FV or surplus moves). The tools only partly move together (§6z6: latent rank correlation 0.62 vMLB, 0.41 PPL; contact
# and avoid K 0.88-0.89) and power closes its gap slower (-0.020 vMLB, -0.025 PPL of the gap a year). Each tool's yearly
# share is the unit's plus its own term: sigma (own spread), sigma_block (one term shared by contact and avoid K), and a
# power shift (zero-sum over the five tools). A league's measured values are shrunk to this common prior by
# n / (n + HITTER_TOOL_SPLIT_N0) player-years; a league with no usable cycle (eMLB) runs on the prior. The prior is the mean
# of the vMLB and PPL fits made by ``data.hitter_tool_development`` (sigma 0.12 / 0.20, block 0.15 / 0.25, power D -0.020 /
# -0.024 x HITTER_TOOL_SHIFT_SHARE).
# N0 and the shift share are stated defaults, not fitted. Re-measure as seasons accumulate (§6z6 forward check passes in vMLB
# and misses slightly in PPL).
HITTER_TOOL_SPLIT_PRIOR: dict[str, float] = {"sigma": 0.16, "sigma_block": 0.20, "power_shift": -0.018}
HITTER_TOOL_SPLIT_N0: float = 1500.0
HITTER_TOOL_SHIFT_SHARE: float = 0.8

# Per-tool pitcher development (finalization §7f; display only, the pitcher analogue of the hitter split above: the three
# tools' mean share equals the drawn row's, so no WAR, FV or surplus moves). Each tool's displayed share is its row's plus
# a zero-sum shift, an own spread ``sigma`` and one shared block on one pair of tools. A league's measured values are shrunk
# to this common prior by n / (n + PITCHER_TOOL_SPLIT_N0) player-years; a league with no usable cycle (eMLB) runs on the prior.
# The prior is the mean of the vMLB and PPL training-side measurements (vMLB even player ids; PPL 1954 cycles) made by
# ``data.pitcher_tool_development``; generator: ``scripts/research/make_pitcher_tool_prior.py``. N0 is the hitter split's
# stated default, not fitted. Re-measure as seasons accumulate.
PITCHER_TOOL_SPLIT_PRIOR: dict[str, float] = {
    "sigma": 0.04, "block_sm": 0.0, "block_sc": 0.1, "block_mc": 0.0,
    "shift_stuff": -0.00101, "shift_movement": -0.00723, "shift_control": 0.00824}
PITCHER_TOOL_SPLIT_N0: float = HITTER_TOOL_SPLIT_N0

# ---------------------------------------------------------------------------
# Extracted inline model constants (legacy arb OVR fallback, risk label,
# scarcity position shifts, deterministic pitch-display simulation seed)
# ---------------------------------------------------------------------------

# Legacy composite-curve arb fallback (player_value.py when arb_fit is absent):
# maps peak_war to an approximate 40-75 OVR scale.
ARB_WAR_TO_OVR_SLOPE: float = 0.19
ARB_WAR_TO_OVR_BASE: int = 50
ARB_OVR_MIN: int = 40
ARB_OVR_MAX: int = 75

# Risk-label development-confidence factors (fv.py): age-bracket base discount
# and excess-gap scale thresholds (evaluated in order; fallback default applies
# above the final bracket).
RISK_AGE_BASE_DISCOUNT: tuple[tuple[int, float], ...] = ((19, 0.30), (21, 0.35), (23, 0.45))
RISK_AGE_BASE_DISCOUNT_DEFAULT: float = 0.60
RISK_EXCESS_GAP_SCALE: tuple[tuple[int, float], ...] = ((15, 0.70), (8, 0.85))
RISK_EXCESS_GAP_SCALE_DEFAULT: float = 1.00
RISK_EXPECTED_GAP_AGE_MIN: int = 17
RISK_EXPECTED_GAP_AGE_MAX: int = 25
RISK_EXPECTED_GAP_DEFAULT: int = 5

# Positional scarcity shift on ceiling lookup (surplus.py:scarcity_multiplier).
SCARCITY_POS_BASE_SHIFT: dict[str, int] = {
    "SS": 4, "CF": 2, "SP": 2, "C": 1, "2B": 1, "3B": 1,
    "COF": -2, "RP": -2, "1B": -3,
}
SCARCITY_DEF_SCALED_BUCKETS: frozenset[str] = frozenset({"CF", "SS", "C", "2B", "3B"})

# Deterministic RNG seed base & age stride for display-only pitch rails (outcome_detail.py).
PITCH_SIM_BASE_SEED: int = 20261213
PITCH_SIM_AGE_STRIDE: int = 7
