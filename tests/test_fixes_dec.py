# tests/test_fixes_dec.py - certificates, search and the Android voice call.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import certs, dashboard_core as dash, speech_core

with tempfile.NamedTemporaryFile(delete=False) as f:
    bundle = f.name
missing = types.SimpleNamespace(cafile="/nowhere/cert.pem")
env = {}
assert certs.install(env, missing, ("/nowhere", bundle)) == bundle
assert env["SSL_CERT_FILE"] == bundle
assert certs.install({}, types.SimpleNamespace(cafile=bundle)) is None
os.unlink(bundle)

menu = [("disk_space", "Disk Space"), ("speech", "Speech"), ("chess", "Chess")]
assert [r for r, _ in dash.search(menu, "s")] == ["speech", "disk_space"]
assert [r for r, _ in dash.search(menu, "es")] == ["chess"]


class Tts:
    """Only the signature pyjnius can match from Python strings."""
    said = []

    def speak(self, text, queue, params):
        self.said.append(text)
        return 0

    def setSpeechRate(self, rate):
        pass

    def isSpeaking(self):
        return False


engine = speech_core.AndroidEngine.__new__(speech_core.AndroidEngine)
engine._tts, engine._status = Tts(), [0]
engine._ready = types.SimpleNamespace(wait=lambda t: True)
speech_core.time = types.SimpleNamespace(monotonic=iter(range(0, 999, 10)).__next__,
                                         sleep=lambda s: None)
engine.say("hello", 1.0, lambda: False)
assert Tts.said == ["hello"]

if os.environ.get("DISPLAY"):
    from unittest.mock import MagicMock
    from kivy.clock import Clock
    from kivy.core.window import Window
    from screens.dashboard_screen import Dashboard

    def settle():
        for _ in range(12):
            Clock.tick()
            import time
            time.sleep(0.02)

    d = Dashboard(name="d", open_route=MagicMock())
    d.manager = MagicMock()
    Window.add_widget(d)
    settle()
    d._sv.scroll_y = 0                  # scrolled to the bottom, then search
    d._search.text = "chess"
    settle()
    grid, sv = d._grid, d._sv
    assert grid.height < sv.height
    top = grid.to_window(grid.x, grid.top)[1]
    assert abs(top - sv.to_window(sv.x, sv.top)[1]) < 2, "results are not at the top"
    first = d._tile_cache.copy()
    d._search.text = ""
    settle()
    d._search.text = "chess"
    settle()
    assert all(d._tile_cache[k] is v for k, v in first.items()), "tiles rebuilt"

print("fixes: OK")
