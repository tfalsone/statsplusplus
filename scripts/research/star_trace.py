#!/usr/bin/env python3
"""Star trace-back (report only; finalization STATUS 3jj).

How today's young stars became stars, against cohort base rates, and whether the stored model saw them coming.

Data: the golden copy's stats, players and ratings tables (identical across golden copies), frozen copies only. Evaluations are
read through ``evaluation_store`` from the as-of copies (``--head-asof`` HEAD engine, ``--rows-asof`` row engine).

* stars: definition (ii) of ``star_check_gate`` (3-season mean WAR >= 4.2 over qualified seasons, >= 2 qualified, qualified in t) at the
  latest complete season, age <= 27 there; regulars: the same rule with mean 2.0-4.2. Hitters and pitchers separately.
* ``cards``   one line per star: ``<out>/<lg>_paths.md``.
* ``signals`` cohort design: ``<out>/signals.md``.
* ``model``   what the stored model said at the as-of snapshot: ``<out>/model_view.md``.

    python3 scripts/research/star_trace.py --gold golden-hp5 --head-asof new18h --rows-asof hp5asof --out data/baselines/startrace
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
if os.environ.get("STAR_SRC"):
    sys.path.insert(0, os.environ["STAR_SRC"])
import star_check as sc  # noqa: E402
if os.environ.get("STAR_SRC"):      # star_check's imports put this tree's src first again: restore the wip code tree
    for _m in [m for m in sys.modules if m == "statsplusplus" or m.startswith("statsplusplus.")]:
        del sys.modules[_m]
    sys.path.insert(0, os.environ["STAR_SRC"])
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
STAR, REG = 4.2, 2.0
LV = {1: "MLB", 2: "AAA", 3: "AA", 4: "A", 5: "A-", 6: "Rk"}
GRIFFIN = ("emlb", 57516)
MIN_PA_SIG, MIN_IP_SIG = 150.0, 40.0
K_SHRINK = 10.0


def ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def wilson(x: int, n: int, z: float = 1.645) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def primary_orgs(conn: Any) -> set[int]:
    """Organizations of the primary league: those with a rostered player in it (all organizations when the league has no
    stored primary league id)."""
    from statsplusplus.data.db import ORG_ID_SQL, primary_league_predicate
    try:
        row = conn.execute("SELECT primary_league_id FROM league_meta WHERE id = 1").fetchone()
        plid = int(row[0]) if row and row[0] is not None else None
    except sqlite3.OperationalError:
        plid = None
    clause, params = primary_league_predicate(plid, "p")
    return {int(r[0]) for r in conn.execute(
        f"SELECT DISTINCT {ORG_ID_SQL} FROM players p WHERE COALESCE(p.free_agent, 0) = 0 AND COALESCE(p.team_id, 0) != 0 "
        f"AND {clause}", params) if r[0] is not None}


class League:
    def __init__(self, gold: str, lg: str) -> None:
        self.lg = lg
        self.dir = BASE / gold / lg
        self.conn = ro(self.dir / "league.db")
        self.cur = int(json.loads((self.dir / "config" / "state.json").read_text())["year"])
        ls = json.loads((self.dir / "config" / "league_settings.json").read_text())
        self.lvl: dict[int, int] = {int(k): int(v["level"]) for k, v in (ls.get("milb_league_map") or {}).items()}
        self.data, self.years = sc.seasons(self.conn, self.cur)
        self.last = self.years[-1]
        self.p: dict[int, dict[str, Any]] = {}
        for r in self.conn.execute("SELECT player_id, name, age, date_of_birth, pos, level, draft_year, draft_round, draft_pick, "
                                   "draft_overall_pick FROM players"):
            dob = r["date_of_birth"]
            by = int(str(dob)[:4]) if dob else None
            self.p[int(r["player_id"])] = dict(name=r["name"], by=by, pos=r["pos"], draft_year=r["draft_year"] or 0,
                                                rnd=r["draft_round"] or 0, pick=r["draft_pick"] or 0, ov=r["draft_overall_pick"] or 0,
                                                dprim=False)
        # A co-resident league (Cuba, Mexico, South Africa in eMLB; NPB in PPL) runs its own draft with its own pick 1, and its
        # draftees never appear in the primary league's MLB lines. Only picks by the primary league's organizations are this
        # league's draft (finalization STATUS 3kk Step 1).
        orgs = primary_orgs(self.conn)
        team_org = {int(t): int(par) if par else int(t) for t, par in self.conn.execute("SELECT team_id, parent_team_id FROM teams")}
        for r in self.conn.execute("SELECT player_id, draft_team_id FROM players WHERE COALESCE(draft_team_id, 0) != 0"):
            if int(r["player_id"]) in self.p:
                self.p[int(r["player_id"])]["dprim"] = team_org.get(int(r["draft_team_id"]), int(r["draft_team_id"])) in orgs
        self.rat: dict[int, Any] = {int(r["player_id"]): r for r in self.conn.execute(
            "SELECT player_id, wrk_ethic, int_, lead, acc FROM latest_ratings")}
        self._load_lines()
        self.status = {"H": self._status(self.data["H"], sc.MIN_PA), "P": self._status(self.data["P"], sc.MIN_IP)}

    def typ(self, pid: int) -> str:
        return "P" if self.p[pid]["pos"] == 1 else "H"

    def age(self, pid: int, y: int) -> Optional[int]:
        b = self.p[pid]["by"]
        return None if b is None else y - b

    def level_of(self, lid: Optional[int]) -> int:
        return 1 if lid is None else self.lvl.get(int(lid), 9)

    def _load_lines(self) -> None:
        self.bat: dict[int, dict[int, dict[int, dict[str, float]]]] = defaultdict(lambda: defaultdict(dict))
        self.pit: dict[int, dict[int, dict[int, dict[str, float]]]] = defaultdict(lambda: defaultdict(dict))
        for r in self.conn.execute(
                "SELECT player_id, year, COALESCE(league_id, -1) lid, SUM(pa) pa, SUM(ab) ab, SUM(h) h, SUM(d) d, SUM(t) t, SUM(hr) hr, "
                "SUM(bb) bb, SUM(hbp) hbp, SUM(sf) sf FROM batting_stats WHERE split_id = 1 GROUP BY player_id, year, lid"):
            self.bat[int(r["player_id"])][int(r["year"])][int(r["lid"])] = {
                k: float(r[k] or 0) for k in ("pa", "ab", "h", "d", "t", "hr", "bb", "hbp", "sf")}
        for r in self.conn.execute(
                "SELECT player_id, year, COALESCE(league_id, -1) lid, SUM(outs) outs, SUM(k) k, SUM(bb) bb, SUM(bf) bf, SUM(er) er "
                "FROM pitching_stats WHERE split_id = 1 GROUP BY player_id, year, lid"):
            self.pit[int(r["player_id"])][int(r["year"])][int(r["lid"])] = {k: float(r[k] or 0) for k in ("outs", "k", "bb", "bf", "er")}
        # league-year context: OPS, ERA, K-BB%, PA- or IP-weighted mean age
        hb: dict[tuple[int, int], list[float]] = defaultdict(lambda: [0.0] * 11)
        pb: dict[tuple[int, int], list[float]] = defaultdict(lambda: [0.0] * 8)
        for pid, ys in self.bat.items():
            for y, ls in ys.items():
                a = self.age(pid, y)
                for lid, v in ls.items():
                    x = hb[(lid, y)]
                    for i, k in enumerate(("pa", "ab", "h", "d", "t", "hr", "bb", "hbp", "sf")):
                        x[i] += v[k]
                    if a is not None:
                        x[9] += v["pa"] * a
                        x[10] += v["pa"]
        for pid, ys in self.pit.items():
            for y, ls in ys.items():
                a = self.age(pid, y)
                for lid, v in ls.items():
                    x = pb[(lid, y)]
                    for i, k in enumerate(("outs", "k", "bb", "bf", "er")):
                        x[i] += v[k]
                    if a is not None:
                        x[6] += v["outs"] * a
                        x[7] += v["outs"]
        self.h_ctx = {k: self._h_ctx(v) for k, v in hb.items()}
        self.p_ctx = {k: self._p_ctx(v) for k, v in pb.items()}

    @staticmethod
    def ops(v: dict[str, float]) -> Optional[float]:
        ab, bb, hbp, sf = v["ab"], v["bb"], v["hbp"], v["sf"]
        if ab <= 0 or ab + bb + hbp + sf <= 0:
            return None
        tb = v["h"] + v["d"] + 2 * v["t"] + 3 * v["hr"]
        return (v["h"] + bb + hbp) / (ab + bb + hbp + sf) + tb / ab

    def _h_ctx(self, x: list[float]) -> dict[str, float]:
        v = dict(zip(("pa", "ab", "h", "d", "t", "hr", "bb", "hbp", "sf"), x[:9]))
        return {"ops": self.ops(v) or 0.0, "age": (x[9] / x[10]) if len(x) > 10 and x[10] else float("nan")}

    @staticmethod
    def _p_ctx(x: list[float]) -> dict[str, float]:
        outs, k, bb, bf, er = x[:5]
        return {"era": er * 27 / outs if outs else float("nan"), "kbb": (k - bb) / bf if bf else float("nan"),
                "age": (x[6] / x[7]) if len(x) > 7 and x[7] else float("nan")}

    def _status(self, data: dict[int, dict[int, tuple[float, float]]], minq: float) -> dict[int, dict[int, str]]:
        out: dict[int, dict[int, str]] = defaultdict(dict)
        ys = set(self.years)
        for pid, lines in data.items():
            for t in self.years:
                if t not in lines or lines[t][1] < minq:
                    continue
                win = [lines[y][0] for y in (t - 2, t - 1, t) if y in ys and y in lines and lines[y][1] >= minq]
                if len(win) < 2:
                    continue
                m = st.mean(win)
                out[pid][t] = "S" if m >= STAR else ("R" if m >= REG else "N")
        return out

    def stars(self, tier: str) -> dict[str, list[int]]:
        res: dict[str, list[int]] = {"H": [], "P": []}
        for k in ("H", "P"):
            for pid, ys in self.status[k].items():
                if pid in self.p and ys.get(self.last) == tier and (self.age(pid, self.last) or 99) <= 27 and self.typ(pid) == k:
                    res[k].append(pid)
        return res

    # -- per player-year lines ---------------------------------------------------------------------------------------------
    def primary(self, pid: int, y: int) -> Optional[tuple[int, dict[str, float]]]:
        """(level, line) of the player's largest-sample row in year y (PA for hitters, outs for pitchers)."""
        src, key = (self.pit, "outs") if self.typ(pid) == "P" else (self.bat, "pa")
        ls = src[pid].get(y) if pid in src else None
        if not ls:
            return None
        lid = max(ls, key=lambda i: ls[i][key])
        return self.level_of(None if lid == -1 else lid), ls[lid] | {"lid": float(lid)}

    def rel(self, pid: int, y: int) -> Optional[dict[str, float]]:
        """Level-year relative production and age at the primary row."""
        pr = self.primary(pid, y)
        if pr is None:
            return None
        lvl, v = pr
        lid = int(v["lid"])
        if self.typ(pid) == "H":
            c = self.h_ctx.get((lid, y))
            o = self.ops(v)
            if not c or not c["ops"] or o is None:
                return None
            return dict(level=lvl, vol=v["pa"], prod=o / c["ops"], ops=o, age_rel=(self.age(pid, y) or 0) - c["age"])
        c = self.p_ctx.get((lid, y))
        if not c or v["bf"] <= 0 or v["outs"] <= 0:
            return None
        kbb = (v["k"] - v["bb"]) / v["bf"]
        era = v["er"] * 27 / v["outs"]
        return dict(level=lvl, vol=v["outs"] / 3.0, prod=kbb - c["kbb"], kbb=kbb, era=era,
                    era_rel=(era / c["era"]) if c["era"] else float("nan"), age_rel=(self.age(pid, y) or 0) - c["age"])

    def seasons_of(self, pid: int) -> list[int]:
        ys = set(self.bat.get(pid, {})) | set(self.pit.get(pid, {}))
        return sorted(ys)

    def acquired(self, pid: int) -> str:
        p = self.p[pid]
        ys = self.seasons_of(pid)
        if p["draft_year"] > 0 and p["ov"] > 0:
            sa = (p["draft_year"] - p["by"]) if p["by"] else None
            return f"drafted {p['draft_year']} rd {p['rnd']} pk {p['pick']} (ov {p['ov']}), age {sa}"
        if not ys:
            return "not yet drafted or signed (draft-pool prospect), no stat rows"
        a = self.age(pid, ys[0])
        return f"undrafted / other; first stat row {ys[0] if ys else '-'} at age {a}"


