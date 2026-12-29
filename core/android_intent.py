# core/android_intent.py - receive "Open with Srboli" / "Share to Srboli" on
# Android. Everything touching jnius lives here and is guarded: off Android (or
# on any error) install() does nothing and the app is unaffected.
#
# The other app gives us a content:// address, not a file, so the content is
# copied (java/.../SharedCopy.java) into the app's cache folder, the tool gets that copy
# (the original is never modified). Cache copies are cleared by "Clear cache".
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import mimetypes
import os
import shutil

from core import open_with_core as core

_MAX_COPY = 200 * 1024 * 1024        # always allowed; more when there is room


def _original(activity, uri, size):
    """The file behind a content:// address, when Srboli may read it itself."""
    try:
        opened = activity.getContentResolver().openFileDescriptor(uri, "r")
        try:
            path = core.storage_path(os.readlink(f"/proc/self/fd/{opened.getFd()}"))
        finally:
            opened.close()
        if path and os.path.isfile(path) and os.access(path, os.R_OK) \
                and (not size or os.path.getsize(path) == size):
            return path
    except Exception:
        pass
    return ""


def _describe(activity, uri):
    """(file name, size in bytes or 0) as the app that shares it tells them."""
    name, size = None, 0
    try:
        cur = activity.getContentResolver().query(uri, None, None, None, None)
        if cur is not None:
            try:
                if cur.moveToFirst():
                    at = cur.getColumnIndex("_display_name")
                    if at >= 0:
                        name = cur.getString(at)
                    at = cur.getColumnIndex("_size")
                    if at >= 0:
                        size = int(cur.getLong(at))
            finally:
                cur.close()
    except Exception:
        pass
    return name or uri.getLastPathSegment() or "shared_file", size


def _as_uri(thing):
    """getParcelableExtra hands back "some Parcelable", which Java methods that want an
    address refuse: say what it is. (Without this, "Share" opened Srboli and nothing else.)"""
    from jnius import autoclass, cast
    autoclass("android.net.Uri")
    return cast("android.net.Uri", thing)


def read_intent(intent, activity):
    """What an Android Intent carries, or None. A file behind a content:// address comes
    back as {"kind": "content", "uri": ..., "mime": ...}: it still has to be copied."""
    if intent is None:
        return None
    action = intent.getAction()
    mime = intent.getType() or ""
    if action == "android.intent.action.VIEW":
        uri = intent.getData()
        if uri is None:
            return None
        if uri.getScheme() == "file":
            path = uri.getPath()
            return {"kind": "file", "path": path, "name": os.path.basename(path), "mime": mime}
        found = {"kind": "content", "uri": uri, "mime": mime}
        try:   # set by the overlay player's "Open in Srboli"
            found["from_overlay"] = bool(intent.getBooleanExtra("srboli_from_overlay", False))
        except Exception:
            pass
        return found
    if action == "android.intent.action.SEND_MULTIPLE":
        streams = intent.getParcelableArrayListExtra("android.intent.extra.STREAM")
        uris = [_as_uri(streams.get(i)) for i in range(streams.size())] if streams else []
        return {"kind": "content", "uri": uris[0], "uris": uris, "mime": mime} if uris else None
    if action == "android.intent.action.SEND":
        stream = intent.getParcelableExtra("android.intent.extra.STREAM")
        if stream is not None:
            return {"kind": "content", "uri": _as_uri(stream), "mime": mime}
        text = intent.getStringExtra("android.intent.extra.TEXT")
        if not text:                        # some apps send text with formatting
            styled = intent.getCharSequenceExtra("android.intent.extra.TEXT")
            text = styled.toString() if styled is not None else None
        if text:
            return {"kind": "text", "text": text}
    return None


def cancel():
    """Stop the copy that is going on."""
    if "ANDROID_ARGUMENT" in os.environ:
        from jnius import autoclass
        autoclass("org.somore100.srboli.SharedCopy").stop()


def install(callback, on_error=None, on_copy=None):
    """Call callback(item) for the intent that started the app and for every later one,
    on Kivy's thread. A shared file is copied on a Java thread of its own, so a long
    video doesn't freeze the screen: on_copy(name, copied, total) while that goes on,
    then on_copy(None, 0, 0). Returns True if hooked up (Android only)."""
    if "ANDROID_ARGUMENT" not in os.environ:
        return False
    try:
        from android import activity as android_activity
        from jnius import autoclass
        from kivy.clock import Clock
        import app_data
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        copier = autoclass("org.somore100.srboli.SharedCopy")
        watching = []

        def fail(why):
            if on_error:
                on_error(why)

        def copy(found):
            """Fetch what was shared, one file after another, then hand it over."""
            uris = list(found.get("uris") or [found["uri"]])
            queue, got, failed = list(uris), [], []
            while watching:
                watching.pop().cancel()         # a newer share replaces the one being copied

            def finish():
                if on_copy:
                    on_copy(None, 0, 0)
                if got:
                    name = os.path.basename(got[0])
                    mime = found["mime"] if len(uris) == 1 else \
                        mimetypes.guess_type(name)[0] or ""
                    item = {"kind": "file", "path": got[0], "name": name, "mime": mime,
                            "from_overlay": found.get("from_overlay", False)}
                    if len(got) > 1:
                        item["more"] = got[1:]
                    callback(item)
                if failed:
                    fail(failed[0] if len(uris) == 1 else
                         f"{len(failed)} of {len(uris)} files: {failed[0]}")

            def following():
                while queue:
                    uri = queue.pop(0)
                    name, total = _describe(act, uri)
                    mime = found["mime"] if len(uris) == 1 else \
                        mimetypes.guess_type(name)[0] or ""
                    if core.wants_original(name, mime, total, _MAX_COPY):
                        path = _original(act, uri, total)
                        if path:
                            copier.stop()
                            got.append(path)
                            continue
                    folder = app_data.subdir(os.path.join("cache", "open_with"))
                    dest = core.unique_path(folder, name)
                    copier.start(act, uri, dest,
                                 core.copy_limit(shutil.disk_usage(folder).free, _MAX_COPY))
                    return watch(dest, total)
                finish()

            def watch(dest, total):
                def look(dt):
                    state = str(copier.state())
                    if state == "copying":
                        if on_copy:
                            on_copy(os.path.basename(dest), copier.copied(), total)
                        return True
                    del watching[:]
                    if state == "stopped":              # Cancel: nothing is opened
                        if on_copy:
                            on_copy(None, 0, 0)
                        return False
                    (got if state == "done" else failed).append(
                        dest if state == "done" else state)
                    following()
                    return False
                watching.append(Clock.schedule_interval(look, 0.2))

            following()

        def receive(intent):
            try:
                item = read_intent(intent, act)
                if item and item["kind"] == "content":
                    copy(item)
                elif item:
                    callback(item)
            except Exception as e:
                fail(str(e))

        # Android calls this on its own screen thread, where Kivy must not be touched
        android_activity.bind(
            on_new_intent=lambda intent: Clock.schedule_once(lambda dt: receive(intent)))
        receive(act.getIntent())
        return True
    except Exception as e:
        if on_error:
            on_error(str(e))
        return False
