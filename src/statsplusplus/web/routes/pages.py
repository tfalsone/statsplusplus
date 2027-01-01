"""Core page routes.

Handles /, /dashboard, /offseason, and /changelog.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flask import Blueprint, g, redirect, render_template

from statsplusplus.utils.logging import get_logger
from statsplusplus.web.context import get_cfg

bp = Blueprint("pages", __name__)


# Inline-SVG icons for the offseason phase stepper (see /offseason route). Line
# glyphs on a 24x24 box, stroke=currentColor so each inherits the stepper dot's
# dim / done / current color. Rendered with |safe in offseason.html.
def _svg(body: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true" focusable="false">' + body + "</svg>"
    )


_PHASE_ICONS = {
    # Recap bar chart — the season in review.
    "season_review": _svg(
        '<line x1="5" y1="20" x2="5" y2="12"/>'
        '<line x1="12" y1="20" x2="12" y2="6"/>'
        '<line x1="19" y1="20" x2="19" y2="14"/>'
    ),
    # Balance scale — arbitration.
    "arbitration": _svg(
        '<line x1="12" y1="4" x2="12" y2="20"/>'
        '<line x1="6" y1="20" x2="18" y2="20"/>'
        '<line x1="5" y1="7" x2="19" y2="7"/>'
        '<path d="M5 7 L2.5 13 h5 Z"/>'
        '<path d="M19 7 L16.5 13 h5 Z"/>'
    ),
    # Toggle switch — options (exercise / decline).
    "options": _svg(
        '<rect x="3" y="8" width="18" height="8" rx="4"/>'
        '<circle cx="9" cy="12" r="2.2" fill="currentColor" stroke="none"/>'
    ),
    # Signing tag — free agency.
    "free_agency": _svg(
        '<path d="M4 4 h7 l9 9 a2 2 0 0 1 0 2.8 l-4.2 4.2 a2 2 0 0 1 -2.8 0 l-9 -9 Z"/>'
        '<circle cx="8" cy="8" r="1.4" fill="currentColor" stroke="none"/>'
    ),
    # Shield "5" — Rule 5.
    "rule5": _svg(
        '<path d="M12 3 l7 2.5 v6 c0 4.2 -3 7 -7 9 c-4 -2 -7 -4.8 -7 -9 v-6 Z"/>'
        '<path d="M13.5 8.5 h-3 v2.6 h1.6 a1.6 1.6 0 1 1 -1.6 1.6"/>'
    ),
    # Sprout — spring training.
    "spring": _svg(
        '<path d="M12 21 V11"/>'
        '<path d="M12 13 C12 9 8 8 5 8 C5 12 8 13 12 13 Z"/>'
        '<path d="M12 11 C12 7.5 15.5 6.5 19 6.5 C19 10 15.5 11 12 11 Z"/>'
    ),
}


@bp.route("/")
def index():
    import queries

    return redirect(f"/team/{queries.get_my_team_id()}")


@bp.route("/dashboard")
def dashboard():
    import queries

    return redirect(f"/team/{queries.get_my_team_id()}")


def load_offseason_panels(tid: int, phase: str) -> dict[str, Any]:
    """Compute only the offseason panel loaders required for ``phase``.

    ``phase == ""`` loads all six non-spring panels; ``phase == "spring"``
    loads only the Spring Training Opening Day projection. Unneeded panels
    are returned as ``None`` so callers never execute discarded queries.
    """
    import offseason_queries as osq
    from api_routes import finance_payload

    show = osq.panels_for_phase(phase)
    season_review = osq.get_season_review(tid) if show.get("season_review") else None
    arbitration = osq.get_arbitration(tid) if show.get("arbitration") else None
    options = osq.get_option_decisions(tid) if show.get("options") else None
    market = osq.get_market_board(tid) if show.get("free_agency") else None
    finance = finance_payload(tid) if show.get("free_agency") else None
    extensions = osq.get_extension_candidates(tid) if show.get("extensions") else None
    rule5 = osq.get_rule5(tid) if show.get("rule5") else None
    spring = None
    if phase == "spring":
        # Spring Training — Opening Day builder. Load a saved plan if present,
        # else the auto recommendation. Computed server-side for the initial
        # Board render; the client re-projects edits via /api/spring-project.
        try:
            saved = osq.load_spring_plan(tid)
            if saved:
                spring = osq.get_spring_projection(
                    tid, saved["config"], saved["out_of_options"]
                )
                spring["saved"] = {
                    "saved_at": saved["saved_at"],
                    "stale": saved["stale"],
                    "dropped": saved["dropped"],
                }
            else:
                spring = osq.get_spring_projection(tid)
                spring["saved"] = None
        except Exception as _e:
            get_logger("web").warning("spring projection failed: %s", _e)
            spring = None

    return {
        "show": show,
        "season_review": season_review,
        "arbitration": arbitration,
        "options": options,
        "market": market,
        "finance": finance,
        "extensions": extensions,
        "rule5": rule5,
        "spring": spring,
    }


@bp.route("/offseason")
def offseason():
    """Phase-aware Offseason page (Phase A). A manual sub-phase selector drives
    which panels are surfaced; Trades stays visible across all phases."""
    import queries

    cfg = get_cfg()
    tid = queries.get_my_team_id()
    team_name = cfg.team_names_map.get(tid, "My Team")
    ln = cfg.settings.get("league", "League")
    # Resolve current manual sub-phase before calling any data loader
    # (empty = show all non-spring panels).
    phase = ""
    try:
        _sp = Path(g.league_dir) / "config" / "state.json"
        if _sp.exists():
            phase = (json.loads(_sp.read_text()).get("offseason_phase") or "").strip().lower()
    except Exception:
        phase = ""
    # Chronological phases + display labels + which panels each surfaces.
    phases = [
        {"key": "season_review", "label": "Season Review", "icon": _PHASE_ICONS["season_review"]},
        {"key": "arbitration", "label": "Arbitration", "icon": _PHASE_ICONS["arbitration"]},
        {"key": "options", "label": "Options", "icon": _PHASE_ICONS["options"]},
        {"key": "free_agency", "label": "Free Agency", "icon": _PHASE_ICONS["free_agency"]},
        {"key": "rule5", "label": "Rule 5", "icon": _PHASE_ICONS["rule5"]},
        {"key": "spring", "label": "Spring", "icon": _PHASE_ICONS["spring"]},
    ]
    # Guard against a stale/renamed saved phase (e.g. an old "playoffs") that no
    # longer exists — fall back to "show all" rather than crash the stepper.
    if phase and phase not in {p["key"] for p in phases}:
        phase = ""
    panels = load_offseason_panels(tid, phase)
    return render_template(
        "offseason.html",
        breadcrumbs=[
            {"label": ln, "url": "/league"},
            {"label": "Offseason", "url": "/offseason"},
        ],
        team_name=team_name,
        tid=tid,
        phases=phases,
        current_phase=phase,
        **panels,
    )


@bp.route("/changelog")
def changelog():
    """Version history — curated per-release highlights."""
    from statsplusplus import updates
    from statsplusplus.version import current_version

    cfg = get_cfg()
    return render_template(
        "changelog.html",
        breadcrumbs=[
            {"label": cfg.settings.get("league", "League"), "url": "/league"},
            {"label": "Version History", "url": "/changelog"},
        ],
        versions=updates.all_highlights(),
        current_version=current_version(),
        full_changelog_url="https://github.com/tfalsone/statsplusplus/blob/main/docs/changelog.md",
        release_url="https://github.com/tfalsone/statsplusplus/releases/latest",
    )
