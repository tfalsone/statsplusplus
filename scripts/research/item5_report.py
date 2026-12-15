#!/usr/bin/env python3
"""MLB-history view fix (Phase 4 item 5): before / after on evaluated copies of the frozen leagues (report only; read-only).

``--before`` and ``--after`` are directories under ``data/baselines`` holding evaluated copies (before = the views that drop an
affiliate-assigned veteran's MLB rows, after = the fixed views). Per league:

* how many players the old scope hid (current league = an affiliate, top-level stat rows present), hitters and pitchers, and how
  many of them have 600+ MLB PA;
* the prospect pool (the ``prospect_fv`` rule: stat confidence < .5, FV graded, age <= 25): size, players who left it, FV >= 50 / 55 / 60
  counts, hitters and pitchers, the top 25 by the shared ranking key before and after;
* the affected veterans (hidden before): stat confidence, years of control and surplus, before -> after (means and the five largest
  movers).

    python3 scripts/research/item5_report.py --before golden-u2 --after golden-i5 --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")


def load(tag: str, lg: str) -> tuple[sqlite3.Connection, dict[int, dict[str, Any]]]:
    c = sqlite3.connect(f"file:{eb.BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    return c, {int(r["player_id"]): r for r in store.evaluation_records(c)}


def hidden(conn: sqlite3.Connection) -> dict[str, dict[int, float]]:
    """Players assigned to an affiliate with top-level (MLB) stat rows: {kind: {pid: MLB PA or IP}} (the after DB has the table)."""
    out: dict[str, dict[int, float]] = {"bat": {}, "pit": {}}
    aff = "(SELECT league_id FROM affiliate_leagues)"
    for pid, pa in conn.execute(
            f"SELECT b.player_id, SUM(b.pa) FROM batting_stats b JOIN players p ON p.player_id = b.player_id "
            f"WHERE b.league_id IS NULL AND p.player_league_id IN {aff} GROUP BY b.player_id"):
        out["bat"][int(pid)] = float(pa or 0)
    for pid, outs in conn.execute(
            f"SELECT b.player_id, SUM(b.outs) / 3.0 FROM pitching_stats b JOIN players p ON p.player_id = b.player_id "
            f"WHERE b.league_id IS NULL AND p.player_league_id IN {aff} GROUP BY b.player_id"):
        out["pit"][int(pid)] = float(outs or 0)
    return out


def pool(ev: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = [r for r in ev.values() if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25]
    return sorted(rows, key=lambda r: store.prospect_rank_key(r["fv_continuous"], r["peak_war"]))


def tiers(rows: list[dict[str, Any]]) -> str:
    return " / ".join(str(sum(1 for r in rows if (r["fv"] or 0) >= t)) for t in (50, 55, 60))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    w = [f"# Item 5: MLB history for players assigned to an affiliate ({a.before} -> {a.after})\n"]
    for lg in LEAGUES:
        cb, b = load(a.before, lg)
        ca, f = load(a.after, lg)
        h = hidden(ca)
        hit_ids = {p for p in h["bat"] if p in f and f[p]["bucket"] not in ("SP", "RP")}
        pit_ids = {p for p in h["pit"] if p in f and f[p]["bucket"] in ("SP", "RP")}
        big = {p for p in hit_ids if h["bat"][p] >= 600}
        w.append(f"\n## {lg}\n")
        w.append(f"Players the old scope hid (assigned to an affiliate, MLB stat rows): {len(hit_ids)} hitters ({len(big)} with 600+ MLB PA), "
                 f"{len(pit_ids)} pitchers ({sum(1 for p in pit_ids if h['pit'][p] >= 200)} with 200+ MLB IP).\n")
        pb, pf = pool(b), pool(f)
        ib, i_f = {r["player_id"] for r in pb}, {r["player_id"] for r in pf}
        w.append("| prospect pool | before | after |\n|---|---|---|")
        w.append(f"| players | {len(pb)} | {len(pf)} |")
        w.append(f"| left the pool / entered | | {len(ib - i_f)} / {len(i_f - ib)} |")
        for kind, sel in (("hitters", lambda r: r["bucket"] not in ("SP", "RP")), ("pitchers", lambda r: r["bucket"] in ("SP", "RP"))):
            w.append(f"| FV >= 50 / 55 / 60, {kind} | {tiers([r for r in pb if sel(r)])} | {tiers([r for r in pf if sel(r)])} |")
        w.append(f"\nVeterans hidden before and now in the pool or not: of {len(hit_ids)} hitters, {len(hit_ids & ib)} were in the pool before and {len(hit_ids & i_f)} are now.\n")
        w.append("Top 25 prospects, before -> after (name, bucket, level, age, FV, stat confidence):\n")
        w.append("| # | before | after |\n|---|---|---|")
        fmt = lambda r: (f"{r['name']} {r['bucket']} {r['level']} {r['age']} FV {r['fv_continuous']:.1f} sc {r['stat_confidence']:.2f}"  # noqa: E731
                         + (" (was hidden)" if r["player_id"] in hit_ids | pit_ids else ""))
        for i in range(25):
            w.append(f"| {i + 1} | {fmt(pb[i]) if i < len(pb) else ''} | {fmt(pf[i]) if i < len(pf) else ''} |")
        aff = sorted(hit_ids | pit_ids)
        both = [p for p in aff if p in b and p in f]
        w.append(f"\nAffected veterans ({len(both)} with an evaluation both times), before -> after:\n")
        w.append("| group | n | stat confidence | years of control | surplus $M (mean) | surplus $M (median) | graded as a prospect (FV not null) |")
        w.append("|---|---|---|---|---|---|---|")
        for label, ids in (("hitters", [p for p in both if p in hit_ids]), ("hitters 600+ PA", [p for p in both if p in big]),
                           ("pitchers", [p for p in both if p in pit_ids])):
            if not ids:
                continue
            m = lambda src, k: st.mean([float(src[p][k] or 0) for p in ids])  # noqa: E731
            md = lambda src, k: st.median([float(src[p][k] or 0) for p in ids])  # noqa: E731
            w.append(f"| {label} | {len(ids)} | {m(b, 'stat_confidence'):.2f} -> {m(f, 'stat_confidence'):.2f} | "
                     f"{m(b, 'years_control'):.1f} -> {m(f, 'years_control'):.1f} | {m(b, 'surplus') / 1e6:.1f} -> {m(f, 'surplus') / 1e6:.1f} | "
                     f"{md(b, 'surplus') / 1e6:.1f} -> {md(f, 'surplus') / 1e6:.1f} | "
                     f"{sum(1 for p in ids if b[p]['fv'] is not None)} -> {sum(1 for p in ids if f[p]['fv'] is not None)} |")
        mv = sorted(both, key=lambda p: -abs((f[p]["surplus"] or 0) - (b[p]["surplus"] or 0)))[:6]
        w.append("\nLargest surplus movers:\n")
        w.append("| player | bucket | level | age | FV | stat confidence | years of control | surplus $M |\n|---|---|---|---|---|---|---|---|")
        for p in mv:
            w.append(f"| {b[p]['name']} | {b[p]['bucket']} | {b[p]['level']} | {b[p]['age']} | {b[p]['fv']} -> {f[p]['fv']} | "
                     f"{b[p]['stat_confidence']:.2f} -> {f[p]['stat_confidence']:.2f} | {b[p]['years_control']} -> {f[p]['years_control']} | "
                     f"{b[p]['surplus'] / 1e6:.1f} -> {f[p]['surplus'] / 1e6:.1f} |")
        cb.close()
        ca.close()
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
