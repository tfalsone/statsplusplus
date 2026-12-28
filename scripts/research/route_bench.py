#!/usr/bin/env python3
"""Deterministic offline route timing & SQLite query-count benchmark.

Seeds a synthetic 6-team / 330-player league (150 MLB + 180 MiLB, 60 games,
evaluated via ``fv_calc.run()``) under a temp ``STATSPP_DATA_DIR``, stubs
StatsPlus API calls, traces all SQLite connections, and checks 8 smoke routes.
"""
from __future__ import annotations

import argparse, contextlib, hashlib, io, json, os  # noqa: E401
import shutil, sqlite3, statistics, sys, tempfile, time  # noqa: E401
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "src"))

SMOKE_ROUTES: tuple[str, ...] = (
    "/", "/league", "/team/1", "/team/1/minors",
    "/player/100", "/offseason", "/settings", "/changelog",
)
YEAR, GAME_DATE = 2033, "2033-07-01"
TEAMS = ((1, "Alpha", "ALP"), (2, "Bravo", "BRV"), (3, "Charlie", "CHR"),
         (4, "Delta", "DLT"), (5, "Echo", "ECH"), (6, "Foxtrot", "FOX"))
_HITTER_POS = (8, 2, 3, 4, 5, 6, 7, 9, 10, 2, 4, 6, 7, 9)
_POS_COLS = ((2, "c"), (3, "first_b"), (4, "second_b"), (5, "third_b"),
             (6, "ss"), (7, "lf"), (8, "cf"), (9, "rf"))
_MILB_LEVELS = (("2", "AAA", 10, 23), ("3", "AA", 20, 21), ("4", "A", 30, 19))
_TRACE = {"active": False, "count": 0}


class _TracedConnection(sqlite3.Connection):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.set_trace_callback(self._on_sql)

    @staticmethod
    def _on_sql(_sql: str) -> None:
        if _TRACE["active"]:
            _TRACE["count"] += 1


def _write_config(league_dir: Path) -> None:
    cfg = league_dir / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "league_settings.json").write_text(json.dumps({
        "league": "Benchmark League", "statsplus_slug": "bench", "ratings_scale": "20-80",
        "minimum_salary": 720000, "default_team_id": 1, "wild_cards_per_league": 1,
        "teams": {str(tid): {"name": n, "abbr": a} for tid, n, a in TEAMS},
        "leagues": [{"name": "BL", "short": "BL", "color": "#50b4ff", "divisions": {"East": [1, 2, 3], "West": [4, 5, 6]}}],
        "minor_leagues": [{"lid": int(lv), "name": t, "level": int(lv), "batting_avg": {"obp": 0.325, "slg": 0.410},
                           "pitching_avg": {"era": 4.10}} for lv, t, _, _ in _MILB_LEVELS],
    }))
    (cfg / "state.json").write_text(json.dumps({"game_date": GAME_DATE, "year": YEAR, "my_team_id": 1, "offseason_mode": True}))
    (cfg / "league_averages.json").write_text(json.dumps({
        "dollar_per_war": 8_000_000,
        "batting": {"avg": 0.260, "obp": 0.330, "slg": 0.420, "ops": 0.750, "iso": 0.160, "babip": 0.295, "k_pct": 22.0, "bb_pct": 8.5, "hr": 22, "sb": 10, "woba": 0.320},
        "pitching": {"era": 4.00, "fip": 4.05, "k_pct": 22.0, "bb_pct": 8.0, "babip": 0.295, "whip": 1.28, "k9": 8.5, "bb9": 3.0},
    }))


