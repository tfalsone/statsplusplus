"""Player-page projection displays from the stored outcome view (finalization §6z). Pure: no I/O, no DB.

Every number comes from what the batch stored (``player_outcome_view.detail``, ``evaluation.outcome_detail``) or from the
page's own peer pool; nothing here rebuilds a distribution. Plain words only on screen: FV is his expected grade counting
the chance he doesn't make it; Upside is the 1 in 10 chance he reaches that grade or better.

* ``peer_bell``: the positional bell of MLB players at his position (Now dot; peak middle half as a slice; 1 in 10 as a
  thin mark; scouted potential as a faint ring; labels are peer shares; quartile shading of the field).
* ``tool_projection`` / ``pitch_projection``: one rated row's two-segment rail (middle half, then to the 1-in-10 value; a
  notch at the 1-in-2 value) with its hover zones on the 5-point scale.
* ``fan_chart``: composite history then nested bands by age to his peak age, the full-closure path to potential.
* ``outlook_panel``: the FV grade buckets with WAR labels, potential marker, one summary sentence.
* ``comp_markers``: the named comps on a WAR-a-season scale.
"""

from __future__ import annotations

import html
import json
import math
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as LADDER

# App grade colours (``web/static/style.css`` ``.grade-cur[data-g]``), by 5-point grade.
GRADE_HEX: dict[int, str] = {20: "#c0392b", 25: "#d35400", 30: "#e67e22", 35: "#f39c12", 40: "#f1c40f", 45: "#d4ac0d",
                             50: "#b7b020", 55: "#7daf24", 60: "#27ae60", 65: "#1e8449", 70: "#2196a8", 75: "#2980b9",
                             80: "#3a6fd8"}
MIN_SEGMENT = 0.3                                # rating points: narrower segments are collapsed
PAGE_TOOLS = {"hit": "contact", "gap": "gap", "power": "power", "eye": "eye", "krate": "avoidk"}   # page rating key -> bat tool (§6z7)
NOWC, BANDC, UPC, POTC, AVGC = "#4caf50", "#f0b429", "#ffd166", "#f3e3b0", "#8a8a9a"
SHADES = ("#1b2f52", "#22406b", "#2a4f82", "#335e96")
_Q = (0.1, 0.25, 0.5, 0.75, 0.9)                  # order of the stored per-age quantiles (outcome_detail.QS)
_e = html.escape


def r5(x: float) -> int:
    """A rating on the 5-point grade scale (colour only)."""
    return int(max(20, min(80, round(float(x) / 5.0) * 5)))


def grade_hex(x: float) -> str:
    return GRADE_HEX[r5(x)]


def _rgba(h: str, a: float) -> str:
    return f"rgba({int(h[1:3], 16)},{int(h[3:5], 16)},{int(h[5:7], 16)},{a})"


def bar_pct(v: float) -> float:
    """Horizontal position (percent) of a 20-80 rating on a grade bar."""
    return (float(v) - 20.0) / 60.0 * 100.0 if v > 20 else 2.0


def one_in(p: float) -> str:
    """A small chance as plain odds: "about 1 in 140" (tens above 100), "essentially never" at 0."""
    if p <= 0:
        return "essentially never"
    k = 1.0 / p
    if k < 1.5:
        return "almost always"
    return f"about 1 in {int(round(k, -1)) if k >= 100 else int(round(k))}"


def pool_label(bucket: str) -> str:
    """The peer pool named on the page: "MLB COFs", "MLB SPs"."""
    return "MLB " + {"C": "Cs", "COF": "COFs"}.get(bucket, f"{bucket}s")


def peer_share(pool: Sequence[float], x: float) -> float:
    """Share (0-100) of the pool below ``x`` (ties count half)."""
    n = len(pool)
    if not n:
        return 0.0
    lo = sum(1 for v in pool if v < x - 1e-9)
    eq = sum(1 for v in pool if abs(v - x) <= 1e-9)
    return 100.0 * (lo + 0.5 * eq) / n


def label_width(txt: str) -> float:
    return 6.6 * len(txt) + 6


