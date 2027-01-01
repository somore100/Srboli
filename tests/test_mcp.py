# tests/test_mcp.py - python3 tests/test_mcp.py  (no Kivy)
# The MCP server: off by default, only what the user allowed, files only inside allowed
# folders, no option injection, and the AI can't change its own permissions.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io, json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import cli, mcp_server as m

assert m.launch_command({"APPIMAGE": "/a/S.AppImage"}, True, "/tmp/x") == ["/a/S.AppImage"]
assert m.launch_command({}, True, "/opt/srboli/Srboli") == ["/opt/srboli/Srboli"]
assert m.launch_command({}, False, "/v/python3")[1].endswith("main.py")
assert json.loads(m.setup_text())["mcpServers"]["srboli"]["args"][-1] == "--mcp"
from core import cli_docs
assert "main.py" not in cli_docs.plain("srboli") and "srboli --cli mcp-status" in cli_docs.plain("srboli")

def setup(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), out=out, err=err)
    return code, out.getvalue() + err.getvalue()

def rpc(method, params=None, rid=1):
    return m.handle({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})

def tools():
    return {t["name"]: t for t in rpc("tools/list")["result"]["tools"]}

def call(name, **args):
    r = rpc("tools/call", {"name": name, "arguments": args})["result"]
    return r["isError"], r["content"][0]["text"]

work = os.path.realpath(tempfile.mkdtemp())
other = os.path.realpath(tempfile.mkdtemp())
note = os.path.join(work, "a.txt"); open(note, "w").write("hello")
secret = os.path.join(other, "secret.txt"); open(secret, "w").write("nope")

# --- off by default
r = rpc("initialize", {"protocolVersion": "2024-11-05"})["result"]
assert r["serverInfo"]["name"] == "srboli" and "switched off" in r["instructions"]
assert tools() == {}
err, text = call("srboli_color", value="#fff")
assert err and "switched off" in text
assert m.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

# --- enabled but nothing allowed: still nothing
assert setup("mcp-enable")[0] == 0
assert tools() == {}

# --- allow read-only commands
assert setup("mcp-allow", "bogus")[0] == 1
assert setup("mcp-allow", "mcp-enable")[0] == 1                    # setup commands can't be allowed
assert setup("mcp-allow", "all-readonly")[0] == 0
names = set(tools())
assert {"srboli_inspect", "srboli_hash", "srboli_color", "srboli_calc", "srboli_diff"} <= names, names
assert not any("mcp" in n for n in names) and "srboli_list" not in names
assert "srboli_qr" not in names and "srboli_convert" not in names       # they create files
t = tools()["srboli_hash"]
assert t["inputSchema"]["required"] == ["path"] and t["inputSchema"]["properties"]["algo"]["enum"]

# --- a command that needs no files works; arguments are checked
err, text = call("srboli_calc", expression="2*(3+4)")
assert not err and json.loads(text)["result"]["value"] == 14
assert call("srboli_calc", expression="__import__('os')")[0]
assert call("srboli_calc")[0] and "missing" in call("srboli_calc")[1]
assert call("srboli_calc", expression="1", extra="x")[0]
assert call("srboli_calc", expression=5)[0]
assert call("srboli_hash", path=note, algo="crc")[0]
assert call("srboli_nope")[0]

# --- files: refused until a folder is allowed, then only inside it
err, text = call("srboli_hash", path=note)
assert err and "no folder is allowed" in text
assert setup("mcp-allow-folder", "/")[0] == 1 and setup("mcp-allow-folder", os.path.expanduser("~"))[0] == 1
assert setup("mcp-allow-folder", work)[0] == 0
err, text = call("srboli_hash", path=note, algo="sha256")
assert not err and json.loads(text)["result"]["sha256"].startswith("2cf24dba")
assert call("srboli_hash", path=secret)[0]
assert call("srboli_hash", path=os.path.join(work, "..", os.path.basename(other), "secret.txt"))[0]
os.symlink(secret, os.path.join(work, "link.txt"))
err, text = call("srboli_hash", path=os.path.join(work, "link.txt"))
assert err and "outside" in text, "a symlink out of the folder must not work"
assert call("srboli_diff", a=note, b=secret)[0]

# --- writing commands need their own switch
assert setup("mcp-allow", "qr")[0] == 0
assert "srboli_qr" not in tools()
assert setup("mcp-writes", "on")[0] == 0
assert "srboli_qr" in tools()
png = os.path.join(work, "q.png")
try:
    import PIL  # noqa: F401
    err, text = call("srboli_qr", text="--force", out=png)           # a value, not an option
    assert not err and os.path.getsize(png) > 100, text
    before = open(png, "rb").read()
    err, text = call("srboli_qr", text="again", out=png)
    assert err and "already exists" in text and open(png, "rb").read() == before
    err, text = call("srboli_qr", text="again", out=png, force=True)   # not the AI's to say
    assert err and "unknown argument" in text and open(png, "rb").read() == before
    assert call("srboli_qr", text="x", out=os.path.join(other, "o.png"))[0]
    assert not os.path.exists(os.path.join(other, "o.png"))
except ImportError:
    pass
assert setup("mcp-writes", "off")[0] == 0 and "srboli_qr" not in tools()

# --- the AI can never be handed the setup commands, even if the file names them
cfg = m.load_config(); cfg["commands"] += ["mcp-enable", "mcp-allow", "list"]
m.save_config(cfg)
assert not any("mcp" in n or n == "srboli_list" for n in tools())
assert m.call_tool("srboli_mcp_allow", {"name": "calc"}, m.load_config())[1] is True

# --- deny and disable undo it
assert setup("mcp-deny", "calc")[0] == 0 and "srboli_calc" not in tools()
assert setup("mcp-disable")[0] == 0 and tools() == {}

# --- protocol edges
assert rpc("ping")["result"] == {}
assert rpc("nonsense")["error"]["code"] == -32601
out = io.StringIO()
m.serve(io.StringIO('{"jsonrpc":"2.0","id":7,"method":"ping"}\nnot json\n\n'
                    '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'), out)
lines = [json.loads(x) for x in out.getvalue().splitlines()]
assert [x.get("id") for x in lines] == [7, None] and lines[1]["error"]["code"] == -32700

# --- the real entry point, in an isolated home so the user's own settings are untouched
home = tempfile.mkdtemp()
env = dict(os.environ, HOME=home, XDG_DATA_HOME=home + "/d", XDG_CONFIG_HOME=home + "/c",
           APPDATA=home + "/a", SRBOLI_CONFIG_FILE=home + "/config.json")
msgs = ('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
p = subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), "--mcp"], input=msgs,
                   capture_output=True, text=True, timeout=60, env=env)
rows = [json.loads(x) for x in p.stdout.splitlines()]
assert p.returncode == 0 and rows[0]["result"]["serverInfo"]["name"] == "srboli"
assert rows[1]["result"]["tools"] == [], "a fresh install offers nothing"
print("mcp OK")
