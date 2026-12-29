"""Plain SVG for the batted-ball profile concepts (no dependencies): the contact fingerprint, the contact ribbon and the luck gauge.

Every figure is a ``role="img"`` with a text summary; numbers live in ``data-tip`` attributes (a hover tooltip, as on the Recent form
chart: pointer only, no click and no keys) and in the summary. Red is better and blue is worse, the percentile rankings' gradient
(hue 240 at the bottom, 0 at the top). Pitchers' directions are flipped by the callers.
"""
from __future__ import annotations

import html
from typing import Any, Optional

import mock_data as md

# ---- the fingerprint's grid: the contact model's own bins (5 mph by 6 degrees), clipped to where the balls are
E0, E1 = 10, 23            # exit-velocity bins shown: 50 to 115 mph
J0, J1 = -5, 10            # launch-angle bins shown: -30 to 66 degrees (the top bin is open-ended)
W, H = 300, 196            # drawing size; the SVG scales to its box, so 10 units of type stay at least 10 px on a 390 px page
CW, CH = W / (E1 - E0), H / (J1 - J0 + 1)
AX = 4                     # room kept at the edges for the strokes

RED, BLUE = 0, 240


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def hue(t: float) -> float:
    """0 (worst) to 1 (best) to the percentile gradient's hue."""
    return BLUE - max(0.0, min(1.0, t)) * (BLUE - RED)


def cell_xy(e: int, j: int) -> tuple[float, float]:
    return (e - E0) * CW, (J1 - j) * CH


def smooth(counts: dict[tuple[int, int], float]) -> dict[tuple[int, int], float]:
    """A 3 by 3 box blur so a small sample reads as a shape, not as scattered cells."""
    out: dict[tuple[int, int], float] = {}
    for (e, j), n in counts.items():
        for de in (-1, 0, 1):
            for dj in (-1, 0, 1):
                out[(e + de, j + dj)] = out.get((e + de, j + dj), 0.0) + n / 9.0
    return out


def core(counts: dict[tuple[int, int], float], share: float = 0.5) -> set[tuple[int, int]]:
    """The fewest cells that hold ``share`` of the balls: the region where most of the contact lands."""
    total = sum(counts.values())
    if not total:
        return set()
    chosen, acc = set(), 0.0
    for cell, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        chosen.add(cell)
        acc += n
        if acc >= share * total:
            break
    return chosen


def outline(cells: set[tuple[int, int]]) -> str:
    """The outer edge of a set of cells, as one SVG path (an edge is drawn where the neighbour is not in the set)."""
    d = []
    for (e, j) in cells:
        if not (E0 <= e < E1 and J0 <= j <= J1):
            continue
        x, y = cell_xy(e, j)
        if (e, j + 1) not in cells:
            d.append(f"M{x:.1f} {y:.1f}h{CW:.1f}")
        if (e, j - 1) not in cells:
            d.append(f"M{x:.1f} {y + CH:.1f}h{CW:.1f}")
        if (e - 1, j) not in cells:
            d.append(f"M{x:.1f} {y:.1f}v{CH:.1f}")
        if (e + 1, j) not in cells:
            d.append(f"M{x + CW:.1f} {y:.1f}v{CH:.1f}")
    return "".join(d)