def fmt(x: Any, d: int = 2) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def card(L: League, pid: int, snaps: dict[int, list[tuple[str, float, float]]], model: dict[str, dict[int, dict[str, Any]]]) -> str:
    p, k = L.p[pid], L.typ(pid)
    ys = L.seasons_of(pid)
    first: dict[int, tuple[int, int]] = {}
    best: dict[int, tuple[float, dict[str, float]]] = {}
    seas: dict[int, int] = defaultdict(int)
    for y in ys:
        for lid in (set(L.bat.get(pid, {}).get(y, {})) | set(L.pit.get(pid, {}).get(y, {}))):
            lvl = L.level_of(None if lid == -1 else lid)
            seas[lvl] += 1
            a = L.age(pid, y) or 0
            if lvl not in first or y < first[lvl][0]:
                first[lvl] = (y, a)
    for y in ys:
        for lid in (set(L.bat.get(pid, {}).get(y, {})) | set(L.pit.get(pid, {}).get(y, {}))):
            lvl = L.level_of(None if lid == -1 else lid)
            if lvl == 1:
                continue
            v = (L.bat if k == "H" else L.pit).get(pid, {}).get(y, {}).get(lid)
            if not v:
                continue
            vol = v["pa"] if k == "H" else v["outs"] / 3
            if lvl not in best or vol > best[lvl][0]:
                best[lvl] = (vol, v | {"lid": float(lid), "y": float(y)})
    lv_txt = "; ".join(f"{LV.get(l, 'Oth')} {first[l][1]}y x{seas[l]}" for l in sorted(first, reverse=True))
    bl: list[str] = []
    for l in sorted(best, reverse=True):
        vol, v = best[l]
        lid, y = int(v["lid"]), int(v["y"])
        if k == "H":
            o = L.ops(v)
            c = L.h_ctx.get((lid, y), {}).get("ops")
            bl.append(f"{LV.get(l, 'Oth')} {vol:.0f} PA OPS {fmt(o, 3)} ({fmt(o / c if o and c else None)}x lg)")
        else:
            kbb = (v["k"] - v["bb"]) / v["bf"] if v["bf"] else float("nan")
            era = v["er"] * 27 / v["outs"] if v["outs"] else float("nan")
            c = L.p_ctx.get((lid, y), {})
            bl.append(f"{LV.get(l, 'Oth')} {vol:.0f} IP K-BB {kbb * 100:.1f}% (lg {c.get('kbb', float('nan')) * 100:.1f}) ERA {era:.2f} ({fmt(era / c['era'] if c.get('era') else None)}x)")
    mlb = [y for y in ys if (-1 in L.bat.get(pid, {}).get(y, {})) or (-1 in L.pit.get(pid, {}).get(y, {}))]
    debut = L.age(pid, mlb[0]) if mlb else None
    minq = sc.MIN_PA if k == "H" else sc.MIN_IP
    fullw = next(((y, L.data[k][pid][y][0]) for y in sorted(L.data[k].get(pid, {})) if L.data[k][pid][y][1] >= minq), None)
    r = L.rat.get(pid)
    pers = "-" if r is None else f"WE {r['wrk_ethic']} INT {r['int_']} LEAD {r['lead']} Acc {r['acc']}"
    sn = snaps.get(pid, [])
    sn_txt = " ".join(f"{d[2:7]}:{c:.0f}/{e:.0f}" for d, c, e in sn) if sn else "none"
    mv = []
    for tag in ("head", "rows"):
        e = model[tag].get(pid)
        if e is None:
            mv.append(f"{tag}: no row")
        elif str(e["level"]) == "MLB":
            mv.append(f"{tag}: MLB-level at as-of (no prospect view)")
        else:
            mv.append(f"{tag}: FV {fmt(e['fv'], 0)} fvc {fmt(e['fv_continuous'], 1)} Star {fmt(e['star_pct'], 1)}% rank {e.get('rank', '-')}")
    return (f"| {p['name']} | {pid} | {k}/{p['pos']} | {L.acquired(pid)} | {lv_txt} | {' / '.join(bl) or '-'} | "
            f"MLB debut {debut}; first qualified yr {fullw[0] if fullw else '-'} WAR {fmt(fullw[1], 1) if fullw else '-'} | {pers} | {sn_txt} | {'; '.join(mv)} |")


