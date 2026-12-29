# tests/test_transfer_core.py - no display needed (python3 tests/test_transfer_core.py)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, time, shutil, tempfile, subprocess, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import transfer_core as T
from core import file_safety

fails = 0
def check(name, got, want):
    global fails
    if got != want:
        fails += 1
        print(f"FAIL {name}\n  got : {got!r}\n  want: {want!r}")
    else:
        print(f"ok   {name}")

root = tempfile.mkdtemp()
def tree(name, n=30, size=2000, age=3600, nested=True):
    base = os.path.join(root, name); os.makedirs(base)
    for i in range(n):
        folder = os.path.join(base, f"d{i % 4}") if nested else base
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, f"f{i}.bin")
        open(p, "wb").write(os.urandom(size))
        if age:
            t = time.time() - age; os.utime(p, (t, t))
    return base
def listing(base):
    return sorted(os.path.relpath(os.path.join(r, f), base) for r, _d, fs in os.walk(base) for f in fs)

# ── worker limits ──
check("clamp: junk and low", (T.clamp_workers("x")[0], T.clamp_workers(0)[0], T.clamp_workers(-3)[0]), (1, 1, 1))
check("clamp: fine", T.clamp_workers(8), (8, None))
n, w = T.clamp_workers(32); check("clamp: warns above 16", (n, w is not None), (32, True))
n, w = T.clamp_workers(200); check("clamp: capped at 64", (n, "64" in w), (64, True))

# ── collecting ──
src = tree("src")
open(os.path.join(src, "d0", "x.bin.srboli-part"), "wb").write(b"half")
pairs = T.collect_files_with_relpaths(src)
check("collect: all files, no temp leftovers", (len(pairs), any("srboli-part" in a for a, _ in pairs)), (30, False))
check("collect: non-recursive is flat", T.collect_files_with_relpaths(src, recursive=False), [])
check("rel paths rebuild the structure", sorted(r for _a, r in pairs)[0], os.path.join("d0", "f0.bin"))

# ── copy: identical, nested, no temp files, and FAST for old files ──
dst = os.path.join(root, "dst")
t0 = time.perf_counter()
res = T.run_transfer(pairs, dst, "copy", 4)
took = time.perf_counter() - t0
check("copy: all done", sorted(r[0] for r in res), ["done"] * 30)
check("copy: same folder structure", listing(dst), [f for f in listing(src) if "srboli-part" not in f])
check("copy: contents identical", all(open(a, "rb").read() == open(os.path.join(dst, r), "rb").read() for a, r in pairs), True)
check("copy: sources untouched", all(os.path.exists(a) for a, _ in pairs), True)
check("copy: no temp files in destination", [f for f in listing(dst) if "srboli-part" in f], [])
check("old files need no waiting (30 files < 1s; used to be ~3s at 4 workers)", took < 1.0, True)
big = tree("src_big", n=200, size=1000)
t0 = time.perf_counter()
T.run_transfer(T.collect_files_with_relpaths(big), os.path.join(root, "dst_big"), "copy", 1)
check("200 old files, ONE worker, under 2s (was ~90s)", time.perf_counter() - t0 < 2.0, True)

# ── names: unique unless overwrite ──
res = T.run_transfer(pairs[:3], dst, "copy", 2)
check("identical files already there are skipped", ([r[0] for r in res], len(listing(dst))), (["same"] * 3, 30))
res = T.run_transfer(pairs[:3], dst, "copy", 2, rules=T.Rules(same="both"))
check("kept beside them when asked", all(os.path.exists(r[2]) and " (1)" in r[2] for r in res), True)
a, rel = pairs[0]
open(a, "wb").write(b"CHANGED"); t = time.time() - 3600; os.utime(a, (t, t))
res = T.run_transfer([(a, rel)], dst, "copy", 1, overwrite=True)
check("overwrite=True replaces", (res[0][0], open(os.path.join(dst, rel), "rb").read()), ("done", b"CHANGED"))

# ── move ──
msrc = tree("msrc", n=12); mdst = os.path.join(root, "mdst")
mp = T.collect_files_with_relpaths(msrc)
res = T.run_transfer(mp, mdst, "move", 3)
check("move: done, sources gone, destination complete", (sorted(set(r[0] for r in res)), [a for a, _ in mp if os.path.exists(a)], len(listing(mdst))), (["done"], [], 12))

# ── files that are not ready ──
young = tree("young", n=2, age=0, nested=False)
yp = T.collect_files_with_relpaths(young)
t0 = time.time()
res = T.run_transfer(yp, os.path.join(root, "ydst"), "copy", 2, settle=1.0)
took = time.time() - t0
check("young files wait for the settle time, then copy", (sorted(r[0] for r in res), 0.9 <= took < 5), (["done", "done"], True))
if os.path.isdir("/proc/self/fd"):
    busy = tree("busy", n=2, nested=False); bp = T.collect_files_with_relpaths(busy)
    code = "import sys,time;f=open(sys.argv[1],'ab');print('open',flush=True);time.sleep(60)"
    pr = subprocess.Popen([sys.executable, "-c", code, bp[0][0]], stdout=subprocess.PIPE, text=True); pr.stdout.readline()
    try:
        file_safety._open_cache["at"] = -1e9
        res = T.run_transfer(bp, os.path.join(root, "bdst"), "move", 2, max_wait=0.6)
        by = {os.path.basename(r[1]): r for r in res}
        check("a file another program writes is skipped and left in place",
              (by[os.path.basename(bp[0][0])][0], os.path.exists(bp[0][0])), ("skipped", True))
        check("the other file moved normally", (by[os.path.basename(bp[1][0])][0], os.path.exists(bp[1][0])), ("done", False))
    finally:
        pr.kill(); pr.wait()