def _place(labels: list[dict[str, Any]], width: float, gap: float = 6.0) -> list[dict[str, Any]]:
    """Lay the bell labels out on two rows (0 = lower, 1 = upper). Same row: boxes never overlap (``gap`` apart). Other
    row: centres stay at least a quarter of the two widths apart, so close labels read as two staggered labels, not a
    stack. Each label takes the valid spot nearest its anchor ``x`` (lower row preferred on a near tie). Adds ``lx``
    (box centre), ``row`` and ``w`` to each label."""
    placed: list[tuple[int, float, float]] = []                       # (row, centre, width)

    def ok(r: int, c: float, w: float) -> bool:
        for r2, c2, w2 in placed:
            if r2 == r and abs(c - c2) < (w + w2) / 2 + gap:
                return False
            if r2 != r and abs(c - c2) < (w + w2) / 4:
                return False
        return True
    out = []
    for lab in sorted(labels, key=lambda d: d["x"]):
        w = label_width(lab["txt"])
        lo, hi = 12 + w / 2, width - 12 - w / 2
        cands = [lab["x"]]
        for _, c2, w2 in placed:
            d = (w + w2) / 2 + gap
            cands += [c2 + d, c2 - d, c2 + (w + w2) / 4, c2 - (w + w2) / 4]
        best = None
        for r in (0, 1):
            for c in cands:
                c = min(max(c, lo), hi)
                cost = abs(c - lab["x"]) + (8 if r else 0)
                if ok(r, c, w) and (best is None or cost < best[0]):
                    best = (cost, r, c)
        _, r, c = best if best else (0, 1, min(max(lab["x"], lo), hi))
        placed.append((r, c, w))
        out.append({**lab, "lx": c, "row": r, "w": w})
    return out


# ---------------------------------------------------------------------------- the positional bell (§6r V1 option a)

def pool_quantile(pool: Sequence[float], share: float) -> float:
    """The pool value at peer share ``share`` (0-100); inverse of ``peer_share`` on distinct values, linear between."""
    v = sorted(float(x) for x in pool)
    pos = min(len(v) - 1.0, max(0.0, share / 100.0 * len(v) - 0.5))
    i = int(pos)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (pos - i)


def war_marks(detail: Mapping[str, Any]) -> tuple[float, float, float, float, float]:
    """The WAR a stored view puts at Now, the middle half's two edges, 1 in 10 and scouted potential."""
    pw = detail["peak_war"]
    return float(detail["w0"]), float(pw[1]), float(pw[3]), float(pw[4]), float(detail["w1"])