def load_snaps(L: League) -> dict[int, list[tuple[str, float, float]]]:
    out: dict[int, list[tuple[str, float, float]]] = defaultdict(list)
    for r in L.conn.execute("SELECT player_id, snapshot_date, composite_score c, ceiling_score e FROM ratings_history ORDER BY snapshot_date"):
        if r["c"] is not None and r["e"] is not None:
            out[int(r["player_id"])].append((r["snapshot_date"], float(r["c"]), float(r["e"])))
    return out


def load_model(path: Path) -> dict[int, dict[str, Any]]:
    c = ro(path / "league.db")
    recs = {int(r["player_id"]): dict(r) for r in store.evaluation_records(c)}
    for kind in ("H", "P"):
        pool = [r for r in recs.values() if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
                and ((r["bucket"] in ("SP", "RP")) == (kind == "P"))]
        pool.sort(key=lambda r: store.prospect_rank_key(r["fv_continuous"], r["peak_war"]))
        for i, r in enumerate(pool, 1):
            r["rank"] = f"{i}/{len(pool)}"
    return recs


def asof_dir(root: str, lg: str) -> Path:
    return BASE / "scorecard" / root / "root" / "data" / lg


def cmd_cards(a: Any, Ls: dict[str, League]) -> None:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    summ = ["# Star trace-back: counts", "", "Stars: definition (ii) at the latest complete season, age <= 27 there. Regular: mean 2.0-4.2.", "",
            "| league | latest season | stars H | stars P | regulars H | regulars P |", "|---|---|---|---|---|---|"]
    for lg, label in LEAGUES:
        L = Ls[lg]
        st_, rg = L.stars("S"), L.stars("R")
        summ.append(f"| {label} | {L.last} | {len(st_['H'])} | {len(st_['P'])} | {len(rg['H'])} | {len(rg['P'])} |")
        snaps = load_snaps(L)
        model = {"head": load_model(asof_dir(a.head_asof, lg)), "rows": load_model(asof_dir(a.rows_asof, lg))}
        lines = [f"# {label}: young-star path cards (latest season {L.last}, stats history MLB {L.years[0]}-{L.years[-1]})", "",
                 "Level cells: first-appearance age and seasons per level. Best line per level = largest sample, with production against that "
                 "level-league-year average. Snapshots: `yymm:current/potential` composite from `ratings_history` (the only ratings history; "
                 "no snapshot is older than the earliest listed). Model view = stored evaluation at the as-of snapshot "
                 "(head = HEAD engine, rows = row engine). Personality and Acc are the latest ratings.", ""]
        for tier, nm in (("S", "Stars"), ("R", "Young regulars")):
            grp = L.stars(tier)
            for k, kn in (("H", "hitters"), ("P", "pitchers")):
                ids = sorted(grp[k], key=lambda p: -(L.data[k][p][L.last][0] if L.last in L.data[k][p] else 0))
                lines += [f"## {nm}: {kn} (n = {len(ids)})", "",
                          "| name | pid | type/pos | acquired | first age per level x seasons | best line per level | MLB | personality | snapshots | model view |",
                          "|---|---|---|---|---|---|---|---|---|---|"]
                lines += [card(L, p, snaps, model) for p in ids]
                lines.append("")
        (out / f"{lg}_paths.md").write_text("\n".join(lines) + "\n")
    (out / "counts.md").write_text("\n".join(summ) + "\n")
    print("\n".join(summ))


