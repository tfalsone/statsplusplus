#!/usr/bin/env bash
# Release zip boot test (testing pipeline Stage 2).
#
# Builds the release zip with scripts/build_release_zip.sh (the same script
# release.yml ships with), extracts it into a clean temp dir, runs the
# extracted ./start.sh against a fixture league in a temp STATSPP_DATA_DIR, and
# asserts the app boots and the smoke routes answer. Safe to run locally: every
# write goes to a temp dir; the repo's data/ is never used.
#
# Needs: bash, zip, unzip, curl, python3 with pytest (route list import), and
# network (start.sh pip-installs Flask into the extracted copy's .venv).
# Port 5001 must be free (web/app.py hardcodes it).
#
# Usage: scripts/ci_zip_boot_test.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# CI always uses 5001 (what web/app.py hardcodes). BOOT_TEST_PORT is a local
# escape hatch for a dev machine whose 5001 is busy: it rewrites the port in
# the throwaway extracted copy only; the zip and the repo are untouched.
PORT="${BOOT_TEST_PORT:-5001}"
BASE="http://127.0.0.1:${PORT}"
SLUG="_web_ovr"
READY_TIMEOUT="${READY_TIMEOUT:-300}"   # seconds to wait for first response
RUN_TIMEOUT="${RUN_TIMEOUT:-900}"       # hard cap on the launcher process

PY="${PYTHON:-python3}"   # interpreter for the fixture build (needs pytest)
WORK="$(mktemp -d)"
PGID=""
rm -f /tmp/spp_install.log
fail() {
    echo "FAIL: $*" >&2
    if [ -f "$WORK/launcher.log" ]; then
        echo "--- launcher log tail ---" >&2
        tail -n 40 "$WORK/launcher.log" >&2
    fi
    if [ -f /tmp/spp_install.log ]; then
        echo "--- /tmp/spp_install.log tail ---" >&2
        tail -n 40 /tmp/spp_install.log >&2
    fi
    exit 1
}

cleanup() {
    trap - EXIT INT TERM
    if [ -n "$PGID" ]; then
        # The Flask debug reloader forks a child; kill the whole group.
        kill -TERM -- "-$PGID" 2>/dev/null || true
        sleep 1
        kill -KILL -- "-$PGID" 2>/dev/null || true
        PGID=""
    fi
    rm -rf "$WORK"
    rm -f /tmp/spp_install.log
}
trap cleanup EXIT
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM

if curl -s -o /dev/null -m 2 "$BASE/"; then
    fail "something already answers on port $PORT; stop it first"
fi

VERSION="$(sed -nE 's/^version = "([0-9]+\.[0-9]+\.[0-9]+)"$/\1/p' "$ROOT/pyproject.toml" | head -n1)"
[ -n "$VERSION" ] || fail "cannot read version from pyproject.toml"

echo "== 1. build zip"
"$ROOT/scripts/build_release_zip.sh" "$WORK/statsplusplus-v${VERSION}.zip"

echo "== 2. extract into clean dir"
mkdir "$WORK/app"
unzip -q "$WORK/statsplusplus-v${VERSION}.zip" -d "$WORK/app"
[ -f "$WORK/app/MANIFEST.txt" ] || fail "MANIFEST.txt missing from extracted zip"
[ -f "$WORK/app/start.sh" ] || fail "start.sh missing from extracted zip"
chmod +x "$WORK/app/start.sh"
if [ "$PORT" != "5001" ]; then
    sed -i "s/port=5001)/port=${PORT})/" "$WORK/app/web/app.py"
    grep -q "port=${PORT})" "$WORK/app/web/app.py" || fail "could not patch port in extracted copy"
fi

echo "== 3. verify zip & MANIFEST.txt contents"
_ZIP_ENTRIES="$WORK/zip_entries.txt"
unzip -Z1 "$WORK/statsplusplus-v${VERSION}.zip" > "$_ZIP_ENTRIES"

_FORBIDDEN_RE='^(\.git|tests|scripts/research|data|\.venv|\.kiro|\.playwright-mcp|__pycache__|\.pytest_cache|\.mypy_cache|\.hypothesis)(/|$)|(^|/)__pycache__(/|$)|\.py[co]$|\.egg-info(/|$)|(^|/)\.env$|^\.gitignore$|Zone\.Identifier$'

