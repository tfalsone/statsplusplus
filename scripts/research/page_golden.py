#!/usr/bin/env python3
"""Page golden: hash every page / API response of the Flask app before and after a change.

Drives the real app (Flask test client) on COPIES of frozen baseline leagues and records a hash per response, so a
refactor that must not change any page can be proven byte-identical. Never touches ``data/<league>/``:

* league data come only from ``data/baselines/<tag>/`` (a frozen copy; anything else is refused);
* the app runs from a separate ``--code-root`` checkout (an old commit via ``git archive``, or a copy of this tree) and
  sees only ``_g_<league>`` copies under that root's ``data/``; a root that holds a real league directory is refused.

Usage:
    # 1. one evaluated copy of the frozen leagues (frozen data + this tree's fv_calc output)
    python3 scripts/research/page_golden.py prepare --from baseline-s112 --out golden-data
    # 2. run the pages from an old and a new code root, same data
    git archive <old-commit> | tar -x -C /tmp/root_old
    python3 scripts/research/page_golden.py run --code-root /tmp/root_old --data golden-data --out /tmp/old.json
    python3 scripts/research/page_golden.py run --code-root /tmp/root_new --data golden-data --out /tmp/new.json
    # 3. compare
    python3 scripts/research/page_golden.py compare /tmp/old.json /tmp/new.json

Endpoints that call the live StatsPlus API (``/api/draft-picks``) are excluded. Response bodies have the code-root path
replaced by ``<ROOT>`` before hashing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
BASELINES = REPO / "data" / "baselines"
LEAGUES = ("emlb", "vmlb", "ppl")
LIVE_API_ROUTES = ("/api/draft-picks",)


def _inside_baselines(path: Path) -> bool:
    p = path.resolve()
    return BASELINES.resolve() in p.parents or p == BASELINES.resolve()


def _require_baseline_dir(tag: str) -> Path:
    path = (BASELINES / tag).resolve()
    if not _inside_baselines(path) or path == BASELINES.resolve() or not path.is_dir():
        sys.exit(f"refusing: {tag!r} is not a directory under {BASELINES} (a frozen baseline copy)")
    return path


# ---------------------------------------------------------------------------
# prepare
# ---------------------------------------------------------------------------

def cmd_prepare(args: argparse.Namespace) -> None:
    src_tag = _require_baseline_dir(args.src)
    out = (BASELINES / args.out).resolve()
    if not _inside_baselines(out) or out == BASELINES.resolve():
        sys.exit(f"refusing: --out must be a new directory under {BASELINES}")
    sys.path.insert(0, str(REPO / "src"))
    from statsplusplus.data import fv_calc
    for lg in LEAGUES:
        frozen = src_tag / "frozen" / lg
        if not (frozen / "league.db").exists():
            sys.exit(f"no frozen league at {frozen}")
        dst = out / lg
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(frozen, dst)
        fv_calc.run(dst)
        print(f"[{lg}] evaluated copy at {dst}")


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

def _sample(data_dir: Path) -> tuple[list[int], list[int]]:
    c = sqlite3.connect(data_dir / "league.db")
    c.row_factory = sqlite3.Row

    def q(sql: str, n: int) -> list[int]:
        return [r[0] for r in c.execute(sql + f" LIMIT {n}")]

    ids: list[int] = []
    ids += q("SELECT player_id FROM evaluated_player WHERE level='MLB' ORDER BY surplus DESC, player_id", 14)
    ids += q("SELECT player_id FROM evaluated_player WHERE fv IS NOT NULL AND level!='MLB' AND bust_pct IS NOT NULL ORDER BY fv DESC, player_id", 12)
    ids += q("SELECT player_id FROM evaluated_player WHERE fv IS NOT NULL AND bucket IN ('SP','RP') AND level!='MLB' ORDER BY fv DESC, player_id", 8)
    ids += q("SELECT player_id FROM evaluated_player WHERE fv IS NULL AND level!='MLB' AND ctrl_type!='fa' ORDER BY player_id", 8)
    ids += q("SELECT player_id FROM evaluated_player WHERE ctrl_type='fa' ORDER BY player_id", 6)
    ids += q("SELECT p.player_id FROM players p JOIN ratings r USING(player_id) WHERE p.player_id NOT IN "
             "(SELECT player_id FROM evaluated_player) ORDER BY p.player_id", 5)
    ids += q("SELECT player_id FROM evaluated_player WHERE level='MLB' AND bucket IN ('SP','RP') ORDER BY surplus DESC, player_id", 6)
    teams = q("SELECT team_id FROM teams WHERE level='1' ORDER BY team_id", 4)
    my = json.loads((data_dir / "config" / "state.json").read_text()).get("my_team_id")
    return list(dict.fromkeys(ids)), list(dict.fromkeys(([my] if my else []) + teams))


def cmd_run(args: argparse.Namespace) -> None:
    data_src = _require_baseline_dir(args.data)
    root = Path(args.code_root).resolve()
    droot = root / "data"
    droot.mkdir(exist_ok=True)
    real = [d.name for d in droot.iterdir()
            if d.is_dir() and not d.name.startswith("_g_") and d.name != "baselines" and (d / "league.db").exists()]
    if real:
        sys.exit(f"refusing: {root} holds real league data {real}; use a clean code root (git archive or a copy)")
    out = Path(args.out)
    for lg in LEAGUES:
        dst = droot / f"_g_{lg}"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(data_src / lg, dst)
        state_path = dst / "config" / "state.json"
        state = json.loads(state_path.read_text())
        state["offseason_mode"] = True            # render the offseason page instead of redirecting
        state_path.write_text(json.dumps(state))
    cfg = droot / "app_config.json"
    if not cfg.exists():
        cfg.write_text(json.dumps({"active_league": "_g_emlb", "flask_secret_key": "x" * 32}))
    os.chdir(root)
    sys.path[:0] = [str(root / "src"), str(root / "web"), str(root / "scripts")]
    os.environ["STATSPP_LEAGUE"] = "_g_emlb"
    from app import app as flask_app  # type: ignore  # noqa: E402
    flask_app.config["TESTING"] = True

    results: dict[str, dict] = {}
    bodies = Path(args.bodies_dir) if args.bodies_dir else None
    if bodies:
        bodies.mkdir(parents=True, exist_ok=True)

    def record(key: str, resp) -> None:
        body = resp.get_data().replace(str(root).encode(), b"<ROOT>")
        results[key] = {"status": resp.status_code, "md5": hashlib.md5(body).hexdigest(), "len": len(body)}
        if bodies:
            (bodies / (key.replace("/", "_").replace(" ", "_").replace(":", "_")[:200] + ".bin")).write_bytes(body)

    for lg in LEAGUES:
        os.environ["STATSPP_LEAGUE"] = f"_g_{lg}"
        pids, tids = _sample(droot / f"_g_{lg}")
        routes = ["/dashboard", "/league", "/offseason", "/api/waiver-wire", "/api/player-search?q=a", "/api/spring-plan"]
        for t in tids:
            routes += [f"/team/{t}", f"/team/{t}/minors", f"/api/org-players/{t}"]
        for p in pids:
            routes += [f"/player/{p}", f"/api/prospect/{p}", f"/api/player-card/{p}",
                       f"/api/player-popup/{p}", f"/api/draft-detail/{p}"]
        posts = [("/api/draft-sim", {"pick": 10, "rounds": 3, "seed": 7}), ("/api/draft-upload-list", {"top": 60})]
        for p in pids:
            posts += [("/api/trade-value", {"player_id": p, "retention_pct": 0.0}),
                      ("/api/trade-value", {"player_id": p, "retention_pct": 0.25})]
        with flask_app.test_client() as client:
            for url, payload in posts:
                key = f"{lg}:POST {url} {json.dumps(payload, sort_keys=True)}"
                try:
                    record(key, client.post(url, json=payload))
                except Exception as e:  # noqa: BLE001
                    results[key] = {"status": "EXC", "md5": repr(e)[:200], "len": 0}
            for r in routes:
                if any(r.startswith(x) for x in LIVE_API_ROUTES):
                    continue
                try:
                    record(f"{lg}:{r}", client.get(r))
                except Exception as e:  # noqa: BLE001
                    results[f"{lg}:{r}"] = {"status": "EXC", "md5": repr(e)[:200], "len": 0}
            # The offseason page once more in the Spring phase (Opening Day builder panel).
            state_path = droot / f"_g_{lg}" / "config" / "state.json"
            state = json.loads(state_path.read_text())
            state_path.write_text(json.dumps({**state, "offseason_phase": "spring"}))
            try:
                record(f"{lg}:/offseason [spring phase]", client.get("/offseason"))
            except Exception as e:  # noqa: BLE001
                results[f"{lg}:/offseason [spring phase]"] = {"status": "EXC", "md5": repr(e)[:200], "len": 0}
            state_path.write_text(json.dumps(state))
    out.write_text(json.dumps(results, indent=1, sort_keys=True))
    counts = {s: sum(1 for v in results.values() if v["status"] == s) for s in {v["status"] for v in results.values()}}
    print(f"responses: {len(results)}  status counts: {counts}")


# ---------------------------------------------------------------------------
# compare
# ---------------------------------------------------------------------------

def cmd_compare(args: argparse.Namespace) -> None:
    a, b = json.loads(Path(args.a).read_text()), json.loads(Path(args.b).read_text())
    diff = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    print(f"{len(a)} vs {len(b)} responses; differing: {len(diff)}")
    by_kind: dict[str, int] = {}
    for k in diff:
        kind = k.split(":", 1)[1].split("/")[1] if "/" in k else k
        by_kind[kind] = by_kind.get(kind, 0) + 1
        if len(diff) <= 60:
            print("  ", k, (a.get(k) or {}).get("len"), "->", (b.get(k) or {}).get("len"))
    if by_kind:
        print("differing by route family:", by_kind)
    sys.exit(1 if diff else 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="copy frozen leagues from data/baselines/<from>/frozen and evaluate them")
    p.add_argument("--from", dest="src", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_prepare)
    p = sub.add_parser("run", help="hash every response of the app in --code-root on data/baselines/<data>")
    p.add_argument("--code-root", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--bodies-dir")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("compare", help="diff two result files (exit 1 when they differ)")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(fn=cmd_compare)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
