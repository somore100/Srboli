# core/stats_overlay.py - how to start System Stats' little always-on-top window. It is
# a process of its own (Kivy allows one window). No Kivy here.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys


def command():
    """`Srboli --overlay`. A packaged build has no separate Python to run a script with,
    and from source it goes the same way, so a test from source tries what users run."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--overlay"]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, os.path.join(root, "main.py"), "--overlay"]
