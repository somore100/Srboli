# tests/test_cli.py - python3 tests/test_cli.py  (no Kivy)
# The command-line mode: exit codes, JSON output, and "never overwrites".
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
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

# calc
code, out, _ = run("calc", "2*(3+4)")
assert code == 0 and out.strip() == "14"
assert json.loads(run("calc", "10/4", "--json")[1])["result"]["value"] == 2.5
code, _, err = run("calc", "__import__('os')")
assert code == 1 and "Can't work that out" in err
assert run("calc", "1/0")[0] == 1

# json: pretty / minify / check / repair; the file is only read
jf = os.path.join(d, "x.json")
open(jf, "w").write('{"a": [1, 2,], "b": "“q”"}')
code, _, err = run("json", jf)
assert code == 1 and "line" in err
code, out, _ = run("json", jf, "--repair", "--mode", "minify")
assert code == 0 and json.loads(out)["a"] == [1, 2], out
assert " " not in out.strip().split('"b"')[0], "minify keeps no spaces"
assert json.loads(run("json", jf, "--repair", "--mode", "check", "--json")[1])["result"]["valid"] is True
assert open(jf).read().startswith('{"a": [1, 2,]'), "json must not rewrite the file"
good = os.path.join(d, "g.json"); open(good, "w").write('{"k":1}')
assert run("json", good, "--mode", "pretty")[1].count("\n") == 3

# regex / text-stats / diff
code, out, _ = run("regex", r"\d+", "--text", "a1 b22")
assert code == 0 and out.startswith("2 match(es)") and "'22'" in out
assert run("regex", r"A", "--text", "a", "--flags", "i")[1].startswith("1 match")
assert run("regex", "(", "--text", "x")[0] == 1                 # bad pattern
assert run("regex", "a")[0] == 1                                # needs --file or --text
t1 = os.path.join(d, "t1.txt"); t2 = os.path.join(d, "t2.txt")
open(t1, "w").write("one\ntwo\n"); open(t2, "w").write("one\nthree\n")
assert run("regex", "o", "--file", t1)[1].startswith("2 match")
code, out, _ = run("text-stats", t1)
assert code == 0 and "Words" in out
r = json.loads(run("diff", t1, t2, "--json")[1])["result"]
assert r["identical"] is False and r["added"] == 1 and r["removed"] == 1
assert json.loads(run("diff", t1, t1, "--json")[1])["result"]["identical"] is True

# cleanup-scan only reads
code, out, _ = run("cleanup-scan", "--json")
assert code == 0 and isinstance(json.loads(out)["result"], list)

# usage errors are exit code 2
assert run("hash")[0] == 2 and run("nonsense")[0] == 2 and run("hash", f, "--algo", "crc")[0] == 2

# writing commands: preview, refuse to overwrite, only the named place
code, out, _ = run("convert", f, "--to", "zzz")
assert code == 1 and "can't become" in _.lower() or code == 1
listing = sorted(os.listdir(d))
code, out, _ = run("convert", f, "--to", "pdf", "--dry-run", "--json")
if code == 0:
    assert json.loads(out)["result"]["dry_run"] is True
    assert sorted(os.listdir(d)) == listing, "dry run must write nothing"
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
