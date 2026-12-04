#!/usr/bin/env python3
"""Pitcher run spine research (Phase A, item 1): how well do ratings predict K%, BB%, HR%, BABIP, FIP and RA9?

Unit: MLB pitcher-season (>= MIN_BF batters faced) with the ratings of the end-of-season snapshot. Per
league-season WLS (weights = batters faced); coefficients per rating point on the 20-80 scale; held-out R2
fits on one league-season and scores the others. Read-only on frozen baselines.

    python3 scripts/research/pitcher_spine.py [table ...]    tables: coef, heldout, redundancy, arsenal, role
"""
from __future__ import annotations

import sys
from typing import Any, Callable, Sequence

import pitcher_common as pc

SEASONS = list(pc.SEASON_SNAPSHOT)
PRIMARY = [k for k in SEASONS if k[0] != "emlb"]


def rates(r: dict[str, Any]) -> dict[str, float]:
    bf, ip = r["s_bf"], r["s_ip"]
    ab, k, hra = r["s_ab"], r["s_k"], r["s_hra"]
    bip = ab - k - hra + r["s_sf"]
    return {
        "K": r["s_k"] / bf, "BB": r["s_bb"] / bf, "HR": hra / bf,
        "BABIP": (r["s_ha"] - hra) / bip if bip > 0 else float("nan"),
        "RA9": r["s_r"] * 9 / ip if ip else float("nan"),
        "FIPraw": (13 * hra + 3 * (r["s_bb"] + r["s_hp"]) - 2 * k) / ip if ip else float("nan"),
        "GB": r["s_gb"] / max(1, r["s_gb"] + r["s_fb"]),
    }


def dataset(key: tuple[str, int], min_bf: int = 100) -> list[dict[str, Any]]:
    out = []
    for r in pc.pitcher_seasons(*key, min_bf=min_bf):
        if any(r.get(c) is None for c in ("stf", "mov", "ctrl")):
            continue
        r.update(rates(r))
        r["mvt"] = r["hra"] if r.get("hra") else r["mov"]       # the engine's movement tool: HRA when the league has it
        r["SP"] = 1.0 if r["s_gs"] >= 0.5 * r["s_g"] else 0.0
        r["w"] = float(r["s_bf"])
        out.append(r)
    return out


def fit(rows: Sequence[dict[str, Any]], y: str, xs: Sequence[str]):
    rr = [r for r in rows if all(r.get(c) is not None for c in xs) and r[y] == r[y]]
    return pc.wls([[r[c] for c in xs] for r in rr], [r[y] for r in rr], [r["w"] for r in rr]), rr


def table_coef() -> None:
    print("\n## Per-league-season WLS: outcome on stuff / movement / control (per rating point; weights = BF)")
    print("| league-season | n | y | stf | mov | ctrl | R2 |")
    print("|---|---|---|---|---|---|---|")
    for key in SEASONS:
        rows = dataset(key)
        for y in ("K", "BB", "HR", "BABIP", "FIPraw", "RA9"):
            (b, se), rr = fit(rows, y, ["stf", "mov", "ctrl"])
            pr = [pc.predict(b, [r["stf"], r["mov"], r["ctrl"]]) for r in rr]
            f = lambda i: f"{b[i]*100 if y in ('K','BB','HR','BABIP') else b[i]:+.3f} ({se[i]*100 if y in ('K','BB','HR','BABIP') else se[i]:.3f})"
            print(f"| {key[0]} {key[1]} | {len(rr)} | {y}{' (pct pts)' if y in ('K','BB','HR','BABIP') else ''} | {f(1)} | {f(2)} | {f(3)} | {pc.r2([r[y] for r in rr], pr, [r['w'] for r in rr]):.3f} |")


