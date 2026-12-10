#!/usr/bin/env python3
"""Phase 4 gate, spot checks (report only; finalization STATUS 4a Step 3).

Reads evaluated golden copies through ``evaluation_store`` (``mode=ro``): ``--final`` (the gate commit's build), ``--before``
(the build before the development package) and ``--pre1`` (the build before item 1). Writes ``--out`` with, per row: FV,
fv_continuous, Upper tail (the stored ``fv_if_works`` ladder grade, P90 floored at fv_continuous), the risk label (computed here
from the approved bands of Upper tail - fv_continuous: Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme >= 14), Bust %,
Star %, peak_war and surplus ($M), final code, with fv_continuous and surplus of ``--before`` beside them.

Sections: TB (vMLB team 57) top 10 hitter and pitcher prospects (prospect ranking key); the named list; the raw-archetype table
(age <= 18, current <= 35, potential >= 65; count per league and the top 15 by FV); the 10 established hitters (stat confidence
>= .5, MLB) with the largest |peak_war| move from item 1 (``--pre1`` -> ``--before``).

    python3 scripts/research/gate4_spot.py --final golden-final --before golden-ww-head --pre1 golden-ww-pre --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
NAMES = ("Bryce Curry", "Chad Nance", "Noel Rosner", "Joe Read", "Rusty Davis", "Kevin Mead", "Victor Vallejos", "Jim Musser",
         "Bobby Teeple", "Mark Hall", "Tristan Cohen", "Konnor Griffin")
BANDS = ((3.0, "Low"), (6.0, "Medium"), (10.0, "High"), (14.0, "Very High"))
HEAD = ("| name | age | level | pos | cur / pot | FV | fv_continuous (before) | Upper tail | risk | Bust % | Star % | peak_war (before) | "
        "surplus $M (before) |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")


def label(ut: Optional[float], fvc: Optional[float]) -> str:
    if ut is None or fvc is None:
        return "-"
    g = float(ut) - float(fvc)
    return next((lab for top, lab in BANDS if g < top), "Extreme")


def load(tag: str, lg: str) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    c = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    recs = {int(r["player_id"]): r for r in store.evaluation_records(c)}
    org = {int(a): int(b) for a, b in c.execute(f"SELECT p.player_id, {ORG_ID_SQL} FROM players p") if b is not None}
    c.close()
    return recs, org


def f(v: Any, fmt: str = "{:.1f}") -> str:
    return "-" if v is None else fmt.format(v)


def line(r: dict[str, Any], b: Optional[dict[str, Any]]) -> str:
    ut = r["fv_if_works"]
    utg = "-" if ut is None else str(int(round(float(ut) / 5)) * 5)
    sb = "-" if b is None or b["surplus"] is None else f"{b['surplus'] / 1e6:.1f}"
    return (f"| {r['name']} | {r['age']} | {r['level']} | {r['bucket']} | {r['composite']} / {r['ceiling']} | {r['fv_str'] or r['fv'] or '-'} | "
            f"{f(r['fv_continuous'])} ({f(b['fv_continuous'] if b else None)}) | {utg} ({f(ut)}) | {label(ut, r['fv_continuous'])} | "
            f"{f(r['bust_pct'])} | {f(r['star_pct'])} | {f(r['peak_war'], '{:.2f}')} ({f(b['peak_war'] if b else None, '{:.2f}')}) | "
            f"{f(None if r['surplus'] is None else r['surplus'] / 1e6)} ({sb}) |")


def prospect(r: dict[str, Any]) -> bool:
    return r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default="golden-final")
    ap.add_argument("--before", default="golden-ww-head")
    ap.add_argument("--pre1", default="golden-ww-pre")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Phase 4 gate, spot checks: final ({a.final}); (before) = {a.before}", "",
           "Definitions in the header of `gate4_spot.py`. Upper tail: the 5-rounded grade, raw value in brackets.", ""]
    for lg, label_ in LEAGUES:
        fr, org = load(a.final, lg)
        br, _ = load(a.before, lg)
        pr, _ = load(a.pre1, lg)
        out += [f"# {label_}", ""]
        if lg == "vmlb":
            for pit, tname in ((False, "hitter"), (True, "pitcher")):
                ps = sorted((p for p, r in fr.items() if prospect(r) and (r["bucket"] in ("SP", "RP")) == pit and org.get(p) == 57),
                            key=lambda p: store.prospect_rank_key(fr[p]["fv_continuous"], fr[p]["peak_war"]))[:10]
                out += [f"## TB top 10 {tname} prospects", "", HEAD] + [line(fr[p], br.get(p)) for p in ps] + [""]
        named = sorted((p for p, r in fr.items() if r["name"] in NAMES and r["fv"] is not None), key=lambda p: fr[p]["name"])
        out += [f"## {label_}: named players", "", HEAD] + [line(fr[p], br.get(p)) for p in named] + [""]
        raw = [p for p, r in fr.items() if prospect(r) and (r["age"] or 99) <= 18 and (r["composite"] or 99) <= 35 and (r["ceiling"] or 0) >= 65]
        raw.sort(key=lambda p: (-int(fr[p]["fv"]), -float(fr[p]["fv_continuous"])))
        n_h = sum(1 for p in raw if fr[p]["bucket"] not in ("SP", "RP"))
        out += [f"## {label_}: raw archetype (age <= 18, current <= 35, potential >= 65): {len(raw)} ({n_h} hitters, {len(raw) - n_h} pitchers); top 15 by FV",
                "", HEAD] + [line(fr[p], br.get(p)) for p in raw[:15]] + [""]
        est = [p for p, r in fr.items() if r["bucket"] not in ("SP", "RP") and (r["stat_confidence"] or 0) >= 0.5 and r["level"] in ("MLB", "1", 1)
               and p in pr and p in br and pr[p]["peak_war"] is not None and br[p]["peak_war"] is not None]
        est.sort(key=lambda p: -abs(float(br[p]["peak_war"]) - float(pr[p]["peak_war"])))
        out += [f"## {label_}: 10 established hitters with the largest item-1 move (peak_war {a.pre1} -> {a.before})", "",
                "| name | age | pos | peak_war pre -> item 1 -> final | surplus $M pre -> item 1 -> final | FV final |", "|---|---|---|---|---|---|"]
        for p in est[:10]:
            x, y, z = pr[p], br[p], fr[p]
            out.append(f"| {z['name']} | {z['age']} | {z['bucket']} | {x['peak_war']:.2f} -> {y['peak_war']:.2f} -> {z['peak_war']:.2f} | "
                       + " -> ".join(f(None if q['surplus'] is None else q['surplus'] / 1e6) for q in (x, y, z)) + f" | {z['fv_str'] or '-'} |")
        out.append("")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