# ---------------------------------------------------------------------------
# Step 2: cohort and signals
# ---------------------------------------------------------------------------

def cohort(L: League, min_last_age: int = 24) -> list[dict[str, Any]]:
    first_milb = min(L.lvl and (y for p in L.bat.values() for y, ls in p.items() if any(i != -1 for i in ls)) or [L.years[0] + 1])
    first_milb = min((y for p in L.bat.values() for y, ls in p.items() if any(i != -1 for i in ls)), default=L.years[0] + 1)
    rows: list[dict[str, Any]] = []
    for pid, p in L.p.items():
        if p["by"] is None or p["pos"] is None:
            continue
        ys = L.seasons_of(pid)
        if not ys:
            continue
        drafted = p["draft_year"] > 0 and p["ov"] > 0
        if drafted and not p["dprim"]:
            continue                       # another league's draft (STATUS 3kk Step 1)
        E = p["draft_year"] if drafted else ys[0]
        if drafted and E < L.years[0] + 1:
            continue
        if not drafted and E < first_milb + 1:
            continue
        ea = E - p["by"]
        if ea > 21 or ea < 14 or L.last - p["by"] < min_last_age or E > L.last - 2:
            continue
        k = L.typ(pid)
        best = "N"
        age_s: Optional[int] = None
        age_r: Optional[int] = None
        for t, s in L.status[k].get(pid, {}).items():
            at = L.age(pid, t) or 99
            if at <= 27 and s == "S":
                age_s = at if age_s is None else min(age_s, at)
            if at <= 27 and s in ("S", "R"):
                age_r = at if age_r is None else min(age_r, at)
            if (L.age(pid, t) or 99) <= 27 and s == "S":
                best = "S"
            elif (L.age(pid, t) or 99) <= 27 and s == "R" and best != "S":
                best = "R"
        row: dict[str, Any] = dict(pid=pid, k=k, E=E, ea=ea, drafted=drafted, out=best, ageS=age_s, ageR=age_r, obs=L.last - p["by"], ov=p["ov"])
        ov = p["ov"]
        row["draft"] = "undrafted" if not drafted else ("pk1-30" if ov <= 30 else "pk31-100" if ov <= 100 else "pk101-300" if ov <= 300 else "pk301+")
        row["entry"] = "<=17" if ea <= 17 else str(ea)
        for age in (19, 20, 21):
            y = p["by"] + age
            r = L.rel(pid, y) if y <= L.last else None
            vmin = MIN_PA_SIG if k == "H" else MIN_IP_SIG
            if r is not None and r["vol"] >= vmin:
                cuts = (1.10, 0.95) if k == "H" else (0.05, -0.02)
                band = "hi" if r["prod"] >= cuts[0] else ("mid" if r["prod"] >= cuts[1] else "lo")
                row[f"prod{age}"] = f"{band}|{'AA+' if r['level'] <= 3 else 'A-'}"
                row[f"relage{age}"] = "young" if r["age_rel"] <= -1.5 else ("old" if r["age_rel"] >= 1.5 else "peer")
            if y <= L.last:
                vol = 0.0
                for lid, v in (L.bat if k == "H" else L.pit).get(pid, {}).get(y, {}).items():
                    vol += v["pa"] if k == "H" else v["outs"] / 3.0
                hi = (400, 200) if k == "H" else (100, 40)
                row[f"pt{age}"] = "none" if vol == 0 else ("full" if vol >= hi[0] else "part" if vol >= hi[1] else "cup")
        r_ = L.rat.get(pid)
        if r_ is not None:
            row["we"], row["int"], row["acc"] = r_["wrk_ethic"], r_["int_"], r_["acc"]
        rows.append(row)
    return rows