def peer_bell(pool: Sequence[float], now: float, *, bucket: str, peak: Optional[Sequence[float]] = None,
              potential: Optional[float] = None, war_pool: Optional[Sequence[float]] = None,
              marks_war: Optional[Sequence[float]] = None) -> Optional[dict[str, Any]]:
    """The bell of MLB composites at his position with his marks. ``peak`` is the stored peak composite at the
    ``outcome_detail.QS`` quantiles (None for an established player: Now only); ``potential`` his scouted potential.

    Pitchers (no WAR-to-composite chain): ``war_pool`` is the peak WAR of the MLB pitchers in ``pool`` and ``marks_war``
    his outcome WAR at Now, middle half (low, high), 1 in 10 and potential (``war_marks``). Each mark's peer share is
    counted in WAR; the mark is drawn at the pool's composite of that same share, so the bell stays the composite bell
    and the labels stay peer shares."""
    v = sorted(float(x) for x in pool)
    n = len(v)
    if n < 5:
        return None
    wsh: list[float] = []
    by_war = bool(war_pool) and marks_war is not None and peak is not None and potential is not None
    if by_war:
        assert war_pool is not None and marks_war is not None
        wsh = [peer_share(war_pool, float(w)) for w in marks_war]
        wsh = [max(wsh[:i + 1]) for i in range(5)]                    # monotone along Now <= a <= z <= 1 in 10 <= potential
        pos = [pool_quantile(v, s) for s in wsh]
        now = pos[0]
        peak = [0.0, pos[1], 0.0, pos[2], pos[3]]
        potential = pos[4]
    mean = sum(v) / n
    sd = (sum((a - mean) ** 2 for a in v) / n) ** 0.5
    h = max(1.5, 1.06 * sd * n ** -0.2)
    prospect = peak is not None and potential is not None
    pts = [v[0] - 3, v[-1] + 3, float(now) - 3] + ([float(potential) + 3] if prospect else [])   # type: ignore[arg-type]
    lo, hi = min(pts), max(pts)
    W, H, base, top, x0, x1 = 560.0, 176.0, 150.0, 64.0, 16.0, 544.0

    def raw(x: float) -> float:
        return sum(math.exp(-0.5 * ((x - a) / h) ** 2) for a in v)
    mx = max(raw(lo + i * (hi - lo) / 400) for i in range(401)) or 1.0

    def X(c: float) -> float:
        return x0 + (c - lo) / (hi - lo) * (x1 - x0)

    def Y(c: float) -> float:
        return base - (base - top) * raw(c) / mx
    q = [v[min(n - 1, int(f * n))] for f in (0.25, 0.5, 0.75)]
    s = [f'<svg viewBox="0 0 {W:.0f} {H:.0f}" width="100%" style="display:block;height:auto" class="peer-bell">']

    def poly(a: float, b: float, fill: str, op: float) -> None:
        xs = [a + i * (b - a) / 60 for i in range(61)]
        p = [f"{X(a):.1f},{base}"] + [f"{X(x):.1f},{Y(x):.1f}" for x in xs] + [f"{X(b):.1f},{base}"]
        s.append(f'<polygon points="{" ".join(p)}" fill="{fill}" opacity="{op}"/>')
    edges = [lo] + q + [hi]
    for i in range(4):
        poly(edges[i], edges[i + 1], SHADES[i], 1)
    for k, qv in enumerate(q):
        s.append(f'<line x1="{X(qv):.1f}" y1="{Y(qv):.1f}" x2="{X(qv):.1f}" y2="{base}" stroke="#7fa6d6" '
                 f'stroke-width="{1.2 if k == 1 else 0.7}" opacity="0.6"/>')
    xs = [lo + i * (hi - lo) / 200 for i in range(201)]
    s.append(f'<polyline points="{" ".join(f"{X(x):.1f},{Y(x):.1f}" for x in xs)}" fill="none" stroke="#5aa9e6" stroke-width="1.6"/>')
    s.append(f'<line x1="{x0}" y1="{base}" x2="{x1}" y2="{base}" stroke="#0f3460"/>')
    who = pool_label(bucket)
    tops: dict[str, float] = {NOWC: Y(float(now))}
    shares = {"now": wsh[0] if by_war else peer_share(v, float(now))}
    mk: list[tuple[str, float, float, str, str, int, float]] = [        # (name, x, share, colour, tag, weight, opacity)
        ("Now", X(float(now)), shares["now"], NOWC, "now", 700, 1)]
    bands: list[dict[str, Any]] = []
    if prospect:
        assert peak is not None and potential is not None
        a, z, u = float(peak[1]), float(peak[3]), float(peak[4])
        pot = float(potential)
        if by_war:
            shares.update(a=wsh[1], z=wsh[2], u=wsh[3], pot=wsh[4])
        else:
            shares.update(a=peer_share(v, a), z=peer_share(v, z), u=peer_share(v, u), pot=peer_share(v, pot))
        poly(a, z, BANDC, 0.8)
        s.append(f'<rect x="{X(a):.1f}" y="{base + 2}" width="{max(3.0, X(z) - X(a)):.1f}" height="5" rx="2" fill="{BANDC}"/>')
        s.append(f'<line x1="{X(u):.1f}" y1="{Y(u) - 2:.1f}" x2="{X(u):.1f}" y2="{base}" stroke="{UPC}" stroke-width="1.6"/>')
        s.append(f'<circle cx="{X(pot):.1f}" cy="{Y(pot):.1f}" r="4.5" fill="#16213e" stroke="{POTC}" stroke-width="1.3" '
                 f'stroke-dasharray="2 1.5" opacity="0.8"/>')
        tops.update({BANDC: Y((a + z) / 2), UPC: Y(u), POTC: Y(pot)})
        rng = (f"{shares['a']:.0f}–{shares['z']:.0f}%" if round(shares["a"]) != round(shares["z"])
               else f"{shares['a']:.0f}%")
        bands.append({"x": X((a + z) / 2), "txt": rng, "col": BANDC, "wt": 700, "op": 1,
                      "tip": f"Peak, middle half: better than {rng} of {who}",
                      "marks": [(X((a + z) / 2), tops[BANDC] - 4, BANDC)]})
        mk += [("1 in 10", X(u), shares["u"], UPC, "u", 700, 1), ("scouted potential", X(pot), shares["pot"], POTC, "pot", 600, 0.85)]
    s.append(f'<circle cx="{X(float(now)):.1f}" cy="{Y(float(now)):.1f}" r="5.5" fill="{NOWC}" stroke="#fff" stroke-width="1.2"/>')
    labels: list[dict[str, Any]] = list(bands)
    done: set[int] = set()
    for i, (nm, x, sh, col, tag, wt, op) in enumerate(mk):          # marks at the same rounded share share one label
        if i in done:
            continue
        grp = [j for j in range(i, len(mk)) if j not in done and round(mk[j][2]) == round(sh)]
        done.update(grp)
        names = [mk[j][0] for j in grp]
        who_txt = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        if names == ["1 in 10"]:
            who_txt = "Peak, 1 in 10"
        elif names == ["scouted potential"]:
            who_txt = "Scouted potential"
        mks = [(mk[j][1], tops[mk[j][3]] - (8 if mk[j][3] in (NOWC, POTC) else 4), mk[j][3]) for j in grp]
        labels.append({"x": sum(m[0] for m in mks) / len(mks), "txt": f"{sh:.0f}%", "col": mk[grp[0]][3] if len(grp) == 1 else
                       (UPC if UPC in [m[2] for m in mks] else col), "wt": wt, "op": op, "marks": mks,
                       "tip": f"{who_txt}: better than {sh:.0f}% of {who}"})
    row_y = {0: 46, 1: 26}
    for lab in _place(labels, W):
        y = row_y[lab["row"]]
        for mx_, ty, mcol in lab["marks"]:
            s.append(f'<line x1="{lab["lx"]:.1f}" y1="{y + 3}" x2="{mx_:.1f}" y2="{ty:.1f}" stroke="{mcol}" '
                     f'stroke-width="0.8" stroke-dasharray="2 2" opacity="0.55"/>')
        s.append(f'<text x="{lab["lx"]:.1f}" y="{y}" fill="{lab["col"]}" font-size="12" font-weight="{lab["wt"]}" '
                 f'text-anchor="middle" opacity="{lab["op"]}" stroke="#16213e" stroke-width="4" paint-order="stroke" '
                 f'style="cursor:help"><title>{_e(lab["tip"])}</title>{_e(lab["txt"])}</text>')
    s.append("</svg>")
    return {"svg": "".join(s), "pool": who, "n": n, "mean": mean, "shares": {k: round(x, 1) for k, x in shares.items()},
            "prospect": prospect}


