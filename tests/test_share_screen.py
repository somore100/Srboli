# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""The Device Share screen: one screen sends to another, through the popups."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SRBOLI_CONFIG_FILE", os.path.join(tempfile.mkdtemp(), "c.json"))

from kivy.clock import Clock                                     # noqa: E402

from core import share_core as core                              # noqa: E402
from screens import send_to                                      # noqa: E402
from screens.device_share_screen import DeviceShareScreen        # noqa: E402


def until(what, seconds=20):
    end = time.monotonic() + seconds
    while not what():
        Clock.tick()
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


if core.available():
    print("share screen: no cryptography here, not tried")
    sys.exit(0)

src = tempfile.mkdtemp()
one = os.path.join(src, "[b]note.txt")          # a name that looks like markup
with open(one, "w") as f:
    f.write("hello")

assert ("device_share", "add_files", "Send to another device") in send_to.targets([one])
assert any(c[0] == "device_share" for c in send_to.text_targets("hi"))

there = DeviceShareScreen(name="device_share")
there.folder = tempfile.mkdtemp()
there.show("receive")
there.start_receiving()
assert there.receiver is not None

here = DeviceShareScreen(name="device_share")
here.add([one, one, os.path.join(src, "missing")])
assert here.paths == [one] and "1 file(s), 5 B" in here.chosen.text
here.input.text = "some text"
here.address.text = f"127.0.0.1:{there.receiver.port}"
here.send_typed()
until(lambda: here.popup is not None and there.status.text)
here.popup.reply(True)
until(lambda: there.popup is not None)
there.popup.reply(True)
until(lambda: here.status.text == "Sent." and there.received)
assert os.listdir(there.folder) == ["[b]note.txt"] and here.sender is None
assert there.send_out() == {"files": there.received, "text": "some text"}

there.on_leave()                                # leaving stops listening
assert there.receiver is None
here.send_typed()
until(lambda: here.sender is None)
assert "Sent" not in here.status.text
print("share screen OK")