def table_ext() -> None:
    print("\n## Adding the extended ratings (hra, pbabip) where the league has them")
    print("| league-season | y | stf | mov | ctrl | hra | pbabip | R2 base | R2 +hra,pbabip |")
    print("|---|---|---|---|---|---|---|---|---|")
    for key in SEASONS:
        if key[0] == "emlb":
            continue
        rows = dataset(key)
        for y in ("K", "BB", "HR", "BABIP", "FIPraw", "RA9"):
            (b0, _), rr = fit(rows, y, ["stf", "mov", "ctrl"])
            p0 = [pc.predict(b0, [r["stf"], r["mov"], r["ctrl"]]) for r in rr]
            (b, se), rr = fit(rows, y, ["stf", "mov", "ctrl", "hra", "pbabip"])
            p1 = [pc.predict(b, [r[c] for c in ("stf", "mov", "ctrl", "hra", "pbabip")]) for r in rr]
            sc = 100 if y in ("K", "BB", "HR", "BABIP") else 1
            cells = " | ".join(f"{b[i]*sc:+.3f} ({se[i]*sc:.3f})" for i in range(1, 6))
            ys, ws = [r[y] for r in rr], [r["w"] for r in rr]
            print(f"| {key[0]} {key[1]} | {y} | {cells} | {pc.r2(ys, [pc.predict(b0, [r['stf'], r['mov'], r['ctrl']]) for r in rr], ws):.3f} | {pc.r2(ys, p1, ws):.3f} |")


def table_heldout() -> None:
    print("\n## Held-out R2: fit on one league-season, score each other (outcome centred per league-season, so only slopes transfer)")
    for y in ("K", "BB", "HR", "BABIP", "FIPraw", "RA9"):
        for xs in (["stf", "mov", "ctrl"], ["stf", "mov", "ctrl", "hra", "pbabip"]):
            if "hra" in xs and y in ():
                continue
            print(f"\n{y} ~ {'+'.join(xs)}")
            hdr = [k for k in SEASONS if "hra" not in xs or k[0] != "emlb"]
            print("| fit \\ score | " + " | ".join(f"{k[0]}{k[1]}" for k in hdr) + " |")
            print("|---|" + "---|" * len(hdr))
            data = {k: dataset(k) for k in hdr}
            for a in hdr:
                (b, _), _ = fit(data[a], y, xs)
                cells = []
                for s in hdr:
                    rr = [r for r in data[s] if r[y] == r[y]]
                    ys = [r[y] for r in rr]
                    ws = [r["w"] for r in rr]
                    pr = [pc.predict(b, [r[c] for c in xs]) for r in rr]
                    mw = sum(w * v for w, v in zip(ws, ys)) / sum(ws)
                    mp = sum(w * v for w, v in zip(ws, pr)) / sum(ws)
                    cells.append(f"{pc.r2(ys, [p - mp + mw for p in pr], ws):.3f}")
                print(f"| {a[0]}{a[1]} | " + " | ".join(cells) + " |")


def arsenal(r: dict[str, Any]) -> dict[str, float]:
    v = sorted([r[c] for c in pc.PITCH_COLS if r.get(c) is not None], reverse=True)
    v += [20.0] * (5 - len(v))
    return {"n45": float(sum(x >= 45 for x in v)), "n50": float(sum(x >= 50 for x in v)), "n_any": float(len([c for c in pc.PITCH_COLS if r.get(c) is not None])),
            "p1": v[0], "p2": v[1], "p3": v[2], "p4": v[3], "top3": sum(v[:3]) / 3, "p3_4": (v[2] + v[3]) / 2,
            "best_minus_stf": v[0] - r["stf"]}


