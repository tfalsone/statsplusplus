"""Gate report of a change to arbitration pricing (research only, read-only): evaluated copies before and after.

    python3 scripts/research/arb_gate_report.py --before golden-2b --after golden-hfit [--out FILE]

Per league: mean surplus before -> after by FV tier of prospects (hitters, pitchers) and by projected peak-WAR band of MLB hitters; the
hitter : pitcher prospect surplus ratio at equal FV; the pitcher share of prospect surplus next to the pitcher share of MLB WAR; V-5
(mean prospect surplus at FV 45 / 50 / 55 scaled to $8M per WAR, hitters beside pitchers, with the FanGraphs references of the pitcher
spec step 9); the named spot checks. Dollar leagues only for V-5 (PPL has no dollar scale: it reports ratios).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.outcome_validation import FG_HITTER  # noqa: E402

DEFAULT_LEAGUES = ("vmlb", "emlb", "ppl")
ORG = ("Rookie", "A-Short", "A", "AA", "AAA")
FG_PITCHER = {45: 9.5, 55: 45.0}            # pitcher spec step 9: FanGraphs pitcher surplus $M at FV 45 / 55
BANDS = ((-9, 1.0), (1.0, 2.0), (2.0, 3.5), (3.5, 99))
DPW_REF = 8_000_000


def load(tag: str, lg: str) -> tuple[dict[int, dict[str, Any]], Any, sqlite3.Connection]:
    d = eb.BASE / tag / lg
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    return {int(r["player_id"]): r for r in store.evaluation_records(conn)}, load_evaluation_context(d), conn


def m(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--leagues", default=",".join(DEFAULT_LEAGUES),
                    help="Comma-separated league slugs to include (default: vmlb,emlb,ppl)")
    ap.add_argument("--names", default="",
                    help="Optional comma-separated full player names for spot checks")
    ap.add_argument("--team-id", type=int, default=None,
                    help="Optional team/parent_team ID for last-name spot checks")
    ap.add_argument("--team-last-names", default="",
                    help="Optional comma-separated last names to match alongside --team-id")
    a = ap.parse_args(argv)
    leagues = [s.strip() for s in a.leagues.split(",") if s.strip()]
    spot_names = {s.strip() for s in a.names.split(",") if s.strip()}
    team_last = {s.strip() for s in a.team_last_names.split(",") if s.strip()}
    w = [f"# Arbitration gate: {a.before} -> {a.after}\n"]
    for lg in leagues:
        B, cb, _ = load(a.before, lg)
        A, ca, conn = load(a.after, lg)
        common = sorted(set(A) & set(B))
        dpw = float(ca.dollars_per_war) if getattr(ca, "dollars_per_war", None) else 0.0
        scale = DPW_REF / dpw if dpw > 1e6 else None
        w.append(f"\n## {lg}\n")
        pros = [i for i in common if B[i]["level"] in ORG and (B[i]["stat_confidence"] or 0) < 0.5 and B[i]["fv"] is not None]
        w.append("Prospect surplus ($M, mean) by FV tier, before -> after (n):\n")
        w.append("| type | FV 40 | 45 | 50 | 55 | 60+ |")
        w.append("|---|---|---|---|---|---|")
        for typ, hit in (("hitters", True), ("pitchers", False)):
            cells = []
            for lo, hi in ((40, 40), (45, 45), (50, 50), (55, 55), (60, 99)):
                g = [i for i in pros if (B[i]["bucket"] not in ("SP", "RP")) == hit and lo <= (B[i]["fv"] or 0) <= hi]
                cells.append(f"{m([B[i]['surplus'] / 1e6 for i in g]):.1f} -> {m([A[i]['surplus'] / 1e6 for i in g]):.1f} ({len(g)})" if len(g) >= 3 else f"n {len(g)}")
            w.append(f"| {typ} | " + " | ".join(cells) + " |")
        w.append("\nEstablished MLB hitters, surplus ($M, mean) by projected peak-WAR band (after), before -> after (n):\n")
        w.append("| band | surplus | n |")
        w.append("|---|---|---|")
        mlb = [i for i in common if B[i]["level"] == "MLB" and B[i]["bucket"] not in ("SP", "RP")]
        for lo, hi in BANDS:
            g = [i for i in mlb if lo <= (A[i]["peak_war"] or 0) < hi]
            w.append(f"| {lo:g} to {hi:g} | {m([B[i]['surplus'] / 1e6 for i in g]):.1f} -> {m([A[i]['surplus'] / 1e6 for i in g]):.1f} | {len(g)} |")
        w.append("\nHitter : pitcher prospect surplus at equal FV, before -> after:\n")
        w.append("| FV | hitters $M | pitchers $M | ratio |")
        w.append("|---|---|---|---|")
        for t in (40, 45, 50, 55):
            row = []
            for D in (B, A):
                h = m([D[i]["surplus"] / 1e6 for i in pros if D[i]["fv"] == t and D[i]["bucket"] not in ("SP", "RP")])
                p = m([D[i]["surplus"] / 1e6 for i in pros if D[i]["fv"] == t and D[i]["bucket"] in ("SP", "RP")])
                row.append((h, p))
            (h0, p0), (h1, p1) = row
            w.append(f"| {t} | {h0:.1f} -> {h1:.1f} | {p0:.1f} -> {p1:.1f} | {h0 / p0 if p0 else float('nan'):.2f} -> {h1 / p1 if p1 else float('nan'):.2f} |")
        # shares
        year = int(conn.execute("SELECT MAX(year) FROM mlb_batting_stats WHERE split_id=1").fetchone()[0]) - 1
        wb = float(conn.execute("SELECT COALESCE(SUM(war), 0) FROM mlb_batting_stats WHERE split_id=1 AND year=?", (year,)).fetchone()[0])
        wp = float(conn.execute("SELECT COALESCE(SUM((war + COALESCE(ra9war, war)) / 2.0), 0) FROM mlb_pitching_stats WHERE split_id=1 AND year=?", (year,)).fetchone()[0])
        w.append("\nPitcher share of prospect surplus (before -> after) next to the pitcher share of MLB WAR "
                 f"({year}): " + " -> ".join(f"{sum(D[i]['surplus'] for i in pros if D[i]['bucket'] in ('SP', 'RP')) / max(1, sum(D[i]['surplus'] for i in pros)):.1%}" for D in (B, A))
                 + f"; MLB WAR share {wp / max(1e-9, wp + wb):.1%}.")
        if scale:
            w.append(f"\nV-5, mean prospect surplus scaled to $8M per WAR (x{scale:.3f}), before -> after; FanGraphs hitters / pitchers in brackets:\n")
            w.append("| FV | hitters | pitchers |")
            w.append("|---|---|---|")
            for t in (45, 50, 55):
                cells = []
                for hit in (True, False):
                    g = [i for i in pros if B[i]["fv"] == t and (B[i]["bucket"] not in ("SP", "RP")) == hit]
                    ref = (FG_HITTER.get(t, (None,))[0] if hit else FG_PITCHER.get(t))
                    cells.append(f"{m([B[i]['surplus'] * scale / 1e6 for i in g]):.1f} -> {m([A[i]['surplus'] * scale / 1e6 for i in g]):.1f}" + (f" [{ref}]" if ref else ""))
                w.append(f"| {t} | " + " | ".join(cells) + " |")
        if spot_names or (a.team_id is not None and team_last):
            w.append("\nNamed spot checks (surplus $M, FV, peak WAR), before -> after:\n")
            w.append("| player | team | age | level | pos | FV | peak WAR | surplus $M | years control |")
            w.append("|---|---|---|---|---|---|---|---|---|")
            for i in common:
                nm = B[i]["name"]
                team_match = (
                    a.team_id is not None
                    and nm.split(" ")[-1] in team_last
                    and a.team_id in (B[i]["team_id"], B[i]["parent_team_id"])
                )
                if nm in spot_names or team_match:
                    b, x = B[i], A[i]
                    w.append(f"| {nm} | {b['team_id']} | {b['age']} | {b['level']} | {b['bucket']} | {b['fv_continuous'] if b['fv_continuous'] is None else round(b['fv_continuous'], 1)} | "
                             f"{(b['peak_war'] or 0):.2f} -> {(x['peak_war'] or 0):.2f} | {b['surplus'] / 1e6:.1f} -> {x['surplus'] / 1e6:.1f} | {b['years_control']} |")
    out = a.out or eb.BASE / a.after / "arb_gate.md"
    out.write_text("\n".join(w) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
