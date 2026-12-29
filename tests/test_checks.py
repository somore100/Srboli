# tests/test_checks.py - the built-in per-tool checks: safety and reporting.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import when_done_core as w
from core.checks import runner

# every power command of every system is refused in a test process
for system in ("linux", "win32", "darwin"):
    for action in ("Shut down", "Sleep"):
        assert runner.forbidden(w.power_command(action, system)), (system, action)
assert runner.forbidden(["shutdown", "-h", "now"]) and runner.forbidden("reboot")
assert not runner.forbidden(["ffmpeg", "-i", "shutdown.mp4"])
code = ("import subprocess\nfrom core.checks.runner import guard\nguard()\n"
        "try:\n    subprocess.Popen(['systemctl', 'poweroff'])\n"
        "except PermissionError:\n    print('blocked')\n")
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True,
                     text=True, env=dict(os.environ, PATH=""))
assert out.stdout.strip() == "blocked", out

# a screen can bring its own check; failures and skips are reported
with tempfile.TemporaryDirectory() as tmp:
    for name, body in (("good", "pass"), ("bad", "raise ValueError('broken')"),
                       ("later", "ctx.skip('no hardware')")):
        with open(os.path.join(tmp, f"addon_{name}.py"), "w") as f:
            f.write(f"class S:\n    def __init__(self, **kw): pass\n"
                    f"def self_check(ctx):\n    open(ctx.path('x'), 'w').close()\n    {body}\n")
    sys.path.insert(0, tmp)
    res = runner.run(tmp, screens=[(n, f"addon_{n}", "S") for n in ("good", "bad", "later")])
    assert [r[1] for r in res] == ["PASS", "FAIL", "SKIP"], res
    assert "broken" in res[1][2] and os.path.isfile(os.path.join(tmp, "test", "good", "x"))
    assert runner.report(res).endswith("1 passed, 1 failed, 1 skipped\nFUNCTEST FAILED\n")

# every registered tool is known to the checks
from core.checks import tools  # noqa: E402,F401
from screens.registry import SCREENS  # noqa: E402

assert set(runner.CHECKS) <= {r for r, _m, _c in SCREENS}

print("checks: OK")