def table_arsenal() -> None:
    """Does anything about the arsenal / velocity / stamina add to K%, BB%, HR%, RA9 beyond stuff, movement, control?"""
    print("\n## Extra predictors beyond stf, mov, ctrl: coefficient (se) per league-season; held-out error removed (pooled, fit on the other league-seasons)")
    extras = ["n45", "n50", "n_any", "p1", "p3", "p4", "top3", "vel", "stm", "SP"]
    data = {}
    for k in SEASONS:
        rows = dataset(k)
        for r in rows:
            r.update(arsenal(r))
        data[k] = rows
    for y in ("K", "BB", "HR", "FIPraw", "RA9"):
        sc = 100 if y in ("K", "BB", "HR") else 1
        print(f"\n### {y}{' (pct pts)' if sc == 100 else ''}")
        print("| extra | " + " | ".join(f"{k[0]}{k[1]}" for k in SEASONS) + " | held-out R2 gain (mean of leave-one-season-out) |")
        print("|---|" + "---|" * (len(SEASONS) + 1))
        for ex in extras:
            cells = []
            gains = []
            for k in SEASONS:
                rows = [r for r in data[k] if r.get(ex) is not None]
                if len(rows) < 60:
                    cells.append("n<60")
                    continue
                (b, se), rr = fit(rows, y, ["stf", "mov", "ctrl", ex])
                cells.append(f"{b[4]*sc:+.3f} ({se[4]*sc:.3f})")
            for k in SEASONS:
                train = [r for kk in SEASONS if kk != k for r in _center(data[kk], [y, "stf", "mov", "ctrl", ex]) if r.get(ex) is not None]
                test = [r for r in _center(data[k], [y, "stf", "mov", "ctrl", ex]) if r.get(ex) is not None]
                if len(train) < 100 or len(test) < 60:
                    continue
                (b0, _), _ = fit(train, y, ["stf", "mov", "ctrl"])
                (b1, _), _ = fit(train, y, ["stf", "mov", "ctrl", ex])
                ys, ws = [r[y] for r in test], [r["w"] for r in test]
                gains.append(pc.r2(ys, [pc.predict(b1, [r[c] for c in ("stf", "mov", "ctrl", ex)]) for r in test], ws)
                             - pc.r2(ys, [pc.predict(b0, [r[c] for c in ("stf", "mov", "ctrl")]) for r in test], ws))
            print(f"| {ex} | " + " | ".join(cells) + f" | {sum(gains)/len(gains):+.4f} |" if gains else f"| {ex} | " + " | ".join(cells) + " | — |")


def _center(rows: Sequence[dict[str, Any]], cols: Sequence[str]) -> list[dict[str, Any]]:
    """Copy of the rows with the columns centred on the league-season weighted mean (only slopes transfer)."""
    rr = [r for r in rows if all(r.get(c) is not None and r[c] == r[c] for c in cols)]
    sw = sum(r["w"] for r in rr)
    mu = {c: sum(r["w"] * r[c] for r in rr) / sw for c in cols}
    return [{**r, **{c: r[c] - mu[c] for c in cols}} for r in rr]


def legacy_weights(league: str) -> dict[str, Any]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.evaluation_engine import resolve_tool_weights
    ctx = load_evaluation_context(pc.ROOT / "data" / "baselines" / pc.BASELINE / "frozen" / league)
    return resolve_tool_weights(ctx.tool_weights)


def legacy_composite(r: dict[str, Any], weights: dict[str, Any]) -> float:
    """Today's grade-space tool-only pitcher composite for a pitcher-season (the engine's own inputs and function)."""
    from statsplusplus.data.evaluation_engine import _extract_arsenal, _extract_pitcher_tools
    from statsplusplus.evaluation.composite import compute_composite_pitcher
    ident = lambda v: v
    role = "SP" if r["SP"] else "RP"
    tools = _extract_pitcher_tools(r, ident)
    arsenal = _extract_arsenal(r, ident)
    tf = (weights.get("tool_transforms") or {}).get(role)
    return float(compute_composite_pitcher(tools, weights["pitcher"].get(role, weights["pitcher"]["SP"]), arsenal, r.get("stm") or 50, role, tf))


def war_dataset(key: tuple[str, int], min_ip: float = 40.0) -> list[dict[str, Any]]:
    """Pitcher-seasons with the app's blended WAR per 9 IP, the existing composite and the spine inputs."""
    weights = legacy_weights(key[0])
    comp = {}
    conn = pc.conn_for(key[0])
    for pid, c in conn.execute("SELECT player_id, composite_score FROM ratings_history WHERE snapshot_date = ?", (pc.SEASON_SNAPSHOT[key],)):
        comp[int(pid)] = c
    conn.close()
    out = []
    for r in dataset(key, min_bf=int(min_ip * 4.3)):
        if r["s_ip"] < min_ip:
            continue
        r["wblend9"] = (r["s_war"] + r["s_ra9war"]) / 2 / (r["s_ip"] / 9)
        r["w"] = r["s_ip"]
        r["comp"] = comp.get(r["pid"])
        r["legacy"] = legacy_composite(r, weights)
        out.append(r)
    return out


