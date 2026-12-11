#!/usr/bin/env python3
"""Evaluated copies of the frozen leagues for the pitcher evaluation step 4 gate (research only).

Runs with whatever code tree it is started from (the tree's ``src`` comes first on ``sys.path`` through
``eval_baseline``), so the same file run from an old checkout (``git archive``, with ``data/baselines`` linked to this
repository's) and from this tree gives the before / after copies the gate report compares. Nothing outside
``data/baselines/<tag>/`` is written.

    prepare  copy each frozen league to data/baselines/<tag>/<league>, run the refresh pipeline on it (calibrate ->
             engine -> fv_calc -> validation), then time one more fv_calc on the evaluated copy (<tag>/timing.json)
    board    the draft board of each copy's draft pool in draft_value order (<tag>/<league>_board.json)

    python3 scripts/research/pitcher_step4_prepare.py prepare --tag golden-pe5n [--from baseline-s112]
    python3 scripts/research/pitcher_step4_prepare.py board --tag golden-pe5n
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402  (puts this tree's src first on sys.path)

LEAGUES = ("vmlb", "ppl", "emlb")


def _tag_dir(tag: str) -> Path:
    out = (eb.BASE / tag).resolve()
    if eb.BASE.resolve() not in out.parents:
        sys.exit(f"refusing: {tag!r} is not under {eb.BASE}")
    return out


def cmd_prepare(args: argparse.Namespace) -> int:
    from statsplusplus.data import fv_calc
    out = _tag_dir(args.tag)
    out.mkdir(parents=True, exist_ok=True)
    timing: dict[str, float] = {}
    for lg in args.leagues:
        src = eb.BASE / args.src / "frozen" / lg
        dst = out / lg
        if dst.exists():
            import shutil
            shutil.rmtree(dst)
        eb._freeze(src, dst)
        print(f"[{lg}] pipeline on {dst} ...", flush=True)
        eb._run_pipeline(dst, out / f"{lg}_pipeline.log")
        with eb._pinned_league(dst), contextlib.redirect_stdout(io.StringIO()):
            t0 = time.time()
            fv_calc.run(dst)
            timing[lg] = round(time.time() - t0, 2)
        print(f"[{lg}] fv_calc {timing[lg]}s", flush=True)
        from statsplusplus.evaluation import service
        if hasattr(service, "pitcher_rows_fingerprint"):   # this code caches the mapped rows: time a run without them
            from unittest import mock
            with mock.patch.object(service, "pitcher_rows_fingerprint", lambda _ctx: "timing-without-cache"), \
                    eb._pinned_league(dst), contextlib.redirect_stdout(io.StringIO()):
                t0 = time.time()
                fv_calc.run(dst)          # the run's results are identical; only the rows are rebuilt (no file write)
                timing[f"{lg}_no_cache"] = round(time.time() - t0, 2)
            print(f"[{lg}] fv_calc without the row cache {timing[f'{lg}_no_cache']}s", flush=True)
    (out / "timing.json").write_text(json.dumps(timing, indent=1))
    return 0


def cmd_board(args: argparse.Namespace) -> int:
    from statsplusplus.draft.board import draft_value, load_board
    out = _tag_dir(args.tag)
    for lg in args.leagues:
        rows, _adp, _needs, _n, conn = load_board(out / lg)
        ranked = sorted(rows, key=lambda r: (-draft_value(r), r["player_id"]))
        (out / f"{lg}_board.json").write_text(json.dumps(
            [{"pid": r["player_id"], "value": round(draft_value(r), 3), "bucket": r["bucket"], "fv": r["fv"]} for r in ranked]))
        conn.close()
        print(f"[{lg}] board of {len(ranked)}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["prepare", "board"])
    p.add_argument("--tag", required=True)
    p.add_argument("--from", dest="src", default="baseline-s112")
    p.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    args = p.parse_args()
    return {"prepare": cmd_prepare, "board": cmd_board}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