def fingerprint(fp: dict[str, Any], p: dict[str, Any], pit: bool) -> str:
    """Launch angle by exit velocity: the league's quality as a faint wash, the league's own contact as a dashed outline, his balls as dots
    and the region holding half of them as a solid outline. The sweet spot is a faint band and the hard-hit speed a dotted line."""
    balls = fp["balls"]
    cells = fp.get("cells")
    gate = cells is not None
    who = "the balls he allowed" if pit else "his batted balls"
    parts = [f'<svg class="bbp-fp" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    # quality wash (needs the contact model); better is red, worse is blue, and for a pitcher the same cells (a pitcher wants a low value)
    if gate:
        vals = [v for (_n, v) in cells.values() if _n >= 3]
        lo, hi = min(vals), max(vals)
        for (e, j), (n, v) in cells.items():
            if n < 3 or not (E0 <= e < E1 and J0 <= j <= J1):
                continue
            t = (v - lo) / (hi - lo) if hi > lo else 0.5
            t = 1 - t if pit else t
            x, y = cell_xy(e, j)
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{CW:.1f}" height="{CH:.1f}" fill="hsl({hue(t):.0f},70%,50%)" fill-opacity="{0.06 + 0.30 * abs(t - 0.5) * 2:.2f}"/>')
    # sweet spot (8 to 32 degrees) and the hard-hit speed
    top, bot = (J1 + 1 - 32 / 6) * CH, (J1 + 1 - 8 / 6) * CH
    parts.append(f'<rect x="0" y="{top:.1f}" width="{W}" height="{bot - top:.1f}" fill="#fff" fill-opacity="0.05"/>')
    cut_x = (p["cut"] - E0 * 5) / 5 * CW
    parts.append(f'<line x1="{cut_x:.1f}" y1="0" x2="{cut_x:.1f}" y2="{H}" stroke="#fff" stroke-opacity="0.45" stroke-dasharray="2 3"/>')
    if gate:
        lg_core = core(smooth({k: n for k, (n, _v) in cells.items()}), 0.5)
        parts.append(f'<path d="{outline(lg_core)}" fill="none" stroke="#fff" stroke-opacity="0.7" stroke-width="1.1" stroke-dasharray="3 2"/>')
        if p.get("barrel_cut") is not None:
            barrels = {k for k, (n, v) in cells.items() if n >= 3 and v >= p["barrel_cut"]}
            parts.append(f'<path d="{outline(barrels)}" fill="none" stroke="#f5c542" stroke-opacity="0.9" stroke-width="1.3"/>')
    mine: dict[tuple[int, int], float] = {}
    for ev, la in balls:
        b = (int(min(max(ev, 50), 114.99) // 5), int(min(max(la, -30), 66) // 6))
        mine[b] = mine.get(b, 0.0) + 1
    his_core = core(smooth(smooth(mine)), 0.5)
    for ev, la in balls:
        x = (min(max(ev, 50), 115) - E0 * 5) / 5 * CW
        y = (J1 + 1 - min(max(la, -30), 66) / 6) * CH
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.8" fill="#fff" fill-opacity="0.38"/>')
    parts.append(f'<path d="{outline(his_core)}" fill="none" stroke="#fff" stroke-width="1.6"/>')
    # type, in plain words (the only text on the figure)
    parts.append(f'<text x="{W - 4}" y="{H - 4}" text-anchor="end" class="ax">harder</text>')
    parts.append(f'<text x="4" y="11" class="ax">in the air</text><text x="4" y="{H - 4}" class="ax">on the ground</text>')
    # hover cells: one transparent rect per cell, with its numbers
    n_all = len(balls)
    for e in range(E0, E1):
        for j in range(J0, J1 + 1):
            x, y = cell_xy(e, j)
            his = mine.get((e, j), 0)
            lg_n = cells.get((e, j), (0, 0))[0] if gate else None
            if not his and not lg_n:
                continue
            ev_txt = f"{e * 5}-{e * 5 + 5} mph, {j * 6} to {j * 6 + 6} degrees"
            line = f"{int(his)} of {'the ' + str(n_all) + ' balls he allowed' if pit else 'his ' + str(n_all)} ({100 * his / n_all:.0f}%)"
            if gate and lg_n:
                tot = sum(n for n, _v in cells.values())
                line += f"; the league: {100 * lg_n / tot:.1f}%. Worth about {cells[(e, j)][1]:.3f} each"
            parts.append(f'<rect class="tip" x="{x:.1f}" y="{y:.1f}" width="{CW:.1f}" height="{CH:.1f}" data-tip="{esc(ev_txt + ": " + line)}"/>')
    parts.append("</svg>")
    return "".join(parts)


# ---- the ribbon
CLASSES = [("gb", "Ground"), ("ld", "Line"), ("fb", "Fly"), ("pu", "Pop")]
RW, RH = 300, 64


def ribbon(p: dict[str, Any], fp: dict[str, Any], pit: bool) -> str:
    mix, lg = p["mix"], p["league_mix"]
    mine, theirs = fp.get("class_mine"), fp.get("class_league")
    parts = [f'<svg class="bbp-rb" viewBox="0 0 {RW} {RH}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    x = 0.0
    cum = 0.0
    for k, name in CLASSES:
        w = mix[k] / 100 * RW
        if mine and theirs and mine[k] is not None and theirs[k]:
            d = mine[k] - theirs[k]
            t = 0.5 + max(-1, min(1, d / 0.12)) * 0.5 * (-1 if pit else 1)
            fill, op = f"hsl({hue(t):.0f},55%,{40 + 10 * (1 - abs(t - 0.5) * 2):.0f}%)", 1
            tipq = (f" His {name.lower()} contact is worth {mine[k]:.3f} per ball; the league's, {theirs[k]:.3f}."
                    if not pit else f" The {name.lower()}-ball contact he allowed is worth {mine[k]:.3f} per ball; the league's, {theirs[k]:.3f}.")
        else:
            fill, op, tipq = "hsl(215,18%,45%)", 1, ""
        tip = f"{name} balls: {mix[k]:.0f}% of {'the balls he allowed' if pit else 'his batted balls'} (league {lg[k]:.0f}%)." + tipq
        parts.append(f'<rect x="{x:.1f}" y="14" width="{max(w - 1, 0):.1f}" height="26" fill="{fill}" fill-opacity="{op}" data-tip="{esc(tip)}" class="tip"/>')
        if w >= 24:
            parts.append(f'<text x="{x + w / 2:.1f}" y="31" text-anchor="middle" class="rb-lab">{name}</text>')
        x += w
        cum += lg[k] / 100 * RW
        if k != "pu":
            parts.append(f'<path d="M{cum:.1f} 42l-4 7h8z" fill="#fff" fill-opacity="0.85"/>')
    # the barrel share, a gold slice where the line drives meet the fly balls
    barrel = next((m for m in p["metrics"] if m["key"] == "barrel"), None)
    if barrel and not pit:
        bw = barrel["value"] / 100 * RW
        bx = (mix["gb"] + mix["ld"]) / 100 * RW - bw / 2
        parts.append(f'<rect x="{bx:.1f}" y="10" width="{max(bw, 3):.1f}" height="34" rx="1.5" fill="#f5c542" data-tip="{esc(f"Barrels: {barrel['value']:.1f}% of his batted balls (league {barrel['league']:.1f}%). The best contact there is: hard and in the air.")}" class="tip"/>')
    parts.append("</svg>")
    return "".join(parts)


# ---- the luck gauge
GW, GH = 300, 78
LUCK_SPAN = 0.08


def gauge(p: dict[str, Any], scores: list[float], pit: bool) -> tuple[str, str]:
    lk = p["luck"]
    score = -lk["gap"] if pit else lk["gap"]
    kind = "even" if not lk["shown"] else ("lucky" if lk["lucky"] else "unlucky")

    def x_of(v: float) -> float:
        return GW / 2 + max(-1, min(1, v / LUCK_SPAN)) * (GW / 2 - 8)
    parts = [f'<svg class="bbp-gg" viewBox="0 0 {GW} {GH}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    # how the league's players run: a faint silhouette above the track
    bins = [0] * 24
    for s in scores:
        i = int((max(-LUCK_SPAN, min(LUCK_SPAN - 1e-9, s)) + LUCK_SPAN) / (2 * LUCK_SPAN) * 24)
        bins[i] += 1
    top = max(bins) or 1
    bw = (GW - 16) / 24
    for i, n in enumerate(bins):
        h = 30 * n / top
        parts.append(f'<rect x="{8 + i * bw:.1f}" y="{46 - h:.1f}" width="{bw - 1:.1f}" height="{h:.1f}" fill="#fff" fill-opacity="0.12"/>')
    # about-even zone and the track
    z0, z1 = x_of(-md.LUCK_SHOWN_AT), x_of(md.LUCK_SHOWN_AT)
    parts.append(f'<rect x="{z0:.1f}" y="46" width="{z1 - z0:.1f}" height="6" fill="#fff" fill-opacity="0.16"/>')
    parts.append(f'<rect x="8" y="46" width="{GW - 16}" height="6" rx="3" fill="#fff" fill-opacity="0.08"/>')
    parts.append(f'<path d="M8 49h{x_of(0) - 8:.1f}" stroke="#9b59b6" stroke-width="6" stroke-linecap="round" stroke-opacity="0.35" fill="none"/>')
    parts.append(f'<path d="M{x_of(0):.1f} 49h{GW - 8 - x_of(0):.1f}" stroke="#2ecc71" stroke-width="6" stroke-linecap="round" stroke-opacity="0.35" fill="none"/>')
    color = {"lucky": "#2ecc71", "unlucky": "#b88ad0", "even": "#c9c9d1"}[kind]
    mx = x_of(score)
    pin = ("He produced {a:.3f} on contact; his contact should have produced {b:.3f}." if not pit
           else "He allowed {a:.3f} on contact; the contact he allowed should have allowed {b:.3f}.").format(a=lk["produced"], b=lk["expected"])
    ahead = sum(1 for s in scores if s < score)
    tip = pin + f" Gap {lk['gap']:+.3f}. " + (f"Luckier than {100 * ahead / len(scores):.0f}% of the league's players." if scores else "")
    parts.append(f'<path d="M{mx:.1f} 44l-6 -10h12z" fill="{color}" stroke="#16213e" stroke-width="1.5" class="tip" data-tip="{esc(tip)}"/>')
    parts.append(f'<circle cx="{mx:.1f}" cy="49" r="7" fill="{color}" stroke="#16213e" stroke-width="2" class="tip" data-tip="{esc(tip)}"/>')
    parts.append(f'<text x="8" y="72" class="ax">unlucky</text><text x="{GW - 8}" y="72" text-anchor="end" class="ax">lucky</text>')
    parts.append("</svg>")
    return "".join(parts), kind


def verdict_word(kind: str) -> str:
    return {"lucky": "Running lucky", "unlucky": "Running unlucky", "even": "About even"}[kind]
