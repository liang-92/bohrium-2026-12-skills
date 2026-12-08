#!/usr/bin/env bash
# One-command platform entry. Locates the Skill directory from this file,
# runs the deterministic pipeline, then the delivery gate. Both stages are
# allowed to report problems without stopping the harness: result.json is
# written by run_all.py before selfcheck runs.
set -u
export PYTHONDONTWRITEBYTECODE=1

HERE="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
PY=python3
command -v python3 >/dev/null 2>&1 || PY=python

"$PY" "$HERE/scripts/run_all.py" --input "${1:-/input}" --work "${2:-/app/work}" --out "${3:-/app/output}" || true

CASE_PATH="${1:-/input}"
case "$CASE_PATH" in
  *.json) ;;
  *) CASE_PATH="$CASE_PATH/case.json" ;;
esac
"$PY" "$HERE/scripts/selfcheck.py" --result "${3:-/app/output}/result.json" --case "$CASE_PATH" || true
exit 0
