# screens/dashboard_screen.py - the home screen: search, pinned tools, recent
# tools and collapsible sections, laid out as tiles that fill a wide window.
# What is shown is decided by core/dashboard_core.py; main.py supplies
# open_route(route), which builds and shows a tool.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.layout import Layout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.effects.scroll import ScrollEffect
from kivy.uix.textinput import TextInput

import app_data
from core import dashboard_core as dash
from core import theme
from core import tap_slop
from core.toast import toast
from screens.registry import ALIASES, DESCRIPTIONS, INTENTS, LABELS
from screens.settings_screen import (effective_menu_order, groups_in_use, left_out_line,
                                     load_settings, update_dashboard_state)

LONG_PRESS = 0.6
SLOP = dp(10)
TILE_H = dp(62)
GAP = dp(9)
OLD_TILE_H, OLD_GAP = dp(52), dp(5)           # the 5.x looks (Settings > Legacy)


def tile_size():
    """(height, gap) of the home screen's tiles in the look that is on."""
    return (OLD_TILE_H, OLD_GAP) if theme.legacy else (TILE_H, GAP)


class TileGrid(Layout):
    """Tiles of one width in straight columns; a short last row stays on the left.

    Not a GridLayout on purpose: moving a GridLayout's tiles after it has placed
    them makes it place them again, forever (flashing, "too much iteration")."""

    cols = NumericProperty(1)
    spacing = NumericProperty(0)
    tile_h = NumericProperty(TILE_H)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._trigger_layout, size=self._trigger_layout,
                  children=self._trigger_layout, cols=self._trigger_layout)

    def do_layout(self, *args):
        cols, gap = max(1, self.cols), self.spacing
        width = (self.width - (cols - 1) * gap) / float(cols)
        for i, tile in enumerate(reversed(self.children)):
            row, col = divmod(i, cols)
            tile.size = (width, self.tile_h)
            tile.pos = (self.x + col * (width + gap),
                        self.y + self.height - (row + 1) * self.tile_h - row * gap)


class ToolButton(Button):
    """A tool tile. A tap opens it; a long press or a right click pins it."""

    def __init__(self, route, on_open, on_pin, **kw):
        super().__init__(**kw)
        self.route, self._on_open, self._on_pin = route, on_open, on_pin
        self._lp = None
        self._long_done = False
        self.bind(on_release=self._released)

    def _released(self, *a):
        if self._long_done:
            self._long_done = False
            return
        self._on_open(self.route)

    def _long(self, dt):
        self._lp = None
        self._long_done = True
        self._on_pin(self.route)

    def _cancel_long(self):
        if self._lp is not None:
            self._lp.cancel()
            self._lp = None

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and not getattr(
                touch, "is_mouse_scrolling", False):
            if getattr(touch, "button", None) == "right":
                self._on_pin(self.route)
                return True
            self._lp = Clock.schedule_once(self._long, LONG_PRESS)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._lp is not None and (not self.collide_point(*touch.pos)
                                     or tap_slop.moved(touch, SLOP)):
            self._cancel_long()
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        self._cancel_long()
        return super().on_touch_up(touch)


# what "Start here" offers a newcomer, before the full list
STARTERS = ("text_editor", "explorer", "basic_tools", "image_tools", "converter", "drawing")