def _seed_synthetic_league(data_dir: Path) -> Path:
    from statsplusplus.data import fv_calc
    from statsplusplus.data.db import get_connection, init_schema

    league_dir = data_dir / "_bench"
    _write_config(league_dir)
    (league_dir / "tmp").mkdir(parents=True, exist_ok=True)
    init_schema(league_dir)
    conn = get_connection(league_dir)

    def _ins(table: str, **cols: Any) -> None:
        conn.execute(f"INSERT OR REPLACE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))

    for tid, name, _ in TEAMS:
        _ins("teams", team_id=tid, name=name, level="1", parent_team_id=0, league="BL")
        for lvl, tag, offset, _ in _MILB_LEVELS:
            _ins("teams", team_id=offset + tid, name=f"{name} {tag}", level=lvl, parent_team_id=tid, league=tag)
        w = 34 + (tid % 3) * 3 - (tid // 4) * 4
        _ins("standings", team_id=tid, w=w, l=60 - w, t=0, pct=round(w / 60, 3), gb=max(0.0, (40 - w) / 2), pos=tid, streak=1, fetched_date=GAME_DATE)
        _ins("team_batting_stats", team_id=tid, year=YEAR, split_id=1, name=name, r=270 + tid * 6, pa=2300, ab=2050, h=535 + tid * 4, hr=68 + tid * 2,
             bb=195, k=460, sb=34, avg=0.261, obp=0.331, slg=0.422, ops=0.753, iso=0.161, k_pct=20.0, bb_pct=8.5, babip=0.296, woba=0.322)
        _ins("team_pitching_stats", team_id=tid, year=YEAR, split_id=1, name=name, r=260 + (7 - tid) * 5, ip=540.0, era=3.95 + tid * 0.08,
             fip=4.00 + tid * 0.06, hra=62 + tid, bb=170, k=490 - tid * 5, ha=505 + tid * 4, er=237 + tid * 4, g=60, k_pct=21.5, bb_pct=7.5)

    def _add_player(pid: int, tid: int, ptid: int, org: int, lvl: str, pos: int, role: int, age: int, seed: int) -> None:
        base, pot = 44 + (seed % 20), min(75, 44 + (seed % 20) + (14 if lvl != "1" else 4))
        _ins("players", player_id=pid, name=f"Player {pid}", age=age, team_id=tid,
             parent_team_id=ptid, organization_id=org, level=lvl, pos=pos, role=role)
        _ins("ratings", player_id=pid, snapshot_date=GAME_DATE, ovr=base, pot=pot, composite_score=base + 1,
             ceiling_score=pot + 1, offensive_grade=base, defensive_value=50, league_id=1 if lvl == "1" else int(lvl),
             cntct=base, gap=base - 2, pow=base - 1, eye=base, ks=50, speed=52, steal=48, pot_cntct=pot,
             pot_gap=pot - 2, pot_pow=pot, pot_eye=pot - 1, pot_ks=52, ofr=55, ofa=50, ofe=50, ifr=50, ifa=50,
             ife=50, tdp=50, c_arm=50, c_blk=50, c_frm=50, stf=base + 2, mov=base, ctrl=base - 1, ctrl_r=base - 1,
             ctrl_l=base - 2, stm=60 if role == 11 else 30, vel="94", fst=base + 2, sld=base, chg=base - 2,
             pot_stf=pot + 2, pot_mov=pot, pot_ctrl=pot - 1, pot_fst=pot + 2, pot_sld=pot, pot_chg=pot - 1,
             acc="A", wrk_ethic="N", height=185, bats="R" if seed % 3 else "L", throws="R" if seed % 4 else "L",
             **{col: (55 if pos == p else (20 if p == 2 else 45)) for p, col in _POS_COLS})
        lg_id = None if lvl == "1" else int(lvl)
        if role not in (11, 12, 13):
            pa, hr = (240 if lvl == "1" else 200), 5 + (seed % 11)
            ab, h = pa - 24, int((pa - 24) * (0.245 + (seed % 7) * 0.01))
            _ins("batting_stats", player_id=pid, year=YEAR, team_id=tid, split_id=1, league_id=lg_id, pa=pa, ab=ab,
                 h=h, d=12, t=1, hr=hr, r=32, rbi=34, bb=22, k=48, sb=4, g=60, avg=round(h / ab, 3),
                 obp=round((h + 22) / pa, 3), slg=round((h + 12 + hr * 3) / ab, 3), war=round(0.4 + (seed % 6) * 0.35, 2))
            if lvl == "1":
                _ins("fielding_stats", player_id=pid, year=YEAR, team_id=tid, position=pos, g=55, gs=52,
                     ip=460.0, tc=140, a=60, po=76, e=4, dp=12, zr=round(-1.0 + (seed % 5) * 0.8, 1))
        else:
            outs, er = (270 if role == 11 else 96), int((270 if role == 11 else 96) / 27 * (3.2 + (seed % 6) * 0.35))
            _ins("pitching_stats", player_id=pid, year=YEAR, team_id=tid, split_id=1, league_id=lg_id,
                 ip=round(outs / 3.0, 1), outs=outs, g=14 if role == 11 else 28, gs=14 if role == 11 else 0,
                 era=round(er * 27.0 / outs, 2), k=int(outs * 0.32), bb=int(outs * 0.10), ha=int(outs * 0.28),
                 er=er, r=er + 2, war=round(0.5 + (seed % 6) * 0.35, 2), ra9war=round(0.4 + (seed % 6) * 0.35, 2))
        if lvl == "1":
            yrs, sal = 1 + (seed % 4), 720_000 if seed % 3 == 0 else (2_500_000 + (seed % 8) * 1_800_000)
            _ins("contracts", player_id=pid, team_id=tid, contract_team_id=tid, is_major=1, season_year=YEAR,
                 years=yrs, current_year=seed % yrs, salary_0=sal, salary_1=sal, salary_2=sal, salary_3=sal)

    for tid, _, _ in TEAMS:
        bp = 100 + (tid - 1) * 60
        for i in range(25):
            pos, role = (_HITTER_POS[i], 0) if i < 14 else (1, 11 if i < 19 else (13 if i == 24 else 12))
            _add_player(bp + i, tid, 0, tid, "1", pos, role, 23 + (i % 10), tid * 31 + i)
        for li, (lvl, _, offset, base_age) in enumerate(_MILB_LEVELS):
            for j in range(10):
                idx = li * 10 + j
                pos, role = (_HITTER_POS[j], 0) if j < 6 else (1, 11 if j < 8 else 12)
                _add_player(bp + 25 + idx, offset + tid, tid, tid, lvl, pos, role, base_age + (j % 3), tid * 47 + idx)

    pairs = [(a, b) for a in range(1, 7) for b in range(a + 1, 7)]
    for gid in range(1, 61):
        home, away = pairs[(gid - 1) % len(pairs)]
        if (gid - 1) // len(pairs) % 2: home, away = away, home
        _ins("games", game_id=gid, home_team=home, away_team=away, date=f"{YEAR}-{4 + (gid - 1) // 20:02d}-{1 + (gid - 1) % 20:02d}",
             runs0=2 + (gid % 6), runs1=1 + ((gid * 3) % 6), game_type=0, played=1)
    conn.commit()
    conn.close()
    with contextlib.redirect_stdout(io.StringIO()):
        fv_calc.run(league_dir)
    return league_dir


def _copy_league_readonly(src: Path, data_dir: Path) -> Path:
    src = src.resolve()
    if not (src / "league.db").is_file():
        sys.exit(f"error: {src / 'league.db'} not found")
    dst = data_dir / src.name
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("league.db", "league.db-wal", "league.db-shm"):
        if (src / name).exists(): shutil.copy2(src / name, dst / name)
    if (src / "config").is_dir(): shutil.copytree(src / "config", dst / "config")
    return dst


def _collect_counts(league_dir: Path) -> dict[str, int]:
    specs = (("mlb_teams", "teams WHERE level='1'"), ("mlb_players", "players WHERE level='1'"),
             ("milb_players", "players WHERE level!='1'"), ("total_players", "players"),
             ("games", "games"), ("evaluated_players", "evaluated_player"))
    with contextlib.closing(sqlite3.connect(league_dir / "league.db")) as conn:
        return {k: int(conn.execute(f"SELECT COUNT(*) FROM {s}").fetchone()[0]) for k, s in specs}


def run_benchmark(league_dir_arg: Path | None, warm_runs: int) -> dict[str, Any]:
    from statsplusplus.client import statsplus as sp_client

    orig_connect, orig_env = sqlite3.connect, {k: os.environ.get(k) for k in ("STATSPP_DATA_DIR", "STATSPP_LEAGUE")}
    orig_client = (sp_client.get_date, sp_client.get_draft, sp_client.get_draft_pool)

    def _traced_connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        kwargs.setdefault("factory", _TracedConnection)
        conn = orig_connect(*args, **kwargs)
        if not isinstance(conn, _TracedConnection):
            conn.set_trace_callback(_TracedConnection._on_sql)
        return conn

    try:
        with tempfile.TemporaryDirectory(prefix="spp_route_bench_") as tmp:
            data_dir = Path(tmp)
            os.environ["STATSPP_DATA_DIR"] = str(data_dir)
            league_dir = _copy_league_readonly(league_dir_arg, data_dir) if league_dir_arg else _seed_synthetic_league(data_dir)
            os.environ["STATSPP_LEAGUE"] = league_dir.name
            (data_dir / "app_config.json").write_text(json.dumps({"active_league": league_dir.name, "flask_secret_key": "0" * 64}))
            counts = _collect_counts(league_dir)
            state_p = league_dir / "config" / "state.json"
            game_date = (json.loads(state_p.read_text()).get("game_date") or GAME_DATE) if state_p.is_file() else GAME_DATE
            sp_client.get_date = lambda: game_date  # type: ignore[assignment]
            sp_client.get_draft = lambda lid=None, all_picks=False: []  # type: ignore[assignment]
            sp_client.get_draft_pool = lambda lid=None: []  # type: ignore[assignment]
            sqlite3.connect = _traced_connect  # type: ignore[assignment]
            from statsplusplus.web.app import create_app

            flask_app = create_app(init_db=False)
            flask_app.config["TESTING"] = True
            routes_out: dict[str, dict[str, Any]] = {}
            data_b, root_b = str(data_dir).encode(), str(REPO).encode()
            with flask_app.test_client() as client:
                for route in SMOKE_ROUTES:
                    def _hit() -> tuple[float, int, int, str, int]:
                        _TRACE["count"], _TRACE["active"] = 0, True
                        t0 = time.perf_counter()
                        try:
                            resp = client.get(route)
                        finally:
                            ms, _TRACE["active"] = (time.perf_counter() - t0) * 1000.0, False
                        body = resp.get_data().replace(data_b, b"<DATA_DIR>").replace(root_b, b"<ROOT>")
                        return ms, int(_TRACE["count"]), resp.status_code, hashlib.md5(body).hexdigest(), len(body)

                    cold_ms, cold_q, status, md5, nbytes = _hit()
                    warm = [_hit() for _ in range(warm_runs)]
                    warm_ms = [round(m, 2) for m, _, _, _, _ in warm]
                    routes_out[route] = {
                        "status": status, "cold_ms": round(cold_ms, 2),
                        "warm_median_ms": round(float(statistics.median(warm_ms)), 2), "warm_ms": warm_ms,
                        "cold_queries": cold_q, "queries": int(statistics.median(q for _, q, _, _, _ in warm)),
                        "md5": md5, "bytes": nbytes,
                        "warm_match": all(s == status and h == md5 for _, _, s, h, _ in warm),
                    }
    finally:
        sqlite3.connect = orig_connect  # type: ignore[assignment]
        sp_client.get_date, sp_client.get_draft, sp_client.get_draft_pool = orig_client  # type: ignore[assignment]
        for k, v in orig_env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    return {"schema_version": 1, "warm_runs": warm_runs, "fixture_counts": counts, "routes": routes_out,
            "fixture": f"league-dir:{league_dir_arg.resolve().name}" if league_dir_arg else "synthetic-6t-330p"}


def _print_table(result: dict[str, Any], baseline: dict[str, Any] | None) -> None:
    if baseline is None:
        print("| Route | Status | Cold ms | Warm med ms | Cold Q | Warm Q | MD5 |\n| :--- | ---: | ---: | ---: | ---: | ---: | :--- |")
        for route, r in result["routes"].items():
            tag = "" if r.get("warm_match", True) else " (WARM DRIFT)"
            print(f"| `{route}` | {r['status']} | {r['cold_ms']:.2f} | {r['warm_median_ms']:.2f} | {r['cold_queries']} | {r['queries']} | `{r['md5'][:12]}`{tag} |")
        return
    print("| Route | Status | Base warm ms | Cur warm ms | Delta | Base Q | Cur Q | MD5 parity |\n| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |")
    base = baseline["routes"]
    for route, r in result["routes"].items():
        b = base.get(route, {})
        b_ms, b_q = b.get("warm_median_ms", 0.0), b.get("queries", 0)
        pct = ((r["warm_median_ms"] - b_ms) / b_ms * 100.0) if b_ms else 0.0
        st = f"{r['status']}" if r["status"] == b.get("status") else f"{b.get('status')}->{r['status']}"
        parity = "MATCH" if (r["md5"] == b.get("md5") and r.get("warm_match", True)) else "DIFF"
        print(f"| `{route}` | {st} | {b_ms:.2f} | {r['warm_median_ms']:.2f} | {pct:+.1f}% | {b_q} | {r['queries']} | {parity} |")


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic Stats++ route timing & SQLite query benchmark.")
    ap.add_argument("--json", action="store_true", help="Emit JSON payload to stdout.")
    ap.add_argument("--baseline", type=Path, help="Write JSON result to this path.")
    ap.add_argument("--compare", type=Path, help="Compare against baseline JSON (exit 1 on status/MD5 drift).")
    ap.add_argument("--assert-warm-ms", type=float, help="Exit 1 if any route warm median TTFB exceeds threshold.")
    ap.add_argument("--league-dir", type=Path, help="Benchmark a read-only copy of an existing league directory.")
    ap.add_argument("--warm-runs", type=int, default=5, help="Warm requests per route (default: 5).")
    args = ap.parse_args()

    baseline: dict[str, Any] | None = None
    if args.compare:
        loaded = json.loads(args.compare.read_text())
        if not isinstance(loaded, dict) or not isinstance(loaded.get("routes"), dict):
            sys.exit(f"error: invalid baseline JSON in {args.compare} (expected dict with 'routes' mapping)")
        baseline = loaded
    result = run_benchmark(args.league_dir, max(1, args.warm_runs))
    if args.baseline:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2)) if args.json else _print_table(result, baseline)
    cur = result["routes"]
    mismatches = 0 if baseline is None else sum(
        1 for k in (set(cur) | set(baseline["routes"]))
        if cur.get(k, {}).get("status") != baseline["routes"].get(k, {}).get("status")
        or cur.get(k, {}).get("md5") != baseline["routes"].get(k, {}).get("md5"))
    warm_drift = [k for k, r in cur.items() if not r.get("warm_match", True)]
    slow = [k for k, r in cur.items() if args.assert_warm_ms is not None and r["warm_median_ms"] > args.assert_warm_ms]
    if warm_drift: print(f"FAIL: warm response drifted from cold on: {', '.join(warm_drift)}", file=sys.stderr)
    if slow: print(f"FAIL: warm median TTFB exceeded {args.assert_warm_ms}ms on: {', '.join(slow)}", file=sys.stderr)
    return 1 if (mismatches or warm_drift or slow) else 0


if __name__ == "__main__":
    raise SystemExit(main())
