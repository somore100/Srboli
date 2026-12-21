# Tools that cannot run on a device are listed as such, and only there.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screens import registry as r

routes = {route for route, _m, _c in r.SCREENS}
assert set(r.ONLY) <= routes, set(r.ONLY) - routes
assert r.not_here("floating_button", "android") == ""
assert r.not_here("floating_button", "linux") == "phone only"
assert r.not_here("cover", "android") == "computer only" and r.not_here("cover", "mac") == ""
assert r.not_here("shortcut", "windows") == "Linux only"
assert all(r.not_here("text_editor", d) == "" for d in ("android", "linux", "windows", "mac"))
print("device only OK")
