# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""The add-on sandbox: what a program inside can and cannot reach."""
import os
import socket
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
base = os.path.realpath(tempfile.mkdtemp(dir="/var/tmp" if os.path.isdir("/var/tmp") else None))
os.environ["HOME"] = os.path.join(base, "home")
os.environ["SRBOLI_DATA_DIR"] = os.path.join(base, "home", ".local", "share", "srboli")

from core import addons_core as A                           # noqa: E402
from core import sandbox_core as box                        # noqa: E402

me = os.environ["HOME"]
work, data = os.path.join(me, "work"), os.environ["SRBOLI_DATA_DIR"]
for d in (work, data):
    os.makedirs(d)
secret = os.path.join(me, "secret.txt")
given = os.path.join(me, "given.txt")
for path in (secret, given):
    with open(path, "w") as f:
        f.write("s3cret")

assert box.too_wide(me) and box.too_wide("/") and box.too_wide(base)
assert box.too_wide(data, [data]) and not box.too_wide(work, [data])
assert box.arguments(["x", "--in=" + given, me, "nothing"], work, [data]) == [given]

if box.available():
    print("sandbox: path rules OK; no sandbox here (" + box.available() + ")")
    sys.exit(0)

PROBE = r'''
import os, socket, sys
def can(fn):
    try:
        fn()
        return "yes"
    except OSError:
        return "no"
secret, given, work, port = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
print(can(lambda: open(secret).read()), can(lambda: open(given).read()),
      can(lambda: open(os.path.join(work, "out.txt"), "w").write("x")),
      can(lambda: open(os.path.expanduser("~/elsewhere.txt"), "w").write("x")),
      can(lambda: open(given, "a").write("x")),
      can(lambda: socket.create_connection(("127.0.0.1", port), 3)),
      os.environ.get("MY_API_KEY", "none"))
'''
server = socket.socket()
server.bind(("127.0.0.1", 0))
server.listen(5)
env = dict(os.environ, MY_API_KEY="k123")
program = [sys.executable, "-c", PROBE, secret, given, work, str(server.getsockname()[1])]


def inside(network):
    argv = box.wrap(program, work, read=[given], write=[work], network=network, env=env)
    done = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


assert inside(False) == ["no", "yes", "yes", "no", "no", "no", "none"], inside(False)
assert inside(True)[5] == "yes"
assert os.path.isfile(os.path.join(work, "out.txt"))
assert not os.path.exists(os.path.join(me, "elsewhere.txt"))

# through the add-on functions: the given file is readable, the home folder refused
addon = {"id": "t", "current": "1", "versions": []}
argv = A.boxed(addon, [sys.executable, "-c", "print(open(__import__('sys').argv[1]).read())",
                       given], work)
assert subprocess.run(argv, capture_output=True, text=True).stdout.strip() == "s3cret"
try:
    A.boxed(addon, program, me)
    raise AssertionError("the whole home folder was handed over")
except A.AddonError:
    pass
assert A.boxed(dict(addon, sandbox=False), program, me) == program

# installing works inside it: a real venv and a wheel, without the internet
folder = os.path.join(data, "addons", "w", "versions", "1")
os.makedirs(folder)
wheel = os.path.join(folder, "hello-1.0-py3-none-any.whl")
with zipfile.ZipFile(wheel, "w") as z:
    z.writestr("hello.py", "def main():\n    print('hello from inside')\n")
    z.writestr("hello-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: hello\nVersion: 1.0\n")
    z.writestr("hello-1.0.dist-info/WHEEL",
               "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
    z.writestr("hello-1.0.dist-info/entry_points.txt", "[console_scripts]\nhello = hello:main\n")
    z.writestr("hello-1.0.dist-info/RECORD", "")
run = A._boxed_run(folder, A._run)
lines = []
venv = os.path.join(folder, "venv")
run([A.system_python(), "-m", "venv", venv], folder, lines.append, lambda: False)
run([os.path.join(venv, "bin", "python"), "-m", "pip", "install", "--no-index",
     "--disable-pip-version-check", wheel], folder, lines.append, lambda: False)
assert "hello from inside" in A.ask_help([os.path.join(venv, "bin", "hello")], folder), lines
print("sandbox OK")
