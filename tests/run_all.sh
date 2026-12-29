#!/usr/bin/env bash
# Whole local check before tagging: every test file + the app's own screen
# selftest. Usage (from the repo root):  xvfb-run -a bash tests/run_all.sh
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-.venv/bin/python3}
fail=0
# a test run must never pop up real desktop notifications
quiet=$(mktemp -d); printf '#!/bin/sh\nexit 0\n' > "$quiet/notify-send"; chmod +x "$quiet/notify-send"
export PATH="$quiet:$PATH"
# every test gets its own throw-away config + data folder: tests never touch the real
# Srboli data or settings, and one test's leftovers can't leak into the next
iso=$(mktemp -d)
fresh() { export SRBOLI_CONFIG_FILE="$(mktemp -d -p "$iso")/config.json"; }
for t in tests/test_*.py; do
  [ "$t" = tests/test_scripts.py ] && continue
  fresh
  $PY "$t" >/tmp/srboli_t.txt 2>&1 || { echo "FAIL $t"; tail -5 /tmp/srboli_t.txt; fail=1; }
done
# CI's "core" job has no Kivy: run the tests it picks with kivy made unimportable too
stub=$(mktemp -d); mkdir "$stub/kivy"
echo "raise ModuleNotFoundError(\"No module named 'kivy'\")" > "$stub/kivy/__init__.py"
for t in tests/test_*.py; do
  [ "$t" = tests/test_scripts.py ] && continue
  grep -qE 'kivy|screens\.' "$t" && continue
  fresh
  PYTHONPATH="$stub:$PWD" $PY "$t" >/tmp/srboli_t.txt 2>&1 || { echo "FAIL without kivy $t"; tail -5 /tmp/srboli_t.txt; fail=1; }
done
rm -rf "$stub"
fresh
$PY main.py --selftest /tmp/srboli_st.txt >/dev/null 2>&1
grep "screens load" /tmp/srboli_st.txt || fail=1
fresh
rm -f /tmp/srboli_ft.txt
$PY main.py --functest /tmp/srboli_ft.txt >/dev/null 2>&1 || { grep -v "^PASS" /tmp/srboli_ft.txt; fail=1; }
rm -rf "$iso" "$quiet"
[ $fail = 0 ] && echo "ALL OK" || echo "PROBLEMS FOUND"
exit $fail
