"""Turn the result JSON files of predict_stats.py / band.py / drift.py into the markdown tables of the report.

usage: summarize.py <results_dir> <league tag>...    (files <tag>_predict.json, <tag>_band.json, <tag>_drift.json)
"""
import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
for tag in sys.argv[2:]:
    pr = json.loads((d / f"{tag}_predict.json").read_text())
    bd = json.loads((d / f"{tag}_band.json").read_text())
    print(f"\n### {tag}: season {pr['year']}, ratings scale {pr['scale']}\n")
    print("| side | stat | players | league mean | SD between players | ratings R2 (out of sample) | r | slope | RMSE model / floor | repeatable share (split-half) | residual talent SD |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    pick = {"batter": "core5", "pitcher": "core"}
    for side in ("batter", "pitcher"):
        for stat, e in pr[side].items():
            name = "core5" if "core5" in e["sets"] else "core"
            s = e["sets"][name]
            print(f"| {side} | {stat} | {e['n_players']} | {e['mean']:.4f} | {e['sd_between']:.4f} | {s['r2_oos']:.2f} | {s['r']:.2f} | {s['slope']:.2f} | "
                  f"{s['rmse_model']:.4f} / {s['rmse_floor']:.4f} | {e['reliability_season']:.2f} | {s['tau']:.4f} |")
    print("\nBand at +/-1 spread, typical player (sampling SD of the window; combined with residual talent), coverage of held-out rolling values\n")
    print("| side | stat | w25 | w50 | w100 | w200 | covered at +/-1 (w50/100/200) | at +/-1.28 | at +/-1.64 |")
    print("|---|---|---|---|---|---|---|---|---|")
    for side in ("batter", "pitcher"):
        for stat, e in bd[side].items():
            hw = e["band_halfwidth_k1"]
            c = e["coverage"]
            f = lambda k, w: f"{c[str(w)][k]['inside']:.2f}"          # noqa: E731
            print(f"| {side} | {stat} | {hw['25']:.4f} | {hw['50']:.4f} | {hw['100']:.4f} | {hw['200']:.4f} | "
                  f"{f('1.0', 50)}/{f('1.0', 100)}/{f('1.0', 200)} | {f('1.2816', 50)}/{f('1.2816', 100)}/{f('1.2816', 200)} | "
                  f"{f('1.6449', 50)}/{f('1.6449', 100)}/{f('1.6449', 200)} |")
