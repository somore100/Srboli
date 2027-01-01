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
# the data alone: JSON comes back as it was, CSV opens in a spreadsheet without running anything
plain = lib.export_json(guns, os.path.join(top, "out"))
back = lib.import_file(plain)
assert back["name"] == "Guns" and back["fields"] == guns["fields"]
assert [(e["title"], e["values"], e["notes"]) for e in back["entries"]] == \
    [(e["title"], e["values"], e["notes"]) for e in guns["entries"]]
assert k.entries_from_json([{"name": "a", "HP": 5, "fire rate": 2}])[0] == ["HP", "Fire rate"]
rifle["notes"], before = "=1+1", rifle["notes"]
import csv
with open(lib.export_csv(guns, os.path.join(top, "out")), encoding="utf-8-sig", newline="") as f:
    table = list(csv.reader(f))
assert table[0] == ["Name", "Class", "Damage", "Description", "Notes", "Source"]
assert table[2][:3] == ["Rifle", "Long gun", "45"] and table[2][4] == "'=1+1"
rifle["notes"] = before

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

# -- from a web page, served by this machine ---------------------------------
import http.server
import io
import threading

from core import web_import as web


def png(size):
    out = io.BytesIO()
    Image.new("RGB", size, (30, 90, 200)).save(out, "PNG")
    return out.getvalue()


PAGE = """<html><head><title>Level 7 - Some Wiki</title></head><body>
<nav><p>NAVIGATION</p></nav><div id="side-bar"><p>SIDEBAR</p></div>
<div class="mw-parser-output">
<aside class="portable-infobox"><div class="pi-data"><h3 class="pi-data-label">Danger</h3>
<div class="pi-data-value">High<sup class="reference">[1]</sup></div></div></aside>
<table class="infobox"><tr><th>Entities:</th><td>Hounds<br>Smilers</td></tr></table>
<p>A flooded house with an <b>ocean</b> outside.<sup class="reference">[2]</sup>
It goes on for a long way, further than anyone has swum, and the water stays cold.
Bring light, and do not trust the sound of rain, because it never rains there at all.</p>
<h2>Survival<span class="mw-editsection">[edit]</span></h2><ul><li>Stay dry</li></ul>
<img src="/pic.png" width="400"><img src="/dot.png"><img src="/icon.png" width="16">
<script>alert("no")</script></div><footer><p>FOOTER</p></footer></body></html>"""
FILES = {"/wiki": ("text/html; charset=utf-8", PAGE.encode()), "/pic.png": ("image/png", png((400, 300))),
         "/dot.png": ("image/png", png((2, 2))), "/file.zip": ("application/zip", b"PK")}


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in FILES:
            self.send_error(403)
            return
        kind, body = FILES[self.path]
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

found = web.fetch(base + "/wiki")
assert found["title"] == "Level 7" and found["source"] == base + "/wiki"
assert found["facts"] == [("Danger", "High"), ("Entities", "Hounds Smilers")], found["facts"]
assert "ocean outside. It goes on" in found["text"] and "SURVIVAL\n\n- Stay dry" in found["text"], found["text"]
for unwanted in ("NAVIGATION", "SIDEBAR", "FOOTER", "alert", "[1]", "[2]", "[edit]", "Hounds"):
    assert unwanted not in found["text"], unwanted
assert found["pictures"] == [base + "/pic.png", base + "/dot.png"]
assert web.match_fields(["danger", "Range"], found["facts"]) == {"danger": "High", "Range": ""}
pics = tempfile.mkdtemp()
assert len(web.fetch_pictures(found["pictures"] + [base + "/gone.png"], pics)) == 1
for wrong in ("file:///etc/passwd", "ftp://x/y", "", base + "/file.zip", base + "/secret"):
    try:
        web.fetch(wrong)
        raise AssertionError(wrong)
    except web.WebError:
        pass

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
screen.copy_from.text = "Backrooms"
assert screen.fields_input.text == "Danger, Expectation, Entities"
screen.show_home()

import time
from kivy.clock import Clock

screen.open_index(levels["id"])
screen.show_web()
screen.url_input.text = base + "/wiki"
screen.fetch_page()
for _ in range(200):
    time.sleep(0.05)
    Clock.tick()
    if "keep" in screen.__dict__:
        break
assert screen.title_input.text == "Level 7" and screen.value_inputs["Danger"].text == "High"
temp = screen._temp
assert os.path.isdir(temp) and len(screen.keep) == 1
screen.save_web(base + "/wiki")
saved = screen.lib.load(levels["id"])["entries"][-1]
assert saved["source"] == base + "/wiki" and len(saved["images"]) == 1 and saved["values"]["Danger"] == "High"
assert not os.path.exists(temp)

# leaving while a page is still loading ignores what arrives
screen.show_web()
screen.url_input.text = base + "/wiki"
screen.fetch_page()
screen.go_back()
for _ in range(20):
    time.sleep(0.05)
    Clock.tick()
assert screen.entry is None and screen._temp is None
server.shutdown()
print("knowledge OK")
