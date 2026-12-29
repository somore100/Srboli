# Saving a page with its styles and pictures. No network. run: python3 tests/test_page_whole.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import page_save

SITE = {
    "https://s.test/a/": (b"<html><head><title>T</title><link rel=stylesheet href='css/m.css' integrity=x>"
                          b"<link rel=canonical href='/c'><style>b{background:url(/bg.png)}</style></head>"
                          b"<body><img src=\"p.png\" srcset=\"p.png 1x, big.png 2x\"><script src=app.js></script>"
                          b"<a href='x.html'>x</a><img src='gone.png'></body></html>", "text/html"),
    "https://s.test/a/css/m.css": (b"@import 'n.css'; i{background:url(../p.png)}", "text/css"),
    "https://s.test/a/css/n.css": (b"u{color:red}", "text/css"),
    "https://s.test/a/p.png": (b"P", "image/png"), "https://s.test/a/big.png": (b"B", "image/png"),
    "https://s.test/bg.png": (b"G", "image/png"), "https://s.test/a/app.js": (b"1", "application/javascript"),
}


class Reply(io.BytesIO):
    def __init__(self, body, kind):
        super().__init__(body)
        self.headers = {"Content-Type": kind}


def opener(request, timeout=0):
    if request.full_url not in SITE:
        raise OSError("404")
    return Reply(*SITE[request.full_url])


with tempfile.TemporaryDirectory() as tmp:
    path, got, missed = page_save.save_whole_page("https://s.test/a/", tmp, opener)
    text = open(path, encoding="utf-8").read()
    assert (got, missed) == (6, 1), (got, missed, sorted(os.listdir(tmp + "/T_files")))
    assert 'href="T_files/m.css"' in text and "integrity" not in text, text
    assert 'src="T_files/p.png"' in text and "T_files/big.png 2x" in text, text
    assert 'url("T_files/bg.png")' in text and 'src="T_files/app.js"' in text
    assert "href='/c'" in text and "href='x.html'" in text           # ordinary links untouched
    assert 'src="https://s.test/a/gone.png"' in text                 # still works online
    css = open(tmp + "/T_files/m.css").read()
    assert '@import "n.css"' in css and 'url("p.png")' in css, css
print("whole page OK")
