# tests/test_script_builder.py - the generated scripts really work (Bash and Python are run)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, shutil, subprocess, tempfile, time, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import script_builder_core as S

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

def world():
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "docs"))
    for n in ("a.txt", "b.txt", "c.md", "skip.tmp", "my file.txt"):
        open(os.path.join(d, "docs", n), "w").write(n)
    old = time.time() - 40 * 86400
    os.utime(os.path.join(d, "docs", "skip.tmp"), (old, old))
    return d

def run(target, steps, cwd):
    script = S.generate(steps, target)
    path = os.path.join(cwd, "s" + S.extension(target))
    open(path, "w").write(script)
    cmd = ["bash", path] if target == "Bash" else [sys.executable, path]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)
    return r, script

have_zip = shutil.which("zip") is not None
for target in ("Bash", "Python"):
    if target == "Bash" and shutil.which("bash") is None:
        continue
    d = world()
    docs = "docs"
    ls = lambda: sorted(os.listdir(os.path.join(d, docs)))
    # zip with include + exclude (and a name with a space)
    if target == "Python" or have_zip:
        r, sc = run(target, [S.new_step("zip", {"src": docs, "include": "*.txt, *.md", "exclude": "b.*",
                                                  "out": "out.zip"})], d)
        names = sorted(zipfile.ZipFile(os.path.join(d, "out.zip")).namelist()) if r.returncode == 0 else r.stderr
        check(f"{target}: zip include/exclude", names == ["a.txt", "c.md", "my file.txt"], names)
    # list
    r, sc = run(target, [S.new_step("list", {"src": docs, "include": "*.txt", "out": "names.txt"})], d)
    got = open(os.path.join(d, "names.txt")).read().split("\n") if r.returncode == 0 else r.stderr
    check(f"{target}: list", sorted(x for x in got if x) == ["a.txt", "b.txt", "my file.txt"], got)
    # copy skips existing, move empties the source
    os.makedirs(os.path.join(d, "bk"))
    open(os.path.join(d, "bk", "a.txt"), "w").write("KEEP")
    r, sc = run(target, [S.new_step("copy", {"src": docs, "include": "*.txt", "dst": "bk", "mode": "Copy",
                                               "existing": "Skip it"})], d)
    check(f"{target}: copy skips a file already there",
          r.returncode == 0 and open(os.path.join(d, "bk", "a.txt")).read() == "KEEP"
          and os.path.exists(os.path.join(d, "bk", "my file.txt")), r.stderr)
    r, sc = run(target, [S.new_step("copy", {"src": docs, "include": "*.md", "dst": "bk", "mode": "Move"})], d)
    check(f"{target}: move", r.returncode == 0 and "c.md" not in ls() and os.path.exists(os.path.join(d, "bk", "c.md")), r.stderr)
    # delete old: show only leaves it, really deletes it
    r, sc = run(target, [S.new_step("delete_old", {"src": docs, "include": "*.tmp", "days": "30"})], d)
    check(f"{target}: show only keeps the file and names it",
          "skip.tmp" in ls() and "skip.tmp" in r.stdout, (ls(), r.stdout, r.stderr))
    r, sc = run(target, [S.new_step("delete_old", {"src": docs, "include": "*.tmp", "days": "30",
                                                     "mode": S.DO})], d)
    check(f"{target}: really delete", "skip.tmp" not in ls() and "a.txt" in ls(), (ls(), r.stderr))
    # rename: prefix, suffix, replace; never over an existing name
    r, sc = run(target, [S.new_step("rename", {"src": docs, "include": "a.txt", "how": "Add a prefix", "text": "new_"})], d)
    check(f"{target}: prefix", "new_a.txt" in ls() and "a.txt" not in ls(), (ls(), r.stderr))
    r, sc = run(target, [S.new_step("rename", {"src": docs, "include": "b.txt", "how": "Add a suffix", "text": "_old"})], d)
    check(f"{target}: suffix goes before the extension", "b_old.txt" in ls(), (ls(), r.stderr))
    r, sc = run(target, [S.new_step("rename", {"src": docs, "include": "my file.txt", "how": "Replace text",
                                                 "text": " ", "with": "_"})], d)
    check(f"{target}: replace text", "my_file.txt" in ls(), (ls(), r.stderr))
    open(os.path.join(d, docs, "x.txt"), "w").write("x"); open(os.path.join(d, docs, "p_x.txt"), "w").write("p")
    r, sc = run(target, [S.new_step("rename", {"src": docs, "include": "x.txt", "how": "Add a prefix", "text": "p_"})], d)
    check(f"{target}: does not overwrite", open(os.path.join(d, docs, "p_x.txt")).read() == "p" and "x.txt" in ls(), ls())
    # own line + hostile names are quoted
    r, sc = run(target, [S.new_step("custom", {"line": "echo hello" if target == "Bash" else "print('hello')"})], d)
    check(f"{target}: own line", "hello" in r.stdout, r.stderr)