res = T.run_transfer(T.collect_files_with_relpaths(tree("stopme", n=5)), os.path.join(root, "sdst"), "copy", 1, stop_check=lambda: True)
check("stop_check: nothing copied", (sorted(set(r[0] for r in res)), os.path.exists(os.path.join(root, "sdst"))), (["stopped"], False))

# ── auto-tune ──
check("knee: fewest workers within 10% of the best", T.pick_knee([(1, 10.0), (2, 5.5), (4, 3.1), (8, 3.0), (16, 3.2)]), 4)
check("knee: more is never picked when it isn't faster", T.pick_knee([(1, 4.0), (2, 4.1), (4, 4.2)]), 1)
check("knee: real gain at the top", T.pick_knee([(1, 10), (2, 6), (4, 3), (8, 1.5)]), 8)
check("sample: nothing to measure", T.pick_sample([]), ([], 0))
big_files = tree("tunesrc", n=100, size=4000)
tp = T.collect_files_with_relpaths(big_files)
paths, total = T.pick_sample(tp)
check("sample: spread, capped at 48 files", (len(paths) <= T.TUNE_MAX_FILES, len(paths) >= 40, total == 4000 * len(paths)), (True, True, True))
paths, total = T.pick_sample(tp, max_files=10, max_bytes=4000 * 6)
check("sample: respects the byte budget", len(paths) <= 6, True)
check("sample: skips files bigger than a quarter of the budget", T.pick_sample(tp, max_bytes=8000), ([], 0))
tune_dst = os.path.join(root, "tune_dst")
seen = []
out = T.autotune(tp, tune_dst, progress=lambda w, i, n: seen.append(w))
check("autotune result shape", (out is not None, [r[0] for r in out["results"]], out["best"] in (1, 2, 4, 8, 16), out["sample_files"] >= 40), (True, [1, 2, 4, 8, 16], True, True))
check("autotune: every setting measured, speeds positive", all(sec > 0 and mbs > 0 for _w, sec, mbs in out["results"]), True)
check("autotune reported progress", seen, [1, 2, 4, 8, 16])
check("autotune leaves nothing behind", os.listdir(tune_dst), [])
check("autotune: too few files -> None", T.autotune(tp[:5], tune_dst), None)
check("autotune: stopped -> None, still cleaned up", (T.autotune(tp, tune_dst, stop_check=lambda: True), os.listdir(tune_dst)), (None, []))
out = T.autotune(tp[:10], tune_dst)
check("autotune: sample smaller than a worker count skips it", [r[0] for r in out["results"]], [1, 2, 4, 8])

