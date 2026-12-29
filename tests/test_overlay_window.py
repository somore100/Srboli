# System Stats' overlay is a process of its own, `main.py --overlay` (the packaged program
# has no separate Python). Packaged, it died at once: kivy rejected that very flag.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY")
                                             or os.environ.get("WAYLAND_DISPLAY")):
    print("overlay window: OK (needs a display)")
    sys.exit(0)

from core import stats_overlay                                # noqa: E402

env = dict(os.environ)
env.pop("KIVY_NO_ARGS", None)               # a user's start has none: it hid this fault
with tempfile.TemporaryFile() as log:
    overlay = subprocess.Popen(stats_overlay.command(), env=env, stdout=log,
                               stderr=subprocess.STDOUT)
    try:
        overlay.wait(timeout=8)
        alive = False
    except subprocess.TimeoutExpired:
        alive = True
    finally:
        overlay.kill()
        overlay.wait()
    log.seek(0)
    said = log.read().decode("utf-8", "replace")
assert alive, said[-800:]
assert "Traceback" not in said, said[-1500:]
print("overlay window: OK")
