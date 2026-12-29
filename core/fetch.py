# core/fetch.py - download one file to disk, checked against its SHA-256.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import urllib.request


class FetchError(Exception):
    pass


def fetch(url, path, sha256="", progress=None, cancelled=lambda: False):
    """progress(done_bytes, total_bytes). Raises FetchError or OSError; the
    caller removes `path` when it is done with it."""
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=30) as reply, open(path, "wb") as out:
        total = int(reply.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled():
                raise FetchError("Download cancelled.")
            block = reply.read(1 << 16)
            if not block:
                break
            out.write(block)
            digest.update(block)
            done += len(block)
            if progress:
                progress(done, total)
    if sha256 and digest.hexdigest() != sha256:
        raise FetchError("The download is damaged or was changed. Try again.")
