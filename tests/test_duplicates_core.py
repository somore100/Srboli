# Duplicate finder: only identical contents count, the last copy is never removed, and a
# file that changed since the search is left alone. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import duplicates_core as d                          # noqa: E402

root = tempfile.mkdtemp()


def make(rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


big = os.urandom(300_000)
middle = big[:150_000] + bytes([big[150_000] ^ 1]) + big[150_001:]     # same size and ends
original = make("photo.jpg", big)
copy1 = make("photo - Copy.jpg", big)
deep = make("a/b/photo.jpg", big)
make("other.jpg", middle)
note = make("note.txt", b"hello")
note2 = make("old/note (1).txt", b"hello")
make("unique.txt", b"world")                                   # same size as the notes
make("empty1", b""), make("empty2", b"")
make(".hidden/photo.jpg", big)
make(d.SET_ASIDE + "/photo.jpg", big)
try:
    os.link(note, os.path.join(root, "hardlink.txt"))          # one file, two names
    os.symlink(original, os.path.join(root, "symlink.jpg"))
except OSError:
    pass

r = d.find(root)
assert [(s, [os.path.relpath(p, root) for p in paths]) for s, paths in r.groups] == [
    (300_000, ["photo.jpg", os.path.join("a", "b", "photo.jpg"), "photo - Copy.jpg"]),
    (5, [r.groups[1][1][0][len(root) + 1:], os.path.join("old", "note (1).txt")])], r.groups
assert r.groups[1][1][0] in (note, os.path.join(root, "hardlink.txt"))
assert r.wasted == 600_005 and not r.stopped
assert len(d.find(root, hidden=True).groups[0][1]) == 4
assert len(d.find(root, min_size=1000).groups) == 1
assert d.find(root, cancelled=lambda: True).stopped == "cancelled"
assert d.spare_copies(r.groups[0]) == [deep, copy1]
assert not d.keep_order("x/copyright.txt")[0] and d.keep_order("x/a_copy2.txt")[0]

# every copy ticked: nothing goes
removed, freed, aside, left = d.remove(r, r.groups[1][1], trash=lambda p: False)
assert not removed and "no other copy" in left[0] and os.path.exists(note2)

# one changed since the search: it stays; the other goes to the set-aside folder
with open(copy1, "ab") as f:
    f.write(b"!")
removed, freed, aside, left = d.remove(r, [deep, copy1], trash=lambda p: False)
assert removed == [deep] and freed == 300_000 and aside == 1 and "changed" in left[0]
assert os.path.exists(os.path.join(root, d.SET_ASIDE, "a", "b", "photo.jpg"))
assert os.path.exists(original) and os.path.exists(copy1)

# the file to keep vanished: its copy is not removed
r = d.find(root)
keep, spare = r.groups[-1][1]
os.remove(keep)
removed, _f, _a, left = d.remove(r, [spare], trash=lambda p: False)
assert not removed and os.path.exists(spare) and left

# with a trash, nothing is set aside
make("t1.bin", b"z" * 10), make("t2.bin", b"z" * 10)
r = d.find(root)
taken = []
removed, _f, aside, left = d.remove(r, [os.path.join(root, "t2.bin")],
                                    trash=lambda p: taken.append(p) or os.remove(p) or True)
assert removed == taken and aside == 0 and not left
# same folder only: the copy a playlist keeps elsewhere is not a duplicate
root = tempfile.mkdtemp()
make("all/song.mp3", b"tune" * 5), make("all/song (1).mp3", b"tune" * 5)
make("playlist/song.mp3", b"tune" * 5)
assert len(d.find(root).groups[0][1]) == 3
r = d.find(root, same_folder=True)
assert [[os.path.relpath(p, root) for p in paths] for _s, paths in r.groups] == [
    [os.path.join("all", "song.mp3"), os.path.join("all", "song (1).mp3")]], r.groups
text = d.report(r)
assert "1 set, 20 bytes in extra copies" in text and "song (1).mp3" in text, text
assert "... and 1 more sets" in d.report(r, limit=10)

# folders belonging to programs are left out, unless asked for or chosen themselves
root = tempfile.mkdtemp()
make("env/pyvenv.cfg", b"home = x"), make("env/lib/big.so", b"so" * 50)
make("tool/node_modules/big.so", b"so" * 50), make("mine/big.so", b"so" * 50)
r = d.find(root)
assert not r.groups and r.programs == 2, (r.groups, r.programs)
assert len(d.find(root, programs=True).groups[0][1]) == 3
make("env/copy/big.so", b"so" * 50)
assert len(d.find(os.path.join(root, "env")).groups[0][1]) == 2
print("duplicates core: OK")
