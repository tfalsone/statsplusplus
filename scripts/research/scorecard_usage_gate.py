#!/usr/bin/env python3
"""Usage-factor gate on the checkpoint scorecard (finalization Phase 4, playing time). Research only, read-only.

Scores the value path's year-one WAR (``player_value_path.war``, what the usage factor moves) of two runs of the new engine on
the as-of frozen leagues, ``--before`` and ``--after`` (directories under ``data/baselines/scorecard``), against the scored
season's actual WAR, in two populations:

* section 1 (existing): established players, hitters >= 130 PA / pitchers >= 30 IP in the scored season (eMLB: partial season,
  >= 80 PA / 15 IP, actual WAR rescaled to 600 PA / 180 IP SP / 65 IP RP), exactly ``scorecard_score.established_rows``;
* section 1b (new): every player at MLB level at the as-of date with a projection, zero seasons and low-usage seasons
  included (a player with no line scores 0 WAR). eMLB's partial season is rescaled by the share of the season played
  (its most-played player's games over the prior full season's).

Gate: bias (mean actual - projected) moves toward 0 and R² is not worse than -.01, per league and role, in both sections.

    python3 scripts/research/scorecard_usage_gate.py --before new7 --after new8 --out data/baselines/scorecard/gate_usage.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402


def _load(tag: str, lg: str) -> tuple[dict[int, dict[str, Any]], dict[int, float]]:
    ss.NEW = tag
    c = ss.eng_db("new", lg)
    ev = {int(r["player_id"]): r for r in ss.store.evaluation_records(c)}
    proj = ss.projections("new", lg, ss.CFG[lg]["k"], ss.CFG[lg]["out_year"])
    c.close()
    return ev, proj


def _season_fraction(L: Any) -> float:
    """Share of a full season played in the scored season (most-played player's games over the prior full season's)."""
    def top(y: int) -> float:
        return float(L.out.execute("SELECT COALESCE(MAX(g), 0) FROM mlb_batting_stats WHERE split_id=1 AND year=?", (y,)).fetchone()[0])
    yr = L.cfg["out_year"]
    full = max(top(yr - 1), 1.0)
    return min(1.0, top(yr) / full) if full else 1.0


def _all_rows(L: Any, ev: dict[int, dict[str, Any]], proj: dict[int, float], frac: float) -> list[dict[str, Any]]:
    out = []
    scaled = L.cfg["scaled"]
    for pid, e in ev.items():
        if e["level"] != "MLB" or pid not in proj:
            continue
        role = L.role(pid) if pid in L.ev["new"] else ("H" if e["bucket"] not in ("SP", "RP") else e["bucket"])
        key = "bat" if role == "H" else "pit"
        ln = L.o_lines[key].get(pid, {}).get(L.cfg["out_year"])
        actual = float(ln["war"]) if ln else 0.0
        if scaled and frac > 0:
            actual /= frac
        out.append({"pid": pid, "role": role, "actual": actual, "p": proj[pid]})
    return out


def _stats(rows: list[dict[str, Any]], key: str) -> tuple[float, float]:
    y = [r["actual"] for r in rows]
    return ss.r2([r[key] for r in rows], y), ss.mean([r["actual"] - r[key] for r in rows]) or 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", default="new7")
    ap.add_argument("--after", default="new8")
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "emlb", "ppl"])
    a = ap.parse_args()
    w = [f"# Usage-factor gate: {a.before} -> {a.after}\n"]
    sec1: list[str] = []
    sec1b: list[str] = []
    head = ["| league | role | n | R² before | R² after | change | bias before | bias after | bias toward 0? | R² within .01? |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for lg in a.leagues:
        ss.NEW = a.before
        L = ss.League(lg)
        ev_b, pr_b = L.ev["new"], L.proj["new"]
        ev_a, pr_a = _load(a.after, lg)
        # section 1 (existing population), the same players for both runs
        L.ev["new"], L.proj["new"] = ev_b, pr_b
        rows_b = {r["pid"]: r for r in ss.established_rows(L)}
        L.ev["new"], L.proj["new"] = ev_a, pr_a
        rows_a = {r["pid"]: r for r in ss.established_rows(L)}
        for role in ("H", "SP", "RP"):
            ids = [p for p in rows_b if p in rows_a and rows_b[p]["role"] == role]
            if len(ids) < 15:
                continue
            rb = [{"actual": rows_b[p]["actual"], "p": rows_b[p]["new"]} for p in ids]
            ra = [{"actual": rows_a[p]["actual"], "p": rows_a[p]["new"]} for p in ids]
            (r2b, bb), (r2a, ba) = _stats(rb, "p"), _stats(ra, "p")
            sec1.append(f"| {lg} | {role} | {len(ids)} | {r2b:.3f} | {r2a:.3f} | {r2a - r2b:+.3f} | {bb:+.2f} | {ba:+.2f} | "
                        f"{'yes' if abs(ba) <= abs(bb) + 1e-9 else 'NO'} | {'yes' if r2a >= r2b - 0.01 else 'NO'} |")
        # section 1b: every MLB-level player with a projection, zero seasons included
        frac = _season_fraction(L)
        ab = {r["pid"]: r for r in _all_rows(L, ev_b, pr_b, frac)}
        aa = {r["pid"]: r for r in _all_rows(L, ev_a, pr_a, frac)}
        for role in ("H", "SP", "RP"):
            ids = [p for p in ab if p in aa and ab[p]["role"] == role]
            if len(ids) < 15:
                continue
            rb = [ab[p] for p in ids]
            ra = [aa[p] for p in ids]
            (r2b, bb), (r2a, ba) = _stats(rb, "p"), _stats(ra, "p")
            zero = sum(1 for r in rb if r["actual"] == 0.0)
            sec1b.append(f"| {lg} | {role} | {len(ids)} ({zero} zero) | {r2b:.3f} | {r2a:.3f} | {r2a - r2b:+.3f} | {bb:+.2f} | {ba:+.2f} | "
                         f"{'yes' if abs(ba) <= abs(bb) + 1e-9 else 'NO'} | {'yes' if r2a >= r2b - 0.01 else 'NO'} |")
    w += ["## 1. Established players (existing population)\n", *head, *sec1,
          "\n## 1b. Every MLB-level player with a projection, zero and low-usage seasons included\n", *head, *sec1b]
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
