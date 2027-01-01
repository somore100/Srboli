# needs kivy and a display (xvfb-run -a)
# "Send to...": the right tools are offered, and the files arrive.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("send to: skipped (needs a display)")
    sys.exit(0)
from kivy.clock import Clock
from kivy.uix.screenmanager import Screen, ScreenManager
from PIL import Image
from screens import send_to
from screens.file_converter_screen import FileConverterScreen
from screens.image_tools_screen import ImageToolsScreen
from screens.volume_screen import VolumeScreen

d = tempfile.mkdtemp()
pics = []
for name in ("a.png", "b.png"):
    pics.append(os.path.join(d, name))
    Image.new("RGB", (8, 8)).save(pics[-1])
song = os.path.join(d, "s.mp3")
with open(song, "wb") as f:
    f.write(b"ID3")

one = [r for r, _a, _t in send_to.targets([song])]
assert "music" in one and "volumes" in one and "image_tools" not in one, one
two = [r for r, _a, _t in send_to.targets(pics, exclude="image_tools")]
assert two == ["converter", "gif_gallery", "volumes", "device_share"], two
assert send_to.targets([os.path.join(d, "gone")]) == []

manager = ScreenManager()
for screen in (Screen(name="home"), ImageToolsScreen(name="image_tools"),
               VolumeScreen(name="volumes"), FileConverterScreen(name="converter")):
    manager.add_widget(screen)


def send(route):
    action = next(a for r, a, _t in send_to.targets(pics) if r == route)
    send_to.deliver(manager, route, action, pics)
    end = time.time() + 2
    while time.time() < end:
        Clock.tick()
        time.sleep(0.02)
    assert manager.current == route
    return manager.get_screen(route)


assert send("image_tools").paths == pics
assert send("volumes").paths == pics
assert send("converter")._files == pics
button = send_to.SendButton(manager.get_screen("home"))
assert button.disabled and button.height == 0
button.set_files(pics)
assert not button.disabled and "2 files" in button.text
pop = send_to.open_menu(manager, pics)
assert pop is not None
pop.dismiss()
print("send to OK")
sys.stdout.flush()
os._exit(0)