class Dashboard(Screen):
    def __init__(self, open_route, version="?", welcome=False, **kw):
        """welcome: show "Start here" to someone who has not opened anything yet."""
        super().__init__(**kw)
        self._welcome = welcome
        self._all_shown = False             # "Show all tools" was pressed (until restart)
        self._open_route = open_route
        self._version = version
        self._show_desc = self._describes()
        if load_settings().get("start_collapsed"):
            update_dashboard_state(collapsed=dash.all_group_keys(groups_in_use()))
        self._build()
        Window.bind(width=self._on_width)

    def _describes(self):
        return not theme.legacy and load_settings().get("tile_descriptions", True)

    def _search_first(self):
        return not theme.legacy and load_settings().get("start_search", False)

    def _content_width(self):
        return min(Window.width, theme.MAX_CONTENT_W)

    def _on_width(self, *a):
        Clock.unschedule(self._refit)
        Clock.schedule_once(self._refit, 0.1)

    def _refit(self, dt):
        if hasattr(self, "_grid"):
            self._fill_list()           # no-op unless the column count changed

    def _build(self):
        self.clear_widgets()
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8),
                         size_hint_x=None)
        root.width = self._content_width()
        self.bind(width=lambda w, v: setattr(root, "width", self._content_width()))

        hdr = BoxLayout(size_hint_y=None, height=dp(70))
        title_col = BoxLayout(orientation="vertical")
        title_col.add_widget(Label(text="[b]Srboli[/b]", markup=True,
                             font_size=sp(30), size_hint_y=None, height=dp(48)))
        title_col.add_widget(Label(text="your pocket swiss-knife",
                             font_size=sp(11), size_hint_y=None, height=dp(18),
                             color=theme.MUTED))
        hdr.add_widget(title_col)
        gear = Button(text="Settings", size_hint=(None, None),
                      width=dp(100), height=dp(40), font_size=sp(12),
                      pos_hint={"center_y": 0.5})
        gear.bind(on_release=lambda *a: setattr(self.manager, "current", "settings"))
        hdr.add_widget(gear)
        root.add_widget(hdr)

        # search: type a few letters and only matching tools are listed;
        # Enter opens the first hit, Ctrl+K (main.py) focuses this box
        search_first = self._search_first()
        self._search = TextInput(hint_text=("What do you want to do?" if search_first
                                            else "Search tools...  (Ctrl+K)"),
                                 multiline=False, size_hint_y=None,
                                 height=dp(40), font_size=sp(14))
        # wait for a pause in typing: building the list on every key stalled it
        search_later = Clock.create_trigger(lambda dt: self._fill_list(), 0.12)
        self._search.bind(text=lambda *a: search_later())
        self._search.bind(on_text_validate=self._open_first_hit)
        root.add_widget(self._search)

        # no overscroll bounce: it left the list hanging part way down the page
        sv = self._sv = ScrollView(do_scroll_x=False, effect_cls=ScrollEffect)
        self._tile_cache = {}
        self._grid = GridLayout(cols=1, spacing=tile_size()[1], size_hint_y=None,
                                padding=(dp(6), dp(6)))
        self._grid.bind(minimum_height=self._grid.setter("height"))
        sv.add_widget(self._grid)
        for prop in ("height",):
            sv.bind(**{prop: self._stay_on_top})
            self._grid.bind(**{prop: self._stay_on_top})
        root.add_widget(sv)
        self._list_sig = None
        self._fill_list()

        from core.version import VERSION, build_id
        build = build_id() if self._version == VERSION else ""
        root.add_widget(Label(text=f"Srboli v{self._version}" + (f" ({build})" if build else ""),
                              font_size=sp(9),
                              size_hint_y=None, height=dp(18), color=theme.MUTED))
        anchor = AnchorLayout(anchor_x="center", anchor_y="top")
        anchor.add_widget(root)
        self.add_widget(anchor)
        self._sig = self._signature()

    def _stay_on_top(self, *a):
        if self._grid.height <= self._sv.height:    # short lists sat at the bottom
            self._sv.scroll_y = 1

    def _scroll_top(self):
        self._sv.effect_y.velocity = 0
        self._sv.scroll_y = 1
        self._sv.update_from_scroll()

    def focus_search(self):
        self._search.focus = True

    # ── the tool list ────────────────────────────────────────────────────
    def _tool_button(self, route, label, font_size=14, pinned=False):
        text = f"* {label}" if pinned else label
        btn = ToolButton(route, self._goto, self._toggle_pin, text=text,
                         size_hint_y=None, height=tile_size()[0], font_size=sp(font_size),
                         shorten=True, shorten_from="right")
        desc = DESCRIPTIONS.get(route, "") if self._show_desc else ""
        if not desc:
            btn.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(8), None)))
            return btn
        # name in the upper part, a short "what is it for" line under it
        btn.halign, btn.valign = "center", "top"
        btn.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(8), v[1] - dp(10))))
        sub = Label(text=desc, font_size=sp(10), color=theme.MUTED, halign="center",
                    valign="middle", shorten=True, shorten_from="right",
                    size_hint=(None, None))
        btn.desc_label = sub

        def place(*a):
            sub.size = (btn.width - dp(8), dp(18))
            sub.text_size = sub.size
            sub.pos = (btn.x + dp(4), btn.y + dp(5))
        btn.bind(pos=place, size=place)
        btn.add_widget(sub)
        place()
        return btn

    def _cached_button(self, slot, route, label, font_size, pinned):
        """Tiles are kept and moved, not rebuilt for every search."""
        key = (slot, route, label, font_size, pinned)
        btn = self._tile_cache.get(key)
        if btn is None:
            btn = self._tile_cache[key] = self._tool_button(route, label,
                                                            font_size, pinned)
        elif btn.parent:
            btn.parent.remove_widget(btn)
        return btn

    def _tiles(self, items, cols, font_size=14, pinned=(), slot="list"):
        """The tools as a grid of `cols` tiles per row."""
        cols = max(1, cols)
        rows = -(-len(items) // cols)
        tile_h, gap = tile_size()
        box = TileGrid(cols=cols, spacing=gap, tile_h=tile_h, size_hint_y=None,
                       height=rows * tile_h + (rows - 1) * gap)
        for route, label in items:
            box.add_widget(self._cached_button(slot, route, label, font_size,
                                               route in pinned))
        return box

    def _section_title(self, text):
        lbl = Label(text=f"[b]{text}[/b]", markup=True, font_size=sp(12),
                    halign="left", size_hint_y=None, height=dp(24),
                    color=theme.ACCENT)
        lbl.bind(size=lbl.setter("text_size"))
        return lbl

    def _offer_ai(self, grid, menu, query):
        """A sentence, and an AI that may search: offer to ask it."""
        from core import ai_core
        if len(query.split()) < 3 or not ai_core.enabled("search"):
            return
        ask = Button(text="Ask the AI which tool fits", size_hint_y=None, height=dp(40),
                     font_size=sp(13), background_color=theme.ACCENT)

        def go(*a):
            from core import ai_search
            from screens import ai_ui

            def done(found, error):
                if error:
                    return ai_ui.show_error(error)
                if not found:
                    return ai_ui.show_error("The AI found no tool that fits.")
                self._ai_answer = (query, found)
                self._fill_list(force=True)
            ai_ui.work(lambda: ai_search.ask(query, menu, DESCRIPTIONS), done)
        ask.bind(on_release=go)
        grid.add_widget(ask)

    def _fill_list(self, force=False):
        menu = effective_menu_order()
        query = self._search.text.strip()
        cfg = load_settings()
        width = self._content_width()
        cols = dash.tile_columns(width, dp(1))
        pinned = dash.visible_recent(cfg["pinned"], menu, shown=dash.PINNED_KEPT)
        recent = [] if not cfg.get("show_recent", True) else dash.visible_recent(
            cfg["recent"], menu, shown=dash.recent_shown(width, dp(1)))
        search_first = self._search_first() and not self._all_shown
        new_here = (self._welcome and not theme.legacy and not cfg["onboarded"] and not cfg["recent"]
                    and not cfg["pinned"] and not search_first)
        sig = (new_here, search_first, tuple(menu), query, tuple(recent), tuple(pinned),
               tuple(cfg["collapsed"]), cols, tuple(sorted(cfg["group_overrides"].items())))
        if sig == getattr(self, "_list_sig", None) and not force:
            return                      # nothing changed: no flash on Back
        old = getattr(self, "_list_sig", None)
        if old is None or old[3] != query:
            Clock.schedule_once(lambda dt: self._scroll_top())
        self._list_sig = sig
        grid = self._grid
        grid.clear_widgets()
        pin_set = {r for r, _l in pinned}

        if query:
            hits = dash.search(menu, query, ALIASES, INTENTS)
            asked = getattr(self, "_ai_answer", None)
            if asked and asked[0] == query:          # SrboliAI's picks go first
                hits = asked[1] + [h for h in hits if h not in asked[1]]
            self._hits = hits
            self._offer_ai(grid, menu, query)
            if not hits:
                grid.add_widget(Label(text=f"No tool matches '{query}'.",
                                      size_hint_y=None, height=dp(40),
                                      font_size=sp(13), color=theme.MUTED))
            else:
                grid.add_widget(self._tiles(hits, cols, pinned=pin_set))
            return
        self._hits = []

        if new_here:
            self._start_here(grid, menu, cols)
            return
        if pinned:
            grid.add_widget(self._section_title("Pinned"))
            grid.add_widget(self._tiles(pinned, cols, pinned=pin_set, slot="pinned"))
        if recent:
            grid.add_widget(self._section_title("Recent"))
            grid.add_widget(self._tiles(recent, max(cols, len(recent)), 12, pin_set, slot="recent"))

        if search_first:                    # nothing else until it is asked for
            hint = Label(text="Type what you want to do in the box above, for example "
                              "\"make a photo smaller\".",
                         size_hint_y=None, height=dp(56), font_size=sp(13), color=theme.MUTED,
                         halign="center", valign="middle")
            hint.bind(size=lambda w, v: setattr(w, "text_size", v))
            grid.add_widget(hint)
            show = Button(text=f"Show all {len(menu)} tools", size_hint_y=None, height=dp(48),
                          font_size=sp(14))
            show.bind(on_release=lambda *a: self.show_all())
            grid.add_widget(show)
            return

        for key, title, members in dash.group_menu(menu, groups_in_use(),
                                                   cfg["group_overrides"]):
            folded = key in cfg["collapsed"]
            head = Button(text=f"[{'+' if folded else '-'}]  {title}  "
                               f"({len(members)})",
                          size_hint_y=None, height=dp(40), font_size=sp(14),
                          halign="left", background_color=theme.header_colour())
            head.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(12), None)))
            head.bind(on_release=lambda inst, k=key: self._toggle_section(k))
            grid.add_widget(head)
            if not folded:
                grid.add_widget(self._tiles(members, cols, pinned=pin_set))
        note = left_out_line()
        if note:
            line = Label(text=note, size_hint_y=None, font_size=sp(11), color=theme.MUTED,
                         halign="center")
            line.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                      texture_size=lambda w, v: setattr(w, "height", v[1] + dp(8)))
            grid.add_widget(line)

    def _start_here(self, grid, menu, cols):
        """A few everyday tools instead of the whole list."""
        first = [(r, l) for r, l in menu if r in STARTERS] or menu[:6]
        first.sort(key=lambda t: STARTERS.index(t[0]) if t[0] in STARTERS else 99)
        grid.add_widget(self._section_title("Start here"))
        hint = Label(text="What do you want to do? Type it in the box above, or pick one.",
                     size_hint_y=None, height=dp(40), font_size=sp(13), color=theme.MUTED,
                     halign="center", valign="middle")
        hint.bind(size=lambda w, v: setattr(w, "text_size", v))
        grid.add_widget(hint)
        grid.add_widget(self._tiles(first, min(cols, 3), slot="start"))
        explore = Button(text=f"Explore all {len(menu)} tools", size_hint_y=None, height=dp(52),
                         font_size=sp(16), background_color=theme.ACCENT)
        explore.bind(on_release=lambda *a: self.explore())
        grid.add_widget(explore)

    def explore(self):
        update_dashboard_state(onboarded=True)
        self._fill_list()

    def show_all(self):
        self._all_shown = True
        self._fill_list()

    def _open_first_hit(self, *a):
        if getattr(self, "_hits", None):
            self._goto(self._hits[0][0])

    def _toggle_section(self, key):
        update_dashboard_state(collapsed=dash.toggle_collapsed(
            load_settings()["collapsed"], key))
        self._fill_list()

    def _toggle_pin(self, route):
        pinned = dash.toggle_pin(load_settings()["pinned"], route)
        update_dashboard_state(pinned=pinned)
        toast(("Pinned " if route in pinned else "Unpinned ")
              + LABELS.get(route, route))
        self._fill_list()

    def _goto(self, route):
        update_dashboard_state(recent=dash.push_recent(
            load_settings()["recent"], route))
        self._open_route(route)

    def _signature(self):
        self._show_desc = self._describes()
        return (tuple(effective_menu_order()), app_data.get_data_dir(), self._show_desc,
                self._search_first())

    def on_pre_enter(self, *a):
        # (pre_enter: refresh BEFORE the first frame, otherwise Back shows the
        # stale list for a frame and then flashes to the new one)
        # Rebuild only when something the dashboard shows has changed
        # (screen order/hidden list from Settings, or the data dir).
        # Rebuilding on every return tore down and recreated every button,
        # which showed up as a visible flash when pressing Back.
        sig = self._signature()
        if sig != getattr(self, "_sig", None):
            self._build()
        else:
            self._search.text = ""      # leave search mode; Recent may have changed
            self._fill_list()

    on_enter = on_pre_enter

    def on_touch_down(self, touch):
        # Only a tool tile reacts to the right mouse button (it pins); other
        # buttons used to fire on any mouse button.
        # a finger touch can carry button=None: only real mouse buttons count
        if isinstance(getattr(touch, "button", None), str):
            if getattr(touch, "is_mouse_scrolling", False):
                return super().on_touch_down(touch)
            if touch.button != "left":
                for w in self.walk():
                    if isinstance(w, ToolButton) and w.collide_point(*touch.pos):
                        return w.on_touch_down(touch)
                return True
        return super().on_touch_down(touch)
