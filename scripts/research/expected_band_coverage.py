"""Coverage of the Recent form ratings band on a league's own data (#145). Research only: reads, never writes.

    python scripts/research/expected_band_coverage.py LEAGUE_DIR

LEAGUE_DIR is a COPY of a league directory (``league.db`` and ``config/``), never live data. For every stat that has a band it prints
the out-of-fold R-squared, whether the band is flagged weak, the gate's verdict and reason, the module's own held-out coverage,
and then the same coverage counted again from the stored plate appearances exactly as the chart draws them (rolling values of 50,
100 and 200 plate appearances or batters faced, one per game day for a hitter and every fifth batter for a pitcher, for players
whose own season was not in the fold that made their line, so it is held-out data; the aim is about two in three), the band's
half width for a typical player at 100, and how wide the band is against the league's own spread of rolling values (a
diagnostic: no rule hides a band by it). A pitcher's FIP is also checked as the chart draws it, from the innings his outs make.
"""
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus import rolling_stats as rs  # noqa: E402
from statsplusplus.data import expected_form as ef  # noqa: E402
from statsplusplus.data import pitcher_outs  # noqa: E402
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
        col = "batter_id" if side == "batter" else "pitcher_id"
        for key, fit in fits.fits.items():
            stat, cols, mult = ef.BAND_STATS[side][key]
            ratings = ef._read_ratings(conn, cols, fits.scale)
            m = fit.full
            half = {w: (m.unit_variance(m.mean) / (w * fit.per_pa) + m.tau2) ** 0.5 for w in WINDOWS}
            ratio = {w: 2 * half[w] / fit.spread(w * fit.per_pa) for w in WINDOWS}
            verdict = fits.why.get(key, "shown") + (" (weak)" if fit.weak else "")
            own = "  ".join(f"w{w}: {s:.3f} (n={n}, {p} players)" for w, s, n, p in fit.coverage)
            print(f"  {key:11s} R2 {fit.r2:.2f}  {verdict}  players {len(fit.members)}\n"
                  f"      module held-out coverage  {own}\n"
                  f"      typical half width at 50/100/200  {half[50]:.4f} / {half[100]:.4f} / {half[200]:.4f}   "
                  f"band / league spread of rolling values  {ratio[50]:.2f} / {ratio[100]:.2f} / {ratio[200]:.2f}   "
                  f"league spread of season values {fit.var_obs ** 0.5:.4f}")
            hit = {w: [0, 0] for w in WINDOWS}
            fip_hit = {w: [0, 0] for w in WINDOWS}
            for pid in fit.members:
                rows = conn.execute(f"SELECT pa_id, date, game_id, result, sac, exit_velo, launch_angle FROM plate_appearances WHERE {col} = ? "
                                    "AND year = ? AND game_type = ? ORDER BY date, time, game_id, inning, outs, pa_id",
                                    (pid, season, reader.REGULAR_SEASON)).fetchall()
                made = (pitcher_outs.load_outs(conn, {r["game_id"] for r in rows}, season)
                        if key == "fip" and fit.affine != (1.0, 0.0) else {})
                vec, outs = [], []
                for r in rows:
                    e = ef._events(r["result"] if r["result"] is not None else -1, r["sac"])
                    v = [0.0] * ef._NV
                    v[ef._PA], v[ef._AB], v[ef._H], v[ef._TB], v[ef._K] = 1, e["ab"], e["h"], e["tb"], e["k"]
                    v[ef._BB], v[ef._HBP], v[ef._SF], v[ef._HR] = e["bb"], e["hbp"], e["sf"], e["hr"]
                    if weights is not None:
                        act = rs._actual_woba(e, weights.weights)
                        x = model.predict(r["exit_velo"], r["launch_angle"]) if model and ef.cq.is_batted(dict(r)) else None
                        v[ef._WNUM], v[ef._XNUM] = act, act if x is None else x
                    vec.append(v)
                    outs.append(made.get(r["pa_id"], 0))
                x = [ratings[pid][c] for c in cols]
                pref = [[0.0] * (len(rows) + 1) for _ in range(ef._NV)]
                for i, v in enumerate(vec):
                    for j in range(ef._NV):
                        pref[j][i + 1] = pref[j][i] + v[j]
                opref = [0]
                for o in outs:
                    opref.append(opref[-1] + o)
                for w in WINDOWS:
                    if len(rows) < w + 30:
                        continue
                    exp, hw = ef.expected_range(fit, x, pid, w)
                    for end in range(w, len(rows) + 1):
                        if side == "batter" and end != len(rows) and rows[end]["date"] == rows[end - 1]["date"]:
                            continue
                        if side == "pitcher" and (end - w) % 5:
                            continue
                        tot = [pref[j][end] - pref[j][end - w] for j in range(ef._NV)]
                        val = ef.season_value(stat, tot)
                        if val is not None:
                            hit[w][1] += 1
                            hit[w][0] += abs(val - exp) <= hw
                        if made and opref[end] - opref[end - w] >= rs.MIN_FIP_OUTS:         # FIP as the chart draws it, over the window's innings
                            innings = (opref[end] - opref[end - w]) / 3.0
                            shown_fip = (rs.FIP_WEIGHTS[0] * tot[ef._HR] + rs.FIP_WEIGHTS[1] * (tot[ef._BB] + tot[ef._HBP]) + rs.FIP_WEIGHTS[2] * tot[ef._K]) / innings + fit.affine[1]
                            fip_hit[w][1] += 1
                            fip_hit[w][0] += abs(shown_fip - (exp * fit.affine[0] + fit.affine[1])) <= hw * fit.affine[0]
            cov = "  ".join(f"w{w}: {h[0] / h[1]:.3f} (n={h[1]})" for w, h in hit.items() if h[1])
            if cov:
                print(f"      chart-exact coverage      {cov}")
            if any(h[1] for h in fip_hit.values()):
                print("      FIP as drawn (innings from outs)  " + "  ".join(f"w{w}: {h[0] / h[1]:.3f} (n={h[1]})" for w, h in fip_hit.items() if h[1]))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
