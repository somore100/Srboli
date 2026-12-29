# tests/test_provenance.py - every code file says whose it is
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import provenance as p                                  # noqa: E402

assert p.add("#!/bin/sh\n# does a thing\n\nls\n", "#").split("\n")[:5] == [
    "#!/bin/sh", "# does a thing", "# " + p.OWNER, "# " + p.LICENCE, ""]
assert p.add('"""Doc."""\n', "#").startswith("# " + p.OWNER)
assert p.marked(p.add("x = 1\n", "#")) and not p.marked("x = 1\n")

if not shutil.which("git") or not os.path.exists(os.path.join(p.ROOT, ".git")):
    print("provenance: file check skipped (needs git)")
    sys.exit(0)
bare = p.missing()
assert not bare, f"no header, run: python3 tools/provenance.py --write  ({bare[:10]})"
print("provenance: OK")
