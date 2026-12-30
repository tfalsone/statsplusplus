"""Coverage of the Recent form ratings band on a league's own data (#145). Research only: reads, never writes.

    python scripts/research/expected_band_coverage.py LEAGUE_DIR

LEAGUE_DIR is a COPY of a league directory (``league.db`` and ``config/``), never live data. For every stat that has a band it
prints the league's out-of-fold R-squared and the gate, how long the fit took, and the share of rolling values (windows of 50,
100 and 200 plate appearances or batters faced, one per game day for a hitter and every fifth batter for a pitcher) that
land inside the band, over players whose own season was not in the fold that made their line (so it is held-out data). The
aim is about two in three.
"""
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import expected_form as ef  # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader  # noqa: E402

WINDOWS = (50, 100, 200)


def main(league_dir: Path) -> None:
    conn = sqlite3.connect(f"file:{league_dir / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    season = reader._season(conn, None)
    weights = reader.load_league_woba(league_dir)
    contact = reader.league_contact_model(conn, weights, season) if weights else None
    model = contact.model if contact else None
    print(f"season {season}")
    for side, minimum in (("batter", ef.MIN_PA), ("pitcher", ef.MIN_BF)):
        t0 = time.time()
        fits = ef.build(conn, league_dir, season, side)
        print(f"\n{side}: fit took {time.time() - t0:.1f} s; no band: {dict(fits.why)}")
        clusters = ef._read_clusters(conn, season, side, weights, model)
        col = "batter_id" if side == "batter" else "pitcher_id"
        for key, fit in fits.fits.items():
            stat, cols, mult = ef.BAND_STATS[side][key]
            ratings = ef._read_ratings(conn, cols, fits.scale)
            hit = {w: [0, 0] for w in WINDOWS}
            for pid in fit.members:
                rows = conn.execute(f"SELECT date, game_id, result, sac, exit_velo, launch_angle FROM plate_appearances WHERE {col} = ? "
                                    "AND year = ? AND game_type = ? ORDER BY date, time, game_id, inning, outs, pa_id",
                                    (pid, season, reader.REGULAR_SEASON)).fetchall()
                vec = []
                for r in rows:
                    e = ef.rs._events({"result": r["result"] if r["result"] is not None else -1, "sac": r["sac"]})
                    v = [0.0] * ef._NV
                    v[ef._PA], v[ef._AB], v[ef._H], v[ef._TB], v[ef._K] = 1, e["ab"], e["h"], e["tb"], e["k"]
                    v[ef._BB], v[ef._HBP], v[ef._SF] = e["bb"], e["hbp"], e["sf"]
                    if weights is not None:
                        act = ef.rs._actual_woba(e, weights.weights)
                        x = model.predict(r["exit_velo"], r["launch_angle"]) if model and ef.cq.is_batted(dict(r)) else None
                        v[ef._WNUM], v[ef._XNUM] = act, act if x is None else x
                    vec.append(v)
                x = [ratings[pid][c] for c in cols]
                for w in WINDOWS:
                    if len(rows) < w + 30:
                        continue
                    e, half = ef.expected_range(fit, x, pid, w)
                    pref = [[0.0] * (len(rows) + 1) for _ in range(ef._NV)]
                    for i, v in enumerate(vec):
                        for j in range(ef._NV):
                            pref[j][i + 1] = pref[j][i] + v[j]
                    for end in range(w, len(rows) + 1):
                        if side == "batter" and end != len(rows) and rows[end][0] == rows[end - 1][0]:
                            continue
                        if side == "pitcher" and (end - w) % 5:
                            continue
                        val = ef.season_value(stat, [pref[j][end] - pref[j][end - w] for j in range(ef._NV)])
                        if val is not None:
                            hit[w][1] += 1
                            hit[w][0] += abs(val - e) <= half
            cov = "  ".join(f"w{w}: {h[0] / h[1]:.3f} (n={h[1]})" for w, h in hit.items() if h[1])
            print(f"  {key:11s} R2 {fit.r2:.2f} {'band' if fit.usable else 'GATED OFF'}  players {len(fit.members)}  inside: {cov}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
