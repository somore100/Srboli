# tests/test_audit_fixes.py - regression tests for the "Doomsday 2.0" audit findings (F-04..F-18).
# No display needed. Run: python3 tests/test_audit_fixes.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time, json, datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tmp_home = tempfile.mkdtemp()
os.environ["HOME"] = tmp_home
import app_data
app_data._APP_ROOT = tmp_home

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

# ── F-07: restore never writes outside the chosen folder ─────────────────────
import core.backup_core as bc
root = tempfile.mkdtemp()
src, dst, out = (os.path.join(root, n) for n in ("src", "dst", "out"))
os.makedirs(src); os.makedirs(dst); os.makedirs(out)
open(os.path.join(src, "a.txt"), "w").write("A")
sd = bc.set_dir_for(dst, src, create=True)
r = bc.run_backup(src, dst, "full")
name = bc.list_backups(sd)[0]["name"]
mpath = os.path.join(sd, name, bc.MANIFEST)
m = json.load(open(mpath))
good = m["files"]["a.txt"]
m["files"]["x/../../escaped.txt"] = list(good)
m["files"]["/abs_escape.txt"] = list(good)
m["files"]["ok/../../../up.txt"] = list(good)
m["files"]["c:evil.txt"] = list(good)
m["files"]["held.txt"] = [good[0], good[1], "../" + name]       # holder name escaping the set
json.dump(m, open(mpath, "w"))
target = os.path.join(root, "restore_here", "inner")
res = bc.run_restore(sd, name, target)
check("restore still restores the good file", os.path.isfile(os.path.join(target, "a.txt")))
check("nothing escaped the target",
      not os.path.exists(os.path.join(root, "restore_here", "escaped.txt"))
      and not os.path.exists("/abs_escape.txt")
      and not os.path.exists(os.path.join(root, "up.txt"))
      and not os.path.exists(os.path.join(target, "c:evil.txt"))
      and not os.path.exists(os.path.join(target, "held.txt")))
check("unsafe entries are reported as failed", len(res.failed) >= 4, res.failed)

# ── F-10: Windows start-at-login command is quoted for Windows ───────────────
from core import autostart
orig = autostart._platform
autostart._platform = lambda: "Windows"
cmdline = autostart._cmd_str([r"C:\Program Files\Srboli\Srboli.exe", "--daemon"])
autostart._platform = orig
check("windows command uses double quotes", cmdline == r'"C:\Program Files\Srboli\Srboli.exe" --daemon', cmdline)
check("linux command still shlex-quoted", autostart._cmd_str(["/opt/my app/x", "--daemon"]) == "'/opt/my app/x' --daemon")

# ── F-11: repeating reminders wait for their start date ──────────────────────
import core.reminders_core as R
now = datetime.datetime(2026, 11, 27, 10, 0)
start = "2026-12-04T09:00:00"
for rep, extra in (("daily", {}), ("weekly", {"weekdays": list(range(7))})):
    rem = dict({"id": "r", "due": start, "repeat": rep, "enabled": True}, **extra)
    check(f"{rep} reminder does not fire before its start", R.scan_due([rem], {}, now=now) == [])
    nxt = R.next_occurrence(rem, after=now)
    check(f"{rep} next occurrence is the start date", nxt == datetime.datetime(2026, 12, 4, 9, 0), nxt)
rem = {"id": "r", "due": start, "repeat": "daily", "enabled": True}
check("daily fires once the start has passed",
      R.scan_due([rem], {}, now=datetime.datetime(2026, 12, 5, 9, 30)) == [rem])

# ── F-12: the daemon survives a failed handshake ─────────────────────────────
from core import daemon_ipc
from multiprocessing import AuthenticationError
class FakeConn:
    closed = False
    def close(self): self.closed = True
class FakeListener:
    def __init__(self): self.calls = 0
    def accept(self):
        self.calls += 1
        if self.calls == 1:
            raise AuthenticationError("digest received was wrong")
        if self.calls == 2:
            return FakeConn()
        raise OSError("closed")
seen = []
srv = daemon_ipc.DaemonServer(lambda req: {"ok": True})
srv._listener = FakeListener()
srv._handle_one = lambda conn: seen.append(conn)
srv.serve_forever()
check("wrong-key client does not end the server", len(seen) == 1, seen)