def table_war() -> None:
    """Out-of-sample prediction of the app's blended WAR per 9 IP: existing composite vs ratings vs the K/BB/HR component spine."""
    print("\n## Held-out R2 of WAR per 9 IP (blend of war and ra9war), IP-weighted; fit on the other league-seasons of the SAME league, slopes only (intercept re-centred on the scored season)")
    print("| scored | n | composite (linear) | stf+mov+ctrl | spine (K,BB,HR -> FIP -> WAR) | stf+mov+ctrl+SP | composite RMSE (war/9) | spine RMSE |")
    print("|---|---|---|---|---|---|---|---|")
    data = {k: war_dataset(k) for k in SEASONS}
    for k in SEASONS:
        same = [kk for kk in SEASONS if kk != k and kk[0] == k[0]] or [kk for kk in SEASONS if kk != k and kk[0] != "emlb"]
        test = list(data[k])
        res = {}
        for name, xs in (("comp", ["legacy"]), ("tools", ["stf", "mvt", "ctrl"]), ("tools_sp", ["stf", "mvt", "ctrl", "SP"])):
            train = [r for kk in same for r in data[kk]]
            (b, _), _ = fit(train, "wblend9", xs)
            pr = [pc.predict(b, [r[c] for c in xs]) for r in test]
            ys, ws = [r["wblend9"] for r in test], [r["w"] for r in test]
            mp = sum(w * p for w, p in zip(ws, pr)) / sum(ws)
            my = sum(w * y for w, y in zip(ws, ys)) / sum(ws)
            pr = [p - mp + my for p in pr]
            res[name] = (pc.r2(ys, pr, ws), (sum(w * (y - p) ** 2 for w, y, p in zip(ws, ys, pr)) / sum(ws)) ** 0.5)
        # spine: components -> FIPraw (observed weights) -> wblend9
        train = [r for kk in same for r in data[kk]]
        comp_fits = {y: fit(train, y, ["stf", "mvt", "ctrl"])[0][0] for y in ("K", "BB", "HR")}
        fip_train = [{**r, "xK": pc.predict(comp_fits["K"], [r["stf"], r["mvt"], r["ctrl"]]), "xBB": pc.predict(comp_fits["BB"], [r["stf"], r["mvt"], r["ctrl"]]),
                      "xHR": pc.predict(comp_fits["HR"], [r["stf"], r["mvt"], r["ctrl"]])} for r in train]
        for r in fip_train:
            r["xFIP"] = 13 * r["xHR"] * 4.3 + 3 * r["xBB"] * 4.3 - 2 * r["xK"] * 4.3      # per IP, ~4.3 BF per IP
        (bs, _), _ = fit(fip_train, "wblend9", ["xFIP"])
        pr = []
        for r in test:
            xk, xbb, xhr = (pc.predict(comp_fits[y], [r["stf"], r["mvt"], r["ctrl"]]) for y in ("K", "BB", "HR"))
            pr.append(pc.predict(bs, [13 * xhr * 4.3 + 3 * xbb * 4.3 - 2 * xk * 4.3]))
        ys, ws = [r["wblend9"] for r in test], [r["w"] for r in test]
        mp = sum(w * p for w, p in zip(ws, pr)) / sum(ws)
        my = sum(w * y for w, y in zip(ws, ys)) / sum(ws)
        pr = [p - mp + my for p in pr]
        res["spine"] = (pc.r2(ys, pr, ws), (sum(w * (y - p) ** 2 for w, y, p in zip(ws, ys, pr)) / sum(ws)) ** 0.5)
        print(f"| {k[0]}{k[1]} | {len(test)} | {res['comp'][0]:.3f} | {res['tools'][0]:.3f} | {res['spine'][0]:.3f} | {res['tools_sp'][0]:.3f} | {res['comp'][1]:.3f} | {res['spine'][1]:.3f} |")


