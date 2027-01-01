# needs kivy and a display (xvfb-run -a) for the screen part
# Knowledge Index: fields, entries, pictures, charts, export and import, then the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("KIVY_NO_ARGS", "1")
top = tempfile.mkdtemp()
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(top, "config.json")

from PIL import Image
from core import knowledge_core as k

lib = k.Library(os.path.join(top, "lib"))
assert k.field_list("Damage, Ammo, damage, ,Range") == ["Damage", "Ammo", "Range"]
assert [k.number(v) for v in ("45", "1,200 m", "7.5/10", "Low", "1,2")] == [45, 1200, 7.5, None, None]

guns = lib.create("Weapons", ["Damage", "Type"])
for name, damage, kind in (("Pistol", "20", "Handgun"), ("Rifle", "45", "Long gun"),
                           ("Shotgun", "80", "long gun")):
    lib.add_entry(guns, name, values={"Damage": damage, "Type": kind})
assert lib.chart(guns, "Damage") == ("numbers", [("Shotgun", 80), ("Rifle", 45), ("Pistol", 20)])
assert lib.chart(guns, "Type") == ("counts", [("Long gun", 2), ("Handgun", 1)])
assert lib.best(guns, "Damage") == 80
assert [e["title"] for e in lib.search(guns, "long 45")] == ["Rifle"]

# a field renamed in place keeps its values; so do fields that are only reordered
lib.set_details(guns, "Guns", ["Damage", "Type"])
lib.set_details(guns, "Guns", ["Damage", "Class"])
assert guns["entries"][1]["values"] == {"Damage": "45", "Class": "Long gun"}
lib.set_details(guns, "Guns", ["Class", "Damage"])
assert guns["entries"][1]["values"] == {"Class": "Long gun", "Damage": "45"}

# only values that would really be thrown away are reported
assert lib.lost_fields(guns, ["Class", "Power"]) == []                    # renamed in place
assert lib.lost_fields(guns, ["Damage", "Class"]) == []                   # reordered
assert lib.lost_fields(guns, ["Class"]) == ["Damage"]
assert lib.lost_fields(guns, ["Damage", "New"]) == ["Class"]

# pictures are copied, shrunk, and removed with their entry
big = os.path.join(top, "big.png")
Image.new("RGB", (4000, 1000), (200, 40, 40)).save(big)
rifle = guns["entries"][1]
name = lib.add_image(guns, rifle, big)
assert Image.open(lib.image_path(guns, name)).size == (1600, 400) and name.endswith(".jpg")
bad = os.path.join(top, "no.png")
open(bad, "w").write("not a picture")
try:
    lib.add_image(guns, rifle, bad)
    raise AssertionError("text taken as a picture")
except ValueError:
    pass

rifle["notes"] = "my favourite"
lib.save(guns)
packed = lib.export(guns, os.path.join(top, "out"))
assert lib.export(guns, os.path.join(top, "out")) != packed        # never overwrites
again = lib.load(lib.import_file(packed)["id"])
assert again["fields"] == ["Class", "Damage"] and again["entries"][1]["notes"] == "my favourite"
assert os.path.isfile(lib.image_path(again, again["entries"][1]["images"][0]))
lib.delete_entry(guns, rifle)
assert not os.path.exists(lib.image_path(guns, name))

# a hostile file cannot write outside its own folder
evil = os.path.join(top, "evil.srbindex")
with zipfile.ZipFile(evil, "w") as z:
    z.writestr("index.json", json.dumps({"name": "../x", "fields": ["A"], "entries": [
        {"id": "../../y", "title": "t", "images": ["../../../escape.png", "a.exe"]}]}))
    z.writestr("images/../../../escape.png", "x")
taken = lib.import_file(evil)
assert taken["entries"][0]["images"] == [] and len(taken["entries"][0]["id"]) == 32
assert not os.path.exists(os.path.join(top, "escape.png"))
for broken in (bad, os.path.join(top, "missing.json")):
    try:
        lib.import_file(broken)
        raise AssertionError(broken)
    except ValueError:
        pass

# the shipped Backrooms levels arrive once, and stay deleted
shipped = os.path.join(ROOT, "backrooms_data.json")
fresh = k.Library(os.path.join(top, "fresh"))
levels = fresh.seed(shipped)
assert len(levels["entries"]) == 85 and levels["fields"] == k.BACKROOMS_FIELDS
first = levels["entries"][0]
assert first["title"] == "Level 0: The Lobby" and first["values"]["Danger"] == "Low"
assert "Tips:\n- Mark your path" in first["text"]
fresh.delete(levels["id"])
assert fresh.seed(shipped) is None and fresh.indexes() == []

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("knowledge OK (screen skipped: needs a display)")
    sys.exit(0)

from screens.knowledge_screen import KnowledgeScreen
screen = KnowledgeScreen(name="knowledge")
levels = screen.lib.indexes()[0]
screen.open_index(levels["id"])
screen.search_input.text = "lobby"
screen._fill_list()
assert screen.status.text.endswith("of 85"), screen.status.text
screen.show_entry(screen.index["entries"][0])
screen.notes.text = "been there"
screen.go_back()                 # leaving keeps the note, without waiting for the timer
assert screen.lib.load(levels["id"])["entries"][0]["notes"] == "been there"
screen.show_charts()
screen.go_back()
screen.show_editor(None)
screen.title_input.text = "Level 999"
screen.value_inputs["Danger"].text = "High"
screen.save_entry(None)
assert screen.lib.load(levels["id"])["entries"][-1]["values"]["Danger"] == "High"
screen.add_picture(big)
assert screen.entry["images"]
screen.go_back()
screen.go_back()                 # to the list of indexes
screen.show_details()
screen.show_home()
print("knowledge OK")
