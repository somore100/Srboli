# tests/test_presets_alarm_page.py - presets, clock-time alarm, saving a page.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import page_save, presets
from screens.registry import default_route_order

routes = default_route_order()
for key, _name, tools in presets.PRESETS:
    assert tools is None or set(tools) <= set(routes), set(tools) - set(routes)
    assert len(presets.hidden_for(key, routes)) < len(routes)
assert presets.hidden_for("all", routes) == []
assert "sync" in presets.hidden_for("casual", routes)


class Reply(io.BytesIO):
    def __init__(self, body, kind="text/html; charset=utf-8"):
        super().__init__(body)
        self.headers = {"Content-Type": kind}


with tempfile.TemporaryDirectory() as tmp:
    body = b"<html><title>A / B &amp; C</title></html>"
    path = page_save.save_page("https://x.org/a", tmp, lambda r, timeout: Reply(body))
    assert os.path.basename(path) == "A B & C.html" and open(path, "rb").read() == body
    again = page_save.save_page("https://x.org/a", tmp, lambda r, timeout: Reply(body))
    assert again != path
    assert page_save.file_name("https://x.org/docs/start", b"") == "x.org docs start.html"
    for url, reply in (("file:///etc/passwd", None),
                       ("https://x.org/v.mp4", Reply(b"x", "video/mp4"))):
        try:
            page_save.save_page(url, tmp, lambda r, timeout: reply)
            raise AssertionError(url)
        except page_save.PageError:
            pass

if os.environ.get("DISPLAY"):
    from screens.basic_tools_screen import BasicToolsScreen as B
    from screens.settings_screen import SettingsScreen, load_settings

    now = datetime.datetime(2026, 1, 1, 8, 0, 0)
    assert B.seconds_until(8, 30, now) == 1800
    assert B.seconds_until(7, 0, now) == 23 * 3600
    tools = B(name="basic_tools")
    tools._al_h.text, tools._al_m.text = "25", "0"
    tools._start_alarm_at()
    assert "Enter an hour" in tools._al_status.text and tools._alarm_ev is None
    tools._al_h.text = "7"
    tools._start_alarm_at()
    assert tools._alarm_ev and "07:00" in tools._al_status.text
    tools._alarm_end = 0                    # the time has passed
    tools._alarm_tick(1)
    assert tools._alarm_ev is None and not tools._al_at_btn.disabled

    scr = SettingsScreen(name="settings")
    scr._cfg = load_settings()
    scr.apply_preset("casual", "Casual")
    assert "sync" in load_settings()["hidden"] and "music" not in load_settings()["hidden"]
    scr.apply_preset("all", "Everything")
    assert load_settings()["hidden"] == []
    scr.set_category_visible(["chess", "minesweeper"], False, "Games")
    assert set(load_settings()["hidden"]) == {"chess", "minesweeper"}
    scr.set_category_visible(["chess", "minesweeper"], True, "Games")
    assert load_settings()["hidden"] == []

print("presets, alarm, page: OK")