# ---------------------------------------------------------------------------- the tool rail (§6w, §6y inset)

def _chance_at(curve: Sequence[Sequence[float]], f: float) -> float:
    """The stored survival curve ``[[share, chance], ...]`` at share ``f`` (linear between points)."""
    if f <= curve[0][0]:
        return float(curve[0][1])
    for (a, pa), (b, pb) in zip(curve, curve[1:]):
        if f <= b:
            return float(pa + (pb - pa) * (f - a) / (b - a)) if b > a else float(pb)
    return float(curve[-1][1])


RAIL_ALPHA = (0.78, 0.42)          # middle half (brighter), from there to the 1 in 10 value (fainter)
MARK_ZONE = 0.75                   # rating points either side of the notch / 1-in-10 end / potential that name that mark


def g5(x: float) -> int:
    """A rating shown on the app's 5-point scale (half up, 20 to 80): the hover's values, as the chip."""
    from statsplusplus.evaluation.outcome_view import grade5
    return int(max(20, min(80, grade5(x))))


def _pct(p: float) -> str:
    r = int(round(p * 100))
    return "under 1%" if r < 1 else f"{r}%"


def rail_hover(cur: float, pot: float, v75: float, v50: Optional[float], v25: float, v10: float,
               chance: Optional[Any], pot_txt: Optional[str]) -> list[list[Any]]:
    """The hover readout of a two-segment rail as zones ``[[from, to, text], ...]`` over the bar's rating axis (20 to
    potential; the page prefixes the rating's label). Every value is on the app's 5-point scale (``g5``), as the chip.

    Today ('40 today'), the notch at the 1-in-2 value ('50 · his most likely landing'), the middle half
    ('45-55 · his middle outcomes'), the 1-in-10 end ('65 · 1 in 10 gets this far') and potential
    ('75 · scouted potential · about 1 in N'). Elsewhere a tool (``chance``: rating -> chance of getting at least that far)
    reads '60 · he gets this far 26% of the time' at the rounded value; a pitch (no ``chance``) has values only: below the
    middle half it reads today, past it the 1-in-10 value, past that potential."""
    cut: list[tuple[float, float, str]] = []

    def add(lo: float, hi: float, text: str) -> None:
        if hi > lo + 1e-9:
            cut.append((lo, hi, text))

    today = f"{g5(cur)} today"
    mid = f"{g5(v75)}-{g5(v25)}" if g5(v75) != g5(v25) else f"{g5(v75)}"
    pts = [(20.0, cur, today)]
    pts.append((cur, v75, ""))                                                # tool: chance; pitch: today
    pts.append((v75, v25, f"{mid} · his middle outcomes"))
    pts.append((v25, v10 - MARK_ZONE, ""))                                    # tool: chance; pitch: the 1-in-10 value
    pts.append((max(v25, v10 - MARK_ZONE), v10 + MARK_ZONE, f"{g5(v10)} · 1 in 10 gets this far"))
    pts.append((v10 + MARK_ZONE, pot - MARK_ZONE, ""))                        # tool: chance; pitch: potential
    pot_line = f"{g5(pot)} · scouted potential" + (f" · {pot_txt}" if chance is not None and pot_txt else "")
    pts.append((max(v10 + MARK_ZONE, pot - MARK_ZONE), pot + 1e-6, pot_line))
    fills = ("", today, "", f"{g5(v10)} · 1 in 10 gets this far", "", f"{g5(pot)} · scouted potential", "")
    for i, (lo, hi, text) in enumerate(pts):
        lo, hi = max(lo, cut[-1][1] if cut else 20.0), min(hi, pot + 1e-6)
        if hi <= lo + 1e-9:
            continue
        if text:
            add(lo, hi, text)
        elif chance is None:
            add(lo, hi, fills[i])
        else:                                                                  # split at the 5-point rounding boundaries
            x = lo
            while x < hi - 1e-9:
                v = g5(x)
                nxt = min(hi, v + 2.5 if v + 2.5 > x + 1e-9 else v + 7.5)
                add(x, nxt, today if v <= g5(cur) else f"{v} · he gets this far {_pct(float(chance(v)))} of the time")
                x = nxt
    def override(zs: list[tuple[float, float, str]], lo: float, hi: float, text: str) -> list[tuple[float, float, str]]:
        out: list[tuple[float, float, str]] = []
        for a, b, t in zs:
            if b <= lo or a >= hi:
                out.append((a, b, t))
                continue
            if a < lo:
                out.append((a, lo, t))
            if b > hi:
                out.append((hi, b, t))
        out.append((lo, hi, text))
        return sorted(out)
    if v50 is not None and v75 <= v50 <= v25:                                  # the notch overrides the middle half
        cut = override(cut, max(v50 - MARK_ZONE, v75, cur), min(v50 + MARK_ZONE, v25, pot), f"{g5(v50)} · his most likely landing")
    cut = override(cut, max(cur, pot - MARK_ZONE), pot + 1e-6, pot_line)       # potential always reads as potential
    return [[round(a, 3), round(b, 3), t] for a, b, t in cut if b > a + 1e-9]


