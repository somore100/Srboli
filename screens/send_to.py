# screens/send_to.py - "Send to...": hand the files one tool made straight to another,
# without looking for them again. The same choices as "Open with Srboli", plus the tools
# that take a list.
import os

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from core import open_with_core
from screens.registry import not_here

PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


def _removed():
    try:
        from screens.settings_screen import load_settings
        return set(load_settings().get("removed", []))
    except Exception:
        return set()


def targets(paths, exclude=""):
    """[(route, action, button text)] for these files, best first."""
    paths = [p for p in paths if os.path.isfile(p)]
    if not paths:
        return []
    per_file = [open_with_core.choices(
        {"kind": "file", "path": p, "name": os.path.basename(p)}, os.path.getsize(p))
        for p in paths]
    if len(paths) == 1:
        out = per_file[0]
    else:                                   # only what takes a whole list
        out = [c for c in per_file[0] if c[0] == "converter" and all(c in f for f in per_file)]
    if all(p.lower().endswith(PICTURES) for p in paths):
        out = [("image_tools", "add_list", "Shrink, resize or upscale")] + out
    out = out + [("volumes", "add_files", "Split into volumes")]
    gone = _removed()
    return [c for c in out if c[0] != exclude and c[0] not in gone and not not_here(c[0])]


def _hand_over(screen, action, paths):
    if action == "add":
        for p in paths:
            screen.add_path(p)
    elif action == "add_list":
        screen.add_paths(paths)
    elif action == "add_files":
        screen.add(paths)
    else:                                   # open_path, play, use, inspect
        getattr(screen, action)(paths[0])


def deliver(manager, route, action, paths):
    """Open the tool (building it first if needed), then give it the files."""
    app = App.get_running_app()
    if app is not None and hasattr(app, "_open_route"):
        app._open_route(route)
    else:
        manager.current = route
    tries = [0]

    def give(dt):
        tries[0] += 1
        if manager.has_screen(route) and manager.current == route:
            try:
                _hand_over(manager.get_screen(route), action, paths)
            except Exception as e:
                print(f"send to {route} failed: {e}")
        elif tries[0] < 50:                 # still "Loading..."
            Clock.schedule_once(give, 0.2)

    Clock.schedule_once(give, 0.2)


def open_menu(manager, paths, exclude=""):
    options = targets(paths, exclude)
    if manager is None or not options:
        return None
    lay = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
    name = os.path.basename(paths[0]) + (f"  (+{len(paths) - 1} more)" if len(paths) > 1 else "")
    lay.add_widget(Label(text=name, font_size=sp(13), shorten=True, shorten_from="right",
                         size_hint_y=None, height=dp(30)))
    pop = Popup(title="Send to...", content=lay, size_hint=(0.9, None),
                height=dp(150 + 54 * len(options)))
    for route, action, text in options:
        b = Button(text=text, font_size=sp(14))
        b.bind(on_release=lambda w, r=route, a=action:
               (pop.dismiss(), deliver(manager, r, a, paths)))
        lay.add_widget(b)
    cancel = Button(text="Cancel", font_size=sp(14), size_hint_y=None, height=dp(44))
    cancel.bind(on_release=lambda w: pop.dismiss())
    lay.add_widget(cancel)
    pop.open()
    return pop


class SendButton(Button):
    """Hidden until there is something to send."""

    def __init__(self, screen, exclude="", **kw):
        kw.setdefault("font_size", sp(13))
        super().__init__(text="Send to...", size_hint_y=None, height=0, opacity=0,
                         disabled=True, **kw)
        self._screen, self._exclude, self.paths = screen, exclude, []
        self.bind(on_release=lambda *a: open_menu(self._screen.manager, self.paths, self._exclude))

    def set_files(self, paths):
        self.paths = [p for p in paths if p and os.path.isfile(p)]
        show = bool(self.paths)
        self.height = dp(42) if show else 0
        self.opacity = 1 if show else 0
        self.disabled = not show
        many = len(self.paths) > 1
        self.text = f"Send {len(self.paths)} files to..." if many else "Send to..."
