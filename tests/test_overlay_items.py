# tests/test_overlay_items.py - the floating button's ring list and its screen (kivy screens.)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import overlay_android as o

D = [("srboli", "", "Open Srboli"), ("calc", "", "Calculator")]
assert o.parse_items("srboli\ncalc") == D
assert o.parse_items(o.encode_items(D)) == D
assert o.parse_items("") == [] and o.parse_items("nonsense\napp||x\napp|a") == []
a = ("app", "com.x.y", "My App")
assert o.parse_items(o.encode_items(D + [a])) == D + [a]
assert o.parse_items("calc\ncalc\nsrboli") == [D[1], D[0]]                 # no repeats
many = [("app", f"p{i}", f"A{i}") for i in range(20)]
assert len(o.parse_items(o.encode_items(many))) == o.MAX_ITEMS
assert o.parse_items("app|p|a|b")[0][2] == "a|b"                           # the label may hold a bar
assert o.items() == D                                                      # off the phone: the defaults

from kivy.core.window import Window
from kivy.clock import Clock
from screens.floating_button_screen import FloatingButtonScreen
state = {"items": list(D)}
apps = [("com.a", "Alpha"), ("com.b", "Beta")]
o.supported = lambda: True
o.items = lambda: list(state["items"])
o.set_items = lambda new: state.update(items=list(new))
o.installed_apps = lambda: apps
o.is_shown = lambda: False
o.is_on = lambda: True
scr = FloatingButtonScreen()
Window.add_widget(scr)
for _ in range(4): Clock.tick()
assert not scr.add_app.disabled
scr.remove(D[1])
assert state["items"] == [D[0]]
scr.refresh()
texts = [getattr(c, "text", "") for c in scr.rows.walk(restrict=True)]
assert "+ Calculator" in texts, texts
scr.pick_app()
state["items"] = state["items"] + [("app", "com.a", "Alpha")]
scr.refresh()
assert any("App: Alpha" in getattr(c, "text", "") for c in scr.rows.walk(restrict=True))
state["items"] = [("app", f"p{i}", f"A{i}") for i in range(o.MAX_ITEMS)]
scr.refresh()
assert scr.add_app.disabled                                                # the ring is full
print("overlay items OK")
