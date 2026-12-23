# The Vault screen, clicked through: create, add, lock, wrong password, recovery.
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

sc.switch("file")
send = os.path.join(tmp, "send.txt")
open(send, "w").write("for a friend")
pop = sc.ask_file_password(send, True)
for w in [w for w in pop.walk() if hasattr(w, "hint_text")]:
    w.text = "friendpass"
press(pop, "Lock it")
tick(sc)
assert os.path.exists(send + ".srbx"), sc.status.text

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
print("vault screen: OK")
