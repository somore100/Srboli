# Programs Srboli starts get the user's own library path. A copy of Srboli itself has to
# set up its bundled libraries again: without that it looked for libbz2 on the system,
# and on Fedora File Inspector failed when the self-test was started from inside the app.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import clean_env as ce                              # noqa: E402

users_own = os.environ.get("LD_LIBRARY_PATH", "")
sys.frozen = True                               # as in a packaged build
os.environ["LD_LIBRARY_PATH_ORIG"] = users_own
os.environ["LD_LIBRARY_PATH"] = "/opt/srboli/_internal"

for own in ([sys.executable, "--daemon"], sys.executable):
    env = ce.env_for(own)
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1", own
    assert env["LD_LIBRARY_PATH"] == users_own, own
for other in (["xdg-open", "x"], ["ffmpeg"], "echo hi", []):
    env = ce.env_for(other)
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in env, other
    assert env["LD_LIBRARY_PATH"] == users_own, other

ce.install()                                    # and it is what a plain Popen uses
said = subprocess.check_output(
    [sys.executable, "-c", "import os; print(os.environ.get('PYINSTALLER_RESET_ENVIRONMENT'))"])
assert said.strip() == b"1", said
print("clean env: OK")
