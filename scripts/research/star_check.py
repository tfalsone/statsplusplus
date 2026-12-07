#!/usr/bin/env python3
"""Star calibration check (Phase 4 item 7; report only, read-only).

Definition-independent: it compares the stars the league needs with the stars the prospect pool expects.

Rules (fixed before running):

* A player-season is QUALIFIED at 300+ PA (hitters) or 100+ IP (pitchers, WAR the war / ra9war blend), in a complete season (the
  season's most-played player reached 90 % of the league's most-played season).
* A player is a TRUE-TALENT STAR in season t when he is qualified in t, has at least two qualified seasons in t-2..t, and the mean
  WAR of his qualified seasons in that window is >= 4.2 (the same line as the distribution's Star %: P(peak >= 4.2 WAR)).
* STOCK = stars per season; STAY = 1 / (1 - h), h = P(star in t+1 | star in t); INFLOW = first-time stars per season (the first
  two computable seasons are a burn-in whose stars are not counted as new).
* Through the pool: a first-time star whose first MLB season falls inside the history (so the years before it are observed) and
  who was 25 or younger then (the prospect pool's own age line). A star whose first MLB season precedes the history is unknown and
  reported apart.
* Expected stars in the pool: sum of Star % over the prospect pool (stat confidence < .5, FV graded, age <= 25), each placed
  ``lead`` seasons ahead, lead = max(1, median age at first star - age) with the median measured above per player type.
* PASS RULE: over the horizon H = 8 seasons, expected stars in the pool within +-30 % of INFLOW x through-pool share x H.

    python3 scripts/research/star_check.py --tag golden-i5 [--tag golden-i5-t12 ...] --out F
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.usage_factor import _lines  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
STAR_WAR, HORIZON = 4.2, 8
MIN_PA, MIN_IP = 300.0, 100.0


def seasons(conn: sqlite3.Connection, cur_year: int) -> tuple[dict[str, dict[int, dict[int, tuple[float, float]]]], list[int]]:
    """{'H' | 'P': {pid: {year: (WAR, PA or IP)}}} and the complete seasons."""
    bat, _pit = _lines(conn)
    years = sorted(y for y in _complete_years_all(bat, cur_year))
    out: dict[str, dict[int, dict[int, tuple[float, float]]]] = {"H": defaultdict(dict), "P": defaultdict(dict)}
    for pid, y, w, pa in conn.execute("SELECT player_id, year, SUM(war), SUM(pa) FROM mlb_batting_stats WHERE split_id = 1 GROUP BY player_id, year"):
        out["H"][int(pid)][int(y)] = (float(w or 0), float(pa or 0))
    for pid, y, w, outs in conn.execute(
            "SELECT player_id, year, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) FROM mlb_pitching_stats WHERE split_id = 1 GROUP BY player_id, year"):
        out["P"][int(pid)][int(y)] = (float(w or 0), float(outs or 0) / 3.0)
    return out, years


def _complete_years_all(bat: dict, cur_year: int) -> list[int]:
    top: dict[int, float] = defaultdict(float)
    for ys in bat.values():
        for y, (_, g) in ys.items():
            top[y] = max(top[y], g)
    ref = max(top.values()) if top else 0.0
    return [y for y, g in top.items() if g >= 0.9 * ref and y < cur_year + 1]


def star_table(data: dict[int, dict[int, tuple[float, float]]], years: list[int], minq: float) -> dict[int, dict[int, bool]]:
    """{pid: {t: is_star}} for the computable seasons t (qualified in t, >= 2 qualified in t-2..t)."""
    out: dict[int, dict[int, bool]] = defaultdict(dict)
    yset = set(years)
    for pid, ys in data.items():
        for t in years:
            if t not in ys or ys[t][1] < minq:
                continue
            win = [ys[y][0] for y in (t - 2, t - 1, t) if y in yset and y in ys and ys[y][1] >= minq]
            if len(win) >= 2:
                out[pid][t] = st.mean(win) >= STAR_WAR
    return out


def analyze(kind: str, data: dict, years: list[int], minq: float, age_now: dict[int, int], cur_year: int) -> dict[str, Any]:
    tbl = star_table(data, years, minq)
    first = years[0]
    count_years = [t for t in years if t >= first + 3]
    stock = {t: sum(1 for p in tbl if tbl[p].get(t)) for t in count_years}
    stay_pairs = [(tbl[p][t], tbl[p].get(t + 1)) for p in tbl for t in years if tbl[p].get(t) and (t + 1) in years and (t + 1) in tbl[p]]
    h = (sum(1 for _, nxt in stay_pairs if nxt) / len(stay_pairs)) if stay_pairs else float("nan")
    new: dict[int, list[int]] = defaultdict(list)
    ever: dict[int, int] = {}
    for p in tbl:
        for t in years:
            if tbl[p].get(t):
                ever.setdefault(p, t)
    for p, t in ever.items():
        if t in count_years:
            new[t].append(p)
    firsts = [p for t in count_years for p in new[t]]
    through = unknown = external = 0
    ages: list[int] = []
    for p in firsts:
        debut = min((y for y in data[p] if data[p][y][1] > 0), default=None)
        age_at = lambda y: age_now.get(p, 27) - (cur_year - y)  # noqa: E731
        ages.append(age_at(ever[p]))
        if debut is None or debut <= first:
            unknown += 1
        elif age_at(debut) <= 25:
            through += 1
        else:
            external += 1
    nobs = through + external
    return {"years": years, "stock": stock, "h": h, "stay": (1 / (1 - h)) if h == h and h < 1 else float("nan"),
            "inflow": (len(firsts) / len(count_years)) if count_years else float("nan"), "n_first": len(firsts),
            "through": through, "external": external, "unknown": unknown,
            "share": (through / nobs) if nobs else float("nan"), "age_first": st.median(ages) if ages else 26.0,
            "replacement": (st.mean(stock.values()) * (1 - h)) if stock and h == h else float("nan")}


def pool_rows(tag: str, lg: str, kind: str) -> list[dict[str, Any]]:
    c = sqlite3.connect(f"file:{eb.BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    rows = [r for r in store.evaluation_records(c)
            if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
            and ((r["bucket"] in ("SP", "RP")) == (kind == "P"))]
    c.close()
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", action="append", required=True, help="evaluated copy; the first also supplies the history")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    w = ["# Star calibration check (Phase 4 item 7)\n",
         f"True-talent star: mean WAR of the qualified seasons in t-2..t >= {STAR_WAR} (>= 2 qualified, qualified in t; hitters 300+ PA, pitchers 100+ IP). "
         f"Horizon H = {HORIZON} seasons; pass = expected stars in the pool within +-30 % of inflow x through-pool share x H. "
         "History from the first tag; the first two computable seasons are burn-in for inflow.\n"]
    summary: list[str] = []
    for lg in LEAGUES:
        src = eb.BASE / a.tag[0] / lg
        cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        data, years = seasons(conn, cur_year)
        age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
        conn.close()
        w.append(f"\n## {lg} (complete seasons {years[0]}-{years[-1]}, {len(years)})\n")
        w.append("| type | stock (stars per season) | P(star next season) | stay (seasons) | first-time stars per season | replacement S x (1-h) | first stars: through pool / external / pre-history | through-pool share | median age at first star |")
        w.append("|---|---|---|---|---|---|---|---|---|")
        res = {}
        for kind, minq, label in (("H", MIN_PA, "hitters"), ("P", MIN_IP, "pitchers")):
            r = analyze(kind, data[kind], years, minq, age_now, cur_year)
            res[kind] = r
            sv = list(r["stock"].values())
            w.append(f"| {label} | {st.mean(sv):.1f} ({min(sv)}-{max(sv)}) | {r['h']:.2f} | {r['stay']:.1f} | {r['inflow']:.1f} ({r['n_first']} in {len(r['stock'])} seasons) | "
                     f"{r['replacement']:.1f} | {r['through']} / {r['external']} / {r['unknown']} | {r['share']:.2f} | {r['age_first']:.0f} |")
        for tag in a.tag:
            w.append(f"\nExpected stars in the pool, `{tag}` (sum of Star %, placed `lead` seasons ahead; needed = inflow x share x h):\n")
            w.append("| type | pool size | expected stars (all) | by season ahead 1-2 / 3-4 / 5-6 / 7-8 / 9+ | within H = 8 | needed over H | ratio | pass (0.70-1.30) |")
            w.append("|---|---|---|---|---|---|---|---|")
            for kind, label in (("H", "hitters"), ("P", "pitchers")):
                rows = pool_rows(tag, lg, kind)
                r = res[kind]
                af = r["age_first"]
                buckets = [0.0] * 5
                tot = 0.0
                cum = {h: 0.0 for h in range(1, 11)}
                for x in rows:
                    e = (x["star_pct"] or 0) / 100.0
                    lead = max(1, round(af - (x["age"] or 25)))
                    tot += e
                    buckets[min(4, (lead - 1) // 2)] += e
                    for h in cum:
                        if lead <= h:
                            cum[h] += e
                need = r["inflow"] * (r["share"] if r["share"] == r["share"] else 1.0) * HORIZON
                ratio = cum[HORIZON] / need if need else float("nan")
                ok = "yes" if 0.7 <= ratio <= 1.3 else "NO"
                w.append(f"| {label} | {len(rows)} | {tot:.2f} | {' / '.join(f'{b:.2f}' for b in buckets)} | {cum[HORIZON]:.2f} | {need:.2f} | {ratio:.2f} | {ok} |")
                summary.append(f"| {lg} | {label} | {tag} | {tot:.2f} | {cum[HORIZON]:.2f} | {need:.2f} | {ratio:.2f} | {ok} |")
                w.append(f"\n  cumulative expected by seasons ahead h = 1..10, {label}, `{tag}`: " + ", ".join(f"{cum[h]:.2f}" for h in range(1, 11))
                         + f"; needed at h: " + ", ".join(f"{r['inflow'] * (r['share'] if r['share'] == r['share'] else 1.0) * h:.2f}" for h in range(1, 11)) + "\n")
    w.append("\n## Summary\n")
    w.append("| league | type | build | expected stars (all) | within H = 8 | needed over H | ratio | pass |\n|---|---|---|---|---|---|---|---|")
    w += summary
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
