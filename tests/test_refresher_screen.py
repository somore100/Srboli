# tests/test_refresher_screen.py - xvfb-run -a python3 tests/test_refresher_screen.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.uix.screenmanager import ScreenManager, Screen
from screens.cleanup_screen import CleanupScreen

sm = ScreenManager()
sm.add_widget(Screen(name="dashboard"))
for r in ("minesweeper", "backrooms", "music", "text_editor"):
    sm.add_widget(Screen(name=r))
cs = CleanupScreen(name="cleanup"); sm.add_widget(cs)
sm.current = "cleanup"
cs.set_tab("srboli")
sc = cs.srboli_panel
assert "Srboli" in sc.info.text and "tools loaded" in sc.info.text, sc.info.text

sc.refresh(False)
assert not sm.has_screen("minesweeper") and not sm.has_screen("backrooms")
assert sm.has_screen("music") and sm.has_screen("text_editor") and sm.has_screen("cleanup")
assert "Unloaded 2" in sc.result.text and "music" in sc.result.text.lower()

sc.refresh(True)                                    # editors go too; music and this tool stay
assert not sm.has_screen("text_editor") and sm.has_screen("music") and sm.has_screen("cleanup")

sc.clear_caches()
assert "Cleared" in sc.result.text
print("refresher screen OK")