# ── rules for what is already there ──
def put(path, data, age=3600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    t = time.time() - age
    os.utime(path, (t, t))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def case(name):
    base = os.path.join(root, name)
    a, b = os.path.join(base, "src"), os.path.join(base, "dst")
    put(a + "/same.txt", b"one"); put(b + "/same.txt", b"one")
    put(a + "/diff.txt", b"new text", age=1000); put(b + "/diff.txt", b"old text", age=9000)
    put(a + "/fresh.txt", b"fresh")
    return a, b


def go(a, b, mode="copy", **kw):
    res = T.run_transfer(T.collect_files_with_relpaths(a), b, mode, 4, **kw)
    return {os.path.basename(r[1]): r[0] for r in res}


a, b = case("r1")
check("default: identical skipped, different kept both", go(a, b),
      {"same.txt": "same", "diff.txt": "done", "fresh.txt": "done"})
check("... and nothing was written over", (read(b + "/diff.txt"), read(b + "/diff (1).txt")), (b"old text", b"new text"))
a, b = case("r2")
go(a, b, rules=T.Rules(different="replace"))
check("different: replace", (read(b + "/diff.txt"), len(listing(b))), (b"new text", 3))
a, b = case("r3")
check("different: skip", go(a, b, rules=T.Rules(different="skip"))["diff.txt"], "kept")
a, b = case("r4")
go(a, b, rules=T.Rules(different="newer"))
check("newer wins: the newer source replaces", read(b + "/diff.txt"), b"new text")
a, b = case("r5")
put(b + "/diff.txt", b"newest there", age=10)
check("newer wins: a newer file there stays", (go(a, b, rules=T.Rules(different="newer"))["diff.txt"], read(b + "/diff.txt")), ("kept", b"newest there"))
a, b = case("r6")
check("identical: replace", go(a, b, rules=T.Rules(same="replace"))["same.txt"], "done")
a, b = case("r7")
put(a + "/other-name.bin", b"copied long ago"); put(b + "/deep/kept.bin", b"copied long ago")
check("there under another name: copied unless asked", go(a, b)["other-name.bin"], "done")
a, b = case("r8")
put(a + "/other-name.bin", b"copied long ago"); put(b + "/deep/kept.bin", b"copied long ago")
check("there under another name: skipped when asked", (go(a, b, rules=T.Rules(other_names=True))["other-name.bin"], os.path.exists(b + "/other-name.bin")), ("same", False))

a, b = case("r9")
put(a + "/keeper.bin", b"old text")               # equals what diff.txt holds there now
got = go(a, b, rules=T.Rules(different="replace", other_names=True))
check("a file about to be overwritten is no proof the contents are there", (got["keeper.bin"], read(b + "/keeper.bin")), ("done", b"old text"))

a, b = case("r10")
items = T.plan(T.collect_files_with_relpaths(a), os.path.join(b, "not", "made", "yet"))
size = sum(i["size"] for i in items)
check("room: a copy needs the files' size", T.space_needed(items, "copy", b + "/not/made/yet")[0], size)
check("room: a move on one disk needs none", T.space_needed(items, "move", b + "/not/made/yet")[0], 0)

# ── moving ──
a, b = case("m1")
check("move leaves the original of an identical file", (go(a, b, "move")["same.txt"], os.path.exists(a + "/same.txt"), listing(a)), ("same", True, ["same.txt"]))
a, b = case("m2")
go(a, b, "move", rules=T.Rules(drop_same=True))
check("... or removes it when the rule says so", (listing(a), read(b + "/same.txt")), ([], b"one"))
lost = 0
for i in range(40):                       # this destroyed a file about 4 times in 10
    a, b = os.path.join(root, f"race{i}", "src"), os.path.join(root, f"race{i}", "dst")
    put(a + "/a.txt", b"first"); put(a + "/a (1).txt", b"second"); put(b + "/a.txt", b"old")
    go(a, b, "move")
    kept = sorted(read(os.path.join(b, f)) for f in listing(b)) + [read(os.path.join(a, f)) for f in listing(a)]
    lost += kept != [b"first", b"old", b"second"]
check("two files never land on one name", lost, 0)

# a move to another disk: the original goes only after its copy passed the check
real_same_device, real_disk_hash = file_safety._same_device, file_safety.disk_hash
file_safety._same_device = lambda *a: False
a, b = case("x1")
states = []
go(a, b, "move", progress=lambda stage, i, n: states.append(stage))
check("across disks: moved and checked", (listing(a), "check" in states, read(b + "/fresh.txt")), (["same.txt"], True, b"fresh"))
a, b = case("x2")
file_safety.disk_hash = lambda p: "rotten" if p.endswith("fresh.txt") and p.startswith(b) else real_disk_hash(p)
got = go(a, b, "move")
check("a copy that does not read back is removed, the original stays",
      (got["fresh.txt"], os.path.exists(a + "/fresh.txt"), os.path.exists(b + "/fresh.txt")), ("bad", True, False))
a, b = case("x3")
got = go(a, b, "move", rules=T.Rules(different="replace"))
file_safety.disk_hash = lambda p: "rotten" if ".srboli-part" in p else real_disk_hash(p)
a, b = case("x4")
got = go(a, b, rules=T.Rules(different="replace"))
check("a bad copy never replaces the file that was there", (got["diff.txt"], read(b + "/diff.txt")), ("error", b"old text"))
file_safety.disk_hash = real_disk_hash
a, b = case("x5")
got = go(a, b, "move", skip_check=lambda: True)
check("check skipped: every original is kept", (got["fresh.txt"], os.path.exists(a + "/fresh.txt")), ("unchecked", True))
file_safety._same_device = real_same_device

# ── folders ──
a = os.path.join(root, "f1", "src")
put(a + "/ok.txt", b"x"); os.makedirs(a + "/nothing/here"); put(a + "/sub/y.txt", b"y")
check("empty folders are found", T.empty_folders(a), [os.path.join("nothing", "here")])
T.run_transfer(T.collect_files_with_relpaths(a), os.path.join(root, "f1", "dst"), "move", 2)
T.tidy_source(a)
check("a move leaves no empty folders behind", os.listdir(a), [])
check("same folder refused", bool(T.nesting_problem(a, a)), True)
check("destination inside the source refused", bool(T.nesting_problem(a, a + "/sub/in")), True)
check("... unless subfolders are not included", T.nesting_problem(a, a + "/sub", recursive=False), "")
check("a neighbour is fine", T.nesting_problem(a, a + "-copy"), "")
if os.name == "posix" and os.geteuid() != 0:
    put(a + "/locked/secret.txt", b"s"); os.chmod(a + "/locked", 0)
    said = []
    T.collect_files_with_relpaths(a, problems=said)
    os.chmod(a + "/locked", 0o700)
    check("an unreadable folder is named, not silently left out", len(said) == 1 and "locked" in said[0], True)

shutil.rmtree(root, ignore_errors=True)
print("\nFAILED" if fails else "\nall passed")
sys.exit(1 if fails else 0)
