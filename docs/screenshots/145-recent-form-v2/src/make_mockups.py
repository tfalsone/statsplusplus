"""Build the three Recent form v2 mockups (standalone HTML) from real route payloads on a snapshot copy of a league DB.

Run: python make_mockups.py <snapshot_league_dir> <out_dir>. Needs the repo's src on sys.path (run from a worktree).
The snapshot is a sqlite backup of a league DB with the saved /atbats sample ingested; never the live data dir.
"""
import json
import sqlite3
import sys
from pathlib import Path

from statsplusplus.data import recent_form as rf

SNAP, OUT = Path(sys.argv[1]), Path(sys.argv[2])
HERE = Path(__file__).parent
CASES = {"hitter": 49885, "pitcher": 44388, "short": 41723}
WINDOWS = (25, 50, 100, 200)
STATS = ("woba", "xwoba", "k_pct", "bb_pct", "ops")

conn = sqlite3.connect(f"file:{SNAP / 'league.db'}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row


def case(pid):
    series, meta = {}, None
    for w in WINDOWS:
        for s in STATS:
            j = rf.recent_form(conn, SNAP, pid, window=w, stat=s)
            if not j.get("available"):
                continue
            meta = meta or {"stats": j["stats"], "unit": j["unit"], "unit_name": j["unit_name"]}
            series[f"{w}:{s}"] = {k: j[k] for k in ("n", "label", "enough", "format", "current", "season_value", "form", "form_text",
                                                    "form_note", "league", "higher_is_better", "points")}
    meta["series"] = series
    return meta


DATA = {name: case(pid) for name, pid in CASES.items()}
# A league whose contact-quality gate did not pass: same hitter, no Contact quality statistic offered.
ng = json.loads(json.dumps(DATA["hitter"]))
ng["stats"] = [s for s in ng["stats"] if s["key"] != "xwoba"]
ng["series"] = {k: v for k, v in ng["series"].items() if not k.endswith(":xwoba")}
DATA["nogate"] = ng

CSS = (HERE / "shared.css").read_text()
JS = (HERE / "shared.full.js").read_text()
OPTS = {
    1: ("cards", "Rich cards: segmented strip for the window, preview cards for the statistic", "1"),
    2: ("slider", "Slider for the window with live preview, grouped list for the statistic", "1"),
    3: ("sentence", "Sentence picker: the clicked value becomes a type-ahead combobox with descriptions", "1"),
    4: ("chips", "Chip cloud: pills in one popover, a bottom sheet on a phone", "1"),
    5: ("compare", "Compare flavour: list with an optional Compare with... row (shown with a comparison applied)", "1"),
    "1-noxlabels": ("cards", "Same as 1 but with no month labels on the x axis (hover date carries it)", "0"),
}
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Recent form v2, option %(n)s</title><style>%(css)s</style></head>
<body data-mode="%(mode)s" data-xlabels="%(xl)s"><main class="stage"><h1>Option %(n)s: %(name)s. Real data (snapshot of a league, saved /atbats sample); everything is clickable.</h1>
<div><p class="cap">Hitter, Contact quality offered (gate passed). Point pinned to show the tooltip.%(cmpcap)s</p><section class="panel" data-case="hitter" data-hover="0.62"%(cmp)s></section></div>
<div><p class="cap">Pitcher (BF, lower is better, red is good for him). Starts on K%%.</p><section class="panel" data-case="pitcher" data-stat="k_pct"></section></div>
<div><p class="cap">Fewer PA than the window (70 PA): no trend, nothing claimed.</p><section class="panel" data-case="short"></section></div>
<div><p class="cap">League whose contact-quality gate failed: the stat menu omits Contact quality.</p><section class="panel" data-case="nogate"></section></div>
<div><p class="cap">Loading</p><section class="panel" data-case="hitter" data-state="loading"></section></div>
<div><p class="cap">Error (Try again works)</p><section class="panel" data-case="hitter" data-state="error"></section></div>
</main><script>const DATA = %(data)s;
%(js)s</script></body></html>"""

OUT.mkdir(parents=True, exist_ok=True)
for n, (mode, name, xl) in OPTS.items():
    html = PAGE % {"n": n, "mode": mode, "name": name, "xl": xl, "cmpcap": " Comparison applied: Contact quality over Results." if mode == "compare" else "", "cmp": ' data-compare="woba" data-stat="xwoba"' if mode == "compare" else "", "css": CSS, "js": JS, "data": json.dumps(DATA, separators=(",", ":"))}
    (OUT / f"option-{n}.html").write_text(html)
    print(n, len(html))
