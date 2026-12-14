# core/page_save.py - save a web page's HTML to a file. Only the page itself:
# not its pictures, and nothing that scripts would add in a browser.
import html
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
