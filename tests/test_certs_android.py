# tests/test_certs_android.py - phone certificates are gathered into one bundle.
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import certs

CERT = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----"
with tempfile.TemporaryDirectory() as tmp:
    store = os.path.join(tmp, "cacerts"); os.makedirs(store)
    for n in ("aa.0", "bb.0"):
        open(os.path.join(store, n), "w").write(f"{CERT}\nCertificate:\n  Data: text dump\n")
    env = {"ANDROID_ARGUMENT": "1", "ANDROID_PRIVATE": tmp}
    got = certs.install(env, stores=(store,))
    text = open(got).read()
    assert got == env["SSL_CERT_FILE"] and text.count("BEGIN CERTIFICATE") == 2
    assert "text dump" not in text
    env2 = {"ANDROID_ARGUMENT": "1", "ANDROID_PRIVATE": tmp}
    assert certs.android_bundle(env2, stores=(os.path.join(tmp, "none"),)) is None
print("android certificates: OK")
