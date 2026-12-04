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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Peak ages
# ---------------------------------------------------------------------------

PEAK_AGE_PITCHER: int = 27
PEAK_AGE_HITTER: int = 28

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

FV_TO_PEAK_WAR_RP_DEFAULT: dict[int, float] = {
    80: 3.2, 70: 2.6, 65: 2.3, 60: 2.0, 55: 1.6, 50: 1.2, 45: 0.8, 40: 0.5,
}

# Sub-40 role ladder (industry 20-80 role scale): 40 = bench/depth, 35 = up/down
# AAAA, 30 = organizational, 25/20 = fringe/won't-reach-MLB. Used by the ceiling-
# anchored FV to grade below-replacement talent (a bad bat or miscast glove whose
# projected peak WAR is sub-replacement) instead of flooring everyone at FV 40.
# The 20-floor WAR is overridden per-league by the run-space saturation bottom cap
# (anchor.sat_bot) when available. These are TALENT grades; surplus keeps its $0
# floor separately (you never pay negative dollars).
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
    # Upper bound on the gap-closure mean for ages 23+ (keys = age; ages above the
    # last key use it). The league's closure table still applies; the distribution
    # uses min(table, cap), so this only lowers closure and leaves ages <= 22 alone.
    # MEASURED from the Session 112-114 accuracy backtest (hitter prospects aged
    # 23-25 at t0, realized current-tool wOBA gain / t0 floor->ceiling gap, one
    # tool-wOBA fit at both dates): vMLB 2033-09-16 -> 2034-11-04 (1.13 y, primary,
    # clean span before the 2034-12 re-grade) and eMLB 2033-11-09 -> 2034-07-03
    # (0.65 y, secondary, post re-grade); PPL excluded (grade scale moved).
    # c' = realized / ((1 - p_bust) x min(1, horizon / (27 - age))), pooled by
    # weight n x horizon (eMLB x 0.5), shrunk toward GAP_CLOSURE_HITTER_DEFAULT with
    # w = W / (W + 150): 23 pooled 0.64 -> 0.60, 24 0.29 -> 0.32, 25 0.03 -> 0.15;
    # 26 = 25 (no data). PROVISIONAL: re-measure when ratings history grows.
    "closure_cap_by_age": {"23": 0.60, "24": 0.32, "25": 0.15, "26": 0.15},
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
# Experimental, hidden league settings (D2): the OOTP development settings a commissioner may know.
# Regime markers only (a change restarts the learned history) and a divergence warning; never
# applied as rate multipliers.
EXPERIMENTAL_DEVELOPMENT_KEYS: tuple[str, ...] = (
    "batter_development_speed", "pitcher_development_speed", "aging_speed", "talent_change_randomness",
)
DEVELOPMENT_BREAK_SDS: float = 2.0     # a season this many between-season sds from its reference is flagged
# BEGIN DEVELOPMENT_PRIOR (generated by scripts/research/development_rates_report.py prior; do not edit by hand)
DEVELOPMENT_PRIOR: dict[str, Any] = {
    "version": 1,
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
}
# END DEVELOPMENT_PRIOR

# ---------------------------------------------------------------------------
# Prospect surplus model defaults
# ---------------------------------------------------------------------------

ARB_PCT_DEFAULT: dict[int, float] = {1: 0.20, 2: 0.22, 3: 0.33}

PROSPECT_DISCOUNT_RATE: float = 0.05
LEVEL_AGE_DISCOUNT_RATE: float = 0.04


NO_TRACK_RECORD_DISCOUNT: float = 0.50

RP_POT_DISCOUNT: float = 0.85

SCARCITY_MULT_DEFAULT: dict[int, float] = {
    42: 0.0, 44: 0.03, 45: 0.10, 46: 0.20, 47: 0.35, 48: 0.50,
    49: 0.65, 50: 0.80, 51: 0.90, 52: 0.97, 53: 1.0, 80: 1.0,
}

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

SERVICE_GAMES_HITTER: int = 162
SERVICE_STARTS_SP: int = 32
SERVICE_GAMES_RP: int = 65

# ---------------------------------------------------------------------------
# Calibration settings
# ---------------------------------------------------------------------------

MIN_REGRESSION_N: int = 40
CALIBRATION_YEARS: int = 3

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
# Relievers get a LOWER cap: an RP's small, noisy IP sample carries almost no
# next-season signal (hold-out: tool R² 0.54 vs stat R² 0.12, optimal flat
# weight ~0.02-0.05). 0.15 keeps a little stat influence while staying far below
# the old ~1.0 that crushed good relievers off 40-50 noisy IP (Session 98/108).
STAT_WAR_WEIGHT_CAP_RP: float = 0.15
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

# RP surplus discount: reliever production is volatile and replaceable
RP_DISCOUNT_BASE: float = 0.35          # Discount for replacement-level RPs
RP_DISCOUNT_RANGE: float = 0.30         # Additional discount for elite RPs
RP_DISCOUNT_WAR_FLOOR: float = 0.5      # WAR below which base discount applies
RP_DISCOUNT_WAR_CEILING: float = 2.5    # WAR above which max discount applies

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
    _fv_to_peak_war_sp: Optional[dict[int, float]] = field(default=None, repr=False)
    _fv_to_peak_war_rp: Optional[dict[int, float]] = field(default=None, repr=False)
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
        """Position-specific COMPOSITE_TO_WAR tables."""
        if self._composite_to_war is None:
            raw = self.raw.get("COMPOSITE_TO_WAR")
            if raw and isinstance(raw, dict):
                self._composite_to_war = {
                    bucket: {int(k): v for k, v in tbl.items()}
                    for bucket, tbl in raw.items() if isinstance(tbl, dict)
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
    def fv_to_peak_war_sp(self) -> dict[int, float]:
        """SP-specific FV → peak WAR table."""
        if self._fv_to_peak_war_sp is None:
            raw = self.raw.get("FV_TO_PEAK_WAR_SP")
            if raw and isinstance(raw, dict):
                self._fv_to_peak_war_sp = {int(k): v for k, v in raw.items()}
            else:
                self._fv_to_peak_war_sp = dict(FV_TO_PEAK_WAR_DEFAULT)
        return self._fv_to_peak_war_sp

    @property
    def fv_to_peak_war_rp(self) -> dict[int, float]:
        """RP-specific FV → peak WAR table."""
        if self._fv_to_peak_war_rp is None:
            raw = self.raw.get("FV_TO_PEAK_WAR_RP")
            if raw and isinstance(raw, dict):
                self._fv_to_peak_war_rp = {int(k): v for k, v in raw.items()}
            else:
                self._fv_to_peak_war_rp = dict(FV_TO_PEAK_WAR_RP_DEFAULT)
        return self._fv_to_peak_war_rp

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
            raw = self.raw.get("SCARCITY_MULT")
            if raw and isinstance(raw, dict):
                self._scarcity_mult = {int(k): v for k, v in raw.items()}
            else:
                self._scarcity_mult = dict(SCARCITY_MULT_DEFAULT)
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
