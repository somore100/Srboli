# tests/test_svg.py - drawing SVG files.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import gzip, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
from core import svg_core as s

assert s.is_svg("a.SVG") and s.is_svg("a.svgz") and not s.is_svg("a.png")
assert s.natural_size('<svg width="2in" height="96">') == (192, 96)
assert s.natural_size('<svg viewBox="0 0 40 20" width="100%">') == (40, 20)
assert s.natural_size('<svg:svg width="80" viewBox="0,0,40,20">') == (80, 40)
assert s.natural_size('<svg title="a>b">') == (300, 150)
assert s.fit((100, 50), width=400) == (400, 200)
assert s.fit((100000, 50000)) == (8192, 4096)

try:
    import resvg_py  # noqa: F401
except ImportError:
    print("svg OK (drawing skipped: no resvg_py)")
    raise SystemExit

top = tempfile.mkdtemp()
def write(name, text):
    p = os.path.join(top, name)
    with (gzip.open if name.endswith("z") else open)(p, "wb") as f:
        f.write(text.encode())
    return p

red = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">'
       '<rect width="10" height="10" fill="#f00"/></svg>')
for name in ("a.svg", "a.svgz"):
    pic, natural = s.render(write(name, red), width=200)
    assert pic.size == (200, 100) and natural == (20, 10)
    assert pic.getpixel((50, 50)) == (255, 0, 0, 255) and pic.getpixel((150, 50))[3] == 0
assert s.render(write("huge.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="1000000" height="10"/>'),
                max_side=512)[0].size == (512, 1)
pic, natural = s.render(os.path.join(top, "a.svg"), long_side=1000)
assert pic.size == (1000, 500) and natural == (20, 10)

# the Image Viewer and the Converter take it
from core import converter_core as cc, image_view_core as view, open_with_core as ow
vector = os.path.join(top, "a.svg")
assert view.is_viewable(vector) and not view.is_image(vector) and vector in view.siblings(vector)
routes = [r for r, _a, _t in ow.choices({"kind": "file", "name": "a.svg", "path": vector,
                                         "mime": "image/svg+xml"}, 100)]
assert routes[0] == "image_viewer" and "converter" in routes and "sticker" not in routes, routes
assert cc.targets_for(vector) == ["png", "jpg", "webp", "pdf"]
out = cc.convert_file(vector, os.path.join(top, "out"), "png", {"max_side": 400})
assert Image.open(out).size == (400, 200) and Image.open(out).getpixel((300, 100))[3] == 0
flat = cc.convert_file(vector, os.path.join(top, "out"), "jpg")
assert Image.open(flat).size == (20, 10) and min(Image.open(flat).getpixel((15, 5))) > 240

# a picture lying next to it is not pulled in
Image.new("RGB", (10, 10), (0, 255, 0)).save(os.path.join(top, "secret.png"))
peek = ('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        '<image href="secret.png" width="10" height="10"/></svg>')
assert s.render(write("peek.svg", peek))[0].getpixel((5, 5))[3] == 0
for bad in ("hello", "<svg", '<svg xmlns="http://www.w3.org/2000/svg"><rect></svg>'):
    try:
        s.render(write("bad.svg", bad))
        raise AssertionError(bad)
    except ValueError:
        pass
print("svg OK")
