# A second copy hands over what it was asked to open and leaves before the graphics
# library is loaded: loading it made a window that sat, never drawn, over the first one.
# (tests/run_all.sh also runs this file with that library unimportable, which proves it.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
folder = tempfile.mkdtemp()
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(folder, "config.json")
os.environ.pop("SROBOLI_MULTI", None)

import app_data                                               # noqa: E402
from core import launch_target, single_instance               # noqa: E402

where = os.path.dirname(app_data._CONFIG_FILE)
assert single_instance.acquire(os.path.join(where, ".srboli.lock"))    # "the first copy"

handed = [os.path.join(folder, n) for n in ("a.txt", "b.txt")]
for path in handed:
    open(path, "w").close()
for args, wanted in ((handed, "file:" + "\n".join(handed)), (["--open", "video"], "video")):
    env = dict(os.environ)
    env.pop("KIVY_NO_ARGS", None)
    run = subprocess.run([sys.executable, os.path.join(ROOT, "main.py")] + args, env=env,
                         capture_output=True, timeout=120)
    said = (run.stdout + run.stderr).decode("utf-8", "replace")
    assert run.returncode == 0 and "already running" in said, said[-800:]
    assert "Provider:" not in said, said[-800:]         # no window, nothing of the graphics
    assert launch_target.take_request(where) == wanted
print("second launch: OK")