def milb_dataset(key: tuple[str, int], min_bf: int = 60) -> list[dict[str, Any]]:
    """Pitcher-seasons in every stats league (MLB and MiLB) of the year with the end-of-season ratings.
    ``env`` is the stats league id (None = MLB); rates are compared within an environment only."""
    conn = pc.conn_for(key[0])
    conn.row_factory = pc.sqlite3.Row
    scale = pc.scale_for(key[0])
    snap = pc.SEASON_SNAPSHOT[key]
    rat = {int(r["player_id"]): r for r in conn.execute(
        "SELECT player_id, stf, mov, ctrl, hra, pbabip, stm FROM ratings_history WHERE snapshot_date = ?", (snap,))}
    dob = {int(r[0]): r[1] for r in conn.execute("SELECT player_id, date_of_birth FROM players")}
    out = []
    for r in conn.execute("""SELECT player_id, league_id, SUM(bf) bf, SUM(k) k, SUM(bb) bb, SUM(hra) hra, SUM(ip) ip, SUM(gs) gs, SUM(g) g, SUM(r) r
                             FROM pitching_stats WHERE split_id = 1 AND year = ? AND league_id IS NOT NULL GROUP BY player_id, league_id HAVING SUM(bf) >= ?""",
                          (key[1], min_bf)):
        q = rat.get(int(r["player_id"]))
        if q is None or q["stf"] is None or q["mov"] is None or q["ctrl"] is None:
            continue
        n = lambda v: pc._n(v, scale)
        mvt = n(q["hra"]) if q["hra"] else n(q["mov"])
        if None in (mvt, n(q["stf"]), n(q["ctrl"])):
            continue
        out.append({"pid": int(r["player_id"]), "env": int(r["league_id"]), "w": float(r["bf"]), "K": r["k"] / r["bf"], "BB": r["bb"] / r["bf"],
                    "HR": r["hra"] / r["bf"], "stf": n(q["stf"]), "mvt": mvt, "ctrl": n(q["ctrl"]), "SP": float(r["gs"] >= 0.5 * r["g"]),
                    "age": pc._age_at(dob.get(int(r["player_id"])), f"{key[1]}-07-01"), "ip": r["ip"]})
    conn.close()
    return out


