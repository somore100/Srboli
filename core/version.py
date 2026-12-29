# core/version.py - the ONE place the app version lives.
# Bump it every build: it is shown on the dashboard footer and must match
# `version =` in buildozer.spec (Android derives its versionCode from that,
# and a higher versionCode is what lets a new APK install over the old one).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
VERSION = "6.1.1"
APP_NAME = "Srboli"


def build_id():
    """The short commit this copy was built from, or "" when unknown. Test builds share a
    version number, so this is how to tell which one is installed."""
    from core.build_info import BUILD
    if BUILD:
        return BUILD
    try:
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        head = os.path.join(root, ".git", "HEAD")
        with open(head, encoding="utf-8") as f:
            ref = f.read().strip()
        if ref.startswith("ref: "):
            with open(os.path.join(root, ".git", *ref[5:].split("/")), encoding="utf-8") as f:
                ref = f.read().strip()
        return ref[:7]
    except OSError:
        return ""


def full_version():
    """"5.80 (abc1234)" for footers and reports."""
    build = build_id()
    return f"{VERSION} ({build})" if build else VERSION
