# tests/test_refresher_screen.py - xvfb-run -a python3 tests/test_refresher_screen.py  (kivy screens.)
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.uix.screenmanager import ScreenManager, Screen
from screens.refresher_screen import RefresherScreen

sm = ScreenManager()
sm.add_widget(Screen(name="dashboard"))
for r in ("minesweeper", "spin", "music", "text_editor"):
    sm.add_widget(Screen(name=r))
sc = RefresherScreen(name="refresher"); sm.add_widget(sc)
sm.current = "refresher"
sc.on_pre_enter()
assert "Srboli" in sc.info.text and "tools loaded" in sc.info.text, sc.info.text

sc.refresh(False)
assert not sm.has_screen("minesweeper") and not sm.has_screen("spin")
assert sm.has_screen("music") and sm.has_screen("text_editor") and sm.has_screen("refresher")
assert "Unloaded 2" in sc.result.text and "music" in sc.result.text.lower()

sc.refresh(True)                                    # editors go too; music and this tool stay
assert not sm.has_screen("text_editor") and sm.has_screen("music") and sm.has_screen("refresher")

sc.clear_caches()
assert "Cleared" in sc.result.text
print("refresher screen OK")
