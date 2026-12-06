"""Which saturation anchor moves what (research only): re-run fv_calc on a copy of an evaluated league with chosen anchors put back.

``saturation_gate_report.py`` compares an evaluated copy before and after a change of the anchor population. This script splits
that change by anchor: it copies the AFTER copy to ``--out`` and writes the BEFORE value of the anchors named in ``--restore``
(any of ``bot``, ``mid``, ``top``; hitters and both pitcher roles) into its ``tool_weights.json``, then runs ``fv_calc`` on it
(composite, ceiling and the spine are unchanged by the anchors, so fv_calc alone reproduces the pipeline). Only data/baselines/ is touched.

    python3 scripts/research/saturation_decompose.py --before golden-topend --after golden-sat --out golden-sat-top --restore bot mid
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context, save_tool_weights  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")


def _copy(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "config").mkdir(parents=True)
    for f in (src / "config").iterdir():
        if f.is_file():
            shutil.copy2(f, dst / "config" / f.name)
    s = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    d = sqlite3.connect(dst / "league.db")
    s.backup(d)
    d.close()
    s.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--restore", nargs="+", choices=("bot", "mid", "top"), required=True)
    a = ap.parse_args()
    from statsplusplus.data import fv_calc
    for lg in LEAGUES:
        dst = eb.BASE / a.out / lg
        _copy(eb.BASE / a.after / lg, dst)
        old = load_evaluation_context(eb.BASE / a.before / lg).tool_weights
        new = json.loads(json.dumps(load_evaluation_context(dst).tool_weights))
        for k in a.restore:
            new["run_space"]["anchor"][f"sat_{k}"] = old["run_space"]["anchor"][f"sat_{k}"]
            for role, sat in new["pitcher_run_space"]["sat"].items():
                o = old["pitcher_run_space"]["sat"][role]
                sat[f"sat_{k}"] = o[f"sat_{k}"]
                if k == "bot":
                    sat["sat_bot_shrunk"] = o["sat_bot_shrunk"]
        save_tool_weights(dst, new)
        with eb._pinned_league(dst):
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                fv_calc.run(dst)
        print(f"{lg}: fv_calc re-run with {a.restore} restored -> {dst}")


if __name__ == "__main__":
    main()
