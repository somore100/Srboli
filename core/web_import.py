# core/web_import.py - read one web page into what a Knowledge Index entry holds: a title,
# the text, "label: value" facts from its info box, and picture links. One page per call,
# only the page the person asked for.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import http.client
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

MAX_PAGE = 10 * 1024 * 1024
MAX_PICTURE = 20 * 1024 * 1024
MAX_TEXT = 30000
MAX_PICTURES = 8
AGENT = {"User-Agent": "Srboli"}

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
         "source", "track", "wbr"}
_SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form",
              "button", "select", "svg", "template", "iframe"}
# wiki furniture: edit links, footnote numbers, contents lists, navigation boxes, ads
_SKIP_CLASSES = {"mw-editsection", "reference", "references", "reflist", "navbox", "toc",
                 "mw-jump-link", "noprint", "catlinks", "printfooter", "advertisement",
                 "wikia-ad", "page-footer", "hatnote", "page-rate-widget-box",
                 "footer-wikiwalk-nav"}
_SKIP_IDS = {"toc", "header", "footer", "sidebar", "side-bar", "top-bar", "login-status"}
_MAIN_IDS = {"mw-content-text", "page-content"}      # MediaWiki, Wikidot
_BLOCKS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
           "tr", "table", "ul", "ol", "pre", "blockquote", "br", "dt", "dd", "figcaption",
           "figure", "main", "body"}
_TEXT_BLOCKS = {"p", "li", "h2", "h3", "h4", "pre", "blockquote", "dd", "dt"}


class WebError(Exception):
    pass


def clean_url(url):
    url = url.strip()
    if url and "://" not in url:
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or " " in parts.netloc:
        raise WebError("Paste a web link, like https://example.com/page")
    # links copied with letters outside ASCII still have to be sendable
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc,
                                    urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=-._~"),
                                    urllib.parse.quote(parts.query, safe="/%:@!$&'()*+,;=?-._~"),
                                    ""))


def _get(url, limit, opener):
    """(bytes, content type, charset, address after redirects)."""
    try:
        with opener(urllib.request.Request(url, headers=AGENT), timeout=30) as reply:
            kind = reply.headers.get("Content-Type", "").lower()
            body = reply.read(limit + 1)
            final = reply.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise WebError(f"The site refused ({e.code}). Some sites don't let apps "
                           "read their pages.")
        raise WebError(f"The site answered {e.code} {e.reason}.")
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise WebError(f"Couldn't reach it: {getattr(e, 'reason', e)}")
    if len(body) > limit:
        raise WebError("That is too big to take.")
    found = re.search(r"charset=([\w-]+)", kind)
    return body, kind.split(";")[0].strip(), found[1] if found else "", final


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []                     # (tag, set of marks)
        self.title, self.meta = [], {}
        self.blocks = []                    # (tag, text, inside the main content)
        self.facts, self.pictures = [], []  # [label, value], (url, inside the content)
        self._buf, self._kind = [], "p"
        self._row = []                      # cells of the table row being read
        self._label = self._value = self._cell = None

    def _inside(self, mark):
        return any(mark in marks for _t, marks in self.stack)

    def _flush(self, kind="p"):
        text = " ".join("".join(self._buf).split())
        self._buf = []
        if text:
            self.blocks.append((self._kind, text, self._inside("main")))
        self._kind = kind

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        classes = set(a.get("class", "").split())
        marks = set()
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key:
                self.meta[key.lower()] = a.get("content", "")
        # wikis put the info box in an <aside>: that one is wanted
        if (tag in _SKIP_TAGS and "portable-infobox" not in classes) or classes & _SKIP_CLASSES or a.get("id") in _SKIP_IDS \
                or "display:none" in a.get("style", "").replace(" ", ""):
            marks.add("skip")
        skipping = "skip" in marks or self._inside("skip")
        if not skipping:
            if tag in ("main", "article") or a.get("id") in _MAIN_IDS \
                    or "mw-parser-output" in classes:
                marks.add("main")
            if "infobox" in classes or "portable-infobox" in classes:
                marks.add("box")
            if tag == "img":
                self._picture(a)
            elif tag == "tr":
                self._row = []
            elif tag in ("th", "td"):
                self._cell = []
            if "pi-data-label" in classes:
                self._label, marks = [], marks | {"label"}
            if "pi-data-value" in classes:
                self._value, marks = [], marks | {"value"}
        if tag in _BLOCKS and not skipping and self._cell is None:
            self._flush(tag if tag in _TEXT_BLOCKS else
                        self._kind if tag == "br" else "p")
        if tag in ("th", "td", "br") and self._cell:
            self._cell.append(" ")
        if tag not in _VOID:
            self.stack.append((tag, marks))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                break
        else:
            return
        closed = self.stack[i:]
        if not self._inside("skip"):
            marks = closed[0][1]
            if "label" in marks and self._label is not None:
                self._row = [" ".join("".join(self._label).split())]
                self._label = None
            if "value" in marks and self._value is not None:
                self._fact(self._row[:1] + [" ".join("".join(self._value).split())])
                self._row, self._value = [], None
            if tag in ("th", "td") and self._cell is not None:
                self._row.append(" ".join("".join(self._cell).split()))
                self._cell = None
            if tag == "tr":
                if len(self._row) == 2 and self._inside("box"):
                    self._fact(self._row)
                elif self._row and not self._inside("box") and self._inside("main"):
                    self.blocks.append(("li", " | ".join(c for c in self._row if c), True))
                self._row = []
            if tag in _BLOCKS and self._cell is None:
                self._flush()
        del self.stack[i:]

    def _fact(self, pair):
        if len(pair) == 2 and all(pair) and len(pair[0]) <= 60 and len(self.facts) < 30:
            self.facts.append((pair[0].rstrip(": "), pair[1][:500]))

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == "title":
            self.title.append(data)
            return
        if self._inside("skip"):
            return
        if self._label is not None and self._inside("label"):
            self._label.append(data)
        elif self._value is not None and self._inside("value"):
            self._value.append(data)
        elif self._cell is not None:
            self._cell.append(data)
        elif not self._inside("box"):
            self._buf.append(data)

    def _picture(self, a):
        src = a.get("data-src") or a.get("src") or ""
        if not src or src.startswith("data:") or src.split("?")[0].lower().endswith(".svg"):
            return
        for side in ("width", "height"):       # icons and tracking dots
            if a.get(side, "").isdigit() and int(a[side]) < 90:
                return
        self.pictures.append((src, self._inside("main") or self._inside("box")))


