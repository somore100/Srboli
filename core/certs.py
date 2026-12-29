# core/certs.py - find the system's HTTPS certificates.
#
# A packaged Python looks for them where they were on the build machine
# (Ubuntu). On Fedora and others nothing is there, and every download failed
# with CERTIFICATE_VERIFY_FAILED.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import glob
import os
import re
import ssl
import tempfile

BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",       # Debian, Ubuntu, Arch
    "/etc/pki/tls/certs/ca-bundle.crt",         # Fedora, RHEL
    "/etc/ssl/ca-bundle.pem",                   # openSUSE
    "/etc/ssl/cert.pem",                        # macOS, Alpine
)


# Android keeps one PEM file per certificate authority, and Python's OpenSSL
# does not look there, so every download failed with CERTIFICATE_VERIFY_FAILED.
ANDROID_STORES = ("/apex/com.android.conscrypt/cacerts", "/system/etc/security/cacerts")
_PEM = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S)


def _shipped():
    """The list that comes with the app, for phones whose own store can't be read."""
    try:
        import certifi
        return [certifi.where()]
    except Exception:
        return []


def android_bundle(environ=os.environ, stores=ANDROID_STORES, shipped=None):
    """One file with every system certificate and the app's own list, written to the
    app's own folder. Returns its path, or None when there is neither."""
    pems = []
    for name in [n for store in stores for n in sorted(glob.glob(os.path.join(store, "*")))] \
            + (shipped or _shipped)():
        try:
            with open(name, encoding="utf-8", errors="ignore") as f:
                pems += _PEM.findall(f.read())
        except OSError:
            pass
    pems = list(dict.fromkeys(pems))
    if not pems:
        return None
    folder = environ.get("ANDROID_PRIVATE") or tempfile.gettempdir()
    path = os.path.join(folder, "system-ca-bundle.pem")
    try:
        with open(path + ".part", "w", encoding="ascii", errors="ignore") as f:
            f.write("\n".join(pems) + "\n")
        os.replace(path + ".part", path)
    except OSError:
        return None
    return path


def always_load(bundle, context_class=ssl.SSLContext):
    """Every HTTPS context also reads the bundle, whatever the environment says. Setting
    SSL_CERT_FILE alone was not enough on a phone: github.com was still refused."""
    original = context_class.load_default_certs

    def load_default_certs(self, *args, **kwargs):
        original(self, *args, **kwargs)
        try:
            self.load_verify_locations(cafile=bundle)
        except (OSError, ssl.SSLError):
            pass

    context_class.load_default_certs = load_default_certs


def install(environ=os.environ, paths=None, bundles=BUNDLES, stores=ANDROID_STORES,
            patch=always_load):
    """Point OpenSSL at the system bundle when its own path has none.
    Returns the file chosen, or None when nothing had to be done."""
    if "ANDROID_ARGUMENT" in environ:
        bundle = android_bundle(environ, stores)
        if bundle:
            environ["SSL_CERT_FILE"] = bundle
            patch(bundle)
            return bundle
    if environ.get("SSL_CERT_FILE"):
        return None
    paths = paths or ssl.get_default_verify_paths()
    if paths.cafile and os.path.isfile(paths.cafile):
        return None
    for bundle in bundles:
        if os.path.isfile(bundle):
            environ["SSL_CERT_FILE"] = bundle
            return bundle
    return None
