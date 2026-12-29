# tests/test_small_tools.py - python3 tests/test_small_tools.py
# The Encode, Tokens and Link tools and the network checks. No Kivy, no internet.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime, http.server, os, socket, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import encode_core as e, link_check as link, network_core as net
from core.text_workbench_core import TextError


def fails(fn, *a):
    try:
        fn(*a)
    except TextError as err:
        return str(err)
    raise AssertionError(f"{fn.__name__}{a} did not fail")


# every kind goes there and back
sample = 'Héllo "you" & <me> 😀\nline two\\end'
for kind in e.KINDS:
    assert e.convert(kind, e.convert(kind, sample), decode=True) == sample, kind
assert e.convert("base64", "hi") == "aGk="
assert e.convert("hex", "0x68,0x69", decode=True) == "hi"
assert e.convert("escape", "\\ud83d\\ude00", decode=True) == "😀"
assert "Base64" in fails(e.convert, "base64", "not base64!", True)
assert "not text" in fails(e.convert, "base64", "//79", True)

# JWT: header {"alg":"none"}, contents {"sub":"a","exp":0}
token = "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJhIiwiZXhwIjowfQ."
out = e.jwt_report(token, now=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc))
assert '"sub": "a"' in out and "NOT checked" in out and "EXPIRED" in out and "WARNING" in out
assert "three parts" in fails(e.jwt_report, "hello")
assert "not a JWT" in fails(e.jwt_report, "aa.bb.cc")
assert "encrypted" in fails(e.jwt_report, "a.b.c.d.e")

assert e.estimate_tokens("") == 0 and e.estimate_tokens("abcd" * 100) == 100
assert "does not fit" in e.token_report("word " * 4000, "1k")
assert "128,000" in e.token_report("hi", "128k")
fails(e.token_report, "hi", "big")

# links
def warns(url):
    return " ".join(link.check(url)[1])

assert link.check("https://example.com/page") == ("example.com", [])
assert "not the site" in warns("https://paypal.com@evil.example/login")
assert link.check("https://paypal.com@evil.example/login")[0] == "evil.example"
assert "number" in warns("http://192.168.1.5/") and "Not encrypted" in warns("http://192.168.1.5/")
assert "number" in warns("https://3232235777/")
assert "Alphabets are mixed" in warns("https://p\u0430ypal.com/")
assert "outside A-Z" in warns("https://xn--mnchen-3ya.de/")
assert "shortener" in warns("bit.ly/abc")
assert "END: evil.xyz" in warns("https://paypal.com.evil.xyz/")
assert "another link" in warns("https://a.example/r?to=https%3A%2F%2Fb.example")
assert "installer" in warns("https://a.example/setup.exe")
assert "port" in warns("https://a.example:8444/")
assert "Don't open" in warns("javascript:alert(1)")
assert "broken" in warns("https://a.example:99999/")
assert link.find_links("go to https://a.example/x. Or www.b.example, ok") == [
    "https://a.example/x", "www.b.example"]
assert "does not mean a link is safe" in link.report("https://example.com")
fails(link.report, "just some words")

# network checks against a server of our own
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(404 if self.path == "/no" else 200)
        self.end_headers()


server = http.server.HTTPServer(("127.0.0.1", 0), Quiet)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]
assert "connected" in net.connect("127.0.0.1", port)
assert "replied 200" in net.web(f"http://127.0.0.1:{port}/")
assert "replied 404" in net.web(f"http://127.0.0.1:{port}/no")
server.shutdown(); server.server_close()
assert "can't connect" in net.connect("127.0.0.1", port)
assert "127.0.0.1" in net.lookup("http://localhost:1/x")
assert "This device" in net.my_addresses()
for bad in (lambda: net.connect("a", "0"), lambda: net.lookup(""),
            lambda: net.web("file:///etc/passwd")):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("accepted bad input")
print("small tools: OK")
