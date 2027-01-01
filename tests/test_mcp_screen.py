# tests/test_mcp_screen.py - the AI apps (MCP) page in Settings.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("KIVY_NO_ARGS", "1")
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import mcp_server as m                         # noqa: E402
from screens.mcp_popup import McpPopup                   # noqa: E402

work = os.path.realpath(tempfile.mkdtemp())
pop = McpPopup()
assert list(pop.checks) == ["enabled"] and not m.load_config()["enabled"]
pop.checks["enabled"].active = True
assert m.load_config()["enabled"] and m.offered(m.load_config()) == {}     # on, nothing yet
pop.add_folder(os.path.expanduser("~"))
assert m.load_config()["folders"] == [] and "specific folder" in pop.note
pop.add_folder(work)
assert m.load_config()["folders"] == [work] and not pop.note
pop.checks["read"].active = True
assert sorted(m.offered(m.load_config())) == m._readonly_names()
pop.checks["write"].active = True
assert "qr" in m.offered(m.load_config())
pop.checks["write"].active = False
assert "qr" not in m.offered(m.load_config()) and not m.load_config()["allow_writes"]
pop.toggle_advanced()
pop.checks["qr"].active = True                           # one writing tool, not the others
assert "qr" in m.offered(m.load_config()) and "convert" not in m.offered(m.load_config())
pop.checks["hash"].active = False
assert "hash" not in m.offered(m.load_config())
pop.remove_folder(work)
pop.checks["enabled"].active = False
assert not m.load_config()["enabled"] and list(pop.checks) == ["enabled"]
print("mcp screen OK")