def parse(page, url):
    """{"title", "text", "facts": [(label, value)], "pictures": [url], "source"}."""
    r = _Reader()
    r.feed(page)
    r.close()
    r._flush()
    title = (r.meta.get("og:title") or "".join(r.title) or
             next((t for kind, t, _m in r.blocks if kind == "h1"), ""))
    title = " ".join(title.split())
    title = re.split(r"\s+(?:\||-|–|—)\s+", title)[0][:200] or urllib.parse.urlsplit(url).netloc

    main = [(k, t) for k, t, inside in r.blocks if inside]
    if sum(len(t) for _k, t in main) < 200:         # no marked content area: take it all
        main = [(k, t) for k, t, _m in r.blocks]
    out = []
    for kind, text in main:
        if kind == "h1" or (kind == "li" and len(text) < 2) or (out and out[-1] == text):
            continue
        if kind == "li":
            out.append("- " + text)
        elif kind in ("h2", "h3", "h4"):
            out.append(text.upper())
        else:
            out.append(text)
    text = "\n\n".join(out)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT].rsplit("\n\n", 1)[0] + "\n\n[cut short]"

    inside = [s for s, m in r.pictures if m] or [s for s, _m in r.pictures]
    pictures = []
    for src in [r.meta.get("og:image", "")] + inside:
        if src:
            full = urllib.parse.urljoin(url, src)
            if full.startswith(("http://", "https://")) and full not in pictures:
                pictures.append(full)
    return {"title": title, "text": text, "facts": r.facts,
            "pictures": pictures[:MAX_PICTURES], "source": url}


def fetch(url, opener=urllib.request.urlopen):
    """The page at `url`, read. WebError says why not."""
    body, kind, charset, final = _get(clean_url(url), MAX_PAGE, opener)
    if kind and kind not in ("text/html", "application/xhtml+xml", "text/plain"):
        raise WebError(f"That is not a web page but {kind}.")
    if not charset:
        found = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4000], re.I)
        charset = found[1].decode() if found else "utf-8"
    try:
        page = body.decode(charset, "replace")
    except LookupError:
        page = body.decode("utf-8", "replace")
    if kind == "text/plain":
        name = urllib.parse.unquote(urllib.parse.urlsplit(final).path.rsplit("/", 1)[-1])
        found = {"title": name or "Page", "text": page[:MAX_TEXT], "facts": [],
                 "pictures": [], "source": final}
    else:
        found = parse(page, final)
    if not found["text"].strip() and not found["facts"]:
        raise WebError("Nothing readable on that page. It may only fill in with scripts.")
    return found


def fetch_pictures(urls, folder, opener=urllib.request.urlopen):
    """Download the pictures that can be had into `folder`; -> their paths."""
    from PIL import Image
    paths = []
    for n, url in enumerate(urls):
        try:
            body = _get(clean_url(url), MAX_PICTURE, opener)[0]
            path = os.path.join(folder, f"{n}.img")
            with open(path, "wb") as f:
                f.write(body)
            with Image.open(path) as im:
                if min(im.size) < 90:          # a dot or an icon
                    continue
            paths.append(path)
        except (WebError, OSError, ValueError, Image.DecompressionBombError) as e:
            print(f"Web import: picture skipped: {e}")
    return paths


def match_fields(fields, facts):
    """Values for the index's own fields, where the page uses the same label."""
    found = {label.strip().lower(): value for label, value in reversed(facts)}
    return {f: found.get(f.lower(), "") for f in fields}
