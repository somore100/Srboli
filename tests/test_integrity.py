# Damaged files are told apart from sound ones.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image                                    # noqa: E402
from core import integrity as it                         # noqa: E402

d = tempfile.mkdtemp()
p = lambda n: os.path.join(d, n)
noise = os.urandom(200 * 200 * 3)
Image.frombytes("RGB", (200, 200), noise).save(p("a.png"))
Image.frombytes("RGB", (200, 200), noise).save(p("a.jpg"))
with zipfile.ZipFile(p("a.zip"), "w") as z:
    z.writestr("x", noise)
with gzip.open(p("a.gz"), "wb") as f:
    f.write(noise)
with tarfile.open(p("a.tar.gz"), "w:gz") as t:
    t.add(p("a.png"), "a.png")
with open(p("a.json"), "w") as f:
    f.write('{"a": [1, 2, 3], "b": "' + "x" * 500 + '"}')
con = sqlite3.connect(p("a.db"))
con.execute("create table t(x)")
con.executemany("insert into t values (?)", [("y" * 200,)] * 300)
con.commit()
con.close()
made = ["a.png", "a.jpg", "a.zip", "a.gz", "a.tar.gz", "a.json", "a.db"]
if shutil.which("ffmpeg"):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", p("a.flac")],
                   check=True)
    made.append("a.flac")
for name in made:
    assert it.check(p(name))[0] == it.OK, (name, it.check(p(name)))
    with open(p(name), "rb") as f:
        data = f.read()
    cut = p("cut-" + name)
    with open(cut, "wb") as f:
        f.write(data[:len(data) // 2])
    assert it.check(cut)[0] == it.DAMAGED, (name, it.check(cut))
    with open(p(name), "rb") as f:
        assert f.read() == data                          # only looked at
open(p("empty.png"), "w").close()
with open(p("zero.bin"), "wb") as f:
    f.write(b"\x00" * 5000)
with open(p("fake.jpg"), "w") as f:
    f.write("this was never a picture")
for name in ("empty.png", "zero.bin", "fake.jpg"):
    assert it.check(p(name))[0] == it.DAMAGED, name
with open(p("note.xyz"), "w") as f:
    f.write("hello")
assert it.check(p("note.xyz"))[0] == it.UNKNOWN
print("integrity: OK")
report = it.check_folder(d)
assert "damaged" in report and "cut-a.png" in report and "note.xyz" not in report, report
assert not any(line == "a.png" for line in report.splitlines())
print("integrity folder: OK")

if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    os.environ["KIVY_NO_ARGS"] = "1"
    try:
        from kivy.base import EventLoop
        from kivy.core.window import Window
    except ModuleNotFoundError:
        sys.exit(0)
    import time
    import app_data
    app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
    from screens.file_inspector_screen import FileInspectorScreen
    sc = FileInspectorScreen(name="file_inspector")
    Window.add_widget(sc)
    for target, expect in ((p("cut-a.jpg"), "DAMAGED"), (p("a.zip"), "Sound"), (d, "damaged,")):
        sc.inspect(target)
        assert sc.damage_row.parent is not None
        sc.check_damage()
        end = time.time() + 120
        while sc._busy and time.time() < end:
            EventLoop.idle()
        assert not sc._busy and expect in sc.output.text, (target, sc.output.text[:300])
    print("integrity screen: OK")