def two_segment_rail(cur: float, pot: float, v75: float, v50: Optional[float], v25: float, v10: float, *,
                     chance: Optional[Any] = None, pot_txt: Optional[str] = None) -> Optional[dict[str, Any]]:
    """One rated row's rail (§6z5 pitches; every rated row since §6z8): after today's solid bar, the middle half (from the
    3-in-4 value to the 1-in-4 value, brighter) and from there to the 1-in-10 value (fainter), a white notch at the 1-in-2
    value, and the faint bar to scouted potential the panel draws. ``hover`` is ``rail_hover``'s zones (JSON). None
    without a gap or when he stays at today's rating."""
    cur, pot = float(cur), float(pot)
    if pot - cur <= 1e-9:
        return None
    v75 = max(cur, min(pot, v75))
    v25 = max(v75, min(pot, v25))
    v10 = max(v25, min(pot, v10))
    segs = []
    for lo, hi, alpha in ((v75, v25, RAIL_ALPHA[0]), (v25, v10, RAIL_ALPHA[1])):
        if hi - lo >= MIN_SEGMENT:
            col = grade_hex(hi)
            a, b = bar_pct(lo), bar_pct(hi)
            segs.append({"left": round(a, 2), "width": round(b - a, 2), "bg": _rgba(col, alpha), "border": col})
    if not segs:
        return None
    notch = None
    if v50 is not None and v25 - v75 >= MIN_SEGMENT:                          # the notch sits inside a drawn middle half
        v50 = max(v75, min(v25, float(v50)))
        notch = round(bar_pct(v50), 2)
    else:
        v50 = None
    hover = rail_hover(cur, pot, v75, v50, v25, v10, chance, pot_txt)
    return {"cur": cur, "pot": pot, "segments": segs, "notch": notch, "v75": round(v75, 2),
            "v50": round(v50, 2) if v50 is not None else None, "v25": round(v25, 2), "v10": round(v10, 2),
            "hover": json.dumps(hover, separators=(",", ":"), ensure_ascii=False)}


def tool_projection(cur: float, pot: float, share_at: Sequence[float], curve: Sequence[Sequence[float]],
                    pot_chance: float) -> Optional[dict[str, Any]]:
    """A tool's two-segment rail from its stored shares at 3 in 4 / 1 in 2 / 1 in 4 / 1 in 10 and its survival curve
    (calibrated odds: the hover gives the chance at each 5-point value and the chance of reaching potential)."""
    cur, pot = float(cur), float(pot)
    gap = pot - cur
    if gap <= 1e-9 or len(share_at) < 4:
        return None
    v75, v50, v25, v10 = (cur + max(0.0, min(1.0, float(f))) * gap for f in share_at[:4])

    def chance(v: float) -> float:
        return _chance_at(curve, max(0.0, min(1.0, (float(v) - cur) / gap)))
    return two_segment_rail(cur, pot, v75, v50, v25, v10, chance=chance, pot_txt=one_in(pot_chance))


def pitch_projection(cur: float, pot: float, share: Sequence[float], share50: Optional[float] = None) -> Optional[dict[str, Any]]:
    """A pitch's two-segment rail from its stored shares at 3 in 4, 1 in 4 and 1 in 10 (and 1 in 2 when stored, the notch).
    Values only, no odds (pitch rows are not calibrated across leagues)."""
    cur, pot = float(cur), float(pot)
    gap = pot - cur
    if gap <= 1e-9 or len(share) < 3:
        return None
    v75, v25, v10 = (cur + max(0.0, min(1.0, float(s))) * gap for s in share[:3])
    v50 = cur + max(0.0, min(1.0, float(share50))) * gap if share50 is not None else None
    return two_segment_rail(cur, pot, v75, v50, v25, v10)


