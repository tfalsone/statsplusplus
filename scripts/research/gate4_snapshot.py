#!/usr/bin/env python3
"""Snapshot data root for the Phase 4 display check (research only; finalization STATUS 4a Step 3).

Copies each league of an evaluated golden copy (``--golden``; sqlite online backup of the DB opened read-only, plus its
``config/``) into ``<root>/data/<league>`` of a clean ``git archive`` root, and writes ``<root>/data/app_config.json`` naming
the active league. The archive's web app resolves its data directory from its own project root, so starting it from that root
touches only these copies; the golden copy is only read.

    python3 scripts/research/gate4_snapshot.py --golden golden-final --root data/baselines/gate4/root
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
BASE = ROOT / "data" / "baselines"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default="golden-final")
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "ppl", "emlb"])
    a = ap.parse_args()
    data = a.root.resolve() / "data"
    if BASE.resolve() not in data.parents:
        raise SystemExit(f"refusing: {data} is not under {BASE}")
    data.mkdir(parents=True, exist_ok=True)
    for lg in a.leagues:
        src, dst = BASE / a.golden / lg, data / lg
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src / "config", dst / "config")
        s = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        d = sqlite3.connect(dst / "league.db")
        s.backup(d)
        d.close()
        s.close()
        print(f"[{lg}] copied")
    (data / "app_config.json").write_text(json.dumps({"active_league": a.leagues[0]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
