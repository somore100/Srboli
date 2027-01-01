# screens/mcp_popup.py - "AI apps (MCP)": switch AI access on or off, choose what the AI
# may do, and copy the setup for the AI app. Rules: core/mcp_server.py. Computers only.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io
import os

from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import cli, mcp_server as mcp
from core import theme


def _text(text, size=13, color=None):
    label = Label(text=text, font_size=sp(size), size_hint_y=None, halign="left", valign="middle")
    if color:
        label.color = color
    label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
               texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return label


def _button(text, on_press, height=42, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(height), font_size=sp(13), **kw)
    b.bind(on_release=lambda *a: on_press())
    return b


class McpPopup(Popup):
    def __init__(self, **kw):
        self.advanced = False
        self.note = ""
        self.checks = {}
        self.column = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6),
                                padding=dp(6))
        self.column.bind(minimum_height=self.column.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.column)
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(scroll)
        box.add_widget(_button("Close", self.dismiss))
        super().__init__(title="AI apps (MCP)", content=box, size_hint=(0.92, 0.9), **kw)
        self.refresh()

    def _check(self, key, text, active, on_change):
        row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(8))
        box = CheckBox(active=active, size_hint_x=None, width=dp(30))
        box.bind(active=lambda w, v: (on_change(v), self.refresh()))
        row.add_widget(box)
        label = Label(text=text, font_size=sp(13), halign="left", valign="middle",
                      shorten=True)
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
        row.add_widget(label)
        self.checks[key] = box
        self.column.add_widget(row)

    def refresh(self):
        cfg = mcp.load_config()
        self.checks = {}
        self.column.clear_widgets()
        add = self.column.add_widget
        add(_text("Lets an AI app on this computer (Claude Desktop, Claude Code and others) "
                  "use some of Srboli's tools. Nothing is ever deleted or replaced, and the "
                  "AI cannot change these settings.", 12, theme.MUTED))
        self._check("enabled", "AI access is on", cfg["enabled"],
                    lambda v: self._save(enabled=v))
        if not cfg["enabled"]:
            return

        add(_text("Folders it may look in", 14))
        if not cfg["folders"]:
            add(_text("None yet: tools that work on files are refused.", 12, theme.MUTED))
        for folder in cfg["folders"]:
            row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
            label = Label(text=folder, font_size=sp(12), halign="left", valign="middle",
                          shorten=True, shorten_from="left")
            label.bind(size=lambda w, v: setattr(w, "text_size", v))
            row.add_widget(label)
            remove = Button(text="Remove", size_hint_x=None, width=dp(80), font_size=sp(12))
            remove.bind(on_release=lambda w, f=folder: self.remove_folder(f))
            row.add_widget(remove)
            add(row)
        add(_button("Add a folder...", self.pick, 38))
        if self.note:
            add(_text(self.note, 12, theme.MUTED))

        add(_text("What it may do", 14))
        read = mcp._readonly_names()
        write = sorted(n for n, c in mcp.ai_commands().items() if c["writes"])
        self._check("read", "Read and check files (changes nothing)",
                    set(read) <= set(cfg["commands"]), lambda v: self.allow(read, v))
        self._check("write", "Also make new files",
                    cfg["allow_writes"] and set(write) <= set(cfg["commands"]),
                    lambda v: self.allow(write, v, writes=v))
        add(_button("Hide advanced" if self.advanced else "Advanced: choose each tool",
                    self.toggle_advanced, 36))
        if self.advanced:
            offered = mcp.offered(cfg)
            for name in read + write:
                self._check(name, name + (" (makes files)" if name in write else ""),
                            name in offered,
                            lambda v, n=name, w=name in write:
                            self.allow([n], v, writes=True if v and w else None))

        add(_text("Then add Srboli to the AI app", 14))
        add(_text(mcp.setup_text(), 12, theme.MUTED))
        add(_button("Copy setup", self.copy, 38))

    def _save(self, **changes):
        cfg = mcp.load_config()
        cfg.update(changes)
        try:
            mcp.save_config(cfg)
        except OSError as e:
            self.note = f"Could not save: {e}"

    def allow(self, names, on, writes=None):
        cfg = mcp.load_config()
        if writes and not cfg["allow_writes"]:
            # switching writing on must not bring back tools ticked earlier and not shown now
            cfg["commands"] = [c for c in cfg["commands"]
                               if not mcp.ai_commands().get(c, {}).get("writes")]
        have = set(cfg["commands"])
        commands = sorted(have | set(names) if on else have - set(names))
        self._save(commands=commands,
                   allow_writes=cfg["allow_writes"] if writes is None else writes)

    def toggle_advanced(self):
        self.advanced = not self.advanced
        self.refresh()

    def pick(self):
        from screens.backup_screen import pick_folder
        pick_folder("A folder the AI may look in", os.path.expanduser("~"), self.add_folder)

    def add_folder(self, folder):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["mcp-allow-folder", "--", folder], out=out, err=err)
        self.note = (err.getvalue() or out.getvalue()).strip() if code else ""
        self.refresh()

    def remove_folder(self, folder):
        self._save(folders=[f for f in mcp.load_config()["folders"] if f != folder])
        self.refresh()

    def copy(self):
        Clipboard.copy(mcp.setup_text())
        self.note = "Copied."
        self.refresh()
