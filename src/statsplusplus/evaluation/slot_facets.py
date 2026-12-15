"""Per-slot facet runs for a roster-building what-if (the spring page's W-c slot value).

Moved from ``web/offseason_queries`` (Phase R step R8) so the page reaches the facet model only
through ``evaluation.service``. Pure: no I/O. Runs are full-season (``pa``) and current-age.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

from statsplusplus.evaluation.composite import project_woba_hitter
from statsplusplus.evaluation.facet_runs import (
    baserunning_runs, bat_runs, facet_aging_mult, fielding_runs, positional_adj_runs,
)


def slot_bat_runs(raw: Mapping[str, Any], hand: Optional[str], rs: Mapping[str, Any], lg_woba: Any,
                  pa: float) -> Optional[float]:
    """Projected bat runs (wRAA) at ``pa`` for a hitter facing ``hand`` ('R', 'L', or None = overall).

    From the run-space tool -> wOBA fit on that hand's split tools; the overall projection falls back
    to the stored ``proj_woba``. None when no wOBA projection is available.
    """
    scale = rs.get("woba_scale")
    if scale is None:
        return None
    lgw = rs.get("lg_woba", lg_woba)
    if hand in ("R", "L"):
        sfx = "_" + hand.lower()
        tools = {
            "contact": raw.get("cntct" + sfx), "gap": raw.get("gap" + sfx),
            "power": raw.get("pow" + sfx), "eye": raw.get("eye" + sfx),
        }
    else:
        tools = {"contact": raw.get("cntct"), "gap": raw.get("gap"),
                 "power": raw.get("pow"), "eye": raw.get("eye")}
    woba = project_woba_hitter(tools, dict(rs))
    if woba is None:
        woba = raw.get("proj_woba") if hand not in ("R", "L") else None
    if woba is None:
        return None
    return bat_runs(woba, lgw, scale, pa)


def slot_facet_runs(raw: Mapping[str, Any], eligible: list[str], slot_def_bucket: Mapping[str, str],
                    rs: Optional[Mapping[str, Any]], lg_woba: Any, weights: Any, age: Optional[float],
                    readiness: float, pa: float) -> Optional[dict[str, Any]]:
    """Current-age per-facet runs at a full ``pa`` season for a hitter, per eligible slot.

    Returns ``{"bat", "bat_R", "bat_L", "br", "fld": {slot: runs}, "pos": {slot: runs}, "rpw", "anchor"}``:
    bat / baserunning / fielding are peak runs times the facet aging multiplier and ``readiness``;
    the positional adjustment is age-invariant. None without run-space calibration or a bat projection.
    """
    if not rs:
        return None
    anchor = rs.get("anchor") or {}
    rpw = anchor.get("runs_per_win", 9.5)
    br_curve = rs.get("br_curve")
    def_curve = rs.get("def_curve")
    pos_models = weights.get("POSITIONAL_MODELS") if isinstance(weights, dict) else None

    bat = slot_bat_runs(raw, None, rs, lg_woba, pa)
    if bat is None:
        return None
    bat_r = slot_bat_runs(raw, "R", rs, lg_woba, pa)
    bat_l = slot_bat_runs(raw, "L", rs, lg_woba, pa)
    if bat_r is None:
        bat_r = bat
    if bat_l is None:
        bat_l = bat
    br = baserunning_runs({"speed": raw.get("speed"), "steal": raw.get("steal")}, br_curve)

    fld: dict[str, float] = {}
    pos: dict[str, float] = {}
    for slot in eligible:
        dbucket = slot_def_bucket.get(slot, slot)
        fld[slot] = fielding_runs(dict(raw), dbucket, def_curve, pos_models)
        pos[slot] = positional_adj_runs(dbucket, rpw)

    best_fld = max(fld.values()) if fld else 0.0
    age_mult = facet_aging_mult(age or 27, bat, br, best_fld)
    scale = age_mult * readiness
    return {
        "bat": bat * scale, "bat_R": bat_r * scale, "bat_L": bat_l * scale,
        "br": br * scale,
        "fld": {s: v * scale for s, v in fld.items()},
        "pos": pos,
        "rpw": rpw, "anchor": anchor,
    }