# quoting: a folder name with quotes and spaces does not break the Bash script
bad = "it's a $dir; rm"
sc = S.generate([S.new_step("list", {"src": bad, "out": "o.txt"})], "Bash")
check("bash quoting keeps the folder one word", "'it'\"'\"'s a $dir; rm'" in sc, sc)
ps = S.generate([S.new_step("list", {"src": bad, "out": "o.txt"})], "PowerShell")
check("powershell quoting doubles the quote", "'it''s a $dir; rm'" in ps, ps)

# values are cleaned
st = S.new_step("delete_old", {"days": "abc", "mode": "bogus", "nope": "x", "include": "  *.log "})
check("bad number and choice fall back, unknown field dropped",
      st["values"]["days"] == "30" and st["values"]["mode"] == S.SHOW and "nope" not in st["values"]
      and st["values"]["include"] == "*.log", st)
try:
    S.new_step("format_disk"); check("unknown action refused", False)
except ValueError:
    check("unknown action refused", True)
check("empty recipe still a valid script", "no steps" in S.generate([], "Bash"))
check("default target", S.default_target("win32") == "PowerShell" and S.default_target("linux") == "Bash")

# presets and saved state
pr = {}
S.remember(pr, "zip", "out", "a.zip"); S.remember(pr, "zip", "out", "b.zip"); S.remember(pr, "zip", "out", "a.zip")
check("recent value goes first, no duplicates", pr["zip.out"] == ["a.zip", "b.zip"], pr)
f = next(x for x in S.ACTIONS["zip"]["fields"] if x["key"] == "out")
check("presets offer the recent ones and the default", S.presets_for(pr, "zip", f) == ["a.zip", "b.zip", "archive.zip"])
steps = [S.new_step("zip", {"out": "z.zip"})]
S.save_state(steps, pr, "Python")
back = S.load_state()
check("state round trip", back["steps"] == steps and back["presets"] == pr and back["target"] == "Python")

# AI answer -> steps
txt = 'Sure!\n```json\n{"steps": [{"action": "zip", "values": {"src": "photos", "include": "*.jpg"}},' \
      '{"action": "delete_old", "values": {"mode": "really do it", "days": 7}}, {"action": "rm_rf"}]}\n```'
got = S.steps_from_text(txt)
check("AI steps parsed, unknown action skipped", [g["action"] for g in got] == ["zip", "delete_old"], got)
check("AI values cleaned", got[0]["values"]["include"] == "*.jpg" and got[1]["values"]["mode"] == S.DO
      and got[1]["values"]["days"] == "7", got)
for bad_text in ("no json", '{"steps": []}', '{"steps": [{"action": "x"}]}'):
    try:
        S.steps_from_text(bad_text); check("rejects " + bad_text[:12], False)
    except ValueError:
        check("rejects " + bad_text[:12], True)
check("prompt lists every action", all(a in S.ai_prompt() for a in S.ACTIONS))
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
