# The AI upscaler with a stand-in program: install is checksum-guarded, run makes files.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib, http.server, io, os, sys, tempfile, threading, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from PIL import Image
from core import upscale_core as up

if os.name == "nt":
    print("upscale: skipped (the stand-in is a script)")
    sys.exit(0)

FAKE = f"""#!{sys.executable}
import sys
from PIL import Image
a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
sys.stderr.write("50.00%\\n")
im = Image.open(a["-i"])
im.resize((im.width * 4, im.height * 4)).save(a["-o"])
"""
web = tempfile.mkdtemp()
archive = os.path.join(web, "x.zip")
with zipfile.ZipFile(archive, "w") as z:
    z.writestr("pack/realesrgan-ncnn-vulkan", FAKE)
    z.writestr("pack/models/realesrgan-x4plus.bin", b"m")
    z.writestr("../../escape.dll", b"bad")
    z.writestr("pack/input.jpg", b"not wanted")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=web))
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_address[1]}/"
with open(archive, "rb") as f:
    digest = hashlib.sha256(f.read()).hexdigest()

for bad in (("x.zip", "0" * 64, 1), ("x.zip", "", 1)):
    try:
        up.install(base=base, entry=bad)
    except up.UpscaleError:
        pass
    else:
        raise AssertionError("installed without a matching checksum")
assert up.program() == ""
up.install(base=base, entry=("x.zip", digest, 1))
server.shutdown()
assert up.program() and sorted(os.listdir(up.folder())) == ["models", "realesrgan-ncnn-vulkan"]

work = tempfile.mkdtemp()
pic = os.path.join(work, "cat.jpg")
Image.new("RGB", (30, 20), "red").save(pic)
seen = []
out, size = up.upscale(pic, os.path.join(work, "out"), factor=4, on_percent=seen.append)
assert size == (120, 80) and out.endswith("cat-4x.jpg") and seen == [50.0], (out, size, seen)
out, size = up.upscale(pic, os.path.join(work, "out"), factor=2)
assert size == (60, 40), size
assert Image.open(pic).size == (30, 20)
stop = threading.Event(); stop.set()
try:
    up.upscale(pic, work, cancel=stop)
except up.Cancelled:
    pass
else:
    raise AssertionError("cancel ignored")
assert up.build("Linux", "aarch64") is None

# the Image Tools tab: there when the upscaler is, and it upscales the list
if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    import time
    os.environ["KIVY_NO_ARGS"] = "1"
    from kivy.clock import Clock
    from screens.image_tools_screen import ImageToolsScreen
    screen = ImageToolsScreen(name="image_tools")
    assert "ai" in screen.tab_btns
    screen.set_mode("ai")
    assert screen.get_btn.parent is None and screen.run_btn.text == "Upscale"
    screen.add_paths([pic])
    screen.run()
    end = time.time() + 20
    while screen._running and time.time() < end:
        Clock.tick()
        time.sleep(0.02)
    assert "1 of 1 upscaled" in screen.status.text, screen.status.text
    up.remove()
    up.build = lambda: ("x.zip", "0" * 64, 47)
    screen.set_mode("ai")
    assert screen.get_btn.parent is not None and "47 MB" in screen.get_btn.text
print("upscale OK")
