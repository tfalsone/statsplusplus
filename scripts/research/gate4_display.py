#!/usr/bin/env python3
"""Phase 4 gate, display check on a snapshot (report only; finalization STATUS 4a Step 3).

Runs the web app of a clean ``git archive`` root (``--root``) through Flask's test client. The archive resolves its data
directory from its own project root, which holds only the snapshot copies written by ``gate4_snapshot.py``; no live data is
opened and no server is started. Run with ``PYTHONPATH=<root>/src``.

Per league and named player: the stored row (``evaluation_store``, read-only on the snapshot) gives FV (``fv_str``), the
Upper tail grade (``fv_if_works`` rounded to 5) and the risk label computed HERE from the approved bands (Low < 3, Medium 3-6,
High 6-10, Very High 10-14, Extreme >= 14 of ``fv_if_works - fv_continuous``), independently of the app's adapter. Pages:

* player page ``/player/<pid>``;
* prospect lists ``/league`` (top 100 and the all-prospects table);
* team page ``/team/<org>/minors`` (the farm table) and ``/team/<org>``;
* draft board: ``/league`` draft tab (pool rows) and ``/api/draft-detail/<pid>`` for the five top pool players.

For each page: does the player appear, and does the page show his FV, "UT <grade>" or "Upper tail <grade>", and the label?
Then every rendered page and every template / script is scanned for "If it works" and for the old risk-column paths
(``p.risk`` / ``.risk`` reads that show the stored Low / Medium / High / Extreme label).

    PYTHONPATH=<root>/src python3 scripts/research/gate4_display.py --root data/baselines/gate4/root --out F
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

NAMES = {
    "vmlb": ("Bryce Curry", "Chad Nance", "Noel Rosner", "Joe Read", "Victor Vallejos"),
    "ppl": ("Bobby Teeple", "Mark Hall", "Tristan Cohen", "Bryan Williams", "Garrett Crockett"),
    "emlb": ("Konnor Griffin", "Mauricio Sampayo", "Chi-eun Park", "Mike Clark", "Jorge Becerra"),
}
BANDS = ((3.0, "Low"), (6.0, "Medium"), (10.0, "High"), (14.0, "Very High"))


def label(ut: Optional[float], fvc: Optional[float]) -> Optional[str]:
    if ut is None or fvc is None:
        return None
    g = float(ut) - float(fvc)
    return next((lab for top, lab in BANDS if g < top), "Extreme")


def g5(v: float) -> int:
    return int(round(v / 5)) * 5


def text(page: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))


def near(page_text: str, name: str, width: int = 400) -> list[str]:
    return [page_text[max(0, m.start() - 40): m.start() + width] for m in re.finditer(re.escape(name), page_text)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    root = a.root.resolve()
    sys.path.insert(0, str(root / "web"))
    sys.path.insert(0, str(root / "src"))
    from statsplusplus.data import evaluation_store as store
    os.environ["STATSPP_LEAGUE"] = "vmlb"
    from app import app as flask_app  # noqa: E402  (runs init_schema over <root>/data only)
    import statsplusplus
    assert root in Path(statsplusplus.__file__).resolve().parents, statsplusplus.__file__
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()
    out = [f"# Phase 4 gate, display check (snapshot `{root / 'data'}`; app from `{root}`)", "",
           "Definitions in the header of `gate4_display.py`. Stored = the evaluation row on the snapshot; the label is "
           "recomputed here from the approved bands.", ""]
    seen_if_works: dict[str, int] = {}
    old_risk_pages: dict[str, list[str]] = {}
    for lg, names in NAMES.items():
        os.environ["STATSPP_LEAGUE"] = lg
        conn = sqlite3.connect(f"file:{root / 'data' / lg / 'league.db'}?mode=ro", uri=True)
        recs = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
        org = {int(p): t for p, t in conn.execute(
            "SELECT p.player_id, COALESCE(NULLIF(t.parent_team_id, 0), p.team_id) FROM players p LEFT JOIN teams t ON t.team_id = p.team_id")}
        conn.close()
        pages: dict[str, str] = {}
        for path in ("/league",):
            r = client.get(path)
            pages[path] = r.get_data(as_text=True) if r.status_code < 400 else ""
            out.append(f"- `{lg}` {path}: HTTP {r.status_code}")
        out += ["", f"## {lg}", "",
                "| player | FV / Upper tail / label (stored) | player page | prospect lists (/league) | team farm page | draft detail |",
                "|---|---|---|---|---|---|"]
        for name in names:
            pid = next((p for p, r in recs.items() if r["name"] == name and r["fv"] is not None), None)
            if pid is None:
                out.append(f"| {name} | not in the snapshot | - | - | - | - |")
                continue
            r = recs[pid]
            ut = r["fv_if_works"]
            lab = label(ut, r["fv_continuous"])
            stored = f"{r['fv_str']} / {g5(ut) if ut is not None else '-'} / {lab or '-'} (fvc {r['fv_continuous']:.1f}, UT raw {ut if ut is None else round(ut, 1)})"
            cells = []
            pp = client.get(f"/player/{pid}")
            pt = text(pp.get_data(as_text=True))
            pages[f"/player/{pid}"] = pp.get_data(as_text=True)
            ok_fv = f"FV {r['fv_str']}" in pt or re.search(rf"FV\s+{re.escape(str(r['fv_str']))}\b", pt) is not None
            ok_ut = ut is not None and f"Upper tail {g5(ut)}" in pt
            ok_lab = lab is not None and f"({lab} risk)" in pt
            cells.append(f"HTTP {pp.status_code}; FV {'yes' if ok_fv else 'NO'}, UT {'yes' if ok_ut else 'NO'}, label {'yes' if ok_lab else 'NO'}")
            lt = text(pages["/league"])
            ctx = near(lt, name)
            ok = [c for c in ctx if f"UT {g5(ut)}" in c or re.search(rf"\b{g5(ut)}\b", c)] if ut is not None else []
            cells.append(f"{len(ctx)} rows; UT grade beside the name in {len(ok)}")
            tid = org.get(pid)
            tp = client.get(f"/team/{tid}/minors") if tid else None
            if tp is not None:
                pages[f"/team/{tid}/minors"] = tp.get_data(as_text=True)
                tt = text(tp.get_data(as_text=True))
                c2 = near(tt, name, 300)
                ok2 = [c for c in c2 if f"UT {g5(ut)}" in c] if ut is not None else []
                lab2 = [c for c in c2 if lab and f"{lab}" in c]
                cells.append(f"HTTP {tp.status_code} (team {tid}); {len(c2)} rows, UT {'yes' if ok2 else 'no'}, label text {'yes' if lab2 else 'no'}")
            else:
                cells.append("no org")
            dd = client.get(f"/api/draft-detail/{pid}")
            try:
                dj = dd.get_json(silent=True) or {}
            except Exception:  # noqa: BLE001
                dj = {}
            keys = sorted(k for k in dj if any(s in k for s in ("fv", "risk", "bust", "tail", "works")))
            cells.append(f"HTTP {dd.status_code}; keys {', '.join(keys) or '-'}" + (f"; risk={dj.get('risk')!r}" if "risk" in dj else ""))
            out.append(f"| {name} | {stored} | " + " | ".join(cells) + " |")
        for path, body in pages.items():
            seen_if_works[f"{lg} {path}"] = body.count("If it works") + body.count("if it works")
            t = text(body)
            hits = re.findall(r"(?:Risk|risk)\s*(?:</th>|:)", body)
            if hits:
                old_risk_pages.setdefault(f"{lg} {path}", []).append(f"{len(hits)} 'Risk' header / label markers")
        out.append("")
    out += ["## Rendered pages containing \"If it works\"", ""]
    bad = {k: v for k, v in seen_if_works.items() if v}
    out += ([f"- {k}: {v}" for k, v in bad.items()] or ["- none"]) + [""]
    out += ["## Rendered pages with a 'Risk' column header or 'Risk:' label", ""]
    out += ([f"- {k}: {'; '.join(v)}" for k, v in old_risk_pages.items()] or ["- none"]) + [""]
    out += ["## Source scan (templates and web scripts): \"If it works\" and reads of the stored risk column", ""]
    for f in sorted(list((root / "web" / "templates").glob("*.html")) + list((root / "web").glob("*.py"))
                    + list((root / "scripts").glob("*.py"))):
        s = f.read_text()
        n_iw = len(re.findall(r"[Ii]f it works", s))
        n_risk = len(re.findall(r"(?:\bp|\bpr|\bt|\bc|\bpe|\bval|\bvaluation|\bx|\br|\brow)\.risk\b|\[['\"]risk['\"]\]|\.get\(['\"]risk['\"]\)", s))
        if n_iw or n_risk:
            out.append(f"- `{f.relative_to(root)}`: \"If it works\" {n_iw}, risk-column reads {n_risk}")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
