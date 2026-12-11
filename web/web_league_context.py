"""
web/league_context.py — request-scoped league context accessors.

In Flask request context, reads from `g`. Outside Flask (scripts), falls back
to the default league resolution.

Usage in query modules:
    from web_league_context import get_db, get_cfg, get_team_abbr_map, ...

NOTE: get_db() now returns a request-scoped connection (cached on g) rather
than opening a new connection on every call. This is the key performance
optimization — a single page load now uses ONE connection instead of 17+.
The connection is closed automatically on request teardown via web/context.py.
"""

from flask import g, has_request_context


def get_db():
    """Get the request-scoped DB connection for the current league.

    Returns a _ScopedConnection wrapper around a single shared connection.
    All query functions now use sqlite3.Row access (no row_factory mutations),
    so the wrapper primarily provides the no-op close() for backward compat
    with any remaining conn.close() calls.
    """
    import sqlite3

    if has_request_context() and hasattr(g, "league_dir"):
        if not hasattr(g, "_db_conn") or g._db_conn is None:
            from statsplusplus.data import db as _db
            raw_conn = _db.get_connection(g.league_dir)
            g._db_conn = raw_conn
        # Return a scoped view that tracks its own row_factory
        return _ScopedConnection(g._db_conn)
    from statsplusplus.data import db as _db
    return _db.get_connection()


class _ScopedConnection:
    """Wrapper around a shared sqlite3.Connection that isolates row_factory.

    Each instance tracks its own row_factory setting without mutating the
    underlying connection. This allows multiple functions to share one
    connection while independently choosing tuple vs Row access.
    """

    __slots__ = ("_conn", "_row_factory")

    def __init__(self, conn):
        self._conn = conn
        self._row_factory = conn.row_factory  # Start with connection default (Row)

    @property
    def row_factory(self):
        return self._row_factory

    @row_factory.setter
    def row_factory(self, value):
        self._row_factory = value

    def execute(self, sql, parameters=()):
        cur = self._conn.cursor()
        cur.row_factory = self._row_factory
        return cur.execute(sql, parameters)

    def executemany(self, sql, seq_of_parameters):
        cur = self._conn.cursor()
        cur.row_factory = self._row_factory
        return cur.executemany(sql, seq_of_parameters)

    def executescript(self, sql_script):
        return self._conn.executescript(sql_script)

    def commit(self):
        return self._conn.commit()

    def close(self):
        pass  # No-op — shared connection closed by teardown

    def cursor(self):
        cur = self._conn.cursor()
        cur.row_factory = self._row_factory
        return cur

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass  # No-op — shared connection managed by teardown


def get_cfg():
    """Get the LeagueConfig for the current league."""
    if has_request_context() and hasattr(g, "league_config"):
        return g.league_config
    from statsplusplus.config.league_config import LeagueConfig; config = LeagueConfig()
    return config


# One implementation, shared with the stub web layer.
from statsplusplus.web.context import get_eval_ctx, get_eval_env  # noqa: E402,F401


# Convenience accessors — avoid repeated get_cfg() calls in hot paths
def team_abbr_map():
    return get_cfg().team_abbr_map

def team_names_map():
    return get_cfg().team_names_map

def team_div_map():
    return get_cfg().team_div_map

def mlb_team_ids():
    return get_cfg().mlb_team_ids

def level_map():
    return get_cfg().level_map

# Development-speed display helper (shared by queries.py + team_queries.py).
_DEV_ICON = {"rising": "\u26a1", "onpace": "\u2197", "watch": "\u26a0",
             "stalled": "\u26a0", "regressing": "\u2198"}


def dev_cell(row, i):
    """Build a compact dev-speed cell from a row slice starting at index i:
    (available, css_class, label, confidence, z). Returns None when unavailable
    so list templates render an empty cell."""
    try:
        available, css, label, conf, z = row[i], row[i + 1], row[i + 2], row[i + 3], row[i + 4]
    except (IndexError, TypeError):
        return None
    if not available:
        return None
    return {"icon": _DEV_ICON.get(css, ""), "css_class": css, "label": label,
            "confidence": conf, "z": z, "dim": conf == "Low"}


def outcome_chips(rows):
    """Attach the list chip (chip C, finalization §5m) to every row that has a stored outcome view: ``row["chip"]`` from
    the stored view (``service.outcome_chip``), else None. Rows carry ``pid`` and ``fv`` (and ``fv_continuous`` when the
    list has it; the FV marker falls back to the grade). Returns the rows."""
    from statsplusplus.data import evaluation_store as _store
    from statsplusplus.evaluation import service as _svc
    ids = [r["pid"] for r in rows if r.get("pid") is not None and r.get("fv") is not None]
    views = _store.get_outcome_views(get_db(), ids) if ids else {}
    for r in rows:
        v = views.get(r.get("pid"))
        r["chip"] = (_svc.outcome_chip(v, float(r.get("fv_continuous") or r["fv"]), int(r["fv"]))
                     if v is not None and r.get("fv") is not None else None)
    return rows


def milb_league_map():
    """Return the cumulative {league_id(int): {"name", "level"}} map.

    Reads the persistent `milb_league_map` from league_settings.json (written
    by refresh, merged across refreshes so historical/removed league_ids keep
    their level attribution). Falls back to the current-snapshot `minor_leagues`
    list for leagues onboarded before the cumulative map existed.
    """
    import json as _json
    path = get_cfg().league_dir / "config" / "league_settings.json"
    if not path.exists():
        return {}
    ls = _json.loads(path.read_text())
    out = {}
    # Base layer: current-snapshot list (back-compat for pre-cumulative-map leagues)
    for ml in ls.get("minor_leagues", []):
        out[int(ml["lid"])] = {"name": ml["name"], "level": ml["level"]}
    # Overlay: cumulative map (includes historical league_ids)
    for lid_str, info in ls.get("milb_league_map", {}).items():
        out[int(lid_str)] = {"name": info.get("name"), "level": info.get("level")}
    return out

def pos_map():
    return get_cfg().pos_map

def pos_order():
    return get_cfg().pos_order

def pyth_exp():
    return get_cfg().pyth_exp

def year():
    return get_cfg().year

def my_team_id():
    return get_cfg().my_team_id


def has_extended_ratings():
    """Check if the ratings table has extended columns (babip, hra, pbabip, prone)."""
    if has_request_context() and hasattr(g, "_has_ext_ratings"):
        return g._has_ext_ratings
    conn = get_db()
    cols = {row[1] for row in conn.execute("PRAGMA table_info(ratings)").fetchall()}
    result = "babip" in cols
    if has_request_context():
        g._has_ext_ratings = result
    return result


def league_averages():
    """Load league_averages.json for the current league, or return zeros."""
    import json
    cfg = get_cfg()
    path = cfg.league_dir / "config" / "league_averages.json"
    if path.exists():
        return json.loads(path.read_text())
    return {
        "year": cfg.year, "teams_in_sample": 0,
        "batting": {"avg": 0, "obp": 0, "slg": 0, "ops": 0, "woba": 0,
                     "babip": 0, "iso": 0, "k_pct": 0, "bb_pct": 0},
        "pitching": {"era": 0, "fip": 0, "x_fip": 0, "k_pct": 0, "bb_pct": 0,
                      "k_bb_pct": 0, "babip": 0, "avg": 0, "obp": 0},
        "dollar_per_war": 0,
    }