SIGNALS = ["draft", "entry", "prod19", "prod20", "prod21", "relage19", "relage20", "relage21", "pt19", "pt20", "pt21", "we", "int", "acc"]
NOTE = {"draft": "draft slot band (overall pick)", "entry": "age at entry (draft year or first stat row)",
        "prodNN": "level-adjusted production at age NN, band | level group; min PA 150 / IP 40",
        "relageNN": "age vs the PA/IP-weighted mean age of the player's level-league-year at NN",
        "ptNN": "playing time at NN (hitters PA full>=400 part>=200; pitchers IP full>=100 part>=40)",
        "we": "work ethic (latest ratings)", "int": "intelligence (latest ratings)", "acc": "scouting accuracy (latest ratings)"}


def loss(ps: list[float], ys: list[int]) -> float:
    e = 1e-6
    return -sum(math.log(max(e, p if y else 1 - p)) for p, y in zip(ps, ys)) / len(ys)


def table_fit(rows: list[dict[str, Any]], sig: str, tgt: set[str]) -> tuple[float, dict[str, tuple[int, int]]]:
    x = sum(1 for r in rows if r["out"] in tgt)
    base = (x + 0.5) / (len(rows) + 1)
    cells: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        if sig in r:
            c = cells[r[sig]]
            c[0] += 1
            c[1] += 1 if r["out"] in tgt else 0
    return base, {k: (v[0], v[1]) for k, v in cells.items()}


def holdout(train: list[dict[str, Any]], test: list[dict[str, Any]], sig: str, tgt: set[str], baseline: Optional[list[str]] = None) -> Optional[tuple[float, float, int]]:
    """(log loss of the base rate, log loss of the band table or baseline+signal table, n test)."""
    base, cells = table_fit(train, sig, tgt)
    if baseline is None:
        sub = [r for r in test if sig in r and r[sig] in cells]
        if len(sub) < 30:
            return None
        ys = [1 if r["out"] in tgt else 0 for r in sub]
        pm = [(cells[r[sig]][1] + K_SHRINK * base) / (cells[r[sig]][0] + K_SHRINK) for r in sub]
        return loss([base] * len(sub), ys), loss(pm, ys), len(sub)
    # baseline table over the baseline keys; the augmented table refines each baseline cell by the signal
    bk = lambda r: tuple(r[b] for b in baseline)  # noqa: E731
    bc: dict[Any, list[int]] = defaultdict(lambda: [0, 0])
    sc_: dict[Any, list[int]] = defaultdict(lambda: [0, 0])
    for r in train:
        if sig in r:
            hit = 1 if r["out"] in tgt else 0
            bc[bk(r)][0] += 1
            bc[bk(r)][1] += hit
            sc_[(bk(r), r[sig])][0] += 1
            sc_[(bk(r), r[sig])][1] += hit
    sub = [r for r in test if sig in r]
    if len(sub) < 30:
        return None
    ys, p0, p1 = [], [], []
    for r in sub:
        n0, x0 = bc.get(bk(r), (0, 0))
        pb = (x0 + K_SHRINK * base) / (n0 + K_SHRINK)
        n1, x1 = sc_.get((bk(r), r[sig]), (0, 0))
        ys.append(1 if r["out"] in tgt else 0)
        p0.append(pb)
        p1.append((x1 + K_SHRINK * pb) / (n1 + K_SHRINK))
    return loss(p0, ys), loss(p1, ys), len(sub)


