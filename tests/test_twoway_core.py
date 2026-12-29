# tests/test_twoway_core.py - no display needed. Real folders, real copies.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import core.twoway_core as tw
import core.sync_core as sc

root = tempfile.mkdtemp()
A, B = os.path.join(root, "A"), os.path.join(root, "B")
os.makedirs(A); os.makedirs(B)
ST = os.path.join(root, "state.json")
clock = [time.time()]

def w(base, rel, data, newer=None):
    p = os.path.join(base, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(data)
    clock[0] += 10                      # every write gets a clearly later time
    t = clock[0] if newer is None else time.time() + newer
    os.utime(p, (t, t))
    return p
def rm(base, rel): os.remove(os.path.join(base, *rel.split("/")))
def tree(base):
    out = {}
    for r, ds, fs in os.walk(base):
        ds[:] = [d for d in ds if d != sc.REPLACED]
        for f in fs:
            out[os.path.relpath(os.path.join(r, f), base).replace(os.sep, "/")] = open(os.path.join(r, f)).read()
    return out
def kept(base):
    return sorted(open(os.path.join(r, f)).read()
                  for r, _, fs in os.walk(os.path.join(base, sc.REPLACED)) for f in fs)
def sync(**kw):
    r = tw.run_sync(A, B, ST, **kw)
    return r
def settled():
    assert tree(A) == tree(B), (tree(A), tree(B))
    assert tw.make_plan(A, B, ST).work == 0

assert tw.check_folders(A, A) and tw.check_folders(A, os.path.join(A, "x")) and tw.check_folders("", B)
assert tw.check_folders(A, B) is None

# --- first sync: combine, nothing deleted, differing files are conflicts
w(A, "only_a.txt", "A"); w(B, "only_b.txt", "B"); w(A, "same.txt", "S"); w(B, "same.txt", "S")
w(A, "both.txt", "from A"); w(B, "both.txt", "from B newer")        # B written later
p = tw.make_plan(A, B, ST)
assert p.first and "First sync" in p.note
assert p.a2b == ["only_a.txt"] and p.b2a == ["only_b.txt"] and p.conflicts == ["both.txt"] and p.adopt == ["same.txt"]
r = sync()
assert r.ok and r.to_b == 1 and r.to_a == 1 and r.conflicts == 1 and not r.failed, vars(r)
t = tree(A)
assert t["both.txt"] == "from B newer"                              # newer wins
losers = [k for k, v in t.items() if "conflict from A" in k]
assert len(losers) == 1 and t[losers[0]] == "from A"                # loser kept, named by its side
settled()

# --- normal changes in both directions
w(A, "new_a.txt", "na"); w(B, "new_b.txt", "nb"); w(A, "only_a.txt", "A edited"); w(B, "only_b.txt", "B edited")
p = tw.make_plan(A, B, ST)
assert sorted(p.a2b) == ["new_a.txt", "only_a.txt"] and sorted(p.b2a) == ["new_b.txt", "only_b.txt"] and not p.conflicts
r = sync(); assert r.ok and r.to_b == 2 and r.to_a == 2
assert tree(B)["only_a.txt"] == "A edited" and tree(A)["only_b.txt"] == "B edited"
assert "A" in kept(B) and "B" in kept(A)                            # old versions kept aside
settled()

# --- deletions travel both ways
rm(A, "new_a.txt"); rm(B, "new_b.txt")
p = tw.make_plan(A, B, ST)
assert p.del_b == ["new_a.txt"] and p.del_a == ["new_b.txt"], vars(p)
r = sync(); assert r.ok and r.deleted_a == 1 and r.deleted_b == 1
assert "new_a.txt" not in tree(B) and "new_b.txt" not in tree(A)
assert "na" in kept(B) and "nb" in kept(A)                          # not really deleted
settled()

# --- a delete never beats an edit
w(A, "keep.txt", "v1"); sync()
rm(B, "keep.txt"); w(A, "keep.txt", "v2 edited")
p = tw.make_plan(A, B, ST); assert p.a2b == ["keep.txt"] and not p.del_a
assert sync().ok and tree(B)["keep.txt"] == "v2 edited"
rm(A, "keep.txt"); w(B, "keep.txt", "v3 edited on B")
assert tw.make_plan(A, B, ST).b2a == ["keep.txt"]
assert sync().ok and tree(A)["keep.txt"] == "v3 edited on B"
settled()

# --- both edited to the same content: no conflict
w(A, "twin.txt", "x"); sync()
w(A, "twin.txt", "same new"); w(B, "twin.txt", "same new")
p = tw.make_plan(A, B, ST); assert not p.conflicts and p.adopt == ["twin.txt"]
assert sync().ok; settled()

# --- both edited differently: conflict, both versions on both sides
w(A, "doc.txt", "base"); sync()
w(A, "doc.txt", "edit A"); w(B, "doc.txt", "edit B (later)")
r = sync(); assert r.ok and r.conflicts == 1
assert tree(A)["doc.txt"] == "edit B (later)"
cp = [k for k in tree(A) if k.startswith("doc (conflict from A")]
assert len(cp) == 1 and tree(A)[cp[0]] == "edit A" and tree(B)[cp[0]] == "edit A"
settled()
# the conflict copy is an ordinary file afterwards, and conflicts inside subfolders keep their folder
w(A, "d/x.txt", "1"); sync(); w(A, "d/x.txt", "2"); w(B, "d/x.txt", "3")
assert sync().ok and any(k.startswith("d/x (conflict") for k in tree(B)); settled()

# --- record lost: nothing is deleted, files are combined
os.remove(ST)
rm(A, "only_a.txt")
p = tw.make_plan(A, B, ST); assert p.first and not p.del_a and not p.del_b
assert "only_a.txt" in p.b2a
assert sync().ok and "only_a.txt" in tree(A); settled()

# --- folders given in the other order use the same record
rm(A, "only_a.txt")
q = tw.make_plan(B, A, ST)
assert q.del_a == ["only_a.txt"] and not q.first, vars(q)             # B is "A" now
r = tw.run_sync(B, A, ST); assert r.ok and "only_a.txt" not in tree(B); settled()

# --- warnings
for i in range(12): w(A, f"many{i}.txt", "m")
assert sync().ok
for i in range(12): rm(A, f"many{i}.txt")
p = tw.make_plan(A, B, ST); assert "would be deleted from B" in p.warning, p.warning
assert sync().ok; settled()
import shutil
for f in list(os.listdir(A)):                                      # A "unplugged": empty
    q = os.path.join(A, f); shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
p = tw.make_plan(A, B, ST); assert "Folder A looks EMPTY" in p.warning, p.warning
# restore from the empty side: files come back from B instead if we sync again with record intact?
# (user declines the warning here; a fresh record gets A's files back from B)
os.remove(ST)
assert sync().ok and tree(A) == tree(B) and len(tree(A)) > 5

# --- a failed copy leaves the record alone, and the next run finishes it
w(A, "late.txt", "L"); w(B, "late2.txt", "L2")
orig = sc.file_safety.safe_copy
def boom(s, d, overwrite=False):
    if s.endswith("late.txt"): raise PermissionError("denied")
    return orig(s, d, overwrite)
sc.file_safety.safe_copy = boom
r = sync(); sc.file_safety.safe_copy = orig
assert [f[0] for f in r.failed] == ["late.txt"] and "late2.txt" in tree(A) and "late.txt" not in tree(B)
assert sync().ok; settled()

# --- an edit that fails to copy puts the old version back
w(A, "late.txt", "L edited")
sc.file_safety.safe_copy = boom
r = sync(); sc.file_safety.safe_copy = orig
assert r.failed and tree(B)["late.txt"] == "L"
assert sync().ok and tree(B)["late.txt"] == "L edited"; settled()

# --- stop is safe and a re-run carries on
for i in range(6): w(A, f"s{i}.txt", str(i))
n = {"i": 0}
def stopper():
    n["i"] += 1; return n["i"] > 3
r = sync(stop=stopper); assert r.stopped and not r.ok
assert not any(".srboli-part" in f for f in os.listdir(B))
assert sync().ok; settled()

# --- the replaced folders are never synced and can be cleared
assert tw.replaced_total(A, B)[0] > 0
assert not any(sc.REPLACED in k for k in sc.scan(A))
assert tw.purge_both(A, B, 30) == 0
assert tw.purge_both(A, B, 0) > 0 and tw.replaced_total(A, B)[0] == 0

# --- F-06: a plan from Preview is re-checked; a file edited since is skipped, not overwritten
root2 = tempfile.mkdtemp()
A2, B2 = os.path.join(root2, "A"), os.path.join(root2, "B")
os.makedirs(A2); os.makedirs(B2)
ST2 = os.path.join(root2, "state.json")
w(A2, "doc.txt", "v1"); w(B2, "doc.txt", "v1")
tw.run_sync(A2, B2, ST2)                                  # first sync: both known
w(A2, "doc.txt", "A edit")                                # A changes
plan = tw.make_plan(A2, B2, ST2)                          # Preview: A -> B
assert plan.a2b == ["doc.txt"], plan.a2b
w(B2, "doc.txt", "B newer edit")                          # B is edited after Preview
r = tw.run_sync(A2, B2, ST2, plan=plan)
assert open(os.path.join(B2, "doc.txt")).read() == "B newer edit", "stale plan overwrote B"
assert any("changed since Preview" in why for _, why in r.failed), r.failed
r = tw.run_sync(A2, B2, ST2)                              # a fresh run sees the real conflict
assert r.conflicts == 1 and not r.failed, (r.conflicts, r.failed)
print("two-way core passed")

# --- a folder that can't be read is not a folder that was emptied
if os.name == "posix" and os.getuid() != 0:
    import tempfile as _tf
    from core import sync_core as _one, twoway_core as _two
    _root = _tf.mkdtemp()
    _a, _b = os.path.join(_root, "a"), os.path.join(_root, "b")
    _state = os.path.join(_root, "state.json")
    os.makedirs(os.path.join(_a, "sub"))
    with open(os.path.join(_a, "sub", "keep.txt"), "w") as f:
        f.write("x")
    assert _two.run_sync(_a, _b, _state).ok
    os.chmod(os.path.join(_a, "sub"), 0)
    try:
        _plan = _two.make_plan(_a, _b, _state)
        assert not _plan.del_b and _plan.unreadable == ["sub"] and "read" in _plan.warning
        _res = _two.run_sync(_a, _b, _state)
        assert os.path.exists(os.path.join(_b, "sub", "keep.txt")) and _res.failed
        _plan = _one.make_plan(_a, _b)
        assert not _plan.removed and _plan.unreadable == ["sub"]
        assert _one.run_sync(_a, _b).failed
        assert os.path.exists(os.path.join(_b, "sub", "keep.txt"))
    finally:
        os.chmod(os.path.join(_a, "sub"), 0o700)
    assert not _two.make_plan(_a, _b, _state).work
    print("sync unreadable OK")

# --- names that differ only in capitals, when a drive can't tell them apart
import tempfile as _tf
from core import sync_core as _one, twoway_core as _two
_real_two, _real_one = _two.folds_case, _one.folds_case
_two.folds_case = _one.folds_case = lambda folder: True
try:
    def _pair(a_files, b_files):
        root = _tf.mkdtemp()
        a, b = os.path.join(root, "a"), os.path.join(root, "b")
        for side, files in ((a, a_files), (b, b_files)):
            os.makedirs(side)
            for rel in files:
                p = os.path.join(side, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as f:
                    f.write(rel)
        return a, b, os.path.join(root, "state.json")

    for a_files, b_files in ((["Photo.jpg", "photo.jpg", "x"], []),      # two on one side
                             (["Docs/a.txt", "docs/b.txt", "x"], []),    # two folders
                             (["IMG.JPG", "x"], ["IMG.jpg"])):           # one each, both new
        a, b, state = _pair(a_files, b_files)
        plan = _two.make_plan(a, b, state)
        assert plan.clashes and "capital" in plan.warning and plan.a2b == ["x"], vars(plan)
        assert not plan.b2a and not plan.conflicts
        assert len(_two.run_sync(a, b, state).failed) == len(plan.clashes)
        assert not _two.make_plan(a, b, state).work
    a, b, state = _pair(["Photo.jpg", "photo.jpg", "x"], [])
    plan = _one.make_plan(a, b)
    assert plan.clashes == ["Photo.jpg", "photo.jpg"] and plan.new == ["x"]
    assert _one.run_sync(a, b).failed and os.listdir(b) == ["x"]
    # a file renamed on one side only is still an ordinary rename
    a, b, state = _pair(["photo.jpg"], [])
    assert _two.run_sync(a, b, state).ok
    os.rename(os.path.join(a, "photo.jpg"), os.path.join(a, "Photo.jpg"))
    plan = _two.make_plan(a, b, state)
    assert not plan.clashes and plan.a2b == ["Photo.jpg"] and plan.del_b == ["photo.jpg"]
finally:
    _two.folds_case, _one.folds_case = _real_two, _real_one
assert _one.folds_case(_tf.mkdtemp()) is False or sys.platform in ("win32", "darwin")
print("sync capitals OK")
