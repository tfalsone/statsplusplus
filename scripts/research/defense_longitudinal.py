#!/usr/bin/env python3
"""Defensive development, longitudinal (report only; finalization STATUS 3mm Step 2).

Pairs the frozen baseline-s112 latest ratings (vMLB 2035-04-13, PPL 1955-11-19; ``data/baselines/baseline-s112/frozen``)
with read-only snapshot copies of the live leagues taken in §3mm Step 1 (``data/baselines/live-2035-07/vmlb``,
``live-1956-05/ppl``), whose ``ratings_history`` / latest ratings carry the fielding tools (vMLB 2035-07-20, PPL
1956-05-21). Both copies are opened ``mode=ro``; ratings go to 20-80 with ``norm_continuous`` (both leagues store 20-80).
eMLB has no second fielding observation yet (reference column: none).

switch   The D3 engine-switch check over the pair. (i) D3 itself on the later copy's history (hitting and pitching
         rating groups, adjacent snapshots <= 90 days, league-wide median change >= 2 raw points) and its exclusion reason
         for the window (the snapshot gaps inside it against the 180-day rule); (ii) the same median rule applied to the
         pair directly, for every fielding tool and every hitting tool (current and potential), all players rated at both
         dates and established players aged 28-33. The pair itself is longer than 90 days (vMLB 98, PPL 184), so (ii) is
         the D3 statistic on a longer step: reported, and the measurement proceeds only if no group reaches the threshold.
long     Hitters (role not a pitcher role) rostered at the first date in a primary-league organization, all ten fielding
         tools rated, aged 17-31 then. Per tool and starting-age band (17-18, 19-20, 21-22, 23-24, 25-27, 28-31): mean
         change annualised (window change x 365.25 / window days; the windows are 3 and 6 months and may be seasonal),
         90% CI by player bootstrap, n, share with a window change >= 5 points. Populations: (A) all hitters, a player
         released by the second date (no team, a free agent, or no rating row) carried as stalled (change 0, R-C1); (B)
         released dropped; (C) the same listed primary position at both dates inside the tool's position group (infield
         tools 2B / 3B / SS, outfield LF / CF / RF, catcher C), released dropped; (D) as (C) for one position (SS for the
         infield tools, CF for the outfield tools, C for the catcher tools). A player who moved to a co-resident league's
         organization is left out. Then: the slope of annualised change on the gap to the age-27 mean (ages 17-24, within
         age band); and development against selection per position: the cross-sectional rise per year between adjacent age
         bands at the first date (listed position) against the longitudinal annual rate of population (D) in the lower
         band, and their ratio (the development share).
gate     The pre-declared rule: development is supported when, in BOTH vMLB and PPL, the 90% CI of population (D) excludes 0
         (positive) at ages 17-18, 19-20 and 21-22 for the main up-the-middle tools (SS ifr, ifa, ife; CF ofr; C c_frm,
         c_blk). The verdict line states it per league and tool.

    python3 scripts/research/defense_longitudinal.py --out-dir D [--sections switch long]
"""
from __future__ import annotations

import argparse
import random
import sqlite3
import statistics as st
import sys
import zlib
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import star_trace as tr  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous, raw_point_grade  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402
from statsplusplus.evaluation.constants import SWITCH_MIN_RAW_POINTS  # noqa: E402

BASE = ROOT / "data" / "baselines"
PAIRS = (("vmlb", "vMLB", BASE / "baseline-s112" / "frozen" / "vmlb", BASE / "live-2035-07" / "vmlb"),
         ("ppl", "PPL", BASE / "baseline-s112" / "frozen" / "ppl", BASE / "live-1956-05" / "ppl"))
TOOLS = ("ifr", "ifa", "ife", "tdp", "ofr", "ofa", "ofe", "c_frm", "c_blk", "c_arm")
HIT = ("cntct", "gap", "pow", "eye", "pot_cntct", "pot_gap", "pot_pow", "pot_eye")
GROUP = {"ifr": "IF", "ifa": "IF", "ife": "IF", "tdp": "IF", "ofr": "OF", "ofa": "OF", "ofe": "OF",
         "c_frm": "C", "c_blk": "C", "c_arm": "C"}
