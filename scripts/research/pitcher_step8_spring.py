#!/usr/bin/env python3
"""Pitcher evaluation step 8 gate: spring (Opening Day builder) diff before / after the pitcher role re-price.

``run`` drives ``offseason_queries.get_spring_projection`` (the auto 26, no saved plan) for every MLB team of each league,
from a separate ``--code-root`` checkout (an old commit via ``git archive``, or a copy of this tree), on ``_s8_<league>``
copies of a frozen evaluated baseline under that root's ``data/``. Never touches ``data/<league>/``. It records, per team,
the rotation and bullpen rows (WAR per full slot, contribution, innings, bucket), the auto 26 and the pool's role WAR.

``compare`` reports, per league: rotation and bullpen contribution WAR per team (old / new / change), the auto-26
changes, and the named swaps of a starter into the pen (an SP-bucket arm that enters or leaves the auto bullpen).

Usage:
    python3 scripts/research/pitcher_step8_spring.py run --code-root R --data golden-pe11n --out old.json
    python3 scripts/research/pitcher_step8_spring.py compare old.json new.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent.parent
BASELINES = REPO / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")


def _baseline(tag: str) -> Path:
    p = (BASELINES / tag).resolve()
    if BASELINES.resolve() not in p.parents or not p.is_dir():
        sys.exit(f"refusing: {tag!r} is not a directory under {BASELINES}")
    return p


def cmd_run(a: argparse.Namespace) -> None:
    if len(a.leagues) > 1:
        # One process per league: the spring calibration caches are keyed by id(conn), which a later league's
        # connection can reuse, so one process across leagues would read another league's staff innings and league mean.
        import subprocess
        merged: dict[str, Any] = {}
        for lg in a.leagues:
            part = Path(f"{a.out}.{lg}")
            subprocess.run([sys.executable, __file__, "run", "--code-root", a.code_root, "--data", a.data,
                            "--out", str(part), "--leagues", lg], check=True)
            merged.update(json.loads(part.read_text()))
            part.unlink()
        Path(a.out).write_text(json.dumps(merged, indent=1, sort_keys=True))
        return
    src = _baseline(a.data)
    root = Path(a.code_root).resolve()
    droot = root / "data"
    droot.mkdir(exist_ok=True)
    real = [d.name for d in droot.iterdir() if d.is_dir() and not d.name.startswith(("_g_", "_s8_"))
            and d.name != "baselines" and (d / "league.db").exists()]
    if real:
        sys.exit(f"refusing: {root} holds real league data {real}")
    for lg in a.leagues:
        dst = droot / f"_s8_{lg}"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src / lg, dst)
    cfg = droot / "app_config.json"
    if not cfg.exists():
        cfg.write_text(json.dumps({"active_league": f"_s8_{a.leagues[0]}", "flask_secret_key": "x" * 32}))
    os.chdir(root)
    sys.path[:0] = [str(root / "src"), str(root / "web"), str(root / "scripts")]
    os.environ["STATSPP_LEAGUE"] = f"_s8_{a.leagues[0]}"
    from app import app as flask_app  # type: ignore  # noqa: E402
    flask_app.config["TESTING"] = True
    out: dict[str, Any] = {}
    for lg in a.leagues:
        os.environ["STATSPP_LEAGUE"] = f"_s8_{lg}"
        c = sqlite3.connect(droot / f"_s8_{lg}" / "league.db")
        teams = [r[0] for r in c.execute(
            "SELECT DISTINCT team_id FROM players WHERE level='1' AND team_id IN "
            "(SELECT team_id FROM teams WHERE parent_team_id=0) ORDER BY team_id")]
        names = {r[0]: r[1] for r in c.execute("SELECT team_id, name FROM teams")}
        c.close()
        out[lg] = {}
        with flask_app.test_request_context():
            import offseason_queries as osq  # type: ignore
            for t in teams:
                try:
                    res = osq.get_spring_projection(t)
                except Exception as e:  # noqa: BLE001
                    out[lg][str(t)] = {"error": repr(e)[:200]}
                    continue
                cons, conf = res["constructed"], res["config"]
                pool = {p["player_id"]: p for p in res["pool"]}

                def rows(key: str) -> list[dict[str, Any]]:
                    return [{"pid": r["pid"], "name": r["name"], "bucket": pool.get(r["pid"], {}).get("bucket"),
                             "war": r["war"], "contrib": r["contrib_war"], "ip": r["proj_ip"]} for r in cons.get(key, [])]
                out[lg][str(t)] = {
                    "abbr": names.get(t, str(t)),
                    "rotation": rows("rotation"), "bullpen": rows("bullpen"),
                    "auto26": sorted(set(conf.get("lineup", {}).values()) | set(conf.get("bench", []))
                                     | set(conf.get("rotation", [])) | set(conf.get("bullpen", []))),
                    "names": {str(k): v["name"] for k, v in pool.items()},
                    "role_war": {str(k): [v.get("bucket"), v.get("war_proj"), v.get("sp_war"), v.get("rp_war")]
                                 for k, v in pool.items() if v.get("is_pitcher")},
                    "wins": res["projection"].get("wins"),
                }
        print(f"[{lg}] {len(teams)} teams")
    Path(a.out).write_text(json.dumps(out, indent=1, sort_keys=True))


def _sum(rows: list[dict[str, Any]], k: str = "contrib") -> float:
    return sum(float(r[k] or 0.0) for r in rows)


def cmd_compare(a: argparse.Namespace) -> None:
    old, new = json.loads(Path(a.old).read_text()), json.loads(Path(a.new).read_text())
    for lg in [x for x in LEAGUES if x in old and x in new]:
        print(f"\n## {lg}\n")
        print("| Team | Rotation WAR old → new | Bullpen WAR old → new | Wins old → new | Auto-26 out | Auto-26 in |")
        print("|---|---|---|---|---|---|")
        tot = [0.0, 0.0, 0.0, 0.0]
        swaps: list[str] = []
        menu: list[str] = []
        moved = 0
        for t in sorted(set(old[lg]) & set(new[lg]), key=int):
            o, n = old[lg][t], new[lg][t]
            if "error" in o or "error" in n:
                print(f"| {t} | error: {o.get('error') or n.get('error')} | | | | |")
                continue
            ro, rn, bo, bn = _sum(o["rotation"]), _sum(n["rotation"]), _sum(o["bullpen"]), _sum(n["bullpen"])
            tot = [tot[0] + ro, tot[1] + rn, tot[2] + bo, tot[3] + bn]
            gone = [o["names"].get(str(p), str(p)) for p in o["auto26"] if p not in n["auto26"]]
            came = [n["names"].get(str(p), str(p)) for p in n["auto26"] if p not in o["auto26"]]
            moved += len(came)
            print(f"| {n['abbr']} | {ro:.1f} → {rn:.1f} | {bo:.1f} → {bn:.1f} | {o['wins']:.1f} → {n['wins']:.1f} | "
                  f"{', '.join(gone) or '—'} | {', '.join(came) or '—'} |")
            pen_o = {r["pid"] for r in o["bullpen"]}
            pen_n = {r["pid"] for r in n["bullpen"]}
            for pid in sorted(pen_o ^ pen_n):
                rw_o, rw_n = o["role_war"].get(str(pid)), n["role_war"].get(str(pid))
                b = (rw_n or rw_o or [None])[0]
                if b != "SP":
                    continue
                way = "into the pen" if pid in pen_n else "out of the pen"
                swaps.append(f"| {n['abbr']} | {n['names'].get(str(pid)) or o['names'].get(str(pid))} | {way} | "
                             f"{rw_o[1] if rw_o else '—'} → {rw_n[1] if rw_n else '—'} | "
                             f"{rw_o[3] if rw_o else '—'} → {rw_n[3] if rw_n else '—'} |")
            # The swap menu: starters outside the auto rotation, valued as relievers, against the auto pen's last arm.
            rot_n = {r["pid"] for r in n["rotation"]}
            last_o = min((float(o["role_war"][str(r["pid"])][3] or 0.0) for r in o["bullpen"]), default=0.0)
            last_n = min((float(n["role_war"][str(r["pid"])][3] or 0.0) for r in n["bullpen"]), default=0.0)
            for pid, rw in n["role_war"].items():
                if rw[0] != "SP" or int(pid) in rot_n or int(pid) in pen_n:
                    continue
                ro_ = o["role_war"].get(pid)
                old_rp = float(ro_[3] or 0.0) if ro_ else None
                new_rp = float(rw[3] or 0.0)
                if new_rp > last_n or (old_rp is not None and old_rp > last_o):
                    menu.append(f"| {n['abbr']} | {n['names'].get(pid)} | {ro_[1] if ro_ else '—'} | "
                                f"{old_rp if old_rp is not None else '—'} → {new_rp} | {last_o:.1f} → {last_n:.1f} | "
                                f"{'yes' if old_rp is not None and old_rp > last_o else 'no'} → "
                                f"{'yes' if new_rp > last_n else 'no'} |")
        nt = max(1, len(set(old[lg]) & set(new[lg])))
        print(f"| **mean** | {tot[0] / nt:.2f} → {tot[1] / nt:.2f} | {tot[2] / nt:.2f} → {tot[3] / nt:.2f} | | "
              f"{moved} players changed in total | |")
        print("\nStarters entering or leaving the auto bullpen:\n")
        print("| Team | Pitcher | Move | war_proj old → new | rp_war old → new |")
        print("|---|---|---|---|---|")
        print("\n".join(swaps) if swaps else "| — | none | | | |")
        print("\nStarters outside the auto rotation whose reliever value beats the auto pen's last arm (a swap the menu"
              " offers as an upgrade), old or new:\n")
        print("| Team | Pitcher | war_proj (SP) | rp_war old → new | pen's last arm rp_war old → new | upgrade old → new |")
        print("|---|---|---|---|---|---|")
        print("\n".join(menu) if menu else "| — | none | | | | |")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--code-root", required=True)
    r.add_argument("--data", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    c = sub.add_parser("compare")
    c.add_argument("old")
    c.add_argument("new")
    args = p.parse_args()
    {"run": cmd_run, "compare": cmd_compare}[args.cmd](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
