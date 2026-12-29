# core/hardware_core.py - what the keyboard test remembers. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
class Keys:
    """Which keys are down now, the most ever down together, and every key seen."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.held, self.seen, self.most, self.most_keys = [], [], 0, []

    def down(self, name):
        if name not in self.held:           # a held key repeats: count it once
            self.held.append(name)
        if name not in self.seen:
            self.seen.append(name)
        if len(self.held) > self.most:
            self.most, self.most_keys = len(self.held), list(self.held)

    def up(self, name):
        if name in self.held:
            self.held.remove(name)


# plain colours that show a stuck or dead pixel
COLOURS = (("White", (1, 1, 1)), ("Black", (0, 0, 0)), ("Red", (1, 0, 0)),
           ("Green", (0, 1, 0)), ("Blue", (0, 0, 1)), ("Grey", (0.5, 0.5, 0.5)))