GROUP_POS = {"IF": {4, 5, 6}, "OF": {7, 8, 9}, "C": {2}}
ONE_POS = {"IF": 6, "OF": 8, "C": 2}
POSNAME = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH"}
AGEB = (("17-18", 17, 18), ("19-20", 19, 20), ("21-22", 21, 22), ("23-24", 23, 24), ("25-27", 25, 27), ("28-31", 28, 31))
MAIN = (("ifr", "SS"), ("ifa", "SS"), ("ife", "SS"), ("ofr", "CF"), ("c_frm", "C"), ("c_blk", "C"))
N_BOOT = 400


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = date.fromisoformat(str(dob)[:10]), date.fromisoformat(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _band(age: int) -> Optional[str]:
    for lab, lo, hi in AGEB:
        if lo <= age <= hi:
            return lab
    return None


def _boot(vals: Sequence[float], seed: int) -> tuple[float, float, float]:
    if not vals:
        return float("nan"), float("nan"), float("nan")
    m = sum(vals) / len(vals)
    if len(vals) < 5:
        return m, float("nan"), float("nan")
    rng = random.Random(seed)
    n = len(vals)
    bs = sorted(sum(vals[int(rng.random() * n)] for _ in range(n)) / n for _ in range(N_BOOT))
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]


def _ci(t: tuple[float, float, float], fmt: str = "{:+.2f}") -> str:
    m, lo, hi = t
    if m != m:
        return "-"
    return fmt.format(m) + ("" if lo != lo else f" [{fmt.format(lo)}, {fmt.format(hi)}]")


class Side:
    """One copy: every player with a latest rating row, roster state, raw and 20-80 fielding and hitting tools."""

    def __init__(self, path: Path) -> None:
        self.ctx = load_evaluation_context(path)
        self.scale = self.ctx.ratings_scale
        self.conn = _ro(path / "league.db")
        self.date = str(self.conn.execute("SELECT MAX(snapshot_date) FROM ratings").fetchone()[0])
        self.orgs = tr.primary_orgs(self.conn)
        roles = ",".join(str(r) for r in dr._PITCHER_ROLES)
        cols = ", ".join(f"r.{t}" for t in TOOLS + HIT)
        self.p: dict[int, dict[str, Any]] = {}
        for r in self.conn.execute(
                f"SELECT p.player_id, p.date_of_birth, p.pos, p.team_id, p.free_agent, {ORG_ID_SQL} AS org, "
                f"p.role IN ({roles}) AS is_p, {cols} FROM players p JOIN latest_ratings r USING(player_id)"):
            raw = {t: r[t] for t in TOOLS + HIT}
            self.p[int(r["player_id"])] = {
                "dob": r["date_of_birth"], "pos": r["pos"], "is_p": bool(r["is_p"]),
                "rostered": (r["team_id"] or 0) != 0 and not (r["free_agent"] or 0),
                "org": None if r["org"] is None else int(r["org"]), "raw": raw,
                "tools": {t: (norm_continuous(v, self.scale) if v is not None else None) for t, v in raw.items()}}

    def primary(self, pid: int) -> bool:
        x = self.p.get(pid)
        return bool(x and x["rostered"] and x["org"] is not None and x["org"] in self.orgs)


class Pair:
    def __init__(self, a_path: Path, b_path: Path) -> None:
        self.a, self.b = Side(a_path), Side(b_path)
        self.days = (date.fromisoformat(self.b.date) - date.fromisoformat(self.a.date)).days
        self.obs: list[dict[str, Any]] = []
        self.n_foreign = 0
        for pid, x in self.a.p.items():
            if x["is_p"] or not self.a.primary(pid) or any(x["tools"][t] is None for t in TOOLS):
                continue
            age = _age(x["dob"], self.a.date)
            if age is None or not 17 <= age <= 36:
                continue
            y = self.b.p.get(pid)
            if y is not None and y["rostered"] and y["org"] is not None and y["org"] not in self.b.orgs:
                self.n_foreign += 1
                continue
            stay = y is not None and self.b.primary(pid) and all(y["tools"][t] is not None for t in TOOLS)
            win = {t: (y["tools"][t] - x["tools"][t]) if stay and y is not None else 0.0 for t in TOOLS}
            self.obs.append({"pid": pid, "age": age, "pos0": x["pos"], "pos1": y["pos"] if y else None,
                             "released": not stay, "t0": x["tools"], "win": win,
                             "ann": {t: v * 365.25 / self.days for t, v in win.items()}})

    def pop(self, which: str, tool: str) -> list[dict[str, Any]]:
        if which == "A":
            return self.obs
        if which == "B":
            return [o for o in self.obs if not o["released"]]
        g = GROUP[tool]
        keep = GROUP_POS[g] if which == "C" else {ONE_POS[g]}
        return [o for o in self.obs if not o["released"] and o["pos0"] == o["pos1"] and o["pos0"] in keep]


