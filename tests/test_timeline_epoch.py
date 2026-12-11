"""Player-page development timeline across a model change (finalization §5c, commit 2a).

``ratings_history`` rows carry the model epoch their composite / ceiling / components were written under (the engine
stamps the newest row; NULL = epoch 0). A composite move between rows of different epochs is a model change, not
development: the snapshot deltas, the riser flag and the timeline's composite / ceiling ignore it, while tool moves
(game ratings) stay.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import evaluation_engine  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from statsplusplus.data.evaluation_engine import compute_snapshot_deltas  # noqa: E402
from statsplusplus.evaluation.constants import MODEL_EPOCH  # noqa: E402


def _snap(comp, ceil, cntct, epoch, date="2033-04-01"):
    s = {"player_id": 1, "snapshot_date": date, "composite_score": comp, "ceiling_score": ceil,
         "offensive_grade": comp, "defensive_value": 50, "cntct": cntct, "pow": 50}
    if epoch is not None:
        s["model_epoch"] = epoch
    return s


def test_no_composite_riser_across_an_epoch_boundary():
    prev, cur = _snap(50, 55, 40, None), _snap(58, 62, 50, 1)          # unstamped = epoch 0
    d = compute_snapshot_deltas(cur, prev)
    assert d["composite_delta"] == 0 and d["ceiling_delta"] == 0 and d["offensive_delta"] == 0
    assert not d["is_riser"] and not d["reduced_ceiling"] and d["top_component_change"] == ""
    assert d["model_change"] == (0, 1)
    assert d["tool_deltas"] == {"cntct": 10, "pow": 0}                  # tool moves stay; no model score in tools
    # Within one epoch the same move is a riser.
    d = compute_snapshot_deltas(_snap(58, 62, 50, 1), _snap(50, 55, 40, 1))
    assert d["composite_delta"] == 8 and d["is_riser"] and d["model_change"] is None
    assert d["tool_deltas"]["cntct"] == 10 and d["tool_deltas"]["composite_score"] == 8


def test_text_columns_do_not_break_the_deltas():
    """``prone`` (H/N/L text) raised a TypeError, so the page silently showed no development deltas at all."""
    d = compute_snapshot_deltas(dict(_snap(58, 62, 50, 1), prone="N"), dict(_snap(50, 55, 40, 1), prone="L"))
    assert d["is_riser"] and "prone" not in d["tool_deltas"]


_TWO_MODELS = [("2033-01-01", 45, 50, 40, None), ("2033-02-01", 46, 51, 42, 0), ("2033-03-01", 47, 52, 43, 0),
               ("2033-04-01", 54, 58, 45, 1), ("2033-05-01", 56, 59, 47, 1)]
_ONE_MODEL = [("2033-01-01", 50, 55, 40, 1), ("2033-02-01", 51, 55, 42, 1), ("2033-03-01", 53, 56, 44, 1)]


@pytest.fixture()
def timeline(db_conn):
    """Load ``rows`` as the conftest hitter's rating history and return his player page."""
    import player_queries
    from conftest import HITTER_ID

    def load(rows):
        db_conn.execute("DELETE FROM ratings_history WHERE player_id=?", (HITTER_ID,))
        db_conn.executemany("INSERT INTO ratings_history (player_id, snapshot_date, composite_score, ceiling_score, "
                            "cntct, model_epoch) VALUES (?,?,?,?,?,?)", [(HITTER_ID, *r) for r in rows])
        return player_queries.get_player(HITTER_ID)
    yield load
    db_conn.execute("DELETE FROM ratings_history WHERE player_id=?", (HITTER_ID,))


def _overview(dh):
    return next(p for p in dh["charts"]["panels"] if p["title"] == "Overview")


def test_player_page_timeline_dims_earlier_model_grades(timeline):
    """§5u: earlier-model Comp / Ceil come back flagged (drawn dimmed), each model's run is its own chart series with
    a Model update line between, and the Comp / Ceil change uses the current model's points only."""
    p = timeline(_TWO_MODELS)
    sd, dh = p["snapshot_deltas"], p["dev_history"]
    assert sd["composite_delta"] == 2 and sd["model_change"] is None     # header: the two newest, both current
    assert [s["composite"] for s in dh["snapshots"]] == [45, 46, 47, 54, 56]
    assert [s["ceiling"] for s in dh["snapshots"]] == [50, 51, 52, 58, 59]
    assert [s["prior_model"] for s in dh["snapshots"]] == [True, True, True, False, False]
    assert [s["model_break"] for s in dh["snapshots"]] == [False, False, False, True, False]
    assert dh["prior_model_points"] == 3
    assert dh["comp_delta"] == 2 and dh["ceil_delta"] == 1               # 54 -> 56, 58 -> 59; not 45 -> 56
    ov = _overview(dh)
    (bx,) = ov["model_breaks"]
    xs = dh["charts"]["x_positions"]
    assert xs[2] < bx < xs[3] and bx == pytest.approx((xs[2] + xs[3]) / 2)
    for key in ("composite", "ceiling"):
        segs = [s for s in ov["series"] if s["key"] == key]
        assert [s["prior_model"] for s in segs] == [True, False]
        assert [len(s["points"]) for s in segs] == [3, 2]
        assert [s["legend"] for s in segs] == [False, True]
        for s in segs:                                                  # no series spans the model change
            assert all(pt["x"] < bx for pt in s["points"]) or all(pt["x"] > bx for pt in s["points"])
    assert [s["tools"]["cntct"] is not None for s in dh["snapshots"]] == [True] * 5    # tools: every update
    assert all("model_breaks" not in p for p in dh["charts"]["panels"] if p["title"] != "Overview")