def tool_projections(detail: Optional[Mapping[str, Any]], tools: Mapping[str, tuple[Any, Any]]
                     ) -> dict[str, dict[str, Any]]:
    """The tool rails of every rating ``tools`` names (key -> (today, potential) as the panel shows them). Hitters: one
    own marks for each of the five bat tools (contact, gap, power, eye, avoid K; §6z7; the unit's shared share for a detail
    stored before that and for BABIP); pitchers: each tool's own progress (keys ``stuff``, ``movement`` /
    ``hra`` (the league's movement tool), ``control``) and each pitch's simplified rail (keys ``pitch:<column>``, from the
    stored ``pitches`` marks). Empty without a stored view."""
    if not detail:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for col, t in (detail.get("pitches") or {}).items():
        cp = tools.get("pitch:" + col)
        if cp and cp[0] is not None and cp[1] is not None:
            row = pitch_projection(cp[0], max(cp[0], cp[1]), t["share"], t.get("share50"))
            if row is not None:
                out["pitch:" + col] = row
    if detail.get("kind") == "hitter":
        for key, (c, p) in tools.items():
            if c is None or p is None:
                continue
            own = (detail.get("tools") or {}).get(PAGE_TOOLS.get(key, ""))
            if own:       # §6z7: the tool's own marks, curve and chance of potential
                row = tool_projection(c, max(c, p), own["share_at"], own["share_curve"], own["p_reach"])
            else:         # a detail stored before §6z7, or a rating with no own development (BABIP): the unit's shared share
                row = tool_projection(c, max(c, p), detail["share_at"], detail["share_curve"], detail["pot_odds"])
            if row is not None:
                out[key] = row
        return out
    mv = "hra" if detail.get("movement_tool") == "hra" else "movement"
    for tool, t in (detail.get("tools") or {}).items():
        key = mv if tool == "movement" else tool
        cp = tools.get(key)
        if not cp or cp[0] is None or cp[1] is None:
            continue
        row = tool_projection(cp[0], max(cp[0], cp[1]), t["share_at"], t["share_curve"], t["p_reach"])
        if row is not None:
            out[key] = row
    return out


# ---------------------------------------------------------------------------- the fan chart (§6r V4)

