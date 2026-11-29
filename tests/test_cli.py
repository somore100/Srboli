# tests/test_cli.py - python3 tests/test_cli.py  (no Kivy)
# The command-line mode: exit codes, JSON output, and "never overwrites".
import io, json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core import cli

def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), out=out, err=err)
    return code, out.getvalue(), err.getvalue()

d = tempfile.mkdtemp()
f = os.path.join(d, "a.txt")
open(f, "w").write("hello")

code, out, _ = run("version", "--json")
assert code == 0 and json.loads(out)["ok"] and json.loads(out)["result"]["version"]

code, out, _ = run("list", "--json")
rows = json.loads(out)["result"]
names = {r["name"] for r in rows}
assert {"inspect", "hash", "qr", "convert", "color", "disk", "version", "list"} <= names, names
conv = next(r for r in rows if r["name"] == "convert")
assert conv["writes"] and any(a["name"] == "--to" and a.get("required") for a in conv["args"])
assert not next(r for r in rows if r["name"] == "inspect")["writes"]

code, out, _ = run("hash", f, "--algo", "sha256", "--json")
assert code == 0 and json.loads(out)["result"]["sha256"] == \
    "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
code, out, _ = run("hash", f)
assert code == 0 and "SHA256" in out and "MD5" in out

code, out, _ = run("inspect", f)
assert code == 0 and "5" in out
code, out, err = run("inspect", os.path.join(d, "missing"))
assert code == 1 and "Error" in err

code, out, _ = run("color", "#1a2b3c", "--json")
assert code == 0 and json.loads(out)["result"]["HEX"].lower() == "#1a2b3c"
code, _, err = run("color", "banana")
assert code == 1 and "Not a colour" in err
code, out, _ = run("color", "banana", "--json")
assert code == 1 and json.loads(out) == {"ok": False, "error": "Not a colour: banana"}

code, out, _ = run("disk", d)
assert code == 0 and "Total" in out
code, _, err = run("disk", os.path.join(d, "nope"))
assert code == 1

# usage errors are exit code 2
assert run("hash")[0] == 2 and run("nonsense")[0] == 2 and run("hash", f, "--algo", "crc")[0] == 2

# writing commands: preview, refuse to overwrite, only the named place
code, out, _ = run("convert", f, "--to", "zzz")
assert code == 1 and "can't become" in _.lower() or code == 1
code, out, _ = run("convert", f, "--to", "pdf", "--dry-run", "--json")
if code == 0:
    assert json.loads(out)["result"]["dry_run"] is True
    assert sorted(os.listdir(d)) == ["a.txt"], "dry run must write nothing"
png = os.path.join(d, "q.png")
try:
    import PIL  # noqa: F401
    code, out, _ = run("qr", "hello", "--out", png)
    assert code == 0 and os.path.getsize(png) > 100
    before = open(png, "rb").read()
    code, _, err = run("qr", "other text", "--out", png)
    assert code == 1 and "already exists" in err and open(png, "rb").read() == before
    assert run("qr", "other text", "--out", png, "--force")[0] == 0
except ImportError:
    pass

# the real entry point: main.py --cli must run without importing Kivy
r = subprocess.run([sys.executable, os.path.join(ROOT, "main.py"), "--cli", "version"],
                   capture_output=True, text=True, timeout=60)
assert r.returncode == 0 and r.stdout.startswith("Srboli "), (r.stdout, r.stderr)
probe = ("import sys, runpy\n"
         "sys.argv = ['main.py', '--cli', 'version']\n"
         "try:\n    runpy.run_path(%r, run_name='__main__')\n"
         "except SystemExit:\n    pass\n"
         "print('KIVY' if 'kivy' in sys.modules else 'NO-KIVY')\n" % os.path.join(ROOT, "main.py"))
r = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60)
assert r.stdout.strip().endswith("NO-KIVY"), (r.stdout, r.stderr)
print("cli OK")
