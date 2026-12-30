#!/usr/bin/env python3
"""Playwright UI sweep (testing pipeline Stage 3).

Boots the Flask app on a fixture league in a TEMP ``STATSPP_DATA_DIR`` (never the
real ``data/``), visits the smoke routes at desktop and narrow widths and checks:

  * HTTP status < 400
  * zero ``console.error`` messages and zero uncaught ``pageerror`` exceptions
  * zero failed ``/static/*`` requests
  * no document-level horizontal overflow, at desktop and at narrow width (existing
    overflowing routes are recorded as known issues; a NEW one fails)
  * axe-core critical/serious violations, ratcheted against a committed baseline
    (``tests/ui_axe_baseline.json``): only NEW violations fail. The same file lists
    ``known_issues`` (existing page problems found by the checks above, recorded but not
    fixed by the PR that added this script); only NEW ones fail. Console and pageerror
    keys carry a short hash of the message, so a different error on the same route is NEW.

``--update-baseline`` records only console, pageerror and overflow findings as known and
refuses (exit 1) when http, exception or static failures exist. Re-record the baseline from
CI output (the sweep job log, with ``UI_CHECK_AXE_DETAIL=1``), not from a local run:
geometry-dependent axe rules such as ``target-size`` count differently on a local machine
and on the CI runner, and a local re-record would lower counts and make CI fail.

Playwright is deliberately not a project dependency. Install it where you run
this (CI does it inside the UI job)::

    pip install playwright && python -m playwright install chromium

Usage::

    PYTHONPATH=src python3 scripts/ui_check.py              # run the sweep
    PYTHONPATH=src python3 scripts/ui_check.py --update-baseline
    python3 scripts/ui_check.py --skip                      # exit 0 (or UI_CHECK_SKIP=1)

Environment: ``UI_CHECK_PORT`` (default 5055), ``UI_CHECK_AXE_JS`` (path to a
local ``axe.min.js``; otherwise ``npm pack axe-core@<pin>`` is used).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = ROOT / "tests" / "ui_axe_baseline.json"

SLUG = "_web_ovr"
AXE_VERSION = "4.10.2"  # exact pin; bump deliberately and re-run --update-baseline
# npm's dist.integrity of the pinned tarball (`npm view axe-core@4.10.2 dist.integrity`).
AXE_INTEGRITY = ("sha512-RE3mdQ7P3FRSe7eqCWoeQ/Z9QXrtniSjp1wUjt5nRC3WIpz5rSCve6o3fsZ2aCpJtrZjSZgjwXAoTO5k4tEI0w==")
DEFAULT_PORT = 5055
SETTLE_MS = int(os.environ.get("UI_CHECK_SETTLE_MS", "1500"))

# Profile smoke routes (docs/frontend_guide.md section 6). Ids match tests/_fixture_league.py.
SMOKE_ROUTES = [
    "/",
    "/league",
    "/team/1",
    "/team/1/minors",
    "/player/100",
    "/player/100/statcast",
    "/offseason",
    "/settings",
    "/changelog",
]
VIEWPORTS = {"desktop": (1280, 800), "narrow": (390, 844)}
# Viewports whose horizontal overflow fails the run (unless recorded as a known issue).
OVERFLOW_FAILS = {"desktop", "narrow"}
# Finding kinds that --update-baseline may record as known; anything else must be fixed.
RECORDABLE_KINDS = {"console", "pageerror", "overflow"}
AXE_IMPACTS = ("critical", "serious")


# ---------------------------------------------------------------------------
# Pure logic (unit-tested in tests/test_ui_check.py; no browser needed)
# ---------------------------------------------------------------------------

def _display(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def has_horizontal_overflow(scroll_width: int, client_width: int) -> bool:
    """True when the document scrolls horizontally (1px tolerance for rounding)."""
    return scroll_width > client_width + 1


def is_static_url(url: str) -> bool:
    """True for same-app ``/static/...`` URLs (any host)."""
    path = url.split("://", 1)[-1]
    path = path[path.find("/"):] if "/" in path else "/"
    return path.split("?", 1)[0].startswith("/static/")


def summarize_axe(violations: list[dict]) -> dict[str, int]:
    """Collapse axe violations to ``{rule_id: affected_node_count}`` (critical/serious only)."""
    out: dict[str, int] = {}
    for v in violations:
        if v.get("impact") in AXE_IMPACTS:
            out[v["id"]] = out.get(v["id"], 0) + len(v.get("nodes", []))
    return out


def compare_axe(current: dict[str, dict[str, int]],
                baseline: dict[str, dict[str, int]]) -> list[str]:
    """Return human-readable NEW violations: a (route, rule) absent from the baseline,
    or with more affected nodes than recorded. Fewer/missing ones are improvements."""
    new: list[str] = []
    for route in sorted(current):
        base = baseline.get(route, {})
        for rule, count in sorted(current[route].items()):
            allowed = base.get(rule, 0)
            if count > allowed:
                new.append(f"{route}: axe '{rule}' {count} node(s) (baseline {allowed})")
    return new


def message_key(kind: str, message: str) -> str:
    """Key suffix for console/pageerror: ``kind:<8 hex of sha1(message)>`` so a different
    error on the same route is not silently accepted."""
    return f"{kind}:{hashlib.sha1(message.encode('utf-8')).hexdigest()[:8]}"


def failure_kind(key: str) -> str:
    """Kind of a failure key ``"<route> [<viewport>] <kind>[:<hash>]"``."""
    return key.split(" ", 2)[2].split(":", 1)[0]


def unrecordable(failures: list[tuple[str, str]]) -> list[str]:
    """Messages of failures that --update-baseline must refuse to record."""
    return [m for k, m in failures if failure_kind(k) not in RECORDABLE_KINDS]


def split_known(failures: list[tuple[str, str]],
                known: list[str]) -> tuple[list[str], list[str]]:
    """Split sweep failures into (new, known). A failure is ``(key, message)`` where the key
    is ``"<route> [<viewport>] <kind>"``; keys listed in the baseline are existing page
    issues that are recorded, not fixed here, and only NEW keys fail the run."""
    known_set = set(known)
    new = [m for k, m in failures if k not in known_set]
    old = [m for k, m in failures if k in known_set]
    return new, old


def format_baseline(axe_version: str, current: dict[str, dict[str, int]],
                    known_issues: list[str] | None = None) -> str:
    """Stable JSON text for the committed baseline (empty routes are kept for coverage)."""
    doc = {
        "axe_core": axe_version,
        "impacts": list(AXE_IMPACTS),
        "known_issues": sorted(set(known_issues or [])),
        "routes": {r: dict(sorted(current[r].items())) for r in sorted(current)},
    }
    return json.dumps(doc, indent=2, sort_keys=False) + "\n"


# ---------------------------------------------------------------------------
# Environment plumbing
# ---------------------------------------------------------------------------

def _server_env(data_dir: str) -> dict[str, str]:
    env = dict(os.environ)
    env["STATSPP_DATA_DIR"] = data_dir
    env["STATSPP_LEAGUE"] = SLUG
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT / "tests")])
    env.pop("FLASK_DEBUG", None)
    return env


def build_fixture(data_dir: str) -> None:
    # The fixture also gets plate appearances, so the player page's Recent form panel is on the page the sweep looks at, and their
    # batted-ball aggregate, so the Statcast tab (/player/100/statcast) and the player page's Statcast line are too.
    code = ("from _fixture_league import build_fixture, seed_plate_appearances; "
            "from statsplusplus.config.league_context import get_data_dir; "
            "from statsplusplus.data import batted_ball_aggregate as bba; "
            "from statsplusplus.data.db import get_connection; "
            f"build_fixture({SLUG!r}, True); seed_plate_appearances({SLUG!r}); "
            f"d = get_data_dir() / {SLUG!r}; c = get_connection(d); bba.refresh(c, d); c.close()")
    res = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                         env=_server_env(data_dir), capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"FAIL: fixture build failed:\n{res.stdout}\n{res.stderr}")


def fetch_axe(workdir: Path) -> str:
    """Return axe.min.js source: UI_CHECK_AXE_JS if set, else `npm pack` of the pinned version."""
    local = os.environ.get("UI_CHECK_AXE_JS")
    if local:
        return Path(local).read_text(encoding="utf-8")
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("FAIL: axe-core needs npm (or set UI_CHECK_AXE_JS to an axe.min.js path)")
    res = subprocess.run([npm, "pack", f"axe-core@{AXE_VERSION}", "--silent"], cwd=workdir,
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"FAIL: npm pack axe-core@{AXE_VERSION} failed:\n{res.stderr}")
    tgz = workdir / res.stdout.strip().splitlines()[-1]
    digest = "sha512-" + base64.b64encode(hashlib.sha512(tgz.read_bytes()).digest()).decode()
    if digest != AXE_INTEGRITY:
        raise SystemExit(f"FAIL: axe-core@{AXE_VERSION} tarball integrity mismatch "
                         f"(got {digest}, expected {AXE_INTEGRITY})")
    with tarfile.open(tgz) as tar:
        member = tar.extractfile("package/axe.min.js")
        if member is None:
            raise SystemExit("FAIL: package/axe.min.js missing from the axe-core tarball")
        return member.read().decode("utf-8")


def start_server(data_dir: str, port: int, log_path: Path) -> subprocess.Popen:
    # New session => own process group, so the whole tree is killed on exit.
    with open(log_path, "wb") as log:  # the child keeps its own dup of the handle
        return subprocess.Popen(
            [sys.executable, "-m", "flask", "--app", str(ROOT / "web" / "app.py"),
             "run", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=_server_env(data_dir), stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True)


def port_in_use(base: str) -> bool:
    try:
        urllib.request.urlopen(base + "/", timeout=2)
        return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


def stop_server(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        try:
            proc.wait(timeout=5)
            break
        except subprocess.TimeoutExpired:
            continue


def wait_ready(base: str, proc: subprocess.Popen, timeout: int = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit("FAIL: flask exited before answering")
        try:
            urllib.request.urlopen(base + "/changelog", timeout=3).read(1)
            return
        except urllib.error.HTTPError:
            return  # it answered
        except OSError:
            time.sleep(0.5)
    raise SystemExit(f"FAIL: server not ready after {timeout}s")


# ---------------------------------------------------------------------------
# Sweep
# ---------------------------------------------------------------------------

# Selectors of the affected nodes per route and rule, printed when a ratchet fails.
AXE_DETAIL: dict[str, dict[str, list[str]]] = {}


def sweep(base: str, axe_js: str) -> tuple[list[tuple[str, str]], list[str], dict[str, dict[str, int]]]:
    """Return (failures, warnings, axe_by_route)."""
    from playwright.sync_api import sync_playwright  # lazy: not a project dependency

    failures: list[tuple[str, str]] = []
    warnings: list[str] = []
    axe_by_route: dict[str, dict[str, int]] = {}
    axe_detail: dict[str, dict[str, list[str]]] = AXE_DETAIL
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for vp_name, (w, h) in VIEWPORTS.items():
                ctx = browser.new_context(viewport={"width": w, "height": h})
                for route in SMOKE_ROUTES:
                    page = ctx.new_page()
                    where = f"{route} [{vp_name}]"

                    def fail(kind: str, msg: str, where: str = where, raw: str = "") -> None:
                        key = message_key(kind, raw) if raw else kind
                        failures.append((f"{where} {key}", f"{where}: {msg}"))
                    console_errors: list[str] = []
                    page_errors: list[str] = []
                    bad_static: list[str] = []
                    page.on("console", lambda m, acc=console_errors:
                            acc.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e, acc=page_errors: acc.append(str(e)))
                    page.on("requestfailed", lambda r, acc=bad_static:
                            acc.append(r.url) if is_static_url(r.url) else None)
                    page.on("response", lambda r, acc=bad_static:
                            acc.append(f"{r.status} {r.url}")
                            if is_static_url(r.url) and r.status >= 400 else None)
                    try:
                        resp = page.goto(base + route, wait_until="load", timeout=30000)
                        page.wait_for_timeout(SETTLE_MS)  # let deferred scripts and fetch-rendered panels settle
                        status = resp.status if resp else 0
                        if status >= 400 or status == 0:
                            fail("http", f"HTTP {status}")
                        for m in console_errors:
                            fail("console", f"console.error: {m[:200]}", raw=m[:200])
                        for m in page_errors:
                            fail("pageerror", f"pageerror: {m[:200]}", raw=m[:200])
                        for u in bad_static:
                            fail("static", f"failed static request: {u}")
                        sw, cw = page.evaluate(
                            "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
                        if has_horizontal_overflow(sw, cw):
                            msg = f"horizontal overflow (scrollWidth {sw} > clientWidth {cw})"
                            if vp_name in OVERFLOW_FAILS:
                                fail("overflow", msg)
                            else:
                                warnings.append(f"{where}: {msg}")
                        if vp_name == "desktop" and status < 400:
                            page.evaluate(axe_js)
                            result = page.evaluate(
                                "axe.run(document, {runOnly: {type: 'tag', values: "
                                "['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})")
                            axe_by_route[route] = summarize_axe(result["violations"])
                            for v in result["violations"]:
                                if v.get("impact") in AXE_IMPACTS:
                                    axe_detail.setdefault(route, {})[v["id"]] = [
                                        ".".join(map(str, n.get("target", []))) for n in v["nodes"]]
                    except Exception as exc:  # noqa: BLE001 - report, keep sweeping
                        fail("exception", f"{type(exc).__name__}: {str(exc)[:200]}")
                    finally:
                        page.close()
                ctx.close()
        finally:
            browser.close()
    return failures, warnings, axe_by_route


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--update-baseline", action="store_true",
                    help="rewrite tests/ui_axe_baseline.json from this run (records only "
                         "console/pageerror/overflow; refuses on http/exception/static). "
                         "Re-record from CI output (UI_CHECK_AXE_DETAIL=1): geometry rules "
                         "like target-size differ between local and CI")
    ap.add_argument("--skip", action="store_true", help="exit 0 without running")
    args = ap.parse_args(argv)

    if args.skip or os.environ.get("UI_CHECK_SKIP") == "1":
        print("SKIP: ui_check skipped")
        return 0
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("FAIL: playwright is not installed. Run: pip install playwright && "
              "python -m playwright install chromium (or pass --skip)", file=sys.stderr)
        return 2

    port = int(os.environ.get("UI_CHECK_PORT", DEFAULT_PORT))
    base = f"http://127.0.0.1:{port}"
    if port_in_use(base):
        print(f"FAIL: something already answers on port {port}", file=sys.stderr)
        return 2

    work = Path(tempfile.mkdtemp(prefix="ui_check_"))
    proc: subprocess.Popen | None = None

    def _on_signal(signum: int, _frame: object) -> None:
        raise SystemExit(f"interrupted by signal {signum}")  # runs the cleanup below
    old_handlers = {s: signal.signal(s, _on_signal) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        data_dir = str(work / "data")
        os.makedirs(data_dir)
        print("== fixture league (temp data dir)")
        build_fixture(data_dir)
        print("== axe-core", AXE_VERSION)
        axe_js = fetch_axe(work)
        print(f"== boot flask on {base}")
        proc = start_server(data_dir, port, work / "server.log")
        wait_ready(base, proc)
        print("== sweep")
        sweep_failures, warnings, axe = sweep(base, axe_js)
    except SystemExit as exc:
        tail = ""
        log = work / "server.log"
        if log.exists():
            tail = "\n--- server log tail ---\n" + "\n".join(log.read_text(errors="replace").splitlines()[-30:])
        print(f"{exc}{tail}", file=sys.stderr)
        return 1
    finally:
        stop_server(proc)
        shutil.rmtree(work, ignore_errors=True)
        for s, h in old_handlers.items():
            signal.signal(s, h)

    for w in warnings:
        print(f"WARN: {w}")
    for vp in VIEWPORTS:
        over = [k.split(" ", 1)[0] for k, _ in sweep_failures
                if k.endswith(" overflow") and f"[{vp}]" in k]
        print(f"overflow [{vp}]: {len(over)}/{len(SMOKE_ROUTES)} routes"
              + (f" ({', '.join(over)})" if over else ""))
    failures: list[str] = []
    if args.update_baseline:
        blocked = unrecordable(sweep_failures)
        if blocked:
            for m in blocked:
                print(f"FAIL: {m}", file=sys.stderr)
            print("REFUSED: --update-baseline will not record http, exception or static "
                  "failures as known; fix them first. Baseline not written.", file=sys.stderr)
            return 1
        known = [k for k, _ in sweep_failures]
        BASELINE_PATH.write_text(format_baseline(AXE_VERSION, axe, known), encoding="utf-8")
        print(f"baseline written: {_display(BASELINE_PATH)} "
              f"({len(known)} known issue(s))")
        failures = [m for _, m in sweep_failures]
    elif BASELINE_PATH.exists():
        base_doc = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
        failures, old = split_known(sweep_failures, base_doc.get("known_issues", []))
        for m in old:
            print(f"KNOWN: {m}")
        new_axe = compare_axe(axe, base_doc.get("routes", {}))
        failures += [f"NEW axe violation: {m}" for m in new_axe]
        for route, rules in sorted(AXE_DETAIL.items()):
            for rule, targets in sorted(rules.items()):
                if os.environ.get("UI_CHECK_AXE_DETAIL") or any(m.startswith(f"{route}: axe '{rule}'") for m in new_axe):
                    print(f"AXE detail {route} {rule}: {targets[:12]}")
    else:
        failures = [m for _, m in sweep_failures]
        failures.append(f"axe baseline missing: {_display(BASELINE_PATH)} "
                        "(run --update-baseline)")
    for f in failures:
        print(f"FAIL: {f}", file=sys.stderr)
    print(f"{len(failures)} failure(s), {len(warnings)} warning(s), "
          f"{len(SMOKE_ROUTES)} routes x {len(VIEWPORTS)} viewports")
    if args.update_baseline:
        print("(--update-baseline: recorded the findings above as the baseline; "
              "re-record from CI output, not locally, see the module docstring)")
        return 0
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
