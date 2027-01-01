# tests/test_gif_gallery.py - the GIF library, flood and cleanup, and the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("KIVY_NO_ARGS", "1")
top = tempfile.mkdtemp()
os.environ.setdefault("SRBOLI_CONFIG_FILE", os.path.join(top, "c.json"))
from PIL import Image
from core import gif_gallery_core as g

def gif(name, colour):
    p = os.path.join(top, name)
    Image.new("RGB", (16, 16), colour).save(p)
    return p

a, b = gif("wave.gif", (255, 0, 0)), gif("cat.gif", (0, 0, 255))
twin = gif("twin.gif", (255, 0, 0))
txt = os.path.join(top, "note.txt"); open(txt, "w").write("x")
lib = g.Library(os.path.join(top, "lib"))
assert lib.add([a, b, twin, txt, os.path.join(top, "gone.gif")]) == (2, 1, 2)
assert [e["name"] for e in lib.items()] == ["wave", "cat"]
assert [e["name"] for e in lib.items(sort="name")] == ["cat", "wave"]
wave, cat = lib.items()
lib.favorite(cat); lib.move(cat, -1); lib.move(cat, -1); lib.used(wave)
assert lib.items(favorites=True) == [cat] and lib.items("WAV") == [wave]
assert lib.items() == [cat, wave] and lib.items(sort="most used")[0] is wave
assert [e["name"] for e in g.Library(lib.folder).items()] == ["cat", "wave"]    # remembered

# flood: never over a file of the user's, never twice, first one is newest
album = os.path.join(top, "Pictures", g.FLOOD_NAME)
os.makedirs(album)
mine = os.path.join(album, "cat.gif"); open(mine, "w").write("mine")
made = lib.flood(lib.items(), album)
assert [os.path.basename(p) for p in made] == ["cat (2).gif", "wave.gif"]
assert os.path.getmtime(made[0]) > os.path.getmtime(made[1])
assert lib.flood(lib.items(), album) == [] and len(g.Library(lib.folder).in_gallery()) == 2
assert lib.copy_in_gallery(cat, album) == made[0]

# cleanup: only what flood made and nobody has changed
open(made[1], "ab").write(b"edited")
removed, kept = lib.cleanup()
assert removed == [made[0]] and kept == [made[1]]
assert open(mine).read() == "mine" and os.path.exists(made[1]) and not lib.flooded
os.remove(mine); os.remove(made[1])
lib.flood(lib.items(), album); lib.cleanup()
assert not os.path.exists(album)                                   # the empty album goes too

saved = lib.copy_out(wave, os.path.join(top, "Downloads"))
assert saved.endswith("wave.gif") and os.path.isfile(saved)
lib.delete(wave)
assert lib.items() == [cat] and not os.path.exists(lib.path(wave))

# big pictures are shown small, little ones as they are
big = os.path.join(top, "photo.jpg"); Image.new("RGB", (3000, 2000), (1, 2, 3)).save(big)
lib.add([big])
photo = lib.items("photo")[0]
small = lib.preview(photo, 320)
assert Image.open(small).size == (320, 213) and lib.preview(cat, 320) == lib.path(cat)
lib.delete(photo)
assert not os.path.exists(small)

# the screen
os.environ["HOME"] = top
from kivy.core.window import Window
from kivy.clock import Clock
import app_data
app_data.subdir = lambda name: os.path.join(top, "data", name)
from screens import gif_gallery_screen as s
scr = s.GifGalleryScreen()
Window.add_widget(scr)
assert scr.flood_btn.disabled and scr.clean_btn.disabled and "Nothing" in scr.status.text
scr.add_paths([a, b])
assert len(scr.grid.children) == 2 and not scr.flood_btn.disabled

def wait():
    for _ in range(500):
        Clock.tick()
        if not scr._busy:
            return
    raise AssertionError("still busy")

scr.search.text = "cat"
assert scr.flood_btn.text == "Flood these 1"
scr.flood(); wait()
assert scr.clean_btn.text == "Clean up (1)" and os.path.isfile(os.path.join(s.flood_folder(), "cat.gif"))
scr.search.text = ""
assert scr.flood_btn.text == "Flood my gallery"
scr.flood(); wait()
assert scr.clean_btn.text == "Clean up (2)"
scr.cleanup(); wait()
assert scr.clean_btn.disabled and not os.path.exists(s.flood_folder())
scr.open_item(scr.lib.items()[0]).dismiss(animation=False)
print("gif gallery OK")
