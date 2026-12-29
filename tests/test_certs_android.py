# tests/test_certs_android.py - phone certificates are gathered into one bundle.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import certs
certs._shipped = lambda: []        # only the phone's own store in this test

CERT = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----"
with tempfile.TemporaryDirectory() as tmp:
    store = os.path.join(tmp, "cacerts"); os.makedirs(store)
    for n, pem in (("aa.0", CERT), ("bb.0", CERT.replace("MIIB", "MIIC")), ("cc.0", CERT)):
        open(os.path.join(store, n), "w").write(f"{pem}\nCertificate:\n  Data: text dump\n")
    env = {"ANDROID_ARGUMENT": "1", "ANDROID_PRIVATE": tmp}
    got = certs.install(env, stores=(store,), patch=lambda b: None)
    text = open(got).read()
    assert got == env["SSL_CERT_FILE"] and text.count("BEGIN CERTIFICATE") == 2
    assert "text dump" not in text
    env2 = {"ANDROID_ARGUMENT": "1", "ANDROID_PRIVATE": tmp}
    assert certs.android_bundle(env2, stores=(os.path.join(tmp, "none"),), shipped=lambda: []) is None
print("android certificates: OK")