def fan_chart(history: Sequence[Mapping[str, Any]], *, age: float, now: float, bucket: str, pos_avg: Optional[float],
              detail: Optional[Mapping[str, Any]] = None, potential: Optional[float] = None,
              aging: Optional[Sequence[tuple[float, float]]] = None) -> Optional[dict[str, Any]]:
    """Composite history (``{age, comp, cur}``; earlier-model points dimmed), then for a prospect the stored bands by age
    to his peak age (middle half darker; out to 1 in 10 either side lighter) and the full-closure path to scouted
    potential; for an established player the aging projection line (``aging``: (age, composite))."""
    hist = [h for h in sorted(history, key=lambda h: h["age"]) if h.get("comp") and h["comp"] > 20]
    years = list(detail["years"]) if detail else []
    prospect = bool(years) and potential is not None
    if not prospect and not aging and len(hist) < 2:
        return None
    W, H = 700.0, 300.0
    L, R, T, B = 40.0, 230.0, 22.0, 26.0
    xs = [float(h["age"]) for h in hist] + [float(age)]
    ys = [float(h["comp"]) for h in hist] + [float(now)] + ([float(pos_avg)] if pos_avg is not None else [])
    if prospect:
        xs.append(float(years[-1]["age"]))
        ys += [years[-1]["comp"][0], years[-1]["comp"][4], float(potential)]   # type: ignore[arg-type]
    elif aging:
        xs += [a for a, _ in aging]
        ys += [c for _, c in aging]
    x0, x1 = min(xs), max(xs)
    if x1 - x0 < 1:
        x1 = x0 + 1
    y0, y1 = min(ys) - 3, max(ys) + 3

    def X(a: float) -> float:
        return L + (a - x0) / (x1 - x0) * (W - L - R)

    def Y(v: float) -> float:
        return T + (1 - (v - y0) / (y1 - y0)) * (H - T - B)
    s = [f'<svg viewBox="0 0 {W:.0f} {H:.0f}" width="100%" style="display:block;height:auto" class="fan-chart">']
    s.append(f'<text x="4" y="{T - 9}" fill="#8a8a9a" font-size="9.5">Composite</text>')
    for v in sorted({t for t in (int(math.ceil((y0 + 2) / 10.0)) * 10, int(math.floor((y1 - 2) / 10.0)) * 10, 50)
                     if y0 <= t <= y1}):
        s.append(f'<line x1="{L}" y1="{Y(v):.1f}" x2="{W - R}" y2="{Y(v):.1f}" stroke="#0f3460" stroke-width="0.6"/>')
        s.append(f'<text x="{L - 6}" y="{Y(v) + 3:.1f}" fill="#6a6a7a" font-size="9" text-anchor="end">{v}</text>')
    for a in range(int(math.ceil(x0 - 1e-9)), int(math.floor(x1 + 1e-9)) + 1):
        s.append(f'<text x="{X(a):.1f}" y="{H - 8}" fill="#6a6a7a" font-size="9" text-anchor="middle">{a}</text>')
    if pos_avg is not None:
        s.append(f'<line x1="{L}" y1="{Y(pos_avg):.1f}" x2="{W - R}" y2="{Y(pos_avg):.1f}" stroke="{AVGC}" stroke-width="1" '
                 f'stroke-dasharray="5 4" opacity="0.5"/>')
        s.append(f'<text x="{L + 4}" y="{Y(pos_avg) - 4:.1f}" fill="{AVGC}" font-size="9.5" opacity="0.8">'
                 f'{_e(pool_label(bucket))} average {round(pos_avg)}</text>')
    ends: list[tuple[float, str, str, float]] = []
    xe = W - R + 8
    if prospect:
        assert detail is not None and potential is not None

        def pts(k: int) -> list[tuple[float, float]]:
            return [(float(age), float(now))] + [(float(y["age"]), float(y["comp"][k])) for y in years]

        def band(kl: int, kh: int, op: float) -> None:
            up, lo = pts(kh), pts(kl)
            s.append(f'<polygon points="{" ".join(f"{X(a):.1f},{Y(v):.1f}" for a, v in up + lo[::-1])}" fill="{BANDC}" opacity="{op}"/>')
        band(0, 4, 0.22)
        band(1, 3, 0.34)
        med = pts(2)
        s.append('<polyline points="' + " ".join(f"{X(a):.1f},{Y(v):.1f}" for a, v in med)
                 + f'" fill="none" stroke="{BANDC}" stroke-width="1.2" opacity="0.85"/>')
        den = med[-1][1] - float(now)
        span = med[-1][0] - med[0][0] or 1.0
        full = [(a, float(now) + (float(potential) - float(now)) * ((v - float(now)) / den if den > 1e-6 else (a - med[0][0]) / span))
                for a, v in med]
        s.append('<polyline points="' + " ".join(f"{X(a):.1f},{Y(v):.1f}" for a, v in full)
                 + f'" fill="none" stroke="{POTC}" stroke-width="1" stroke-dasharray="3 3" opacity="0.75"/>')
        last = years[-1]["comp"]
        odds = one_in(float(detail.get("pot_odds") or 0.0)).replace("about ", "")
        ends = [(Y(float(potential)), f"Scouted potential {round(potential)} · {odds}", POTC, 0.85),
                (Y(last[4]), f"1 in 10 above {round(last[4])}", UPC, 1.0),
                (Y(last[2]), f"Middle half {round(last[1])}–{round(last[3])}", BANDC, 1.0),
                (Y(last[0]), f"1 in 10 below {round(last[0])}", UPC, 0.7)]
    elif aging:
        sh = float(now) - aging[0][1]
        ln = [(a, c + sh) for a, c in aging]
        s.append('<polyline points="' + " ".join(f"{X(a):.1f},{Y(v):.1f}" for a, v in [(float(age), float(now))] + ln)
                 + f'" fill="none" stroke="{BANDC}" stroke-width="2" stroke-dasharray="5 3"/>')
        ends = [(Y(ln[-1][1]), f"Projected {round(ln[-1][1])} at {int(ln[-1][0])}", BANDC, 1.0)]
    prev: Optional[float] = None
    for y, txt, col, op in sorted(ends, key=lambda t: t[0]):
        if prev is not None and y - prev < 14:
            y = prev + 14
        prev = y
        s.append(f'<text x="{xe}" y="{y + 3:.1f}" fill="{col}" font-size="11" font-weight="600" opacity="{op}">{_e(txt)}</text>')
    for h0, h1 in zip(hist, hist[1:]):
        dim = not (h0.get("cur") and h1.get("cur"))
        s.append(f'<line x1="{X(h0["age"]):.1f}" y1="{Y(h0["comp"]):.1f}" x2="{X(h1["age"]):.1f}" y2="{Y(h1["comp"]):.1f}" '
                 f'stroke="{NOWC}" stroke-width="1.6" opacity="{0.3 if dim else 0.9}"/>')
    for h in hist:
        if not h.get("cur"):
            s.append(f'<circle cx="{X(h["age"]):.1f}" cy="{Y(h["comp"]):.1f}" r="2.5" fill="{NOWC}" opacity="0.3">'
                     f'<title>Earlier model: {h["comp"]}</title></circle>')
    if hist:
        hl = hist[-1]
        s.append(f'<line x1="{X(hl["age"]):.1f}" y1="{Y(hl["comp"]):.1f}" x2="{X(age):.1f}" y2="{Y(now):.1f}" stroke="{NOWC}" '
                 f'stroke-width="1.6" opacity="{0.9 if hl.get("cur") else 0.3}"/>')
    s.append(f'<circle cx="{X(age):.1f}" cy="{Y(now):.1f}" r="5" fill="{NOWC}" stroke="#fff" stroke-width="1.2"/>')
    s.append(f'<text x="{X(age) - 2:.1f}" y="{Y(now) - 10:.1f}" fill="{NOWC}" font-size="12" font-weight="700" '
             f'text-anchor="middle">{round(now)}</text>')
    s.append("</svg>")
    return {"svg": "".join(s), "prospect": prospect, "dimmed": any(not h.get("cur") for h in hist)}


