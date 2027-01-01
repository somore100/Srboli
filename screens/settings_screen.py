# screens/settings_screen.py
# Settings — manage which screens show up on the Dashboard and in what
# order, plus a few app-wide behaviour toggles (currently: lazy loading).
#
# Persisted to <data_dir>/config/app_settings.json:
#   {
#     "order":      [route, route, ...],   # dashboard menu order
#     "hidden":     [route, route, ...],   # routes hidden from the menu
#     "removed":    [route, ...],          # routes removed for good (Manage tools screen)
#     "lazy_load":  bool,                  # build screens on first visit (default True)
#     "transition": "fade" | "none",       # screen change effect (default fade)
#     "loading_style": "text" | "logo" | "none",  # what shows while a tool builds ("none" = nothing, the default)
#     "rounded": bool,                     # rounded buttons (default True)
#     "legacy": "" | "5.54" | "5.6" | "kivy",  # an old look (core/theme.LEGACY)
#     "settings_layout": "groups" | "page",    # this screen (default groups)
#     "theme": "dark" | "blue" | "light",   # colour preset, applied at startup
#     "show_recent": bool,                 # show the Dashboard "Recent" row (default True)
#     "tile_descriptions": bool,           # a short line under each Dashboard tile (default True)
#     "start_collapsed": bool,             # every Dashboard section starts folded (default False)
#     "group_overrides": {route: section key},  # tools moved to another Dashboard section
#     "recent":     [route, ...],          # last used tools (Dashboard "Recent" row)
#     "collapsed":  [group key, ...]       # Dashboard sections folded shut
#   }
# "recent" and "collapsed" belong to the Dashboard (update_dashboard_state);
# this screen never overwrites them with its own, possibly stale, copy.
#
# Hidden screens are NOT removed from the app — they're just left out of
# the Dashboard's button list. They stay reachable via Quick Switcher
# shortcuts (and via the "settings" route itself, always). That keeps
# hiding a screen from silently breaking any keybind someone already set
# up for it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import copy, os, json, threading, time

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.checkbox import CheckBox
from kivy.uix.popup import Popup
from kivy.uix.widget import Widget
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, Rectangle
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.metrics import dp, sp

import app_data
from core.jsonio import read_json, write_json_atomic
from screens.registry import (SCREENS, LABELS, GROUPS, OLD_GROUPS, default_route_order,
                              not_here)
from core import dashboard_core as dash
from core import tool_removal
from core import presets
from core.daemon_ipc import send_command, daemon_launch_cmd, spawn_detached
import core.autostart as autostart

CONFIG_FILE_NAME = "app_settings.json"
# written only by the Dashboard / onboarding; save_settings keeps them as on disk
TRANSITIONS = {"fade": "Fade", "none": "Instant"}
LOADING_STYLES = {"text": "Plain text", "logo": "Logo",
                  "none": "Nothing"}
DASHBOARD_KEYS = ("recent", "collapsed", "pinned", "onboarded", "removed")
SETTINGS_LAYOUTS = {"groups": "In groups", "page": "One long page"}


def _config_path():
    return os.path.join(app_data.subdir("config"), CONFIG_FILE_NAME)


_cache = {"path": None, "data": None}


def _raw_settings():
    """The saved settings, read from disk once and then kept in memory (it is
    called on every search keystroke). Writes go through _write."""
    path = _config_path()
    if _cache["path"] != path:
        data = read_json(path, {})
        _cache["path"], _cache["data"] = path, data if isinstance(data, dict) else {}
    return copy.deepcopy(_cache["data"])


def groups_in_use():
    """The home screen's categories: the old six while an old look is on."""
    from core import theme as _theme
    return OLD_GROUPS if _theme.legacy else GROUPS


def wrapped_label(text):
    lab = Label(text=text, font_size=sp(12), halign="left", valign="middle")
    lab.bind(size=lambda w, v: setattr(w, "text_size", v))
    return lab


def _legacy_looks():
    from core import theme as _theme
    return _theme.LEGACY


def load_settings():
    data = _raw_settings()
    order  = data.get("order")  or default_route_order()
    hidden = data.get("hidden") or []
    # reconcile against the current registry: keep known routes only,
    # append anything new (e.g. a screen added since this was last saved)
    known = set(default_route_order())
    order = [r for r in order if r in known]
    for r in default_route_order():
        if r not in order:
            order.append(r)
    hidden = [r for r in hidden if r in known]
    data["order"]      = order
    data["hidden"]     = hidden
    data["lazy_load"]  = bool(data.get("lazy_load", True))
    # Background preload froze the UI while heavy screens were built, so it
    # is off by default; saved files from before that change are switched
    # off once ("preload_v2"), after which the user's own choice sticks.
    if not data.get("preload_v2"):
        data["preload_bg"] = False
        data["preload_v2"] = True
    data["preload_bg"] = bool(data.get("preload_bg", False))
    # A phone builds each tool when it is first opened: the fastest start in the app's
    # own speed test. Set once over whatever was saved before; a later choice sticks.
    if "ANDROID_ARGUMENT" in os.environ and not data.get("phone_start2"):
        data["lazy_load"], data["preload_bg"] = True, False
        data["phone_start2"] = True
    data["helpers_auto"] = bool(data.get("helpers_auto", True))
    data["advanced_logging"] = bool(data.get("advanced_logging", False))
    data["show_recent"] = bool(data.get("show_recent", True))
    data["pin_button"] = bool(data.get("pin_button", True))
    data["hover_tips"] = bool(data.get("hover_tips", True))
    data["file_preview"] = bool(data.get("file_preview", True))
    data["file_thumbs"] = bool(data.get("file_thumbs", True))
    data["file_list_icons"] = bool(data.get("file_list_icons", True))
    data["start_collapsed"] = bool(data.get("start_collapsed", False))
    data["start_search"] = bool(data.get("start_search", False))
    data["update_check"] = bool(data.get("update_check", False))
    data["tile_descriptions"] = bool(data.get("tile_descriptions", True))
    data["group_overrides"] = dash.clean_overrides(
        data.get("group_overrides"), known, dash.all_group_keys(GROUPS))
    data["recent"], data["collapsed"] = dash.clean_state(
        data.get("recent"), data.get("collapsed"), known,
        [k for k, _t, _r in GROUPS] + [dash.OTHER_KEY])
    data["pinned"] = dash.clean_routes(data.get("pinned"), known)
    data["removed"] = tool_removal.clean(data.get("removed"), known)
    data["onboarded"] = bool(data.get("onboarded", False))
    data["rounded"] = bool(data.get("rounded", True))
    data["look"] = data.get("look") if data.get("look") in ("classic", "modern", "glass") else "classic"
    data["legacy"] = data.get("legacy") if data.get("legacy") in _legacy_looks() else ""
    data["settings_layout"] = "page" if data.get("settings_layout") == "page" else "groups"
    data["transition"] = data.get("transition") if data.get("transition") in TRANSITIONS else "fade"
    data["loading_style"] = data.get("loading_style") if data.get("loading_style") in LOADING_STYLES else "none"
    from core import theme as _theme
    data["theme"] = data.get("theme") if data.get("theme") in _theme.PRESETS \
        else _theme.DEFAULT_THEME
    data["custom_colors"] = _theme.clean_custom(data.get("custom_colors"))
    data["custom_presets"] = presets.clean_custom(data.get("custom_presets"), known)
    return data