bad_zip="$(grep -E "$_FORBIDDEN_RE" "$_ZIP_ENTRIES" || true)"
if [ -n "$bad_zip" ]; then
    echo "--- forbidden entries in zip ---" >&2
    printf '%s\n' "$bad_zip" | head -n 40 >&2
    fail "release zip contains excluded entries"
fi

bad_manifest="$(grep -E "$_FORBIDDEN_RE" "$WORK/app/MANIFEST.txt" || true)"
if [ -n "$bad_manifest" ]; then
    echo "--- forbidden entries in MANIFEST.txt ---" >&2
    printf '%s\n' "$bad_manifest" | head -n 40 >&2
    fail "MANIFEST.txt contains excluded entries"
fi

for core in pyproject.toml start.sh prune_stale.py src/statsplusplus/__init__.py web/app.py MANIFEST.txt; do
    grep -qxF "$core" "$_ZIP_ENTRIES" || fail "release zip missing core file: $core"
    if [ "$core" != "MANIFEST.txt" ]; then
        grep -qxF "$core" "$WORK/app/MANIFEST.txt" || fail "MANIFEST.txt missing core file: $core"
    fi
done

echo "== 4. build fixture league in temp data dir"
export STATSPP_DATA_DIR="$WORK/data"
export STATSPP_LEAGUE="$SLUG"
mkdir -p "$STATSPP_DATA_DIR"
(cd "$ROOT" && PYTHONPATH="$ROOT/src:$ROOT/tests" "$PY" -c "
from _fixture_league import build_fixture
build_fixture('$SLUG', True)
") || fail "fixture build failed"

# Route list comes from the smoke test so the two cannot drift.
(cd "$ROOT" && PYTHONPATH="$ROOT/src:$ROOT/tests" "$PY" -c "
import sys
sys.path.insert(0, 'tests')
from test_web_smoke import _ROUTES
print('\n'.join(_ROUTES))
") > "$WORK/routes.txt" || fail "cannot import _ROUTES from tests/test_web_smoke.py"
echo "   $(wc -l < "$WORK/routes.txt") routes"

echo "== 5. run extracted ./start.sh"
rm -f /tmp/spp_install.log
cd "$WORK/app"
# New session => own process group. xdg-open/open in the launcher is a no-op
# on a headless runner.
setsid timeout "$RUN_TIMEOUT" ./start.sh > "$WORK/launcher.log" 2>&1 &
PGID=$!

echo "== 6. wait for $BASE/"
for ((i = 0; i < READY_TIMEOUT; i++)); do
    if curl -s -o /dev/null -m 2 "$BASE/"; then break; fi
    kill -0 "$PGID" 2>/dev/null || fail "launcher exited before the server answered"
    sleep 1
done
curl -s -o /dev/null -m 5 "$BASE/" || fail "server not ready after ${READY_TIMEOUT}s"

echo "== 7. route checks"
bad=0
while IFS= read -r route; do
    code="$(curl -s -o /dev/null -m 30 -w '%{http_code}' "$BASE$route" || true)"
    # Same bar as tests/test_web_smoke.py: anything below 500 (the fixture gives
    # 302 on /dashboard and 400 on a percentiles route with no peer pool).
    if [ "${code:-000}" -ge 200 ] && [ "${code:-000}" -lt 500 ]; then
        echo "   $code $route"
    else
        echo "   $code $route   <-- FAIL" >&2
        bad=$((bad + 1))
    fi
done < "$WORK/routes.txt"
[ "$bad" -eq 0 ] || fail "$bad route(s) returned 5xx or no response"

echo "== 8. launcher output"
grep -q "Installed Stats++ v${VERSION}\." "$WORK/launcher.log" \
    || fail "launcher did not print 'Installed Stats++ v${VERSION}.'"
grep -q "Starting Stats++" "$WORK/launcher.log" || fail "launcher did not reach 'Starting Stats++'"
grep -q "^pyproject.toml$" "$WORK/app/MANIFEST.txt" || fail "MANIFEST.txt lacks pyproject.toml"
[ ! -e "$WORK/app/data" ] || fail "app wrote a data/ dir inside the extracted install"

echo "PASS: release zip v${VERSION} boots; $(wc -l < "$WORK/routes.txt") routes OK; MANIFEST.txt present"
