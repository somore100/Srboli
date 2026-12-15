# core/certs.py - find the system's HTTPS certificates.
#
# A packaged Python looks for them where they were on the build machine
# (Ubuntu). On Fedora and others nothing is there, and every download failed
# with CERTIFICATE_VERIFY_FAILED.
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


def android_bundle(environ=os.environ, stores=ANDROID_STORES):
    """One file with every system certificate, written to the app's own folder.
    Returns its path, or None when the phone's store can't be read."""
    pems = []
    for store in stores:
        for name in sorted(glob.glob(os.path.join(store, "*"))):
            try:
                with open(name, encoding="utf-8", errors="ignore") as f:
                    pems += _PEM.findall(f.read())
            except OSError:
                pass
        if pems:
            break
    if not pems:
        return None
    folder = environ.get("ANDROID_PRIVATE") or tempfile.gettempdir()
    path = os.path.join(folder, "system-ca-bundle.pem")
    try:
        with open(path + ".part", "w", encoding="ascii") as f:
            f.write("\n".join(pems) + "\n")
        os.replace(path + ".part", path)
    except OSError:
        return None
    return path


def install(environ=os.environ, paths=None, bundles=BUNDLES, stores=ANDROID_STORES):
    """Point OpenSSL at the system bundle when its own path has none.
    Returns the file chosen, or None when nothing had to be done."""
    if environ.get("SSL_CERT_FILE"):
        return None
    paths = paths or ssl.get_default_verify_paths()
    if paths.cafile and os.path.isfile(paths.cafile):
        return None
    if "ANDROID_ARGUMENT" in environ:
        bundle = android_bundle(environ, stores)
        if bundle:
            environ["SSL_CERT_FILE"] = bundle
            return bundle
    for bundle in bundles:
        if os.path.isfile(bundle):
            environ["SSL_CERT_FILE"] = bundle
            return bundle
    return None
