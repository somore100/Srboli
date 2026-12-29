# Phone and network addresses become ordinary folders.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["XDG_RUNTIME_DIR"] = run = tempfile.mkdtemp()
from core import explorer_core, locations                # noqa: E402

phone = os.path.join(run, "gvfs", "mtp:host=ACME_Phone_123")
os.makedirs(os.path.join(phone, "Internal storage", "DCIM"))
nothing = lambda *a: ""                                  # as if gio were missing
assert locations.resolve("/home/x", nothing) == "/home/x"
assert locations.resolve("file:///tmp/a%20b", nothing) == "/tmp/a b"
got = locations.resolve("mtp://ACME_Phone_123/Internal%20storage/DCIM", nothing)
assert got == os.path.join(phone, "Internal storage", "DCIM")
assert locations.resolve("mtp://Unplugged_Phone/", nothing) is None
assert locations.resolve("smb://nas/share", lambda *a: "local path: /mnt/x\n") == "/mnt/x"
assert locations.devices(nothing) == ([("Phone", phone)] if sys.platform.startswith("linux") else [])
assert locations.devices(lambda *a: "display name: My Phone\n")[0][0] == "My Phone"
assert locations.is_remote(got) and not locations.is_remote("/tmp")

# to and from the phone: contents copied, the original removed only after that
pc = tempfile.mkdtemp()
os.mkdir(os.path.join(pc, "trip"))
with open(os.path.join(pc, "trip", "a.jpg"), "wb") as f:
    f.write(b"x" * 3000000)
there = explorer_core.paste(os.path.join(pc, "trip"), got)
assert os.path.getsize(os.path.join(there, "a.jpg")) == 3000000
back = explorer_core.paste(os.path.join(there, "a.jpg"), pc, move=True)
assert os.path.getsize(back) == 3000000 and not os.path.exists(os.path.join(there, "a.jpg"))

try:                                                     # the picker needs kivy; some runs lack it
    from core import pathbar                             # noqa: E402
except ModuleNotFoundError:
    print("locations: OK (picker part needs kivy)")
    sys.exit(0)
assert pathbar._clean("mtp://ACME_Phone_123/Internal storage") == os.path.join(phone, "Internal storage")
assert pathbar._clean("mtp://Unplugged_Phone/").startswith("mtp://")
print("locations: OK")
