# The Vault screen, clicked through: create, add, lock, wrong password, recovery.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import vault_crypto as vc                      # noqa: E402
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) or vc.available():
    print("vault screen: skipped (needs a display and cryptography)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from kivy.uix.popup import Popup                         # noqa: E402
from PIL import Image as PILImage                        # noqa: E402
from screens.vault_screen import VaultScreen, Tile       # noqa: E402


def tick(sc=None, sec=0.3):
    end = time.time() + sec
    while time.time() < end or (sc is not None and sc.busy):
        Clock.tick()
        time.sleep(0.01)
    Clock.tick()


def popups():
    return [w for w in Window.children if isinstance(w, Popup)]


def press(root, text):
    next(w for w in root.walk() if getattr(w, "text", "") == text
         and hasattr(w, "on_release")).dispatch("on_release")


tmp = tempfile.mkdtemp()
sc = VaultScreen(name="vault")
sc.folder = os.path.join(tmp, "Srboli Vault")
sc.draw()
Window.add_widget(sc)
sc.create("password1", "password2")
assert "differ" in sc.status.text and sc.vault is None
sc.create("password1", "password1")
tick(sc)
assert sc.vault is not None
key = next(w.text for w in popups()[0].walk() if getattr(w, "readonly", False))  # two lines
press(popups()[0], "I have kept it")
tick()

pic, doc = os.path.join(tmp, "p.png"), os.path.join(tmp, "d.txt")
PILImage.new("RGB", (600, 400), (20, 160, 90)).save(pic)
open(doc, "w").write("hello")
sc.add_paths([pic, doc])
tick(sc)
assert len([w for w in sc.walk() if isinstance(w, Tile)]) == 2
press(popups()[0], "Delete originals")
tick()
assert not os.path.exists(pic) and not os.path.exists(doc)
photo = next(e for e in sc.vault.entries() if e["picture"])
sc.open_entry(photo["id"])
tick(sc)
assert popups(), "the picture opens"
sc.lock()                                                 # also closes what was showing
tick()
assert sc.vault is None and not popups() and not [w for w in sc.walk() if isinstance(w, Tile)]

sc.unlock("not the password")
tick(sc)
assert sc.vault is None and "not right" in sc.status.text
sc.unlock("password1")
tick(sc)
assert len(sc.vault.entries()) == 2
sc.on_leave()
assert sc.vault is None
pop = sc.ask_recovery()
boxes = [w for w in pop.walk() if hasattr(w, "hint_text")]
texts = {w.hint_text: w for w in boxes}
texts["Recovery key"].text = key
texts["New password"].text = texts["New password again"].text = "password3"
press(pop, "Unlock and change")
tick(sc)
assert sc.vault is not None
sc.lock()
sc.unlock("password3")
tick(sc)
assert sc.vault is not None

# the fingerprint is offered once after a password unlock, on a phone that has a reader
from screens import vault_screen as vsc                  # noqa: E402
real = vsc.bio.supported, vsc.bio.enabled
vsc.bio.supported, vsc.bio.enabled = lambda: True, lambda ident: False
try:
    sc.lock()
    sc.unlock("password3")
    tick(sc)
    assert sc.vault is not None
    ident = sc.vault.head["id"]
    assert ident in vsc.read_json(vsc._cfg_path(), {})["asked_finger"]
    assert sc.offer_fingerprint() is None                  # not asked again
    vsc.remember_folder(tmp)
    assert ident in vsc.read_json(vsc._cfg_path(), {})["asked_finger"]
    sc.lock()
    field = sc.fields[0]
    assert field.password
    sc.reveal()
    assert not field.password
finally:
    vsc.bio.supported, vsc.bio.enabled = real

from screens.file_lock_screen import FileLockScreen    # noqa: E402

lock = FileLockScreen(name="file_lock")
send = os.path.join(tmp, "send.txt")
open(send, "w").write("for a friend")
for locking, button in ((True, "Lock it"), (False, "Open it")):
    pop = lock.ask_password(send if locking else send + ".srbx", locking)
    for w in [w for w in pop.walk() if hasattr(w, "hint_text")]:
        w.text = "friendpass"
    press(pop, button)
    tick(lock)
    assert lock.status.text.startswith("Saved as "), lock.status.text
assert os.path.exists(send + ".srbx")

# a vault kept inside Srboli's data follows that data when it is moved
from screens import vault_screen as vs_                  # noqa: E402
data = app_data.get_data_dir()
vs_.remember_folder(os.path.join(data, "Srboli Vault"))
moved = app_data.set_data_dir(tempfile.mkdtemp())
assert moved != data and vs_.saved_folder() == os.path.join(moved, "Srboli Vault")
vs_.remember_folder(tmp)
assert vs_.saved_folder() == tmp
assert not vs_.goes_with_the_app(tmp)
os.environ["ANDROID_PRIVATE"] = tmp
assert vs_.goes_with_the_app(os.path.join(tmp, "data", "Srboli Vault"))
del os.environ["ANDROID_PRIVATE"]
# videos: a frame as the picture, and watching one leaves no decrypted copy behind
import shutil                                              # noqa: E402
import subprocess                                          # noqa: E402
from core import vault_core as V                           # noqa: E402


def copies():
    base = tempfile.gettempdir()
    return [n for n in os.listdir(base) if n.startswith(V.PLAY)]


if shutil.which("ffmpeg"):
    clip = os.path.join(tempfile.mkdtemp(), "clip.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=320x180:rate=15:duration=3", "-pix_fmt", "yuv420p", clip],
                   check=True)
    sc.draw()
    sc.unlock("password3")
    tick(sc)
    V.clear_played()
    movie = sc.vault.add(clip)
    assert sc.vault.thumb(movie["id"])                     # a picture of the video
    sc.draw()
    tick(sc)
    sc.open_entry(movie["id"])
    tick(sc)
    press(popups()[0], "Play")
    tick(sc)
    for _ in range(100):
        Clock.tick()
    assert popups() and len(copies()) == 1, (popups(), copies(), sc.status.text)
    popups()[0].dismiss(animation=False)
    for _ in range(5):
        Clock.tick()
    assert not copies(), copies()
    sc.play(movie["id"])
    tick(sc)
    sc.lock()                                              # locking while watching
    for _ in range(5):
        Clock.tick()
    assert not popups() and not copies()
print("vault screen: OK")
