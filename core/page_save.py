# core/page_save.py - save a web page: its HTML alone, or with the stylesheets, scripts,
# pictures and fonts it links to, so it looks right offline. Nothing that scripts would
# only add later in a browser is there.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import html
import os
import re
import urllib.parse
import urllib.request

from core.open_with_core import unique_path

MAX_BYTES = 20 * 1024 * 1024
TYPES = ("text/", "application/xhtml", "application/xml", "application/json")


class PageError(Exception):
    pass


def file_name(url, body):
    """From the page's title, else from the address."""
    found = re.search(rb"<title[^>]*>(.*?)</title>", body[:200000], re.I | re.S)
    name = html.unescape(found[1].decode("utf-8", "replace")) if found else ""
    if not name.strip():
        parts = urllib.parse.urlparse(url)
        name = (parts.netloc + parts.path).strip("/").replace("/", " ")
    name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).split())
    return (name.strip(". ")[:80] or "page") + ".html"


def save_page(url, folder, opener=urllib.request.urlopen):
    """-> path of the saved file. Raises PageError."""
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise PageError("Give a link that starts with http:// or https://")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with opener(request, timeout=30) as reply:
            kind = reply.headers.get("Content-Type", "text/html").lower()
            if not kind.startswith(TYPES):
                raise PageError(f"That is not a web page but {kind.split(';')[0]}.")
            body = reply.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise PageError("That page is too big (over 20 MB).")
        path = unique_path(folder, file_name(url, body))
        with open(path, "xb") as f:
            f.write(body)
    except (OSError, ValueError) as e:
        raise PageError(f"Couldn't save the page: {e}")
    return path


# ---- with its styles and pictures ------------------------------------------
MAX_FILES = 300
MAX_TOTAL = 150 * 1024 * 1024
_TAG = re.compile(r"<(link|script|img|source|video|base)\b[^>]*>", re.I)
_ATTR = re.compile(r"""(\s)(src|href|poster|srcset|data-src)(\s*=\s*)("[^"]*"|'[^']*'|[^\s>]+)""", re.I)
_CSS_URL = re.compile(r"""(url\(\s*)("[^"]*"|'[^']*'|[^)\s]+)(\s*\))|(@import\s+)("[^"]*"|'[^']*')""", re.I)
_EXT = {"text/css": ".css", "javascript": ".js", "image/png": ".png", "image/jpeg": ".jpg",
        "image/svg": ".svg", "image/webp": ".webp", "image/gif": ".gif", "font/woff2": ".woff2"}


class _Files:
    """The linked files of one page, fetched once each into `folder`."""

    def __init__(self, folder, opener, progress):
        self.folder, self.opener, self.progress = folder, opener, progress
        self.names, self.taken, self.total, self.missed = {}, set(), 0, 0

    def get(self, url, base, depth=0):
        """The local file name for `url` as written in `base`, or "" to leave it alone."""
        url = url.strip()
        if not url or url.startswith(("#", "data:", "mailto:", "javascript:", "about:")):
            return ""
        full, _, fragment = urllib.parse.urljoin(base, url).partition("#")
        if urllib.parse.urlparse(full).scheme not in ("http", "https"):
            return ""
        if full not in self.names:
            self.names[full] = ""
            if len(self.taken) >= MAX_FILES or self.total >= MAX_TOTAL or depth > 3:
                self.missed += 1
                return ""
            try:
                request = urllib.request.Request(full, headers={"User-Agent": "Mozilla/5.0"})
                with self.opener(request, timeout=20) as reply:
                    kind = reply.headers.get("Content-Type", "").lower()
                    body = reply.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError("too big")
            except (OSError, ValueError):
                self.missed += 1
                return ""
            name = self.name_for(full, kind)
            if name.endswith(".css"):
                body = self.css(body.decode("utf-8", "surrogateescape"), full, "", depth + 1) \
                    .encode("utf-8", "surrogateescape")
            os.makedirs(self.folder, exist_ok=True)
            with open(os.path.join(self.folder, name), "wb") as f:
                f.write(body)
            self.total += len(body)
            self.names[full] = name
            self.progress(len(self.taken))
        name = self.names[full]
        return name + ("#" + fragment if name and fragment else "")

    def name_for(self, url, kind):
        leaf = urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1])
        stem, ext = os.path.splitext(re.sub(r"[^\w.-]+", "_", leaf).strip("._"))
        ext = next((e for k, e in _EXT.items() if k in kind), ext.lower()[:8])
        stem = stem[:50] or "file"
        name, n = stem + ext, 2
        while name.lower() in self.taken:
            name, n = f"{stem}-{n}{ext}", n + 1
        self.taken.add(name.lower())
        return name

    def css(self, text, base, prefix, depth=0):
        def swap(m):
            start, raw, end = (m[1], m[2], m[3]) if m[1] else (m[4], m[5], "")
            url = raw.strip("\"'")
            name = self.get(url, base, depth)
            if name:
                return f'{start}"{prefix}{name}"{end}'
            if url.startswith(("data:", "#")):
                return m[0]
            return f'{start}"{urllib.parse.urljoin(base, url)}"{end}'     # still works online
        return _CSS_URL.sub(swap, text)


def save_whole_page(url, folder, opener=urllib.request.urlopen, progress=lambda n: None):
    """-> (path of the .html, files saved beside it, files that could not be had)."""
    path = save_page(url, folder, opener)
    stem = os.path.splitext(os.path.basename(path))[0]
    files_name = stem + "_files"
    files = _Files(os.path.join(folder, files_name), opener, progress)
    with open(path, "rb") as f:
        text = f.read().decode("utf-8", "surrogateescape")
    base = url
    found = re.search(r"""<base\b[^>]*\shref\s*=\s*["']([^"']+)""", text, re.I)
    if found:
        base = urllib.parse.urljoin(url, html.unescape(found[1]))
    prefix = urllib.parse.quote(files_name) + "/"

    def local(value):
        name = files.get(value, base)
        return prefix + name if name else urllib.parse.urljoin(base, value)

    def tag(m):
        whole, kind = m[0], m[1].lower()
        if kind == "base":
            return ""
        rel = re.search(r"""\srel\s*=\s*["']?([^"'>]+)""", whole, re.I)
        if kind == "link" and not (rel and re.search(r"stylesheet|icon|preload", rel[1], re.I)):
            return whole

        def attr(a):
            space, name, eq, raw = a[1], a[2].lower(), a[3], a[4]
            value = html.unescape(raw.strip("\"'"))
            if name == "srcset":
                parts = [p.split() for p in value.split(",") if p.strip()]
                value = ", ".join(" ".join([local(p[0])] + p[1:]) for p in parts)
            elif (name == "src" and kind in ("video", "source")) or value.startswith(("data:", "#")):
                return a[0]                     # videos are what the other button is for
            else:
                value = local(value)
            return f'{space}{name}{eq}"{html.escape(value)}"'
        whole = re.sub(r"""\s(integrity|crossorigin)(\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""", "", whole, flags=re.I)
        return _ATTR.sub(attr, whole)

    text = _TAG.sub(tag, text)
    text = re.sub(r"(<style\b[^>]*>)(.*?)(</style>)",
                  lambda m: m[1] + files.css(m[2], base, prefix) + m[3], text, flags=re.I | re.S)
    text = re.sub(r'(\sstyle=")([^"]*url\([^"]*)(")',
                  lambda m: m[1] + files.css(html.unescape(m[2]), base, prefix).replace('"', "'") + m[3],
                  text, flags=re.I)
    with open(path, "wb") as f:
        f.write(text.encode("utf-8", "surrogateescape"))
    return path, len(files.taken), files.missed