# ── F-13: a young or excluded empty folder survives a clean ──────────────────
from core import cleanup_core as c
d = tempfile.mkdtemp()
croot = os.path.join(d, "cache")
os.makedirs(os.path.join(croot, "building"))                       # young, empty
os.makedirs(os.path.join(croot, "skip", "inner"))                  # excluded
os.makedirs(os.path.join(croot, "old_empty"))
old = time.time() - 100 * 3600
os.utime(os.path.join(croot, "old_empty"), (old, old))
f = os.path.join(croot, "old_empty", "gone.bin")
open(f, "wb").write(b"x"); os.utime(f, (old, old))
os.utime(os.path.join(croot, "old_empty"), (old, old))
cat = c.Category("t", "t", croot, "", 72, exclude=[os.path.join(croot, "skip")])
res = c.scan_category(cat)
os.utime(os.path.join(croot, "old_empty"), (old, old))
out = c.clean([res])
check("old file deleted", not os.path.exists(f))
check("young empty folder kept", os.path.isdir(os.path.join(croot, "building")))
check("excluded folder kept", os.path.isdir(os.path.join(croot, "skip", "inner")))

# ── F-17: integer powers in the plotter do not freeze ────────────────────────
try:
    from screens import function_plotter_screen as fp
except ImportError:                                      # the Kivy-free CI job has no kivy
    print("skip F-17 plotter check (no kivy)")
else:
    t0 = time.time()
    try:
        v = fp.compile_expr("floor(9)^floor(9)^floor(7)")(1.0)
    except Exception:
        v = None
    check("floor(9)^floor(9)^floor(7) is fast", time.time() - t0 < 0.05, time.time() - t0)

# ── F-14: exports leave the secrets out ──────────────────────────────────────
from core import export_core
import zipfile
data = tempfile.mkdtemp()
for rel in ("config/ai.json", "daemon/authkey", "config/clipboard_history.json", "config/other.json", "notes/a.txt"):
    pth = os.path.join(data, *rel.split("/")); os.makedirs(os.path.dirname(pth), exist_ok=True)
    open(pth, "w").write("secret")
zp, n = export_core.zip_folders([data], tempfile.mkdtemp(), "t")
names = [x.replace("\\", "/") for x in zipfile.ZipFile(zp).namelist()]
check("export has no key, authkey or clipboard", not any(x.endswith(("ai.json", "authkey", "clipboard_history.json")) for x in names), names)
check("export keeps normal files", any(x.endswith("a.txt") for x in names) and any(x.endswith("other.json") for x in names), names)

# ── F-18: the 'created' rule is honest on platforms without a birth time ─────
from core import file_sorter_core as fsc
label = fsc.FIELDS["created"]["label"]
check("created label matches platform", (label == "Date created") == fsc._HAS_BIRTH, label)

# ── F-15: Settings sees a Startup-Manager 'off' on Linux ─────────────────────
from core import startup_core
fake_home = tempfile.mkdtemp()
real_home_fn = autostart._desktop_path
autostart._desktop_path = lambda: os.path.join(fake_home, "srboli-daemon.desktop")
orig_plat = autostart._platform
autostart._platform = lambda: "Linux"
ok, err = autostart.enable(["/usr/bin/srboli", "--daemon"])
check("linux: enabled after enable()", ok and autostart.is_enabled())
txt = open(autostart._desktop_path()).read()
open(autostart._desktop_path(), "w").write(startup_core.set_desktop_flags(txt, True))   # Startup Manager: off
check("linux: Startup Manager off is reported as disabled", autostart.is_enabled() is False)
autostart.enable(["/usr/bin/srboli", "--daemon"])
check("linux: enable() clears the manager's flag", autostart.is_enabled() is True)
autostart._desktop_path, autostart._platform = real_home_fn, orig_plat

# ── F-08: stopping the service lets the data folder move; sockets are not copied ─────
import socket as _socket
dd = tempfile.mkdtemp()
app_data.set_data_dir(dd, move_old=False)
holder = {}
def handler(req):
    if req.get("cmd") == "stop":
        threading.Thread(target=lambda: (time.sleep(0.2), holder["srv"].stop()), daemon=True).start()
        return {"ok": True}
    return {"ok": True}
import threading
srv = daemon_ipc.DaemonServer(handler)
holder["srv"] = srv
srv.start()
th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
check("service answers before the move", daemon_ipc.is_running())
dirs_, files_ = app_data._tree(app_data.get_data_dir())
check("socket file is not in the list of files to copy",
      not any(f.endswith("srboli.sock") for f in files_), files_)
was = daemon_ipc.stop_and_wait()
check("stop_and_wait reports it was running and it is gone", was is True and not daemon_ipc.is_running())
new_base = tempfile.mkdtemp()
try:
    newdir = app_data.set_data_dir(new_base, move_old=True)
    moved_ok = os.path.isdir(newdir)
except Exception as e:
    moved_ok = False
check("data folder moves once the service is stopped", moved_ok)
check("stop_and_wait is a no-op with nothing running", daemon_ipc.stop_and_wait() is False)

print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
