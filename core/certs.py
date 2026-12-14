# core/certs.py - find the system's HTTPS certificates.
#
# A packaged Python looks for them where they were on the build machine
# (Ubuntu). On Fedora and others nothing is there, and every download failed
# with CERTIFICATE_VERIFY_FAILED.
import os
import ssl

BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",       # Debian, Ubuntu, Arch
    "/etc/pki/tls/certs/ca-bundle.crt",         # Fedora, RHEL
    "/etc/ssl/ca-bundle.pem",                   # openSUSE
    "/etc/ssl/cert.pem",                        # macOS, Alpine
)


def install(environ=os.environ, paths=None, bundles=BUNDLES):
    """Point OpenSSL at the system bundle when its own path has none.
    Returns the file chosen, or None when nothing had to be done."""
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