# ---------------------------------------------------------------------------- the Outlook panel (§6o v2)

def _war_word(w: float) -> str:
    return "½" if abs(w - 0.5) < 0.05 else str(int(round(w)))


def bucket_war_labels() -> list[str]:
    """Each FV bucket's WAR a season, from the documented ladder (Bust is below the FV-40 WAR)."""
    lad = [LADDER[g] for g in (40, 45, 50, 55, 60)]
    return ([f"under {_war_word(LADDER[40])} WAR"] + [f"~{_war_word(w)} WAR" for w in lad]
            + [f"{int(LADDER[65])}+ WAR"])


def _pct_word(v: float) -> str:
    return "under 1" if 0 < v < 0.005 else f"{round(v * 100)}"


def outlook_panel(chart: Mapping[str, Any], probs: Sequence[float], likely_range: Sequence[Any],
                  detail: Optional[Mapping[str, Any]], pot_x: Optional[float]) -> dict[str, Any]:
    """The one Outlook panel of a prospect: the chart's bars with each bucket's WAR a season, the FV diamond and Upside
    tick, scouted potential as one faint end marker with its odds, one summary sentence from the same bucket edges as the
    bars, the middle half. ``pot_x`` is the potential grade's position on the bucket axis."""
    labels = bucket_war_labels()
    bars = [dict(b, war=labels[i]) for i, b in enumerate(chart["bars"])]
    regular, star, bust = sum(probs[3:]), probs[5] + probs[6], probs[0]
    sentence = (f"{_pct_word(regular)}% solid regular (50) or better · {_pct_word(star)}% star (60+) · "
                f"{_pct_word(bust)}% never a regular")
    pot = None
    if detail is not None and detail.get("pot_grade") is not None and pot_x is not None:
        g = int(round(float(detail["pot_grade"]) / 5) * 5)
        pot = {"x": pot_x, "grade": g, "odds": one_in(float(detail.get("pot_odds") or 0.0))}
    return {"bars": bars, "fv": chart["fv"], "fv_x": chart["fv_x"], "upside": chart["upside"],
            "upside_x": chart["upside_x"], "sentence": sentence, "mid": list(likely_range), "pot": pot,
            "nums": (round(regular * 100), round(star * 100), round(bust * 100))}


def established_line(path: Sequence[tuple[float, float]]) -> Optional[str]:
    """An established player's one Outlook line from his stored path ``(age, WAR a season)``."""
    if not path:
        return None
    a, b, end_age = path[0][1], path[-1][1], int(path[-1][0])
    if abs(a - b) < 0.5:
        return f"Projects about {a:.1f} WAR a season through age {end_age}"
    return f"Projects about {a:.1f} WAR a season now, about {b:.1f} by age {end_age}"


# ---------------------------------------------------------------------------- the comps (§6r V6 option B)

def comp_markers(picks: Sequence[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
    """Named markers on a WAR-a-season scale. Each pick: ``label``, ``q`` (0.9 / 0.5 / 0.25), ``war`` (the outcome WAR),
    ``comp`` (``{pid, name, team, age, war}`` or None for no close match) and ``why`` (closest and furthest tools)."""
    if not picks:
        return None
    vals = [x["war"] for x in picks] + [x["comp"]["war"] for x in picks if x.get("comp")]
    hi = float(max(vals)) + 0.6
    lo = min(0.0, float(min(vals)) - 0.4)

    def X(w: float) -> float:
        return 4 + (float(w) - lo) / (hi - lo) * 92
    ticks = [{"x": round(X(w), 2), "label": w} for w in range(int(math.ceil(lo)), int(hi) + 1)]
    items = sorted(((X(x["comp"]["war"] if x.get("comp") else x["war"]), x) for x in picks), key=lambda t: t[0])
    out, lvl, last_end = [], 0, -1e9
    for px, x in items:
        nm = x["comp"]["name"] if x.get("comp") else "No close match"
        wd = (6.8 * len(nm) + 12) / 700 * 100
        lvl = 0 if px - wd / 2 > last_end else 1 - lvl
        if lvl == 0:
            last_end = px + wd / 2
        col = UPC if x["q"] == 0.9 else BANDC if x["q"] == 0.5 else AVGC
        side = "r" if px > 62 else ("l" if px < 38 else "c")      # keeps the tooltip inside the panel
        out.append(dict(x, x=round(px, 2), level=lvl, color=col, name=nm, tip_side=side))
    return {"ticks": ticks, "markers": out}