def cmd_signals(a: Any, Ls: dict[str, League]) -> None:
    out = Path(a.out)
    coh = {lg: cohort(Ls[lg]) for lg, _ in LEAGUES}
    md = ["# Star trace-back: signals against cohort base rates", "",
          "Cohort: drafted (draft year >= first stats year + 1, overall pick known) or undrafted with a first stat row after the first minor-league "
          "season, entry age 14-21, at least 2 seasons before the latest complete season, and age >= 24 at that season (they could have reached "
          "23+). Only players with at least one stat row are included: a draftee with no stat rows never entered pro ball here. Outcome: best "
          "status in any season at age <= 27 (S = star (ii), R = regular, N = neither); players aged 24-26 at the end are right-censored, so "
          "base rates are lower bounds. Signals are measured at entry or at fixed ages 19-21, never after the outcome season they predict, except "
          "personality and Acc, which are the latest ratings (retired players have none: coverage shown). "
          "Draft information coverage is in the cohort table.", "",
          "## Cohort", "", "| league | type | n | entry years | drafted share | stars | regulars | neither | MiLB stats from |", "|---|---|---|---|---|---|---|---|---|"]
    for lg, label in LEAGUES:
        for k in ("H", "P"):
            rs = [r for r in coh[lg] if r["k"] == k]
            ey = (min(r["E"] for r in rs), max(r["E"] for r in rs)) if rs else ("-", "-")
            mb = min((y for p in Ls[lg].bat.values() for y, ls in p.items() if any(i != -1 for i in ls)), default="-")
            md.append(f"| {label} | {k} | {len(rs)} | {ey[0]}-{ey[1]} | {sum(1 for r in rs if r['drafted']) / max(1, len(rs)):.0%} | "
                      f"{sum(1 for r in rs if r['out'] == 'S')} | {sum(1 for r in rs if r['out'] == 'R')} | {sum(1 for r in rs if r['out'] == 'N')} | {mb} |")
    md += ["", "## P(outcome | band) beside the cohort base rate", "",
           "S = P(star); SR = P(star or regular). Lift = band rate / base rate. 90% Wilson interval. Bands with n < 15 are shown but not read.", ""]
    for lg, label in LEAGUES:
        for k in ("H", "P"):
            rs = [r for r in coh[lg] if r["k"] == k]
            if not rs:
                continue
            bs, bsr = sum(1 for r in rs if r["out"] == "S"), sum(1 for r in rs if r["out"] in ("S", "R"))
            md += [f"### {label} {k}: n {len(rs)}, base S {bs / len(rs):.3%} ({bs}), base SR {bsr / len(rs):.2%} ({bsr})", "",
                   "| signal | band | n | S | S 90% CI | S lift | SR | SR 90% CI | SR lift |", "|---|---|---|---|---|---|---|---|---|"]
            for sig in SIGNALS:
                cells: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
                for r in rs:
                    if sig in r:
                        c = cells[r[sig]]
                        c[0] += 1
                        c[1] += r["out"] == "S"
                        c[2] += r["out"] in ("S", "R")
                for b in sorted(cells):
                    n, s, sr = cells[b]
                    lo, hi = wilson(s, n)
                    lo2, hi2 = wilson(sr, n)
                    md.append(f"| {sig} | {b} | {n} | {s / n:.2%} ({s}) | {lo:.1%}-{hi:.1%} | {s / n / (bs / len(rs)) if bs else float('nan'):.1f} | "
                              f"{sr / n:.1%} ({sr}) | {lo2:.0%}-{hi2:.0%} | {sr / n / (bsr / len(rs)) if bsr else float('nan'):.2f} |")
            md.append("")
    # hold-out
    md += ["## Hold-out: fit the band table on one league, score the other (log loss per player; lower is better)", "",
           "Band rates are shrunk toward the training league's base rate (k = 10). `gain` = base-rate loss minus band-table loss on the test league "
           "(positive = the signal helps). A signal holds only if the gain is positive in both vMLB->PPL and PPL->vMLB. eMLB is reference "
           "(vMLB->eMLB, eMLB->vMLB). PPL's draft record starts in 1949 and its minor-league stats in 1949, so its cohort is small (see the cohort "
           "table: 3 hitter and pitcher stars in total); the PPL pair is run as required but has almost no positives to score. The eMLB pair is "
           "the operative second test and is labelled reference.", ""]
    res: dict[tuple[str, str, str], list[tuple[str, float, int]]] = defaultdict(list)
    pairs = (("vmlb", "ppl"), ("ppl", "vmlb"), ("vmlb", "emlb"), ("emlb", "vmlb"))
    for k in ("H", "P"):
        for tname, tgt in (("S", {"S"}), ("SR", {"S", "R"})):
            md += [f"### {k}, outcome {tname}", "", "| signal | vMLB->PPL gain (n) | PPL->vMLB gain (n) | holds (PPL pair) | vMLB->eMLB (ref) | eMLB->vMLB (ref) | holds (eMLB pair) |", "|---|---|---|---|---|---|---|"]
            for sig in SIGNALS:
                cells_ = []
                gains: list[Optional[float]] = []
                for tr, te in pairs:
                    h = holdout([r for r in coh[tr] if r["k"] == k], [r for r in coh[te] if r["k"] == k], sig, tgt)
                    gains.append(None if h is None else h[0] - h[1])
                    cells_.append("n/a" if h is None else f"{h[0] - h[1]:+.5f} ({h[2]})")
                holds = gains[0] is not None and gains[1] is not None and gains[0] > 0 and gains[1] > 0
                holdse = gains[2] is not None and gains[3] is not None and gains[2] > 0 and gains[3] > 0
                md.append(f"| {sig} | {cells_[0]} | {cells_[1]} | {'**yes**' if holds else 'no'} | {cells_[2]} | {cells_[3]} | {'**yes**' if holdse else 'no'} |")
                if holds or holdse:
                    res[(k, tname, sig)] = [("ppl", float(holds), 0), ("emlb", float(holdse), 0)]
            md.append("")
    md += ["## Do the holding signals add over the baseline (draft band x entry age)?", "",
           "Potential and current composite at entry cannot serve as the baseline: ratings history starts 2033 (vMLB, eMLB) and 1953 (PPL), so no "
           "cohort member who has finished developing has a snapshot from entry. The baseline is the draft band x entry age table instead. "
           "Same hold-out; `add` = baseline loss minus (baseline + signal) loss.", "",
           "| type | outcome | signal | vMLB->PPL add | PPL->vMLB add | vMLB->eMLB add (ref) | eMLB->vMLB add (ref) | adds (eMLB pair) |", "|---|---|---|---|---|---|---|---|"]
    for (k, tname, sig) in sorted(res):
        if sig in ("draft", "entry"):
            continue
        tgt = {"S"} if tname == "S" else {"S", "R"}
        add = []
        for tr, te in (("vmlb", "ppl"), ("ppl", "vmlb"), ("vmlb", "emlb"), ("emlb", "vmlb")):
            h = holdout([r for r in coh[tr] if r["k"] == k], [r for r in coh[te] if r["k"] == k], sig, tgt, ["draft", "entry"])
            add.append(None if h is None else h[0] - h[1])
        ok = all(x is not None and x > 0 for x in add[2:])
        md.append(f"| {k} | {tname} | {sig} | " + " | ".join("n/a" if x is None else f"{x:+.5f}" for x in add) + f" | {'**yes**' if ok else 'no'} |")
    md += ["", "## Signal definitions", ""] + [f"* `{k}`: {v}" for k, v in NOTE.items()]
    (out / "signals.md").write_text("\n".join(md) + "\n")
    json.dump({f"{k}|{t}|{s}": v for (k, t, s), v in res.items()}, open(out / "holding.json", "w"), indent=1)
    print("wrote signals.md; holding signals:", sorted(res))