# ---------------------------------------------------------------------------
# switch
# ---------------------------------------------------------------------------

def section_switch(pairs: dict[str, Pair]) -> list[str]:
    out = ["# Step 2a: engine-switch check over the pair (D3 rule; report only)", "",
           "Definitions in the header of `defense_longitudinal.py` (section switch). Threshold: league-wide median change "
           f">= {SWITCH_MIN_RAW_POINTS} raw points.", ""]
    for lg, label, _, _ in PAIRS:
        p = pairs[lg]
        fit = (p.b.ctx.run_space or {}).get("tool_woba_fit")
        sw = dr.league_switch_pairs(p.b.conn, scale=p.b.scale, woba_fit=fit)
        h = dr._History(p.b.conn, dr.HITTER, p.b.scale, fit, sw)
        start = max(d for d in h.dates if d <= p.a.date)
        inside = [d for d in h.dates if start <= d <= p.b.date]
        flagged = sorted(x for x in sw if start <= x[0] and x[1] <= p.b.date)
        out += [f"## {label}: {p.a.date} -> {p.b.date} ({p.days} days)", "",
                f"- (i) D3 on the later copy's history: snapshots in the window {', '.join(inside)}; switch pairs inside: "
                + (", ".join(f"{a} -> {b}" for a, b in flagged) or "none")
                + f"; exclusion reason for {start} -> {p.b.date}: {h.exclusion_reason(start, p.b.date) or 'none'}.", ""]
        thr = SWITCH_MIN_RAW_POINTS * raw_point_grade(p.a.scale)
        both = [pid for pid in p.a.p if pid in p.b.p]
        out += ["- (ii) the median rule on the pair itself (raw points):", "",
                "| tool | all rated at both dates: median / mean change (n) | established 28-33: median / mean (n) | >= threshold? |",
                "|---|---|---|---|"]
        hit_flag = False
        for t in TOOLS + HIT:
            cells = []
            big = False
            for lo, hi in ((0, 99), (28, 33)):
                xs = [float(p.b.p[q]["raw"][t]) - float(p.a.p[q]["raw"][t]) for q in both
                      if p.a.p[q]["raw"][t] is not None and p.b.p[q]["raw"][t] is not None
                      and lo <= (_age(p.a.p[q]["dob"], p.a.date) or -1) <= hi
                      and (t in TOOLS or not p.a.p[q]["is_p"])]
                if not xs:
                    cells.append("-")
                    continue
                md = st.median(xs)
                big = big or abs(md) >= thr - 1e-9
                cells.append(f"{md:+.1f} / {st.mean(xs):+.2f} ({len(xs):,})")
            hit_flag = hit_flag or big
            out.append(f"| {t} | {cells[0]} | {cells[1]} | {'YES' if big else 'no'} |")
        verdict = "switch detected: the pair is NOT measured" if (flagged or hit_flag) else "no switch detected"
        if lg == "ppl":
            verdict += ("; the fielding pair is 184 days, over the 180-day rule by 4 days, with intermediate hitting snapshots "
                        "inside it: an explicit exception (Thomas, §3mm)")
        out += ["", f"**Verdict:** {verdict}.", ""]
        p.switch_ok = not (flagged or hit_flag)  # type: ignore[attr-defined]
    return out


# ---------------------------------------------------------------------------
# long + gate
# ---------------------------------------------------------------------------

