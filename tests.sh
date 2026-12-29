#!/usr/bin/env bash
# Run Srboli's tests. Nothing here touches your own data or settings.
#
#   ./tests.sh            everything: the test files, then every tool doing real work
#   ./tests.sh tools      only the per-tool checks (about a minute)
#   ./tests.sh app PATH   the per-tool checks inside a built Srboli (binary or AppImage)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=${PYTHON:-.venv/bin/python3}
[ -x "$PY" ] || PY=python3
# on a desktop, a virtual screen keeps test windows out of your way
X=""
command -v xvfb-run >/dev/null && X="xvfb-run -a"

report() {    # run "$@" --functest and show the result
    out=$(mktemp); log=$(mktemp)
    $X "$@" --functest "$out" >"$log" 2>&1
    code=$?
    if [ -s "$out" ]; then grep -v "^PASS" "$out"; else tail -20 "$log"; fi
    rm -f "$out" "$log"
    return $code
}

case "${1:-all}" in
    tools) report "$PY" main.py ;;
    app)   [ -n "${2:-}" ] || { echo "usage: ./tests.sh app PATH"; exit 2; }
           report "$(readlink -f "$2")" ;;
    all)   PYTHON="$PY" $X bash tests/run_all.sh; a=$?
           echo "--- every tool"
           report "$PY" main.py; b=$?
           exit $((a || b)) ;;
    *)     sed -n '2,7p' "$0"; exit 2 ;;
esac
