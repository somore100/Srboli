# tests/test_archive.py - xvfb-run -a python3 tests/test_archive.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io
import os
import sys
import tarfile
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
os.environ.setdefault("KIVY_NO_ARGS", "1")

from core import archive_core as core              # noqa: E402
from core import open_with_core                    # noqa: E402

work = tempfile.mkdtemp()


def p(*parts):
    return os.path.join(work, *parts)


os.makedirs(p("pics", "deep"))
os.makedirs(p("pics", "empty"))
for name, text in (("pics/a.txt", "alpha"), ("pics/deep/b.txt", "beta" * 1000)):
    with open(p(name), "w") as f:
        f.write(text)
os.symlink("/etc/hostname", p("pics", "link"))

for kind in core.KINDS:                                   # round trip, every kind
    path, count = core.create([p("pics")], p("made"), "my pics", kind)
    assert count == 2 and path.endswith(core.KINDS[kind]), (kind, path, count)
    folder, written, skipped = core.extract(path, p("out", kind))
    assert written == 2 and not skipped and os.path.basename(folder) == "my pics", skipped
    assert open(os.path.join(folder, "pics", "deep", "b.txt")).read() == "beta" * 1000
    assert os.path.isdir(os.path.join(folder, "pics", "empty"))
    assert not os.path.lexists(os.path.join(folder, "pics", "link"))
assert core.create([p("pics")], p("made"), "my pics")[0].endswith("my pics (2).zip")
assert core.extract(p("made", "my pics.zip"), p("out", "zip"))[0].endswith("my pics (2)")
assert core.create([p("pics")], p("made"), "x", cancelled=lambda: True) == (None, 0)
assert not os.path.exists(p("made", "x.zip")) and not os.path.exists(p("made", "x.zip.part"))

# a hostile zip: nothing may land outside the new folder
with zipfile.ZipFile(p("bad.zip"), "w") as z:
    z.writestr("../escaped.txt", "no")
    z.writestr("/tmp/absolute.txt", "no")
    z.writestr("C:\\win.txt", "no")
    z.writestr("ok/fine.txt", "yes")
    z.writestr("ok/fine.txt", "second")                   # same name twice: both kept
folder, written, skipped = core.extract(p("bad.zip"), p("safe"))
assert written == 2 and [w for _, w in skipped] == ["unsafe path"] * 3, skipped
assert not os.path.exists(p("safe", "escaped.txt")) and not os.path.exists(p("escaped.txt"))
assert sorted(os.listdir(os.path.join(folder, "ok"))) == ["fine (2).txt", "fine.txt"]

with tarfile.open(p("bad.tar"), "w") as t:                # a link used as a way out
    link = tarfile.TarInfo("door")
    link.type, link.linkname = tarfile.SYMTYPE, work
    t.addfile(link)
    info = tarfile.TarInfo("door/through.txt")
    info.size = 2
    t.addfile(info, io.BytesIO(b"no"))
folder, written, skipped = core.extract(p("bad.tar"), p("safe"))
assert skipped == [("door", "link")] and not os.path.exists(p("through.txt"))
assert not os.path.islink(os.path.join(folder, "door"))

assert core.safe_parts("a/b:c?.txt", strict=True) == ["a", "b_c_.txt"]
assert core.safe_parts("a/b:c", strict=False) == ["a", "b:c"]
assert core.stem("x/photos.tar.gz") == "photos" and core.is_archive_name("A.TGZ")
for broken in (p("pics", "a.txt"), p("nothing.zip")):
    try:
        core.list_entries(broken)
        raise AssertionError(broken)
    except core.ArchiveError:
        pass
assert open_with_core.choices({"kind": "file", "name": "a.zip"})[0][0] == "archive"

from kivy.clock import Clock                        # noqa: E402
from screens.archive_screen import ArchiveScreen    # noqa: E402

screen = ArchiveScreen(name="archive")


def wait():
    for _ in range(300):
        Clock.tick()
        if not screen._busy:
            return
        time.sleep(0.02)
    raise AssertionError("still busy")


screen.add([p("pics")])
assert screen.go_btn.text == "Create zip" and screen.name_in.text == "pics"
screen.save_in.text = p("ui")
screen.go()
wait()
assert screen.made == p("ui", "pics.zip") and "Packed 2 files" in screen.status.text
screen.open_path(screen.made)
assert screen.mode == "open" and len(screen.list.data) == 3, screen.list.data
assert screen.go_btn.text == "Extract all" and screen.wanted() is None
screen.pick("pics/a.txt")
assert screen.go_btn.text == "Extract selected (1)"
screen.go()
wait()
assert "Extracted 1 files" in screen.status.text, screen.status.text
screen.pick("pics/a.txt")
screen.toggle_advanced()
screen.filter_in.text = "b.txt"
assert screen.go_btn.text == "Extract shown (1)" and screen.wanted() == {"pics/deep/b.txt"}
screen.test()
wait()
assert screen.status.text.startswith("Sound"), screen.status.text
screen.toggle_advanced()
assert screen.filter_in.text == "" and screen.wanted() is None
screen.open_path(p("pics", "a.txt"))
assert "not a zip" in screen.status.text
print("archive OK")
