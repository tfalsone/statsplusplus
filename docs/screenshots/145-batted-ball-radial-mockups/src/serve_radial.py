"""MOCKUP server for the radial batted-ball chart (#145): this checkout's real app on a SNAPSHOT copy of league data, with the card's
contact fingerprint swapped for one of three radial mockups. Nothing here is production code and nothing is written to the app.

Usage: STATSPP_DATA_DIR=<snapshot data dir> STATSPP_LEAGUE=<league slug in it> PORT=<port> python serve_radial.py
The variant is the ``bbv`` cookie (R1, R2 or R3; default R1), so one server shows all three.

What the mockup adds, only in this process:
  * ``/static/batted_balls.js`` is the production script with its ``fingerprint`` drawing, the map's label and its legend line handed
    to ``radial.js`` (served after it); ``/static/batted_balls.css`` gets ``radial.css`` appended.
  * ``/api/player/<pid>/batted-balls`` gets a ``radial`` key: his batted balls ``[exit velocity, launch angle, outcome, date]`` read from
    ``plate_appearances`` on demand, and the league's zones from the cached contact model (every bin, not the grid map's window), the
    barrel bins, the densest half of his balls and of the league's, both median exit velocities; plus one "What the balls became" row
    in "Show the numbers". A season with aggregate rows but no plate appearances (the snapshot's layout-only stand-in) borrows the
    nearest season that has them and says so.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
for sub in ("src", "web", "scripts"):
    sys.path.insert(0, str(REPO / sub))
assert os.environ.get("STATSPP_DATA_DIR") and os.environ.get("STATSPP_LEAGUE"), "set STATSPP_DATA_DIR and STATSPP_LEAGUE to a snapshot copy"

from flask import Response, request  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from statsplusplus import contact_quality as cq  # noqa: E402
from statsplusplus.data import batted_ball_profile as bbp  # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader  # noqa: E402
from statsplusplus.web.app import create_app  # noqa: E402

OUTCOME = {6: "s", 7: "d", 8: "t", 9: "h"}          # 4 and 5 are outs; 5 with the sacrifice flag is a sacrifice fly
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NAMES = {"s": ("single", "singles"), "d": ("double", "doubles"), "t": ("triple", "triples"), "h": ("home run", "home runs"),
         "o": ("out", "outs"), "f": ("sacrifice fly", "sacrifice flies")}


def outcome(result, sac):
    return OUTCOME.get(result) or ("f" if (result == 5 and sac) else "o")


def his_balls(conn, pid, side, season):
    col = "batter_id" if side == "batter" else "pitcher_id"          # a fixed column name
    rows = conn.execute(f"SELECT exit_velo, launch_angle, result, sac, date FROM plate_appearances WHERE {col} = ? AND year = ? AND game_type = 0",
                        (pid, season)).fetchall()
    out = []
    for ev, la, res, sac, date in rows:
        if cq.is_batted({"exit_velo": ev, "launch_angle": la, "result": res, "sac": sac}):
            m, dd = int(date[5:7]), int(date[8:10])
            out.append([round(ev, 1), int(la), outcome(res, sac), f"{MONTHS[m - 1]} {dd}"])
    return out


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2)


def bin_median(counts):
    """The league's median exit velocity from the model's bin counts, interpolated inside the 5 mph bin (the lowest bin holds all under 45)."""
    by_e = {}
    for (e, _j), n in counts.items():
        by_e[e] = by_e.get(e, 0) + n
    total, acc = sum(by_e.values()), 0
    for e in sorted(by_e):
        if acc + by_e[e] >= total / 2:
            return round(5 * e + 5 * (total / 2 - acc) / by_e[e], 1)
        acc += by_e[e]
    return None


def radial(conn, league_dir, pid, d):
    season, side = d["season"], d["side"]
    balls, borrowed = his_balls(conn, pid, side, season), None
    if not balls:
        years = [r[0] for r in conn.execute("SELECT DISTINCT year FROM plate_appearances ORDER BY year")]
        near = sorted(years, key=lambda y: abs(y - season))
        for y in near:
            balls = his_balls(conn, pid, side, y)
            if balls:
                borrowed = y
                break
    out = {"balls": balls, "borrowed": borrowed, "his_median": median([b[0] for b in balls]), "zones": [], "barrel": [], "lg_core": [],
           "his_core": [], "league": False}
    mine = {}
    for ev, la, _o, _d in balls:
        b = cq.bin_of(ev, la)
        mine[b] = mine.get(b, 0) + 1
    out["his_bins"] = [[e, j, n] for (e, j), n in sorted(mine.items())]
    # on the radial the outline is the densest half of the BLURRED counts (a 3 by 3 box blur), so it reads as one shape and not as
    # scattered 5 mph by 6 degree cells; it holds about half of his balls, not exactly half
    out["his_core"] = sorted([e, j] for e, j in bbp.core(bbp.smooth({b: float(n) for b, n in mine.items()})))
    woba = reader.load_league_woba(league_dir)
    lc = reader.league_contact_model(conn, woba, season) if d.get("gate") and woba is not None else None
    if lc is not None and lc.model is not None:
        counts = lc.model.bin_counts()
        cut = conn.execute("SELECT barrel_value_cut FROM batted_ball_league_season WHERE year = ?", (season,)).fetchone()[0]
        for (e, j), n in sorted(counts.items()):
            if n >= bbp.FP_MIN_LEAGUE_CELL:
                v = lc.model.bin_value((e, j))
                out["zones"].append([e, j, n, round(1000 * v)])
                if cut is not None and v >= cut:
                    out["barrel"].append([e, j])
        out["lg_core"] = sorted([e, j] for e, j in bbp.core(bbp.smooth({b: float(n) for b, n in counts.items()})))
        out["lg_total"] = sum(counts.values())
        out["lg_median"] = bin_median(counts)
        out["league"] = True
    tally = {}
    for b in balls:
        tally[b[2]] = tally.get(b[2], 0) + 1
    out["tally"] = tally
    parts = [f"{tally[k]} {NAMES[k][0 if tally[k] == 1 else 1]}" for k in ("s", "d", "t", "h", "o", "f") if tally.get(k)]
    row = {"label": "What the balls became" if side == "batter" else "What the balls allowed became", "value": ", ".join(parts),
           "tip": "Each batted ball's result: hits by kind, outs, sacrifice flies"}
    if borrowed:
        row["note"] = f"layout-only stand-in: dots from {borrowed}"
    d.setdefault("numbers", []).insert(3, row)
    return out


app = create_app()
JS = (REPO / "web" / "static" / "batted_balls.js").read_text()
CSS = (REPO / "web" / "static" / "batted_balls.css").read_text()


def patched_js():
    s = JS
    a = s.index("  function fingerprint(d) {")
    e = s.index("  function figure(svg, label) {")
    s = s[:a] + "  function fingerprint(d) { return window.BBRadial.draw(d, svgEl); }\n\n" + s[e:]
    old = "    var hasFp = d.fingerprint && d.fingerprint.cells.length;"
    assert old in s
    s = s.replace(old, "    var hasFp = window.BBRadial.has(d);")
    a = s.index("      var ff = figure(fingerprint(d), ")
    e = s.index("\n", a)
    s = s[:a] + "      var ff = figure(fingerprint(d), window.BBRadial.summary(d));" + s[e:]
    a = s.index("    if (F && F.cells.length) {")
    e = s.index("    var gold = d.mix.barrel")
    s = s[:a] + "    if (window.BBRadial.has(d)) { parts.push(window.BBRadial.legend(d)); }\n" + s[e:]
    return (HERE / "radial.js").read_text() + "\n" + s


@app.before_request
def mockup_static():
    if request.path == "/static/batted_balls.js":
        return Response(patched_js(), mimetype="application/javascript", headers={"Cache-Control": "no-store"})
    if request.path == "/static/batted_balls.css":
        return Response(CSS + "\n" + (HERE / "radial.css").read_text(), mimetype="text/css", headers={"Cache-Control": "no-store"})
    return None


@app.after_request
def mockup_payload(resp):
    p = request.path
    if p.startswith("/api/player/") and p.endswith("/batted-balls") and resp.status_code == 200:
        d = json.loads(resp.get_data())
        if d.get("show") and d.get("state") == "ok":
            from statsplusplus.web.context import get_cfg
            from web_league_context import get_db
            d["radial"] = radial(get_db(), get_cfg().league_dir, int(p.split("/")[3]), d)
            resp.set_data(json.dumps(d))
    return resp


if __name__ == "__main__":
    make_server("127.0.0.1", int(os.environ.get("PORT", "5059")), app, threaded=True).serve_forever()
