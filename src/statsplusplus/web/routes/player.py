"""Player page routes.

Handles /player/<pid> route.
"""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for

from statsplusplus.web.context import get_cfg

bp = Blueprint("player", __name__)


def _has_recent_form(pid: int) -> bool:
    """Whether the Recent form panel's shell goes on the page: the player has stored plate appearances on his side
    (two indexed lookups). The panel itself decides, from the route's data, whether there is anything to show."""
    from statsplusplus.data import plate_appearance_reader
    from web_league_context import get_db

    conn = get_db()
    row = conn.execute("SELECT role FROM players WHERE player_id = ?", (pid,)).fetchone()
    side = "pitcher" if row is not None and row[0] in (11, 12, 13) else "batter"
    return plate_appearance_reader.has_plate_appearances(conn, pid, side)


def _has_batted_balls(pid: int) -> bool:
    """Whether the batted-ball card's shell goes on the page: the player has aggregate rows on his side (a primary-key lookup per league season). The card
    itself decides, from the route's data, whether there is anything to show."""
    from statsplusplus.data import batted_ball_profile
    from web_league_context import get_db

    conn = get_db()
    return bool(batted_ball_profile.seasons_of(conn, pid, batted_ball_profile.side_of(conn, pid)))


def _has_statcast_line(pid: int) -> bool:
    """Whether the stats panel gets its one Statcast line: his newest season on his side has the minimum of batted balls. A player below it (or
    with no rows) gets no line at all, so nothing is held and nothing is taken back; the script still removes the line if its reply is empty."""
    from statsplusplus.data import batted_ball_profile as bbp
    from web_league_context import get_db

    conn = get_db()
    side = bbp.side_of(conn, pid)
    seasons = bbp.seasons_of(conn, pid, side)
    if not seasons:
        return False
    row = conn.execute("SELECT bip FROM batted_ball_season WHERE year = ? AND player_id = ? AND side = ?", (seasons[0], pid, side)).fetchone()
    return bool(row and row[0] >= bbp.MIN_BATTED_BALLS)


@bp.route("/player/<int:pid>")
def player(pid: int):
    """Player detail page — ratings, stats, percentiles, scouting. The batted-ball views are on the Statcast tab (``statcast``)."""
    return _render(pid, statcast_page=False)


@bp.route("/player/<int:pid>/statcast")
def statcast(pid: int):
    """The player's Statcast tab (#145): the same header and tab bar as the player page, and under it the batted-ball card with the six-class
    map. A player with no batted-ball rows has no such tab: he is sent to the player page."""
    if not _has_batted_balls(pid):
        return redirect(url_for("player.player", pid=pid))
    return _render(pid, statcast_page=True)


def _render(pid: int, statcast_page: bool):
    import queries

    p = queries.get_player(pid)
    if not p:
        return "Player not found", 404

    my_abbr = queries.get_my_team_abbr()
    cfg = get_cfg()
    team_name = cfg.team_names_map.get(p.get("tid"), p.get("team", ""))
    ln = cfg.settings.get("league", "League")

    bc = [{"label": ln, "url": "/league"}]
    if p.get("tid"):
        bc.append({"label": team_name, "url": f"/team/{p['tid']}"})
    actual_tid = p.get("actual_team_id")
    if actual_tid:
        from web_league_context import get_db as _get_db_bc

        _conn_bc = _get_db_bc()
        _affiliate = _conn_bc.execute(
            "SELECT name, level FROM teams WHERE team_id=?", (actual_tid,)
        ).fetchone()
        if _affiliate:
            _level_name = cfg.level_map.get(str(_affiliate["level"]), "")
            _aff_label = (
                f"{_level_name} {_affiliate['name']}".strip()
                if _level_name
                else _affiliate["name"]
            )
            bc.append({"label": _aff_label, "url": f"/team/{actual_tid}"})
    bc.append({"label": p["name"], "url": f"/player/{pid}"})

    return render_template("player.html", p=p, my_abbr=my_abbr, breadcrumbs=bc, statcast_page=statcast_page,
                           show_recent_form=_has_recent_form(pid) and not statcast_page, show_batted_balls=_has_batted_balls(pid),
                           show_statcast_line=not statcast_page and _has_statcast_line(pid))