POP = {"A": "(A) all hitters, released carried as stalled", "B": "(B) all hitters, released dropped",
       "C": "(C) same listed position at both dates, inside the tool's position group",
       "D": "(D) same listed position at both dates: SS (infield tools), CF (outfield tools), C (catcher tools)"}
MID = {"17-18": 17.5, "19-20": 19.5, "21-22": 21.5, "23-24": 23.5, "25-27": 26.0, "28-31": 29.5}


def _slope(rows: Sequence[tuple[float, float, str]]) -> tuple[float, float, float, int]:
    def fit(rs: Sequence[tuple[float, float, str]]) -> float:
        by: dict[str, list[tuple[float, float]]] = {}
        for x, y, b in rs:
            by.setdefault(b, []).append((x, y))
        sxy = sxx = 0.0
        for v in by.values():
            mx, my = st.mean(a for a, _ in v), st.mean(b for _, b in v)
            sxy += sum((a - mx) * (b - my) for a, b in v)
            sxx += sum((a - mx) ** 2 for a, _ in v)
        return sxy / sxx if sxx else float("nan")
    if len(rows) < 10:
        return float("nan"), float("nan"), float("nan"), len(rows)
    m = fit(rows)
    rng = random.Random(11)
    n = len(rows)
    bs = sorted(fit([rows[int(rng.random() * n)] for _ in range(n)]) for _ in range(N_BOOT))
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1], n


def band_stat(p: Pair, which: str, t: str, lab: str) -> tuple[tuple[float, float, float], int, float]:
    lo, hi = next((a, b) for x, a, b in AGEB if x == lab)
    pop = [o for o in p.pop(which, t) if lo <= o["age"] <= hi]
    m = _boot([o["ann"][t] for o in pop], zlib.crc32(f"{which}{t}{lab}{p.a.date}".encode()))
    up = 100 * sum(1 for o in pop if o["win"][t] >= 5) / len(pop) if pop else float("nan")
    return m, len(pop), up


