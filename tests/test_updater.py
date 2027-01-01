# Updating from inside: versions, the right file, the checksum, and replacing safely.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import io
import json
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import updater_core as u                       # noqa: E402

assert u.newer("v5.93", "5.92") and u.newer("6.0", "5.99") and u.newer("5.100", "5.99")
assert not u.newer("5.92", "5.92") and not u.newer("5.9", "5.90") and not u.newer("junk", "5.92")
no = lambda p: False
assert u.install_kind(android=True) == "apk"
assert u.install_kind(environ={"APPIMAGE": "/x"}, frozen=True) == "appimage"
assert u.install_kind(environ={}, frozen=False) == "source"
assert u.install_kind(environ={}, frozen=True, system="win32") == "windows"
assert u.install_kind(environ={}, frozen=True, system="linux", executable="/opt/srboli/Srboli",
                      exists=no) == "rpm"

NEW = b"new program" * 1000
good = hashlib.sha256(NEW).hexdigest()


def asset(name, digest=good, host="https://github.com/somore100/Srboli/releases/download/v9.0/"):
    return {"name": name, "digest": "sha256:" + digest, "size": len(NEW),
            "browser_download_url": host + name}


release = {"tag_name": "v9.0", "body": "Things", "assets": [
    asset("Srboli-v9.0.apk"), asset("Srboli-v9.0-Windows.zip"),
    asset("Srboli-v9.0-x86_64.AppImage"), asset("Srboli-v9.0-9.0_amd64.deb"),
    asset("Srboli-v9.0-9.0-1.x86_64.rpm")]}
for how, end in u.SUFFIX.items():
    found = u.parse(release, how)
    assert found["version"] == "9.0" and (found["name"].endswith(end) or how == "mac")
assert u.parse(release, "mac")["url"] == ""              # a release without the Mac file
for bad in (asset("Srboli-v9.0.apk", host="https://example.com/"),
            dict(asset("Srboli-v9.0.apk"), digest=None)):
    assert u.parse(dict(release, assets=[bad]), "apk")["url"] == ""


def opener(request, timeout):
    assert request.full_url == u.LATEST
    return io.BytesIO(json.dumps(release).encode())


assert u.latest("apk", opener)["name"] == "Srboli-v9.0.apk"


def fake(content):
    def fetcher(url, path, sha256, progress, cancelled):
        from core.fetch import FetchError
        with open(path, "wb") as f:
            f.write(content)
        if hashlib.sha256(content).hexdigest() != sha256:
            raise FetchError("The download is damaged or was changed. Try again.")
    return fetcher


folder = tempfile.mkdtemp()
running = os.path.join(folder, "My Srboli.AppImage")
with open(running, "wb") as f:
    f.write(b"old")
found = u.parse(release, "appimage")
try:
    u.replace_appimage(found, running, fetcher=fake(b"tampered"))
    raise AssertionError("a changed file was accepted")
except u.UpdateError:
    pass
with open(running, "rb") as f:
    assert f.read() == b"old"
u.replace_appimage(found, running, fetcher=fake(NEW))
with open(running, "rb") as f:
    assert f.read() == NEW
assert os.access(running, os.X_OK) and os.listdir(folder) == ["My Srboli.AppImage"]
assert u.due({}) and not u.due({"looked": 1000}, now=2000)
assert u.worth_telling(found, "5.92", {}) and not u.worth_telling(found, "5.92", {"skipped": "9.0"})

# a Linux package is installed, not just opened
ran = []


def runner(code, err=""):
    def run(args, **kw):
        ran.append(args)
        return type("R", (), {"returncode": code, "stderr": err})()
    return run


have = lambda *names: (lambda n: "/usr/bin/" + n if n in names else None)
assert u.install_package("deb", "/d/a b.deb", runner(0), have("pkexec", "apt-get")) == (True, "")
assert ran[-1] == ["pkexec", "/usr/bin/apt-get", "install", "-y", "/d/a b.deb"]
ok, why = u.install_package("rpm", "/d/s.rpm", runner(126), have("pkexec", "dnf"))
assert not ok and "password" in why and why.endswith("sudo dnf install -y /d/s.rpm")
ok, why = u.install_package("deb", "/d/a b.deb", runner(100, "x\nE: locked"), have("pkexec", "apt-get"))
assert "E: locked" in why and why.endswith("sudo apt-get install -y '/d/a b.deb'")
count = len(ran)
assert not u.install_package("deb", "/d/s.deb", runner(0), have("apt-get"))[0] and len(ran) == count

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("updater: OK (screen part needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from screens.update_popup import UpdatePopup             # noqa: E402

pop = UpdatePopup(found=found, how="appimage")
assert "9.0 is out" in pop.head.text and pop.go_btn.text.startswith("Download and replace")
pop = UpdatePopup(found=u.parse(release, "mac"), how="mac")
assert "no file for your system" in pop.status.text and pop.go_btn.text == "Open the download page"
pop = UpdatePopup(found=dict(found, version="1.0"), how="appimage")
assert "newest version" in pop.head.text and pop.go_btn.disabled


# a phone: Android's download manager does the fetching (a stand-in here)
import screens.update_popup as up                        # noqa: E402


class Phone:
    answer, installed, removed = "running 1 4", [], []

    def allowed(self, a):
        return True

    def start(self, a, url, name):
        return 7

    def status(self, a, number):
        return self.answer

    def remove(self, a, number):
        self.removed.append(number)

    def address(self, a, number):
        return "content://downloads/7"

    def install(self, a, address):
        self.installed.append(address)


phone = up.ANDROID = Phone()
apk = u.parse(release, "apk")
pop = UpdatePopup(found=apk, how="apk")
pop._phone = (phone, None)
pop.go()
assert pop._busy and "25%" in pop.status.text and pop.close_btn.text == "Hide"
assert up.state()["download"] == {"id": 7, "version": "9.0"}
assert up.check_now() is pop                             # hidden, then opened again
pop.dismiss()
pop._checked(7, apk["sha256"], "")
assert phone.installed == ["content://downloads/7"] and pop.go_btn.text == "Install"
pop._checked(7, "0" * 64, "")
assert phone.removed == [7] and "damaged" in pop.status.text and up.state()["download"] is None
assert len(phone.installed) == 1                         # a changed file is never installed
pop.go()
pop.go()                                                 # the same button stops it
assert not pop._busy and pop.status.text == "Stopped." and phone.removed == [7, 7]
up.ANDROID = False
import screens.settings_screen as st                     # noqa: E402
assert st.load_settings()["update_check"] is False       # nothing goes out unless asked
st.SettingsScreen(name="settings")
print("updater: OK")