def test_one_point_under_the_current_model_still_draws_and_has_no_change(timeline):
    dh = timeline(_TWO_MODELS[:4])["dev_history"]
    cur = [s for s in _overview(dh)["series"] if s["key"] == "composite" and not s["prior_model"]]
    assert len(cur) == 1 and len(cur[0]["points"]) == 1
    assert dh["comp_delta"] is None and dh["ceil_delta"] is None


def test_single_model_timeline_is_unchanged(timeline):
    dh = timeline(_ONE_MODEL)["dev_history"]
    assert dh["prior_model_points"] == 0 and _overview(dh)["model_breaks"] == []
    assert [len(s["points"]) for s in _overview(dh)["series"]] == [3, 3]
    assert all(not s["prior_model"] and s["legend"] for s in _overview(dh)["series"])
    assert dh["comp_delta"] == 3 and dh["ceil_delta"] == 1


def _render_dev(p):
    import re
    from jinja2 import Environment
    src = (Path(__file__).resolve().parents[1] / "web" / "templates" / "player.html").read_text()
    macros = "".join(re.search(r"\{% macro " + name + r"\(\) %\}.*?\{% endmacro %\}", src, re.S).group(0)
                     for name in ("dev_charts_panel", "dev_tracking_panel"))
    return Environment().from_string(macros + "{{ dev_charts_panel() }}{{ dev_tracking_panel() }}").render(p=p)


def test_rendered_timeline_marks_the_model_update(timeline):
    import re
    p = timeline(_TWO_MODELS)
    html = _render_dev(p)
    assert html.count(">Model update</text>") == 1                      # chart marker
    assert "Grades left of this line come from the earlier model. Compare points on the same side; a jump " \
           "across the line is not development." in html
    assert html.count('class="dh-model-row"') == 1 and ">Model update</td>" in html     # table divider
    assert "Dimmed grades come from the earlier model; compare points on the same side of the Model update " \
           "line." in html
    assert html.count('class="dh-prior-grade"') == 6                    # 3 earlier points x Comp, Ceil
    assert "dev-chart-line-prior" in html and "dev-chart-dot-prior" in html
    assert "epoch" not in html.lower() and "hidden for the" not in html
    bx = 28 + _overview(p["dev_history"])["model_breaks"][0] * (700 - 28 - 10)
    overview_html = html.split('data-panel-idx="0"')[1].split('data-panel-idx="1"')[0]   # tool charts span it
    lines = re.findall(r'<polyline class="dev-chart-line[^"]*" stroke="[^"]+" points="([^"]+)"', overview_html)
    assert len(lines) == 4                                              # Composite and Ceiling, each model
    for pts in lines:
        xs = [float(xy.split(",")[0]) for xy in pts.split()]
        assert all(x < bx for x in xs) or all(x > bx for x in xs), "a line crosses the Model update line"
    delta = html.split('class="dh-delta-row"')[1]
    assert ">+2<" in delta and ">+1<" in delta and ">+11<" not in delta


def test_rendered_single_model_timeline_has_no_marker_or_note(timeline):
    html = _render_dev(timeline(_ONE_MODEL))
    assert "Model update" not in html and "Dimmed grades" not in html
    assert 'class="dh-prior-grade"' not in html and 'class="dev-chart-line dev-chart-line-prior"' not in html
    assert 'class="dh-model-row"' not in html and "dev-chart-model-break" not in html.split("</style>", 1)[1]


@pytest.fixture()
def league_dir():
    ld = build_fixture("_timeline_epoch_test", with_ovr=True)
    try:
        yield ld
    finally:
        remove_fixture("_timeline_epoch_test")


def test_engine_stamps_the_row_it_rewrites(league_dir):
    conn = get_connection(league_dir)
    conn.executemany("INSERT OR IGNORE INTO ratings_history (player_id, snapshot_date, composite_score, "
                     "ceiling_score, ovr, pot) VALUES (100, ?, 40, 45, 55, 60)", [("2033-02-01",), ("2033-04-01",)])
    conn.commit()
    conn.close()
    evaluation_engine.run(league_dir=league_dir)
    conn = get_connection(league_dir)
    got = conn.execute("SELECT snapshot_date, model_epoch FROM ratings_history WHERE player_id=100 "
                       "ORDER BY snapshot_date").fetchall()
    conn.close()
    assert [tuple(r) for r in got] == [("2033-02-01", None), ("2033-04-01", MODEL_EPOCH)]