def section_long(pairs: dict[str, Pair]) -> tuple[list[str], dict[str, dict[str, dict[str, tuple[float, float, float]]]]]:
    out = ["# Step 2b: defensive development, longitudinal (report only)", "",
           "Definitions in the header of `defense_longitudinal.py` (section long). Cells: mean change in 20-80 points a "
           "year (window change x 365.25 / window days) [90% CI], n, share with a window change >= 5 points. The windows are "
           "short (vMLB 98 days, in season; PPL 184 days, offseason into spring) and may be seasonal.", ""]
    dmeans: dict[str, dict[str, dict[str, tuple[float, float, float]]]] = {}
    for lg, label, _, _ in PAIRS:
        p = pairs[lg]
        n_rel = sum(1 for o in p.obs if o["released"] and o["age"] <= 31)
        out += [f"## {label}: {p.a.date} -> {p.b.date} ({p.days} days)", "",
                f"- Observations aged 17-31: {sum(1 for o in p.obs if o['age'] <= 31):,} ({n_rel} released by the second date); "
                f"moved to a co-resident league's organization (left out): {p.n_foreign}; listed position changed: "
                f"{sum(1 for o in p.obs if not o['released'] and o['pos0'] != o['pos1'])}.", ""]
        if not getattr(p, "switch_ok", True):
            out += ["Not measured: the switch check flagged the pair.", ""]
            continue
        dmeans[lg] = {}
        for which in ("A", "B", "C", "D"):
            out += [f"### {POP[which]}", "", "| tool | " + " | ".join(b[0] for b in AGEB) + " |", "|---|" + "---|" * len(AGEB)]
            for t in TOOLS:
                cells = []
                for lab, _, _ in AGEB:
                    m, n, up = band_stat(p, which, t, lab)
                    if which == "D":
                        dmeans[lg].setdefault(t, {})[lab] = m
                    cells.append(f"n {n}" if n < 10 else f"{_ci(m)} n {n}, {up:.0f}%")
                out.append(f"| {t} | " + " | ".join(cells) + " |")
            out.append("")
        out += ["### Dependence on the starting rating (ages 17-24): slope of annualised change on the gap to the age-27 "
                "mean, within age band", "", "| tool | (A) all hitters: age-27 mean, slope [90%], n | (C) position group | (D) one position |",
                "|---|---|---|---|"]
        for t in TOOLS:
            cells = []
            for which in ("A", "C", "D"):
                base = p.pop(which, t)
                m27v = [o["t0"][t] for o in base if 26 <= o["age"] <= 28]
                if not m27v:
                    cells.append("-")
                    continue
                m27 = st.mean(m27v)
                rows = [(m27 - o["t0"][t], o["ann"][t], _band(o["age"]) or "") for o in base if 17 <= o["age"] <= 24]
                s, lo, hi, n = _slope(rows)
                cells.append(f"{m27:.1f}, {_ci((s, lo, hi), '{:+.3f}')}, {n}")
            out.append(f"| {t} | " + " | ".join(cells) + " |")
        out.append("")
        # development against selection
        out += ["### Development against selection (listed position at the first date)", "",
                "Cross-sectional rise per year between adjacent age bands (band means of the position's players at the first "
                "date) against the longitudinal annual rate of population (D) in the lower band; share = longitudinal / "
                "cross-sectional (the development share; the rest is selection, if the rates are stationary).", "",
                "| position | tool | " + " | ".join(f"{a} -> {b}" for (a, _, _), (b, _, _) in zip(AGEB, AGEB[1:5])) + " |",
                "|---|---|" + "---|" * 4]
        for t, pos in MAIN + (("c_arm", "C"), ("ofa", "CF"), ("ofe", "CF")):
            code = {"SS": 6, "CF": 8, "C": 2}[pos]
            means = {}
            for lab, lo, hi in AGEB:
                xs = [o["t0"][t] for o in p.obs if o["pos0"] == code and lo <= o["age"] <= hi]
                means[lab] = (st.mean(xs), len(xs)) if len(xs) >= 8 else (None, len(xs))
            cells = []
            for (a, _, _), (b, _, _) in zip(AGEB, AGEB[1:5]):
                ma, mb = means[a][0], means[b][0]
                if ma is None or mb is None:
                    cells.append("-")
                    continue
                cs = (mb - ma) / (MID[b] - MID[a])
                lr = dmeans[lg][t][a][0]
                share = f"{100 * lr / cs:.0f}%" if cs > 0.2 else "-"
                cells.append(f"cs {cs:+.2f} / long {lr:+.2f} / {share}")
            out.append(f"| {pos} | {t} | " + " | ".join(cells) + " |")
        out.append("")
    return out, dmeans


def section_gate(dmeans: dict[str, dict[str, dict[str, tuple[float, float, float]]]]) -> tuple[list[str], bool]:
    out = ["# Step 2c: the pre-declared gate", "",
           "Development is supported when, in BOTH vMLB and PPL, population (D)'s 90% CI excludes 0 (positive) at 17-18, 19-20 "
           "and 21-22 for SS ifr / ifa / ife, CF ofr, C c_frm / c_blk.", "", "| tool | position | vMLB 17-18 / 19-20 / 21-22 | PPL |",
           "|---|---|---|---|"]
    ok_all = True
    for t, pos in MAIN:
        cells = []
        for lg in ("vmlb", "ppl"):
            parts = []
            for lab in ("17-18", "19-20", "21-22"):
                m = dmeans.get(lg, {}).get(t, {}).get(lab, (float("nan"),) * 3)
                passed = m[1] == m[1] and m[1] > 0
                ok_all = ok_all and passed
                parts.append(f"{_ci(m)} {'pass' if passed else 'FAIL'}")
            cells.append(" / ".join(parts))
        out.append(f"| {t} | {pos} | " + " | ".join(cells) + " |")
    out += ["", f"**Verdict:** development {'SUPPORTED' if ok_all else 'NOT supported'} under the pre-declared rule.", ""]
    return out, ok_all


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    pairs = {lg: Pair(x, y) for lg, _, x, y in PAIRS}
    (a.out_dir / "switch.md").write_text("\n".join(section_switch(pairs)) + "\n")
    txt, dm = section_long(pairs)
    gate, _ = section_gate(dm)
    (a.out_dir / "long.md").write_text("\n".join(txt + [""] + gate) + "\n")
    print(a.out_dir / "switch.md", a.out_dir / "long.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
