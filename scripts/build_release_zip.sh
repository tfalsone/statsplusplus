#!/usr/bin/env bash
# Build the release zip (excludes + MANIFEST.txt). Single source of truth for
# both .github/workflows/release.yml (the shipped artifact) and the CI
# "release zip boot test" job (the tested artifact), so the two cannot diverge.
#
# Usage: scripts/build_release_zip.sh <output-zip-path>
#   e.g. scripts/build_release_zip.sh statsplusplus-v1.2.3.zip
#
# Zips the repository root this script lives in. MANIFEST.txt is generated from
# the zip's own contents (sorted, one relative path per line) so it can never
# drift from what ships; the launcher's prune_stale.py uses it to delete files
# removed since a prior version. It is built in a temp dir so the working tree
# is left untouched.
set -euo pipefail

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    echo "usage: $0 <output-zip-path>" >&2
    exit 2
fi

case "$1" in
    /*) OUT="$1" ;;
    *)  OUT="$PWD/$1" ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

_EXCLUDES=(
  ".git/*" ".gitignore" "data/*"
  "__pycache__/*" "*/__pycache__/*" "*.pyc"
  ".kiro/*" ".playwright-mcp/*" "tests/*"
  "docs/screenshots/*" "assets/screenshots/*"
  "assets/*.png" "assets/*.jpg" "samples/*"
  "scripts/research/*"
  "*.Zone.Identifier" ".venv/*" "MANIFEST.txt"
)

rm -f "$OUT"

# Create a clean zip excluding dev/runtime files
zip -r "$OUT" . $(printf -- '-x %s ' "${_EXCLUDES[@]}") >/dev/null

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
unzip -Z1 "$OUT" | grep -v '/$' | sort > "$TMP/MANIFEST.txt"
# -j: store as top-level MANIFEST.txt regardless of where it was generated
zip -j "$OUT" "$TMP/MANIFEST.txt" >/dev/null

echo "built $OUT ($(unzip -Z1 "$OUT" | wc -l) entries)"