def _write(data):
    try:
        write_json_atomic(_config_path(), data)
        _cache["path"], _cache["data"] = _config_path(), copy.deepcopy(data)
    except Exception as e:
        print(f"Settings save error: {e}")


def save_settings(data):
    """Save from the Settings screen. The Dashboard's own state ("recent",
    "collapsed") is kept as it is on disk, so a copy loaded earlier can't
    wipe what the Dashboard saved since."""
    current = load_settings()
    merged = dict(data)
    for key in DASHBOARD_KEYS:
        merged[key] = current[key]
    _write(merged)


def update_dashboard_state(recent=None, collapsed=None, pinned=None,
                           onboarded=None, removed=None):
    """Save the Dashboard's own state: recent tools, folded sections, pinned
    tools, first-run done (None = unchanged)."""
    data = load_settings()
    for key, value in (("recent", recent), ("collapsed", collapsed),
                       ("pinned", pinned), ("onboarded", onboarded),
                       ("removed", removed)):
        if value is not None:
            data[key] = value
    _write(data)


def effective_menu_order():
    """Ordered list of (route, label) for routes NOT hidden — what the
    Dashboard should render as buttons."""
    cfg = load_settings()
    hidden = set(cfg["hidden"]) | set(cfg["removed"])
    return [(r, LABELS.get(r, r)) for r in cfg["order"] if r not in hidden and not not_here(r)]


def left_out_line():
    """One short line naming the tools this device cannot run ('' when there are none)."""
    cfg = load_settings()
    gone = [f"{LABELS.get(r, r)} ({not_here(r)})" for r in cfg["order"]
            if not_here(r) and r not in cfg["removed"]]
    return "Not on this device: " + ", ".join(gone) if gone else ""


STARTUP = {
    "open": "When I open them (fastest start)",
    "quiet": "Menu first, then load tools behind it, top to bottom",
    "all": "All at start-up (slow start, instant opening)",
}

class _Row(BoxLayout):
    """One screen entry: checkbox + label, selectable/highlightable."""
    def __init__(self, route, label, visible, selected, on_select,
                 on_toggle, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None,
                         height=dp(38), spacing=6, padding=(6, 0), **kw)
        self.route = route
        self._on_select = on_select

        with self.canvas.before:
            self._bg_color = Color(0.16, 0.16, 0.16, 1)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)
        self.set_selected(selected)

        cb = CheckBox(active=visible, size_hint=(None, None), size=(dp(24), dp(24)))
        cb.bind(active=lambda inst, v: on_toggle(route, v))
        self.add_widget(cb)

        self._lbl = Label(text=label, font_size=sp(13), halign="left",
                          valign="middle",
                          color=(1, 1, 1, 1) if visible else (0.5, 0.5, 0.5, 1))
        self._lbl.bind(size=self._lbl.setter("text_size"))
        self.add_widget(self._lbl)

    def _sync_bg(self, *a):
        self._bg_rect.pos  = self.pos
        self._bg_rect.size = self.size

    def set_visible_style(self, visible):
        self._lbl.color = (1, 1, 1, 1) if visible else (0.5, 0.5, 0.5, 1)

    def set_selected(self, selected):
        self._bg_color.rgba = (0.20, 0.36, 0.55, 1) if selected else (0.16, 0.16, 0.16, 1)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._on_select(self.route)
        return super().on_touch_down(touch)


def _fmt_uptime(seconds):
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {seconds}s"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes}m"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h"


class SettingsScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._cfg = load_settings()
        self._selected = None   # currently selected route, for reordering
        self._rows = {}

        root = BoxLayout(orientation="vertical", padding=10, spacing=8)
        root.add_widget(Label(text="[b]Settings[/b]", markup=True,
                              font_size=sp(20), size_hint_y=None, height=dp(32)))

        # Everything between the title and the Back button scrolls: on a phone
        # the settings are taller than the screen, and the screen list used to
        # be squeezed to nothing. The list keeps its own fixed-height scroll.
        scroll = ScrollView(do_scroll_x=False)
        content = BoxLayout(orientation="vertical", spacing=8, size_hint_y=None,
                            padding=(0, 0, dp(10), 0))   # clear of the scroll bar
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        from screens.settings_search import SettingsSearch
        self._finder = SettingsSearch(scroll, content)
        marks = {}                     # heading -> the group it belongs to
        root.add_widget(self._finder)
        root.add_widget(scroll)

        from core import theme as _theme
        from kivy.utils import platform as _p_

        # ── small builders: text that wraps, rows that grow with it ───────
        def head(text, group, note=""):
            box = BoxLayout(orientation="vertical", size_hint_y=None,
                            height=dp(54 if note else 40), padding=(0, dp(14), 0, 0))
            h = Label(text=f"[b]{text}[/b]", markup=True, font_size=sp(16),
                      halign="left", valign="middle", color=_theme.ACCENT,
                      size_hint_y=None, height=dp(24))
            h.bind(size=lambda w, v: setattr(w, "text_size", v))
            box.add_widget(h)
            if note:
                n = Label(text=note, font_size=sp(11), halign="left",
                          valign="top", color=_theme.MUTED,
                          size_hint_y=None, height=dp(16))
                n.bind(size=lambda w, v: setattr(w, "text_size", v))
                box.add_widget(n)
            content.add_widget(box)
            marks[box] = group

        def wrapped(text, size=12, color=None):
            lbl = Label(text=text, font_size=sp(size), halign="left",
                        valign="middle", size_hint_y=None,
                        color=color or _theme.TEXT)
            lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                     texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
            return lbl

        def check(text, active, handler):
            row = BoxLayout(size_hint_y=None, spacing=dp(10))
            cb = CheckBox(active=active, size_hint=(None, None),
                          size=(dp(28), dp(28)), pos_hint={"center_y": 0.5})
            cb.bind(active=handler)
            lbl = wrapped(text)
            row.add_widget(cb)
            row.add_widget(lbl)
            lbl.bind(height=lambda w, v: setattr(row, "height", max(dp(44), v + dp(8))))
            row.height = dp(44)
            content.add_widget(row)
            return cb

        def choice(title, options, handler, store, key):
            content.add_widget(wrapped(title, 13))
            row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
            for okey, olabel in options:
                b = Button(text=olabel, font_size=sp(12))
                b.bind(on_release=lambda inst, v=okey: handler(v))
                store[okey if key is None else key + (okey,)] = b
                row.add_widget(b)
            content.add_widget(row)

        def action(text, handler, height=42, **kw):
            b = Button(text=text, size_hint_y=None, height=dp(height),
                       font_size=sp(13), **kw)
            b.bind(on_release=handler)
            content.add_widget(b)
            return b

        top_perm = Button(text="Set up permissions (storage, microphone, floating tools)...",
                          size_hint_y=None, height=0, opacity=0, disabled=True,
                          font_size=sp(13))
        content.add_widget(top_perm)

        # ══ Appearance ═══════════════════════════════════════════════════
        head("Appearance", "look", "Changes here apply after you restart Srboli.")
        self._legacy_hint = wrapped("", 11, (0.95, 0.75, 0.35, 1))
        content.add_widget(self._legacy_hint)
        self._look_btns = {}
        choice("Look (shapes and surfaces)", list(_theme.LOOKS.items()),
               self._set_look, self._look_btns, None)
        self._theme_btns = {}
        choice("Theme", [(k, p["label"]) for k, p in _theme.PRESETS.items()],
               self._set_theme, self._theme_btns, None)
        content.add_widget(wrapped("Custom colours (tap one to choose)", 13))
        self._custom_in, self._custom_sw = {}, {}
        saved = self._cfg.get("custom_colors") or {}
        base = _theme.PRESETS["custom"]
        for key, label in _theme.CUSTOM_FIELDS:
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            row.add_widget(wrapped(label, 12))
            # a coloured button showing its code: tap it to choose a colour
            ti = Button(text=saved.get(key) or _theme.to_hex(base[key]), font_size=sp(13),
                        size_hint_x=None, width=dp(150), background_normal="",
                        background_down="")
            self._custom_in[key] = ti
            ti.bind(text=lambda *_a: self._custom_preview())
            ti.bind(on_release=lambda b, k=key, lab=label: self._pick_colour(k, lab))
            row.add_widget(ti)
            content.add_widget(row)
        self._custom_msg = wrapped("", 11, _theme.MUTED)
        content.add_widget(self._custom_msg)
        action("Use these colours", lambda *a: self._use_custom(), 40)
        self._custom_preview()
        self._rnd_cb = check("Rounded buttons", self._cfg.get("rounded", True),
                             self._toggle_rounded)
        from core import hover as _hover, pin as _pin
        if _pin.supported():
            self._pin_cb = check("Pin button (keep Srboli above other windows)",
                                 self._cfg.get("pin_button", True), self._toggle_pin_button)
        if _hover.supported():
            self._hover_cb = check("Say what a button does when the mouse rests on it",
                                   self._cfg.get("hover_tips", True), self._toggle_hover)
        self._preview_cb = check("Show a preview of the highlighted file in file pickers",
                                 self._cfg.get("file_preview", True), self._toggle_preview)
        self._thumbs_cb = check("Pictures and video frames instead of plain icons in file pickers",
                                self._cfg.get("file_thumbs", True), self._toggle_thumbs)
        self._icons_cb = check("Icons beside the names in the file pickers' list view",
                               self._cfg.get("file_list_icons", True), self._toggle_list_icons)
        self._pick_btns = {}
        choice("Moving between screens", list(TRANSITIONS.items()),
               lambda v: self._set_pick("transition", v), self._pick_btns,
               ("transition",))
        choice("While a tool is loading", list(LOADING_STYLES.items()),
               lambda v: self._set_pick("loading_style", v), self._pick_btns,
               ("loading_style",))
        self._mark_theme()
        self._mark_look()
        self._mark_picks()

        # ══ Dashboard ════════════════════════════════════════════════════
        head("Dashboard", "home", "Order, hide or remove the tools on the home screen.")
        self._rec_cb = check("Show a \"Recent\" row (the tools you opened last)",
                             self._cfg.get("show_recent", True),
                             self._toggle_recent)
        self._search_cb = check("Start with just the search box (\"What do you want to do?\")",
                                self._cfg.get("start_search", False),
                                self._toggle_start_search)
        self._fold_cb = check("Start with every category folded (tap one to open it)",
                              self._cfg.get("start_collapsed", False),
                              self._toggle_start_collapsed)
        self._desc_cb = check("Show a short description under each tool",
                              self._cfg.get("tile_descriptions", True),
                              self._toggle_descriptions)
        content.add_widget(wrapped(
            "Presets show just the tools one kind of user needs. Nothing is "
            "deleted, and you can still tick others below.", 11, _theme.MUTED))
        pre_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        for key, name, _tools in presets.PRESETS:
            b = Button(text=name, font_size=sp(12), halign="center")
            b.valign = "middle"
            b.bind(size=lambda w, v: setattr(w, "text_size", v))
            b.bind(on_release=lambda w, k=key, n=name: self.apply_preset(k, n))
            pre_row.add_widget(b)
        content.add_widget(pre_row)
        self._custom_grid = GridLayout(cols=3, spacing=dp(6), size_hint_y=None,
                                       row_default_height=dp(40), row_force_default=True)
        self._custom_grid.bind(minimum_height=self._custom_grid.setter("height"))
        content.add_widget(self._custom_grid)
        own_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        for text, fn in (("Save my layout as a preset...", self._save_preset_popup),
                         ("Delete a preset...", self._delete_preset_popup)):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=lambda w, f=fn: f())
            own_row.add_widget(b)
        content.add_widget(own_row)
        self._fill_custom_presets()
        content.add_widget(wrapped(
            "Tap a tool to select it, then move it up or down inside its "
            "section. Hidden tools stay reachable through Quick Switcher.",
            11, _theme.MUTED))
        move_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        up_btn = Button(text="Move up", font_size=sp(12))
        down_btn = Button(text="Move down", font_size=sp(12))
        up_btn.bind(on_release=lambda *a: self._move_selected(-1))
        down_btn.bind(on_release=lambda *a: self._move_selected(1))
        cat_btn = Button(text="Move to category...", font_size=sp(12))
        cat_btn.bind(on_release=lambda *a: self._move_category())
        move_row.add_widget(up_btn)
        move_row.add_widget(down_btn)
        move_row.add_widget(cat_btn)
        content.add_widget(move_row)
        sv = ScrollView(size_hint_y=None, height=dp(300))
        self._grid = GridLayout(cols=1, spacing=2, size_hint_y=None, padding=(0, 4))
        self._grid.bind(minimum_height=self._grid.setter("height"))
        sv.add_widget(self._grid)
        content.add_widget(sv)
        action("Reset screen list to defaults", self._reset_defaults, 38,
               background_color=(0.45, 0.3, 0.1, 1))
        action("Remove or restore tools permanently...",
               lambda *a: setattr(self.manager, "current", "manage_tools"), 40)

        # ══ Speed and start-up ═══════════════════════════════════════════
        head("Speed and start-up", "startup", "Both apply after you restart Srboli.")
        content.add_widget(wrapped("When should tools be built?", 12, _theme.MUTED))
        from kivy.uix.spinner import Spinner as _Spinner
        now = ("all" if not self._cfg.get("lazy_load", True)
               else "quiet" if self._cfg.get("preload_bg", False) else "open")
        self._startup_sp = _Spinner(text=STARTUP[now], values=list(STARTUP.values()),
                                    font_size=sp(12), size_hint_y=None, height=dp(42))
        self._startup_sp.bind(text=self._set_startup)
        content.add_widget(self._startup_sp)
        self._startup_warn = wrapped("", 11, (0.95, 0.75, 0.35, 1))
        content.add_widget(self._startup_warn)
        self._show_startup_warning(now == "all")

        # ══ Helper programs ══════════════════════════════════════════════
        from core import helpers_core
        if helpers_core.supported():
            head("Helper programs", "extras",
                 "Free programs some tools use. Each download is checked first.")
            from screens.helpers_block import HelpersBlock
            content.add_widget(HelpersBlock(self._cfg.get("helpers_auto", True), self._set_helpers_auto))

        # ══ Updates ══════════════════════════════════════════════════════
        head("Updates", "startup", "Nothing is installed until you press the button.")
        action("Check for updates", self._check_updates, 42)
        self._upd_cb = check("Tell me when a new version is out (looks at github.com once a day)",
                             self._cfg.get("update_check", False), self._toggle_update_check)

        # ══ Data, permissions and notifications ══════════════════════════
        head("Your data and permissions", "data")
        from screens.data_location import DataLocation
        content.add_widget(DataLocation())
        from screens import permissions_block
        self._perm_block = None
        if permissions_block.available():
            self._perm_block = permissions_block.PermissionsBlock()
            content.add_widget(self._perm_block)
            self._scroll = scroll
            top_perm.bind(on_release=lambda *a: self._show_permissions(scroll))
            top_perm.height, top_perm.opacity, top_perm.disabled = dp(42), 1, False

        # ══ AI ═══════════════════════════════════════════════════════════
        head("AI (optional)", "extras",
             "Off by default. Nothing is sent anywhere until you turn it on.")
        from screens.ai_settings import AISettings
        self._ai_settings = AISettings()
        content.add_widget(self._ai_settings)

        # ══ Background service ═══════════════════════════════════════════
        head("Background service", "extras")
        content.add_widget(wrapped(
            "A small process that can run reminders, watch folders, and "
            "answer hotkeys even when Srboli's window is closed. Off by "
            "default: nothing runs in the background unless you start it here.",
            11, _theme.MUTED))
        svc_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=6)
        self._daemon_status_lbl = Label(text="Checking...", font_size=sp(12),
                                        halign="left", valign="middle")
        self._daemon_status_lbl.bind(
            size=self._daemon_status_lbl.setter("text_size"))
        svc_row.add_widget(self._daemon_status_lbl)
        self._daemon_refresh_btn = Button(text="Refresh", size_hint_x=None,
                                          width=dp(72), font_size=sp(11))
        self._daemon_start_btn = Button(text="Start", size_hint_x=None,
                                        width=dp(72), font_size=sp(12),
                                        background_color=(0.2, 0.55, 0.2, 1))
        self._daemon_stop_btn = Button(text="Stop", size_hint_x=None,
                                       width=dp(72), font_size=sp(12),
                                       background_color=(0.55, 0.2, 0.2, 1))
        self._daemon_refresh_btn.bind(
            on_release=lambda *a: self._refresh_daemon_status())
        self._daemon_start_btn.bind(on_release=self._start_daemon)
        self._daemon_stop_btn.bind(on_release=self._stop_daemon)
        svc_row.add_widget(self._daemon_refresh_btn)
        svc_row.add_widget(self._daemon_start_btn)
        svc_row.add_widget(self._daemon_stop_btn)
        content.add_widget(svc_row)
        if autostart.is_supported():
            self._autostart_cb = check(
                "Start the background service automatically when I log in",
                False, self._toggle_autostart)
        else:
            self._autostart_cb = None
        feat_btn = action("Choose what the service may run...",
                          self._open_service_features, 40)
        if _p_ == "android":
            feat_btn.disabled = True
            feat_btn.text = "Background service: desktop only (not on Android yet)"

        # ══ Tests ════════════════════════════════════════════════════════
        head("Tests", "help")
        action("Test the tools, start-up speed and layout...",
               lambda *a: setattr(self.manager, "current", "tests"), 42)
        action("Check this device (will Srboli work here?)", self._run_device_check, 42)
        action("Touch Test (are my taps arriving twice?)",
               self._open_touch_test, 42)

        # ══ Help and diagnostics ═════════════════════════════════════════
        head("Help and diagnostics", "help")
        from screens.feedback_popup import open_feedback
        action("Leave feedback", open_feedback, 42)
        if _p_ != "android":
            action("AI apps (MCP): on or off, and what they may do", self._show_mcp, 42)
            action("Commands for the terminal", self._show_commands, 42)
        action("Overlay Sandbox (experimental floating tools)",
               self._open_overlay_sandbox, 42)
        self._adv_cb = check(
            "Advanced logging: write what the app receives (touches, clicks, "
            "keys; typed letters are not recorded) and what it does to a log "
            "file. Applies immediately.",
            self._cfg.get("advanced_logging", False), self._toggle_adv_log)
        action("Reset all settings to defaults...", self._ask_reset_all, 40,
               background_color=(0.45, 0.3, 0.1, 1))
        from core.version import full_version
        content.add_widget(wrapped(f"Srboli v{full_version()}", 11, _theme.MUTED))

        # ══ Legacy ═══════════════════════════════════════════════════════
        head("Legacy", "legacy", "How Srboli used to look, if you liked that better.")
        self._legacy_btns = {}
        choice("Look of the whole app (restart to apply)", list(_theme.LEGACY.items()),
               self._set_legacy, self._legacy_btns, None)
        self._legacy_note = wrapped("", 11, _theme.MUTED)
        content.add_widget(self._legacy_note)
        self._layout_btns = {}
        choice("This Settings screen", list(SETTINGS_LAYOUTS.items()),
               self._set_layout, self._layout_btns, None)
        self._mark_legacy()

        from screens.settings_groups import SettingsGroups
        self._groups = SettingsGroups(scroll, content, marks)
        self._groups.show(self._cfg.get("settings_layout", "groups"))
        self._finder.groups = self._groups

        self._status = Label(text="", size_hint_y=None, height=dp(22),
                             font_size=sp(11), color=(0.4, 1, 0.4, 1))
        root.add_widget(self._status)

        back = Button(text="Back", size_hint_y=None, height=dp(42))
        back.bind(on_release=lambda *a: setattr(self.manager, "current", "dashboard"))
        root.add_widget(back)

        self.add_widget(root)
        self._refresh_list()

    def _show_permissions(self, scroll):
        self._groups.reveal(self._perm_block)
        Clock.schedule_once(lambda dt: scroll.scroll_to(self._perm_block), 0.15)

    # ── old looks and the layout of this screen ──────────────────────────
    def _mark_legacy(self):
        from core import theme as _theme
        chosen = self._cfg.get("legacy", "")
        for store, value in ((self._legacy_btns, chosen),
                             (self._layout_btns, self._cfg.get("settings_layout", "groups"))):
            for key, b in store.items():
                b.background_color = _theme.ACCENT if key == value else _theme.SURFACE2
        self._legacy_note.text = _theme.LEGACY_NOTES[chosen]
        self._legacy_hint.text = "" if not chosen else (
            "An old look is chosen (see Legacy), so Look, Rounded buttons, the lines "
            "under tools and the search-box start wait until it is off."
            + (" So does the theme." if chosen == "kivy" else ""))

    def _set_legacy(self, key):
        self._cfg["legacy"] = key
        save_settings(self._cfg)
        self._mark_legacy()
        self._status.text = "Saved - restart Srboli to apply."

    def _set_layout(self, key):
        self._cfg["settings_layout"] = key
        save_settings(self._cfg)
        self._mark_legacy()
        self._groups.show(key, "legacy")             # stay where the button was pressed
        self._status.text = ("Settings are one long page." if key == "page"
                             else "Settings are in groups.")

    # ── list rendering ───────────────────────────────────────────────────
    def _refresh_list(self):
        self._grid.clear_widgets()
        self._rows = {}
        hidden = set(self._cfg["hidden"])
        gone = set(self._cfg.get("removed", []))
        gone |= {r for r in self._cfg["order"] if not_here(r)}
        menu = [(r, LABELS.get(r, r)) for r in self._cfg["order"] if r not in gone]
        for _key, title, members in dash.group_menu(menu, groups_in_use()):
            head = Label(text=f"[b]{title}[/b]", markup=True, font_size=sp(12),
                         halign="left", size_hint_y=None, height=dp(26),
                         color=(0.55, 0.8, 1, 1))
            head.bind(size=head.setter("text_size"))
            head.valign = "middle"
            # hide or show the whole category at once
            routes = [r for r, _l in members]
            shown = any(r not in hidden for r in routes)
            line = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
            head.height = dp(34)
            line.add_widget(head)
            both = Button(text="Hide all" if shown else "Show all", font_size=sp(11),
                          size_hint_x=None, width=dp(84))
            both.bind(on_release=lambda w, rs=routes, on=not shown, t=title:
                      self.set_category_visible(rs, on, t))
            line.add_widget(both)
            self._grid.add_widget(line)
            for route, label in members:
                row = _Row(route, label, visible=(route not in hidden),
                           selected=(route == self._selected),
                           on_select=self._select, on_toggle=self._toggle_visible)
                self._rows[route] = row
                self._grid.add_widget(row)

    def _select(self, route):
        self._selected = route
        for r, row in self._rows.items():
            row.set_selected(r == route)

    def _toggle_visible(self, route, active):
        hidden = set(self._cfg["hidden"])
        if active:
            hidden.discard(route)
        else:
            hidden.add(route)
        self._cfg["hidden"] = list(hidden)
        save_settings(self._cfg)
        if not active:
            self._stop_tool(route)
        if route in self._rows:
            self._rows[route].set_visible_style(active)
        self._status.text = f"{'Shown' if active else 'Hidden'}: {LABELS.get(route, route)}"

    def _stop_tool(self, route):
        """A tool that is switched off must not keep working in the background
        (a Pomodoro timer would go on ringing)."""
        try:
            if self.manager and self.manager.has_screen(route):
                stop = getattr(self.manager.get_screen(route), "stop_background", None)
                if stop:
                    stop()
        except Exception:
            pass

    def set_category_visible(self, routes, visible, title):
        hidden = set(self._cfg["hidden"])
        hidden = hidden - set(routes) if visible else hidden | set(routes)
        self._cfg["hidden"] = list(hidden)
        save_settings(self._cfg)
        if not visible:
            for route in routes:
                self._stop_tool(route)
        self._refresh_list()
        self._status.text = f"{'Shown' if visible else 'Hidden'}: all of {title}."

    def _fill_custom_presets(self):
        self._custom_grid.clear_widgets()
        for name in self._cfg.get("custom_presets", {}):
            b = Button(text=name, font_size=sp(12))
            b.bind(on_release=lambda w, n=name: self.apply_custom_preset(n))
            self._custom_grid.add_widget(b)

    def apply_custom_preset(self, name):
        preset = self._cfg.get("custom_presets", {}).get(name)
        if not preset:
            return
        before = set(self._cfg["hidden"])
        presets.apply_custom(self._cfg, preset, set(default_route_order()))
        save_settings(self._cfg)
        for route in set(self._cfg["hidden"]) - before:
            self._stop_tool(route)
        self._refresh_list()
        self._status.text = f"{name}: your layout is back."

    def save_preset(self, name):
        """Keep the current layout under `name`. Returns the message to show."""
        name = presets.clean_name(name)
        if not name:
            return "Give the preset a name."
        mine = self._cfg.setdefault("custom_presets", {})
        if name not in mine and len(mine) >= presets.MAX_CUSTOM:
            return f"That is the most presets ({presets.MAX_CUSTOM}). Delete one first."
        mine[name] = presets.capture(self._cfg)
        save_settings(self._cfg)
        self._fill_custom_presets()
        return f"Saved \"{name}\": which tools are shown, their order and categories."

    def delete_preset(self, name):
        if self._cfg.get("custom_presets", {}).pop(name, None) is not None:
            save_settings(self._cfg)
            self._fill_custom_presets()
        return f"Deleted \"{name}\"."

    def _save_preset_popup(self):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        box.add_widget(wrapped_label("Saves what is hidden, the order of the tools and the "
                                     "category each is in, as it is now."))
        name = TextInput(hint_text="Name, e.g. Work", multiline=False, size_hint_y=None,
                         height=dp(42), font_size=sp(14))
        box.add_widget(name)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        save, cancel = Button(text="Save"), Button(text="Cancel")
        row.add_widget(save)
        row.add_widget(cancel)
        box.add_widget(row)
        pop = Popup(title="Save my layout", content=box, size_hint=(0.9, None), height=dp(260))

        def go(*a):
            self._status.text = self.save_preset(name.text)
            if self._status.text.startswith("Saved"):
                pop.dismiss()
        save.bind(on_release=go)
        name.bind(on_text_validate=go)
        cancel.bind(on_release=pop.dismiss)
        pop.open()

    def _delete_preset_popup(self):
        names = list(self._cfg.get("custom_presets", {}))
        if not names:
            self._status.text = "You have not saved any presets yet."
            return
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(10))
        pop = Popup(title="Delete which preset?", content=box, size_hint=(0.9, None),
                    height=dp(110 + 48 * len(names)))
        for n in names:
            b = Button(text=n, size_hint_y=None, height=dp(42))
            b.bind(on_release=lambda w, n=n: (setattr(self._status, "text",
                                                      self.delete_preset(n)), pop.dismiss()))
            box.add_widget(b)
        close = Button(text="Cancel", size_hint_y=None, height=dp(42))
        close.bind(on_release=pop.dismiss)
        box.add_widget(close)
        pop.open()

    def apply_preset(self, key, name):
        before = set(self._cfg["hidden"])
        self._cfg["hidden"] = presets.hidden_for(key, self._cfg["order"])
        save_settings(self._cfg)
        for route in set(self._cfg["hidden"]) - before:
            self._stop_tool(route)
        self._refresh_list()
        self._status.text = (f"{name}: {len(self._cfg['order']) - len(self._cfg['hidden'])} "
                             "tools shown.")

    def _move_selected(self, direction):
        if self._selected is None:
            self._status.text = "Select a screen first (click a row)."
            return
        order = self._cfg["order"]
        menu = [(r, LABELS.get(r, r)) for r in order]
        # the Dashboard shows each section in the user's order, so a move
        # means: swap with the neighbouring screen of the SAME section
        section = next(([r for r, _l in members]
                        for _k, _t, members in dash.group_menu(menu, groups_in_use())
                        if self._selected in dict(members)), [self._selected])
        k = section.index(self._selected) + direction
        if not 0 <= k < len(section):
            return
        i, j = order.index(self._selected), order.index(section[k])
        order[i], order[j] = order[j], order[i]
        self._cfg["order"] = order
        save_settings(self._cfg)
        self._refresh_list()
        self._status.text = f"Moved: {LABELS.get(self._selected, self._selected)}"

    def _toggle_descriptions(self, inst, active):
        self._cfg["tile_descriptions"] = active
        save_settings(self._cfg)
        self._status.text = ("Tools show a short description." if active
                             else "Tools show their name only.")

    def _toggle_start_collapsed(self, inst, active):
        self._cfg["start_collapsed"] = active
        save_settings(self._cfg)
        self._status.text = ("Categories will start folded." if active
                             else "Categories will start the way you left them.")

    def _move_category(self):
        if self._selected is None:
            self._status.text = "Tap a tool in the list first."
            return
        route = self._selected
        box = BoxLayout(orientation="vertical", spacing=dp(4), padding=dp(6))
        groups = groups_in_use()
        pop = Popup(title=f"Move {LABELS.get(route, route)} to...", content=box,
                    size_hint=(0.85, None), height=dp(120 + 44 * (len(groups) + 2)))
        for key, title, _r in groups + [(dash.OTHER_KEY, dash.OTHER_TITLE, [])]:
            b = Button(text=title, size_hint_y=None, height=dp(40))
            b.bind(on_release=lambda w, k=key, t=title: (pop.dismiss(), self.set_category(route, k, t)))
            box.add_widget(b)
        back = Button(text="Back to its normal category", size_hint_y=None, height=dp(40))
        back.bind(on_release=lambda w: (pop.dismiss(), self.set_category(route, None, "")))
        box.add_widget(back)
        pop.open()

    def set_category(self, route, key, title=""):
        """Put a tool in another Dashboard section (key None = back to the default)."""
        ov = dict(self._cfg.get("group_overrides") or {})
        if key is None:
            ov.pop(route, None)
        else:
            ov[route] = key
        self._cfg["group_overrides"] = ov
        save_settings(self._cfg)
        self._status.text = (f"{LABELS.get(route, route)} is back in its normal category."
                             if key is None else f"{LABELS.get(route, route)} moved to {title}.")

    def _reset_defaults(self, *a):
        self._cfg["order"]  = default_route_order()
        self._cfg["hidden"] = []
        self._cfg["group_overrides"] = {}
        self._selected = None
        save_settings(self._cfg)
        self._refresh_list()
        self._status.text = "Screen list reset to defaults."

    def _show_startup_warning(self, show):
        # the label sizes itself to its text: no text, no gap
        self._startup_warn.text = (
            "Warning: this builds every tool before the first screen shows. On a phone that "
            "added about 5 seconds to every start. 'When I open them' is almost always better."
            if show else "")

    def _set_startup(self, spinner, text):
        key = next((k for k, v in STARTUP.items() if v == text), "open")
        self._show_startup_warning(key == "all")
        self._cfg["lazy_load"] = key != "all"
        self._cfg["preload_bg"] = key == "quiet"
        save_settings(self._cfg)
        self._status.text = "Saved. Restart Srboli to apply."

    def _check_updates(self, *a):
        from screens import update_popup
        update_popup.check_now()

    def _toggle_update_check(self, inst, active):
        self._cfg["update_check"] = active
        save_settings(self._cfg)
        self._status.text = ("Srboli will look for a new version once a day." if active
                             else "Srboli no longer looks for new versions by itself.")

    def _set_helpers_auto(self, active):
        self._cfg["helpers_auto"] = bool(active)
        save_settings(self._cfg)

    def _mark_theme(self):
        from core import theme as _theme
        for key, b in self._theme_btns.items():
            b.text = _theme.PRESETS[key]["label"]
            b.background_color = (_theme.ACCENT if key == self._cfg.get("theme")
                                  else _theme.SURFACE2)

    def _custom_values(self):
        return {k: ti.text for k, ti in self._custom_in.items()}

    def _custom_preview(self):
        """Colour swatches next to the fields, and a warning for unreadable text."""
        from core import theme as _theme
        cols = {k: _theme.parse_hex(ti.text) for k, ti in self._custom_in.items()}
        for k, b in self._custom_in.items():
            c = cols[k]
            b.background_color = c or (0.5, 0.1, 0.1, 1)
            b.color = (0, 0, 0, 1) if c and _theme._lum(c) > 0.4 else (1, 1, 1, 1)
        bad = [lab for k, lab in _theme.CUSTOM_FIELDS if cols[k] is None]
        if bad:
            self._custom_msg.text = "Not a colour: " + ", ".join(bad) + " (use #rrggbb)."
        elif min(_theme.contrast(cols["TEXT"], cols["BG"]),
                 _theme.contrast(cols["TEXT"], cols["SURFACE2"])) < 3:
            self._custom_msg.text = ("Text is hard to read on those backgrounds - "
                                     "pick a lighter or darker text colour.")
        else:
            self._custom_msg.text = "Looks fine. Saved colours apply after you restart Srboli."

    def _pick_colour(self, key, label):
        from screens.color_picker import pick_color
        pick_color(label, self._custom_in[key].text,
                   lambda hx: setattr(self._custom_in[key], "text", hx))

    def _use_custom(self):
        from core import theme as _theme
        vals = self._custom_values()
        if any(_theme.parse_hex(v) is None for v in vals.values()):
            self._status.text = "Fix the colours first (use #rrggbb)."
            return False
        self._cfg["custom_colors"] = _theme.clean_custom(vals)
        self._cfg["theme"] = "custom"
        save_settings(self._cfg)
        self._mark_theme()
        self._status.text = "Custom colours saved - restart Srboli to apply."
        return True

    def _mark_look(self):
        from core import theme as _theme
        for key, b in self._look_btns.items():
            b.background_color = (_theme.ACCENT if key == self._cfg.get("look", "classic")
                                  else _theme.button_colour())

    def _set_look(self, key):
        self._cfg["look"] = key
        save_settings(self._cfg)
        self._mark_look()
        self._status.text = "Look saved - restart Srboli to apply."

    def _set_theme(self, key):
        self._cfg["theme"] = key
        save_settings(self._cfg)
        self._mark_theme()
        self._status.text = "Theme saved - restart Srboli to apply."

    def _ask_reset_all(self, *a):
        lay = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        lay.add_widget(Label(text="Reset every setting to its default?\n"
                                  "Your files and data are not touched.",
                             font_size=sp(13)))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        pop = Popup(title="Reset settings", content=lay, size_hint=(0.85, None),
                    height=dp(200))
        no = Button(text="Cancel")
        no.bind(on_release=lambda *x: pop.dismiss())
        yes = Button(text="Reset")
        yes.bind(on_release=lambda *x: (pop.dismiss(), self._reset_all()))
        row.add_widget(no)
        row.add_widget(yes)
        lay.add_widget(row)
        pop.open()

    def _reset_all(self):
        _write({})
        self._status.text = "All settings reset - restart Srboli."

    def _mark_picks(self):
        names = {"transition": TRANSITIONS, "loading_style": LOADING_STYLES}
        from core import theme as _theme
        for (key, okey), b in self._pick_btns.items():
            b.text = names[key][okey]
            b.background_color = (_theme.ACCENT if self._cfg.get(key) == okey
                                  else _theme.SURFACE2)

    def _set_pick(self, key, value):
        self._cfg[key] = value
        save_settings(self._cfg)
        self._mark_picks()
        self._status.text = "Saved - restart Srboli to apply."

    def _toggle_rounded(self, inst, active):
        self._cfg["rounded"] = active
        save_settings(self._cfg)
        self._status.text = "Rounded buttons " + ("on" if active else "off") \
            + " - restart Srboli to apply."

    def _toggle_pin_button(self, inst, active):
        from core import pin
        self._cfg["pin_button"] = active
        save_settings(self._cfg)
        for screen in (self.manager.screens if self.manager else []):
            pin.attach(screen, active)
        self._status.text = ("Every screen now has a Pin button."
                             if active else "The Pin button is off.")

    def _toggle_list_icons(self, inst, active):
        self._cfg["file_list_icons"] = active
        save_settings(self._cfg)
        self._status.text = "List icons " + ("on." if active else "off.") + " Reopen a picker to see it."

    def _toggle_thumbs(self, inst, active):
        self._cfg["file_thumbs"] = active
        save_settings(self._cfg)
        self._status.text = "File thumbnails " + ("on." if active else "off.") + " Reopen a picker to see it."

    def _toggle_preview(self, inst, active):
        self._cfg["file_preview"] = active
        save_settings(self._cfg)
        self._status.text = "File previews " + ("on." if active else "off.")

    def _toggle_hover(self, inst, active):
        self._cfg["hover_tips"] = active
        save_settings(self._cfg)
        self._status.text = "Hover messages " + ("on." if active else "off.")

    def _toggle_start_search(self, inst, active):
        self._cfg["start_search"] = active
        save_settings(self._cfg)
        self._status.text = ("The home screen now starts with the search box." if active
                             else "The home screen shows all tools again.")

    def _toggle_recent(self, inst, active):
        self._cfg["show_recent"] = active
        save_settings(self._cfg)
        self._status.text = ("The Recent row is shown on the Dashboard." if active
                             else "The Recent row is hidden.")

    def _toggle_adv_log(self, inst, active):
        self._cfg["advanced_logging"] = active
        save_settings(self._cfg)
        try:
            import core.advlog as advlog
            advlog.set_enabled(active)
            where = advlog.log_path() or "(no writable folder)"
        except Exception as e:
            where = f"(failed: {e})"
        self._status.text = ("Advanced logging ON: " + where if active
                             else "Advanced logging OFF.")

    # ── keyboard reorder (Up/Down while this screen is active) ─────────────
    def _run_device_check(self, *a):
        """core/checks/device: memory, graphics, sound, microphone, network, certificates."""
        import threading
        from app_data import get_data_dir
        from core.checks import device
        if getattr(self, "_checking", False):
            return
        self._checking = True
        self._status.text = "Checking this device..."
        # screen and graphics must be read on this thread; only the network waits
        results = device.run(get_data_dir(), online=False)

        def work():
            results.append(device.network())
            text = device.report(results)
            Clock.schedule_once(lambda dt: self._show_checks(text, "This device", None))

        threading.Thread(target=work, daemon=True).start()

    def _show_checks(self, text, title="Test results", hide="PASS"):
        from kivy.core.clipboard import Clipboard
        self._checking, self._status.text = False, ""
        lines = text.strip().splitlines()
        # what went wrong or was skipped first; passes only as a number
        shown = [l for l in lines if not (hide and l.startswith(hide))]
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        box.add_widget(TextInput(text="\n".join(shown), readonly=True, font_size=sp(12)))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        copy = Button(text="Copy full report")
        copy.bind(on_release=lambda *a: Clipboard.copy(text))
        close = Button(text="Close")
        row.add_widget(copy)
        row.add_widget(close)
        box.add_widget(row)
        pop = Popup(title=title, content=box, size_hint=(0.94, 0.8))
        close.bind(on_release=pop.dismiss)
        pop.open()

    def on_pre_enter(self, *a):
        self._finder.listen(True)

    def on_pre_leave(self, *a):
        self._finder.listen(False)

    def on_enter(self, *a):
        self._cfg = load_settings()     # the Dashboard / first-run setup may have changed it
        self._refresh_list()
        if getattr(self, "_perm_block", None) is not None:
            self._perm_block.refresh()      # the user may have just allowed something
        Window.bind(on_key_down=self._on_key)
        self._refresh_daemon_status()
        if self._autostart_cb is not None:
            self._autostart_syncing = True
            self._autostart_cb.active = autostart.is_enabled()
            self._autostart_syncing = False

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._on_key)

    # ── background service ──────────────────────────────────────────────
    def _refresh_daemon_status(self):
        self._daemon_status_lbl.text = "Checking..."
        self._daemon_status_lbl.color = (0.7, 0.7, 0.7, 1)

        def worker():
            resp = send_command("status", timeout=1.5)
            Clock.schedule_once(lambda dt: self._apply_daemon_status(resp))
        threading.Thread(target=worker, daemon=True).start()

    def _apply_daemon_status(self, resp):
        from kivy.utils import platform as _plat
        if _plat == "android":
            # The detached-process daemon is a desktop feature (Android has
            # no way to spawn it this way). Reminders are checked from inside
            # the app instead.
            self._daemon_status_lbl.text = ("Desktop only - on Android, "
                                            "reminders fire while Srboli is open")
            self._daemon_status_lbl.color = (0.75, 0.75, 0.75, 1)
            self._daemon_start_btn.disabled = True
            self._daemon_stop_btn.disabled = True
            self._daemon_refresh_btn.disabled = True
            return
        if resp and resp.get("ok"):
            uptime = _fmt_uptime(resp.get("uptime", 0))
            self._daemon_status_lbl.text = f"Running  (pid {resp.get('pid')}, up {uptime})"
            self._daemon_status_lbl.color = (0.45, 0.85, 0.45, 1)
            self._daemon_start_btn.disabled = True
            self._daemon_stop_btn.disabled = False
        else:
            self._daemon_status_lbl.text = "Not running"
            self._daemon_status_lbl.color = (0.75, 0.75, 0.75, 1)
            self._daemon_start_btn.disabled = False
            self._daemon_stop_btn.disabled = True

    def _start_daemon(self, *a):
        self._daemon_start_btn.disabled = True
        self._daemon_status_lbl.text = "Starting..."
        self._daemon_status_lbl.color = (0.7, 0.7, 0.7, 1)

        def worker():
            try:
                spawn_detached(daemon_launch_cmd())
            except Exception as e:
                msg = str(e)
                def fail(dt, msg=msg):
                    self._daemon_status_lbl.text = f"Couldn't start: {msg}"
                    self._daemon_start_btn.disabled = False
                Clock.schedule_once(fail)
                return
            # give the new process a moment to bind its socket, then
            # confirm over IPC rather than just trusting Popen succeeded
            resp = None
            for _ in range(10):
                time.sleep(0.3)
                resp = send_command("ping", timeout=1.0)
                if resp:
                    break
            Clock.schedule_once(lambda dt: self._apply_daemon_status(resp))
        threading.Thread(target=worker, daemon=True).start()

    def _stop_daemon(self, *a):
        self._daemon_stop_btn.disabled = True
        self._daemon_status_lbl.text = "Stopping..."
        self._daemon_status_lbl.color = (0.7, 0.7, 0.7, 1)

        def worker():
            send_command("stop", timeout=1.5)
            resp = None
            for _ in range(10):
                time.sleep(0.2)
                resp = send_command("ping", timeout=0.5)
                if resp is None:
                    break
            Clock.schedule_once(lambda dt: self._apply_daemon_status(resp))
        threading.Thread(target=worker, daemon=True).start()

    def _show_mcp(self, *a):
        from screens.mcp_popup import McpPopup
        McpPopup().open()

    def _show_commands(self, *a):
        from kivy.uix.popup import Popup
        from kivy.uix.textinput import TextInput
        from core import cli_docs, mcp_server
        text = TextInput(text=cli_docs.plain(mcp_server.program_line()), readonly=True, font_size=sp(13))
        text.cursor = (0, 0)
        Popup(title="Commands (select and copy what you need)", content=text,
              size_hint=(0.92, 0.9)).open()

    def _open_touch_test(self, *a):
        self._open_extra("touch_test", "screens.touch_test_screen", "TouchTestScreen")

    def _open_overlay_sandbox(self, *a):
        self._open_extra("overlay_sandbox", "screens.overlay_sandbox_screen",
                         "OverlaySandboxScreen")

    def _open_extra(self, route, module, cls):
        """Diagnostics / experiments that live in Settings, not on the Dashboard."""
        if not self.manager.has_screen(route):
            import importlib
            scr = getattr(importlib.import_module(module), cls)(name=route)
            scr.back_to = "settings"
            self.manager.add_widget(scr)
        self.manager.current = route

    def _open_service_features(self, *a):
        import core.service_config as svc_cfg
        allow = svc_cfg.load()
        layout = BoxLayout(orientation="vertical", padding=dp(10),
                           spacing=dp(8))
        intro = Label(
            text=("The service is a separate process: closing Srboli does "
                  "NOT stop it. Stop it with the Stop button in Settings, "
                  "or it ends when the computer shuts down (unless 'start "
                  "when I log in' is ticked). It is off until you start it.\n\n"
                  "Pick what a running service is allowed to do:"),
            font_size=sp(12), halign="left", valign="top",
            size_hint_y=None, height=dp(120))
        intro.bind(size=lambda i, sz: setattr(i, "text_size", (sz[0], None)))
        layout.add_widget(intro)
        boxes = {}
        for key, (title, desc) in svc_cfg.FEATURES.items():
            row = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(8))
            cb = CheckBox(active=allow.get(key, True), size_hint=(None, None),
                          size=(dp(32), dp(32)))
            boxes[key] = cb
            col = Label(text=f"[b]{title}[/b]\n{desc}", markup=True,
                        font_size=sp(12), halign="left", valign="middle")
            col.bind(size=lambda i, sz: setattr(i, "text_size", (sz[0], None)))
            row.add_widget(cb)
            row.add_widget(col)
            layout.add_widget(row)
        layout.add_widget(Label())
        save_b = Button(text="Save", size_hint_y=None, height=dp(46))
        layout.add_widget(save_b)
        popup = Popup(title="Background service features", content=layout,
                      size_hint=(0.94, 0.8))

        def _save(*_):
            ok = svc_cfg.save({k: c.active for k, c in boxes.items()})
            popup.dismiss()
            self._status.text = ("Saved." if ok else "Couldn't save.")
            threading.Thread(
                target=lambda: send_command("reload", timeout=1.0),
                daemon=True).start()
        save_b.bind(on_release=_save)
        popup.open()

    def _toggle_autostart(self, checkbox, active):
        if getattr(self, "_autostart_syncing", False):
            return          # programmatic set from on_enter, not a user click
        if active:
            ok, err = autostart.enable(daemon_launch_cmd())
        else:
            ok, err = autostart.disable()
        if not ok:
            self._autostart_syncing = True
            checkbox.active = not active     # revert the visual toggle
            self._autostart_syncing = False
            self._status.text = f"Couldn't update autostart: {err}"

    def _on_key(self, window, key, scancode, codepoint, modifiers):
        if key == 273:      # Up arrow
            self._move_selected(-1)
            return True
        if key == 274:      # Down arrow
            self._move_selected(1)
            return True
        return False