# ---------------------------------------------------------------------------
# Step 3: model view
# ---------------------------------------------------------------------------

def cmd_model(a: Any, Ls: dict[str, League]) -> None:
    out = Path(a.out)
    md = ["# Star trace-back: did the stored model see the stars coming?", "",
          "As-of snapshots: HEAD engine (`" + a.head_asof + "`) and the row engine (`" + a.rows_asof + "`), built on the frozen as-of copies. "
          "Stars: definition (ii) at the latest complete season of the golden copy, age <= 27 there; the as-of snapshot is "
          "1.5-2 seasons earlier, so stars whose as-of row is already MLB-level have no prospect view and are counted separately. "
          "Comparison group: every other prospect of the same type (stat confidence < 0.5, age <= 25) with the same FV tier at the as-of "
          "snapshot and age within one year. 'If it works' is as stored in each as-of build (HEAD stores the median of the non-bust outcomes, "
          "the row engine P75 floored at FV).", ""]
    ana: list[str] = []
    for lg, label in LEAGUES:
        L = Ls[lg]
        asd = ro(asof_dir(a.head_asof, lg) / "league.db")
        md += [f"## {label}", ""]
        for k, kn in (("H", "hitters"), ("P", "pitchers")):
            for tier, tn in (("S", "stars"), ("R", "young regulars")):
                stars = L.stars(tier)[k]
                for tag, root in (("HEAD", a.head_asof), ("rows", a.rows_asof)):
                    recs = load_model(asof_dir(root, lg))
                    prosp = {p: r for p, r in recs.items() if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
                             and ((r["bucket"] in ("SP", "RP")) == (k == "P"))}
                    sp = [p for p in stars if p in prosp]
                    mlb_lvl = [p for p in stars if p in recs and p not in prosp]
                    nos = len(stars) - len(sp) - len(mlb_lvl)
                    both = set(L.stars('S')[k]) | set(L.stars('R')[k])
                    ns = [p for p in prosp if p not in both]
                    md += [f"### {label} {kn}, {tag}: {len(stars)} {tn}; {len(sp)} with a prospect-era row, {len(mlb_lvl)} already MLB-level / not prospects at the as-of, {nos} no row", ""]
                    if not sp:
                        md.append("None of them had a prospect view at the as-of snapshot.\n")
                        continue
                    def share(f: Any) -> str:
                        return f"{sum(1 for p in sp if f(prosp[p])) / len(sp):.0%} ({sum(1 for p in sp if f(prosp[p]))}/{len(sp)})"
                    allns = ns
                    ms = st.mean([prosp[p]["star_pct"] or 0 for p in sp])
                    mn = st.mean([prosp[p]["star_pct"] or 0 for p in allns]) if allns else float("nan")
                    md += [f"* {tn} graded FV >= 55: {share(lambda r: r['fv'] >= 55)}; >= 50: {share(lambda r: r['fv'] >= 50)}; < 45: {share(lambda r: r['fv'] < 45)}. "
                           f"Non-stars FV >= 50: {sum(1 for p in allns if prosp[p]['fv'] >= 50) / max(1, len(allns)):.1%} of {len(allns)}.",
                           f"* Mean Star % {tn} {ms:.1f} vs all other prospects {mn:.2f}.", "",
                           "| player | as-of age | FV | fv_cont | Star % | If it works | rank | same-tier non-stars: n, mean Star % |", "|---|---|---|---|---|---|---|---|"]
                    for p in sorted(sp, key=lambda p: -(prosp[p]["fv_continuous"] or 0)):
                        r = prosp[p]
                        grp = [q for q in allns if prosp[q]["fv"] == r["fv"] and abs((prosp[q]["age"] or 0) - (r["age"] or 0)) <= 1]
                        gm = st.mean([prosp[q]["star_pct"] or 0 for q in grp]) if grp else float("nan")
                        md.append(f"| {L.p[p]['name']} ({p}) | {r['age']} | {r['fv']} | {r['fv_continuous']:.1f} | {fmt(r['star_pct'], 1)} | "
                                  f"{fmt(r['fv_if_works'], 1)} | {r['rank']} | {len(grp)}, {gm:.2f} |")
                    md.append("")
    # Griffin analogues
    glg, gpid = GRIFFIN
    G = Ls[glg]
    gs = ro(asof_dir(a.head_asof, glg) / "league.db")
    gr = gs.execute("SELECT composite_score c, ceiling_score e, acc FROM latest_ratings WHERE player_id=?", (gpid,)).fetchone()
    gcur = G.conn.execute("SELECT composite_score c, ceiling_score e, acc FROM latest_ratings WHERE player_id=?", (gpid,)).fetchone()
    gage = G.age(gpid, G.cur)
    md += ["## Griffin's nearest analogues among the stars", "",
           f"Griffin (eMLB {gpid}): {G.p[gpid]['name']}, {G.acquired(gpid)}; current ratings snapshot {gcur['c']:.0f}/{gcur['e']:.0f} (Acc {gcur['acc']}) at age {gage}. "
           "Stars carry composite/potential from every ratings snapshot of the golden copy (ratings history is 1.5-2.5 years deep) and "
           "from the as-of copy. Distance = sqrt(((age-18)/1)^2 + ((current-42)/5)^2 + ((potential-73)/5)^2) over every star snapshot taken at "
           "age <= 23; the 8 nearest are shown, with the star's path card in `<league>_paths.md`.", ""]
    cands: list[tuple[float, str, int, str, int, float, float]] = []
    for lg, label in LEAGUES:
        L = Ls[lg]
        snaps = load_snaps(L)
        for k in ("H",):
            for pid in L.stars("S")[k] + L.stars("R")[k]:
                for d, c, e in snaps.get(pid, []):
                    y = int(d[:4])
                    age = L.age(pid, y)
                    if age is None or age > 23:
                        continue
                    dist = math.sqrt(((age - 18) / 1.0) ** 2 + ((c - 42) / 5) ** 2 + ((e - 73) / 5) ** 2)
                    cands.append((dist, label, pid, d, age, c, e))
    cands.sort()
    seen: set[tuple[str, int]] = set()
    md += ["| distance | league | player | tier | snapshot | age | current | potential | acquired |", "|---|---|---|---|---|---|---|---|---|"]
    n = 0
    for dist, label, pid, d, age, c, e in cands:
        if (label, pid) in seen:
            continue
        seen.add((label, pid))
        lg = next(l for l, lb in LEAGUES if lb == label)
        L = Ls[lg]
        tier = "star" if pid in L.stars("S")["H"] else "regular"
        md.append(f"| {dist:.1f} | {label} | {L.p[pid]['name']} ({pid}) | {tier} | {d} | {age} | {c:.0f} | {e:.0f} | {L.acquired(pid)} |")
        n += 1
        if n >= 8:
            break
    if not cands:
        md.append("| - | no star or regular has a snapshot at age <= 23 | | | | | | | |")
    # Griffin's own stats-and-acquisition signals for the comparison
    md += ["", "Griffin's own signals in the cohort terms: " + G.acquired(gpid) + ". Seasons: "
           + ", ".join(f"{y} age {G.age(gpid, y)} {fmt((G.rel(gpid, y) or {}).get('prod'))}x/{LV.get((G.rel(gpid, y) or {}).get('level', 9), 'Oth')}" for y in G.seasons_of(gpid)) + "."]
    (out / "model_view.md").write_text("\n".join(md) + "\n")
    print("wrote model_view.md")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="golden-hp5")
    ap.add_argument("--head-asof", default="new18h")
    ap.add_argument("--rows-asof", default="hp5asof")
    ap.add_argument("--out", default=str(BASE / "startrace"))
    ap.add_argument("--sections", nargs="*", default=["cards", "signals", "model"])
    a = ap.parse_args()
    Ls = {lg: League(a.gold, lg) for lg, _ in LEAGUES}
    for s in a.sections:
        {"cards": cmd_cards, "signals": cmd_signals, "model": cmd_model}[s](a, Ls)


if __name__ == "__main__":
    main()
