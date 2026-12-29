# The speed test recommends a start-up setting, and the Tests page can apply it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core.checks import runner
from screens.settings_screen import STARTUP, load_settings

assert runner.recommend_startup(5300) == "open" and runner.recommend_startup(600) == "quiet"
slow = runner.speed_report([(1192, "precision_canvas"), (900, "minesweeper")] * 3)
assert "Best start-up setting for this device: " + STARTUP["open"] in slow, slow
fast = runner.speed_report([(30, "chess")] * 20)
assert "Best start-up setting for this device: " + STARTUP["quiet"] in fast

# a phone builds in the background: set once over an old choice, then left alone
from screens.settings_screen import save_settings
save_settings(dict(load_settings(), lazy_load=False, preload_bg=False))
assert load_settings()["lazy_load"] is False              # a computer keeps its choice
os.environ["ANDROID_ARGUMENT"] = "x"
import screens.settings_screen as ss
ss._cache.update(path=None, data=None)
phone = load_settings()
assert phone["lazy_load"] is True and phone["preload_bg"] is False
save_settings(dict(phone, lazy_load=False, preload_bg=False))
ss._cache.update(path=None, data=None)
assert load_settings()["lazy_load"] is False              # the later choice sticks
del os.environ["ANDROID_ARGUMENT"]
save_settings(dict(load_settings(), lazy_load=True, preload_bg=False, phone_start2=False))
ss._cache.update(path=None, data=None)

if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    from screens.settings_screen import SettingsScreen
    from screens.tests_screen import TestsScreen
    tests = TestsScreen(name="tests")
    assert tests.apply_btn.disabled
    tests.offer_startup(slow)
    assert not tests.apply_btn.disabled and tests.best == "open"
    tests.apply_startup()
    cfg = load_settings()
    assert cfg["lazy_load"] is True and cfg["preload_bg"] is False
    tests.offer_startup(fast); tests.apply_startup()
    assert load_settings()["preload_bg"] is True
    settings = SettingsScreen(name="settings")
    assert settings._startup_warn.text == ""
    settings._set_startup(None, STARTUP["all"])
    assert "Warning" in settings._startup_warn.text
    settings._set_startup(None, STARTUP["open"])
    assert settings._startup_warn.text == ""
print("startup advice OK")
sys.stdout.flush()
os._exit(0)
