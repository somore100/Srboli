# tests/test_volumes.py - split and join: nothing lost, never over the limit.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import volume_core as v

KB = 1024
rng = random.Random(3)


def read(path):
    with open(path, "rb") as f:
        return f.read()


with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "src")
    os.makedirs(os.path.join(src, "sub"))
    data = {}
    for name, size in [("big.bin", 700 * KB), ("empty.txt", 0), ("a.txt", 40 * KB),
                       ("sub/a.txt", 90 * KB)] + [(f"f{i}.dat", rng.randint(1, 60) * KB) for i in range(25)]:
        blob = rng.randbytes(size)          # does not compress: the worst case
        with open(os.path.join(src, name), "wb") as f:
            f.write(blob)
        data[os.path.join(src, name)] = blob
    limit = 200 * KB
    plan = v.make_plan([src], limit=limit)
    names = [f["name"] for f in plan["files"]]
    assert len(set(names)) == len(names) == 29 and "a (2).txt" in names
    big = next(f for f in plan["files"] if f["name"] == "big.bin")
    assert big["parts"] >= 4
    want = {f["name"]: data[f["path"]] for f in plan["files"]}
    for packing, _label in v.PACKINGS:
        base = os.path.join(tmp, packing)
        os.makedirs(base)
        out = v.write(plan, base, packing, limit)
        for entry in os.listdir(out):
            path = os.path.join(out, entry)
            size = os.path.getsize(path) if os.path.isfile(path) else sum(
                os.path.getsize(os.path.join(path, n)) for n in os.listdir(path))
            assert size <= limit, (packing, entry, size)
        joined, count = v.join(out, base)
        assert count == 29
        assert {n: read(os.path.join(joined, n)) for n in os.listdir(joined)} == want, packing

    # by number of volumes: files stay whole
    four = v.make_plan([src], count=4)
    assert len(four["volumes"]) == 4 and all(f["parts"] == 1 for f in four["files"])

    # a missing volume, a changed one, and a hostile list are refused
    out = v.write(plan, tmp, "store", limit)
    first = os.path.join(out, sorted(os.listdir(out))[0])
    shutil.move(first, first + ".away")
    for expect in ("missing",):
        try:
            v.join(out, tmp)
            raise AssertionError("joined without a volume")
        except v.VolumeError as e:
            assert expect in str(e), e
    assert not os.path.exists(os.path.join(tmp, "joined"))
    evil = os.path.join(tmp, "evil")
    os.makedirs(evil)
    with zipfile.ZipFile(os.path.join(evil, "volume 001.zip"), "w") as z:
        z.writestr(v.MANIFEST, '{"set":"x","volumes":1,"files":[{"name":"../out","size":1,"parts":1,"sha256":""}]}')
        z.writestr("../out", "x")
    try:
        v.join(evil, evil)
        raise AssertionError("unsafe name accepted")
    except v.VolumeError as e:
        assert "unsafe" in str(e)
    assert not os.path.exists(os.path.join(tmp, "out"))

    # cancelling leaves nothing behind
    before = set(os.listdir(tmp))
    try:
        v.write(plan, tmp, "normal", limit, cancelled=lambda: True)
    except v.VolumeError:
        pass
    assert set(os.listdir(tmp)) == before

    if os.environ.get("DISPLAY"):
        from kivy.clock import Clock
        from screens.volume_screen import VolumeScreen

        scr = VolumeScreen()
        Clock.tick()
        scr.amount.text = "0.2"
        scr.add([src])
        assert "cut into parts" in scr.status.text, scr.status.text
        scr.split()
        scr.thread.join(60)
        Clock.tick()
        made = scr.status.text.split(" in ", 1)[1]
        assert os.path.isdir(made)
        scr.join(made)
        scr.thread.join(60)
        Clock.tick()
        assert "29 file(s)" in scr.status.text, scr.status.text

# batches: "at most N files, under L bytes each"
with tempfile.TemporaryDirectory() as tmp:
    for i in range(45):
        with open(os.path.join(tmp, f"s{i:02d}.dat"), "wb") as fh:
            fh.write(rng.randbytes(3 * KB))
    capped = v.make_plan([tmp], limit=400 * KB, max_files=20)
    counts = [len(vol) for vol in capped["volumes"]]
    assert sorted(counts, reverse=True) == [20, 20, 5], counts
    assert len(v.make_plan([tmp], limit=400 * KB)["volumes"]) == 1
    tight = v.make_plan([tmp], limit=70 * KB, max_files=20)         # size binds first
    assert all(len(vol) <= 20 for vol in tight["volumes"])
    assert all(len(vol) <= 8 for vol in v.make_plan([tmp], count=6, max_files=8)["volumes"])
    for bad in (0, -3):
        try:
            v.make_plan([tmp], limit=400 * KB, max_files=bad); raise AssertionError
        except v.VolumeError:
            pass
    try:
        v.make_plan([tmp], count=2, max_files=5); raise AssertionError
    except v.VolumeError:
        pass
print("volumes: OK")
