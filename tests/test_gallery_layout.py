# tests/test_gallery_layout.py - xvfb-run -a python3 tests/test_gallery_layout.py  (kivy screens.)
# Gallery Sorter's controls must all stay visible on a narrow phone screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.button import Button
from screens.gallery_sorter_screen import GallerySorterScreen

sc = GallerySorterScreen(name="gallery")
Window.add_widget(sc); sc.size = Window.size; Window.canvas.ask_update()
for _ in range(5): Clock.tick()

def buttons(w):
    for c in w.walk(restrict=True):
        if isinstance(c, Button) and c.text:
            yield c

seen = {b.text: b for b in buttons(sc)}
for need in ("+ Source", "Save cfg", "Load cfg", "Undo", "Commit (0)", "Rescan",
             "Rename", "Pick", "Create", "Albums", "< Prev", "Pass >", "Delete", "Back"):
    assert need in seen, f"missing button {need}"
    b = seen[need]
    assert b.width >= dp(36) and b.height >= dp(24), (need, b.size)
    assert b.x >= -1 and b.right <= Window.width + 1, (need, b.x, b.right)
assert sc._src_lbl.width >= dp(40), sc._src_lbl.width      # the source name is not squeezed out
assert sc._dest_in.width >= dp(80), sc._dest_in.width

# the simple view: same picture, everything on a narrow screen, one tap moves
import tempfile, time
from screens import gallery_sorter_screen as gss
home = tempfile.mkdtemp()
camera = os.path.join(home, "DCIM", "Camera")
trips, cats = os.path.join(home, "Pictures", "Trips"), os.path.join(home, "Pictures", "Cats")
for folder in (camera, trips, cats):
    os.makedirs(folder)
for name in ("a.jpg", "b.jpg", "c.jpg"):
    open(os.path.join(camera, name), "wb").write(b"x")
gss._home = lambda: home


sc._clear_loaded(destinations=True)


def pump(done, secs=6):
    end = time.time() + secs
    while not done() and time.time() < end:
        Clock.tick()
        time.sleep(0.01)
    assert done()


from kivy.uix.screenmanager import ScreenManager
Window.remove_widget(sc)
sm = ScreenManager()
sm.add_widget(sc)
Window.add_widget(sm)
sm.size = Window.size
sc._add_camera()                                  # a new user lands on the camera
pump(lambda: len(sc._files) == 3)
assert sc._sources == [camera]
sc.set_simple(True)
for _ in range(10):
    Clock.tick()
view = sc._simple_view
assert sc._pf.parent is view.picture and sc._status.parent is view.status
assert view.count.text.startswith("1 / 3"), view.count.text
seen = {b.text: b for b in buttons(sc)}
for need in ("< Back", "Full view", "Undo", "Next >", "Delete", "All", "Add", "New",
             "Trips", "Cats"):
    b = seen[need]
    x, y = b.to_window(b.x, b.y)
    assert b.width >= dp(40) and x >= -1 and x + b.width <= Window.width + 1 and y >= 0, (need, x, y)
assert sc._pf.height > dp(200), sc._pf.height
seen["Trips"].dispatch("on_release")
pump(lambda: len(sc._files) == 2 and not sc._busy)
assert os.path.exists(os.path.join(trips, "a.jpg")) and sc._recent == [trips]
assert [label for label, _p in sc._albums()][0] == "Trips"
assert sc.new_album("../no") and sc.new_album("Food") == ""
assert os.path.isdir(os.path.join(home, "Pictures", "Food"))
pop = view.show_all()
pop.dismiss()
sc.set_simple(False)
# the full view lists the device's albums too: a tap moves, without adding them first
def album_rows():
    return {w.text: w for w in sc._dest_grid.children if type(w).__name__ == "Button"
            and w.size_hint_x == 1}
assert "Cats" in album_rows() and "Trips" in album_rows(), list(album_rows())
here = sc._files[sc._index]
time.sleep(0.5)                                  # past the double-tap guard
album_rows()["Cats"].dispatch("on_release")
pump(lambda: not sc._busy and not os.path.exists(here))
assert os.path.exists(os.path.join(cats, os.path.basename(here)))
# two albums of one name are told apart
for base in ("DCIM", "Pictures"):
    os.makedirs(os.path.join(home, base, "Shots"), exist_ok=True)
sc._found_albums = None
labels = [label for label, _p in sc._albums()]
assert "DCIM/Shots" in labels and "Pictures/Shots" in labels and "Shots" not in labels, labels
assert sc._pf.parent is sc._pf_slot and sc._status.parent is sc._status_slot
assert GallerySorterScreen(name="g2")._simple is False
sc.set_simple(True)
assert GallerySorterScreen(name="g3")._simple is True       # the choice is remembered
print("gallery layout OK")
