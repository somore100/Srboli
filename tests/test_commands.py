# split / join from the command line and over MCP, and the commands document.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io, json, os, sys, tempfile
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import cli, cli_docs, mcp_server as m, volume_core as v


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv) + ["--json"], out=out, err=err)
    return code, json.loads(out.getvalue())


root = tempfile.mkdtemp()
src, out = os.path.join(root, "src"), os.path.join(root, "out")
os.makedirs(src); os.makedirs(out)
for name, size in (("a.bin", 700_000), ("b.bin", 90_000), ("skip.tmp", 10)):
    with open(os.path.join(src, name), "wb") as f:
        f.write(os.urandom(size))

code, data = run("split", src, "--out-dir", out, "--max-mb", "0.3", "--exclude", "*.tmp", "--dry-run")
assert code == 0 and data["result"]["files"] == 2 and os.listdir(out) == [], data
code, data = run("split", src, "--out-dir", out, "--max-mb", "0.3", "--keep-whole")
assert code == 1 and "bigger than one volume" in data["error"], data
for packing in ("folder", "normal"):
    code, data = run("split", src, "--out-dir", out, "--max-mb", "0.3", "--packing", packing,
                     "--name", "../my:set", "--exclude", "*.tmp")
    assert code == 0, data
    made = data["result"]["path"]
    assert os.path.dirname(made) == out and os.path.basename(made).startswith("myset"), made
    code, data = run("join", made)
    assert code == 0 and data["result"]["files"] == 2, data
    with open(os.path.join(data["result"]["path"], "a.bin"), "rb") as f, \
            open(os.path.join(src, "a.bin"), "rb") as g:
        assert f.read() == g.read()
assert v.clean_name("  .. ") == "volume"

# over MCP: off without permission, and the output folder must be allowed too
cfg = {"enabled": True, "commands": ["split"], "folders": [src], "allow_writes": True}
text, bad = m.call_tool("srboli_split", {"path": src, "out_dir": out}, cfg)
assert bad and "outside the folders" in text, text
text, bad = m.call_tool("srboli_split", {"path": src}, cfg)
assert bad and "out_dir" in text, text
assert not m.offered({**cfg, "allow_writes": False})

with open(cli_docs.path(), encoding="utf-8") as f:
    assert f.read() == cli_docs.markdown(), "docs/COMMANDS.md is old: python3 -m core.cli_docs"
for name in cli.COMMANDS:
    assert name in cli_docs.plain(), name
print("commands OK")