def _fe(rows: Sequence[dict[str, Any]], cols: Sequence[str]) -> list[dict[str, Any]]:
    """Demean the columns within environment (weighted)."""
    by: dict[Any, list[dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(r["env"], []).append(r)
    out = []
    for g in by.values():
        sw = sum(r["w"] for r in g)
        mu = {c: sum(r["w"] * r[c] for r in g) / sw for c in cols}
        out += [{**r, **{c: r[c] - mu[c] for c in cols}} for r in g]
    return out


def table_milb() -> None:
    """Is the rating -> rate map linear below the MLB range? Within-environment slopes, MiLB vs MLB, and band residuals."""
    print("\n## Linearity below the MLB range: within-environment WLS of K, BB, HR on stf / mvt / ctrl (per rating point, pct pts)")
    print("| league-season | pool | n | rating range stf p5-p95 | K~stf | BB~ctrl | HR~mvt | K~stf quad term (per 100 pt2) | BB~ctrl quad | HR~mvt quad |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    bands_out = []
    for key in SEASONS:
        rows = milb_dataset(key)
        mlb = [r for r in rows if False]
        for r in dataset(key, min_bf=60):
            mlb.append({"pid": r["pid"], "env": -1, "w": r["w"], "K": r["K"], "BB": r["BB"], "HR": r["HR"], "stf": r["stf"], "mvt": r["mvt"], "ctrl": r["ctrl"], "SP": r["SP"]})
        for name, pool in (("MLB", mlb), ("MiLB", rows), ("both", mlb + rows)):
            cols = ["K", "BB", "HR", "stf", "mvt", "ctrl"]
            d = _fe(pool, cols) if name != "MLB" else _fe(pool, cols)
            res = []
            quad = []
            for y, x in (("K", "stf"), ("BB", "ctrl"), ("HR", "mvt")):
                b, se = pc.wls([[r["stf"], r["mvt"], r["ctrl"]] for r in d], [r[y] for r in d], [r["w"] for r in d])
                i = {"stf": 1, "mvt": 2, "ctrl": 3}[x]
                res.append(f"{b[i]*100:+.3f} ({se[i]*100:.3f})")
                b2, se2 = pc.wls([[r["stf"], r["mvt"], r["ctrl"], r[x] ** 2 / 100] for r in d], [r[y] for r in d], [r["w"] for r in d])
                quad.append(f"{b2[4]*100:+.3f} ({se2[4]*100:.3f})")
            sv = sorted(r["stf"] + 0 for r in pool)
            # un-demeaned stuff range
            raw = sorted(r["stf"] for r in pool)
            print(f"| {key[0]} {key[1]} | {name} | {len(d)} | {raw[len(raw)//20]:.0f}-{raw[-len(raw)//20]:.0f} | " + " | ".join(res + quad) + " |")


def table_variants() -> None:
    """Candidate spine inputs for WAR per 9 IP (blend), held out by season: same-league other season / other league (slopes only)."""
    variants = {"stf+mvt+ctrl": ["stf", "mvt", "ctrl"], "+pbabip": ["stf", "mvt", "ctrl", "pbabip"], "+SP": ["stf", "mvt", "ctrl", "SP"],
                "+pbabip+SP": ["stf", "mvt", "ctrl", "pbabip", "SP"], "+pbabip+SP+p1": ["stf", "mvt", "ctrl", "pbabip", "SP", "p1"],
                "+pbabip+SP+n_any": ["stf", "mvt", "ctrl", "pbabip", "SP", "n_any"], "+pbabip+SP+stm": ["stf", "mvt", "ctrl", "pbabip", "SP", "stm"]}
    keys = [k for k in SEASONS if k[0] != "emlb"]
    data = {k: war_dataset(k) for k in keys}
    for k in keys:
        for r in data[k]:
            r.update(arsenal(r))
    print("\n## WAR per 9 IP (blend), IP-weighted held-out R2; train = other seasons (same league first; the other primary league in brackets)")
    print("| variant | " + " | ".join(f"{k[0]}{k[1]}" for k in keys) + " | mean |")
    print("|---|" + "---|" * (len(keys) + 1))
    for name, xs in variants.items():
        cells, vals = [], []
        for k in keys:
            test = [r for r in data[k] if all(r.get(c) is not None for c in xs)]
            out = []
            for train_keys in ([kk for kk in keys if kk != k and kk[0] == k[0]], [kk for kk in keys if kk[0] != k[0]]):
                train = [r for kk in train_keys for r in data[kk] if all(r.get(c) is not None for c in xs)]
                (b, _), _ = fit(train, "wblend9", xs)
                pr = [pc.predict(b, [r[c] for c in xs]) for r in test]
                ys, ws = [r["wblend9"] for r in test], [r["w"] for r in test]
                mp, my = sum(w * p for w, p in zip(ws, pr)) / sum(ws), sum(w * y for w, y in zip(ws, ys)) / sum(ws)
                out.append(pc.r2(ys, [p - mp + my for p in pr], ws))
            cells.append(f"{out[0]:.3f} [{out[1]:.3f}]")
            vals.append(out[0])
        print(f"| {name} | " + " | ".join(cells) + f" | {sum(vals)/len(vals):.3f} |")


TABLES: dict[str, Callable[[], None]] = {"variants": table_variants, "milb": table_milb, "war": table_war, "coef": table_coef, "ext": table_ext, "heldout": table_heldout, "arsenal": table_arsenal}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(TABLES)):
        TABLES[name]()
