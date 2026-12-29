# core/checks/layout.py - open every screen at several window sizes and list what
# looks wrong: widgets off the window, text wider than its button, siblings drawn on
# top of each other, huge buttons. Warnings, not proof: a person decides. Needs Kivy
# and a display (xvfb-run is fine). Used by tests/test_layout_sizes.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib

SIZES = [(360, 640), (412, 915), (800, 600), (1280, 720), (1920, 1080)]
TOLERANCE = 4
TINY = 10.5             # sp: a button label shrunk below this is hard to read
SAMPLE = "\n".join(f"https://example.org/a/rather/long/line/number/{i:02d}" for i in range(30))
SCROLLERS = ("ScrollView",)             # what is inside one can be reached by scrolling


def _is(widget, *names):
    return any(c.__name__ in names for c in type(widget).__mro__)


def _rect(w):
    x, y = w.to_window(*w.pos)
    return x, y, x + w.width, y + w.height


def _shown(w):
    return w.opacity > 0 and w.width > 1 and w.height > 1 and not getattr(w, "disabled_hidden", False)


def inspect(root, size):
    """[(kind, what)] for the widgets under `root` in a window of `size`."""
    from kivy.metrics import dp, sp
    issues, (win_w, win_h) = [], size

    def walk(w, scrolled):
        if not _shown(w):
            return
        scrolled = scrolled or _is(w, *SCROLLERS)
        leaf = not w.children
        text = getattr(w, "text", "")
        label = (text if isinstance(text, str) and text else type(w).__name__)[:30].replace("\n", " ")
        if leaf and not scrolled and (_is(w, "Button", "Label", "TextInput", "CheckBox", "Slider")):
            left, bottom, right, top = _rect(w)
            if (right > win_w + TOLERANCE or left < -TOLERANCE
                    or top > win_h + TOLERANCE or bottom < -TOLERANCE):
                issues.append(("off-window", f"{type(w).__name__} '{label}' reaches outside the window"))
        if _is(w, "Button") and not w.children and isinstance(getattr(w, "text", ""), str) and w.text and w.texture_size:
            if w.texture_size[0] > w.width - 2 and not getattr(w, "shorten", False) \
                    and not getattr(w, "text_size", (None, None))[0]:
                issues.append(("text-wider", f"Button '{label}' text is wider than the button"))
            if w.font_size < sp(TINY) and getattr(w, "_base_font", 0) > w.font_size:
                issues.append(("tiny-text", f"Button '{label}' text is shrunk to {w.font_size / sp(1):.0f}sp"))
            if w.width > dp(260) and w.height > dp(100) and not _is(w, "Spinner", "ToggleButton"):
                issues.append(("huge-button", f"Button '{label}' is {int(w.width)}x{int(w.height)}"))
        if _is(w, "BoxLayout", "GridLayout") and not scrolled:
            kids = [k for k in w.children if _shown(k) and (_is(k, "Button", "Label", "TextInput"))
                    and not k.children]
            for i, a in enumerate(kids):
                for b in kids[i + 1:]:
                    ax0, ay0, ax1, ay1 = _rect(a)
                    bx0, by0, bx1, by1 = _rect(b)
                    ow, oh = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
                    if ow > 2 and oh > 2 and ow * oh > 0.25 * min(a.width * a.height, b.width * b.height):
                        issues.append(("overlap", f"'{str(getattr(a, 'text', '') or 'box')[:20]}' and "
                                                  f"'{str(getattr(b, 'text', '') or 'box')[:20]}' overlap"))
        for child in w.children:
            walk(child, scrolled)

    walk(root, False)
    return issues


def _all(widget):
    """The widget and everything shown inside it."""
    if _shown(widget):
        yield widget
        for child in widget.children:
            yield from _all(child)


def cramped_boxes(root, ticks):
    """Text boxes that must scroll a long text while empty space sits unused. Each
    empty box is filled with sample lines, looked at, and emptied again."""
    from kivy.metrics import dp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.textinput import TextInput
    from kivy.uix.widget import Widget
    spare = [w for w in _all(root) if type(w) in (Widget, BoxLayout) and not w.children
             and w.height >= dp(120) and w.width >= dp(200)]
    boxes = [w for w in _all(root) if isinstance(w, TextInput) and w.multiline
             and not w.readonly and not w.text] if spare else []
    issues = []
    for box in boxes:
        hint = box.hint_text[:30] or "text box"
        try:
            box.text = SAMPLE
            ticks()
            if box.minimum_height > box.height + dp(4) and any(w.height >= dp(120) for w in spare):
                issues.append(("cramped-box", f"'{hint}' scrolls at {box.height / dp(1):.0f}dp "
                                              "high while space below it is empty"))
        finally:
            box.text = ""
            ticks()
    return issues


def scan(sizes=SIZES, routes=None, log=None):
    """{(route, (w, h)): [(kind, what)]}; a screen that cannot be built is
    reported as one 'build' issue."""
    from kivy.base import EventLoop
    from kivy.clock import Clock
    from kivy.core.window import Window
    from kivy.uix.screenmanager import NoTransition, ScreenManager
    from screens.registry import SCREENS
    EventLoop.ensure_window()
    from core import theme
    theme.install()                     # the real look: its rules change button sizes
    manager = ScreenManager(transition=NoTransition())
    Window.add_widget(manager)
    built, out = {}, {}
    try:
        for size in sizes:
            Window.size = size
            for _ in range(4):
                Clock.tick()
            for route, module, cls in SCREENS:
                if routes and route not in routes:
                    continue
                try:
                    if route not in built:
                        built[route] = getattr(importlib.import_module(module), cls)(name=route)
                        manager.add_widget(built[route])
                    manager.current = route
                    for _ in range(12):
                        Clock.tick()
                    found = inspect(built[route], size)
                    found += cramped_boxes(built[route], lambda: [Clock.tick() for _ in range(6)])
                except Exception as e:
                    found = [("build", f"{type(e).__name__}: {e}")]
                out[(route, size)] = found
                if log and found:
                    log(f"{route} @ {size[0]}x{size[1]}: {len(found)} issue(s)")
    finally:
        Window.remove_widget(manager)
    return out


def summarize(results):
    """Counts per kind, and the lines for a report."""
    kinds, lines = {}, []
    for (route, size), found in sorted(results.items()):
        for kind, what in found:
            kinds[kind] = kinds.get(kind, 0) + 1
            lines.append(f"{kind:12} {route} @ {size[0]}x{size[1]}: {what}")
    return kinds, lines
