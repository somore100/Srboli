# core/vault_crypto.py - AES-256-GCM, the one primitive the vault is built on. A computer
# uses the "cryptography" package; a phone uses Android's own (java/.../VaultCrypto.java),
# so the APK carries no extra library. Both give the same bytes.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ
TAG = 16


class WrongKey(Exception):
    """The key is wrong, or the data was changed."""


def available():
    """'' when encryption works here, else what is missing."""
    if ON_ANDROID:
        return ""
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return 'The "cryptography" package is not installed (pip install cryptography).'
    return ""


def seal(key, nonce, data, aad=b""):
    """data encrypted, with the 16 byte check tag on the end."""
    if ON_ANDROID:
        return _java(True, key, nonce, data, aad)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(key).encrypt(nonce, data, aad)


def unseal(key, nonce, data, aad=b""):
    if ON_ANDROID:
        return _java(False, key, nonce, data, aad)
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        return AESGCM(key).decrypt(nonce, data, aad)
    except InvalidTag:
        raise WrongKey() from None


def prepare():
    """Call on the main thread before using this on another one: a new thread of a
    phone cannot look up the app's own Java classes, only ones already looked up."""
    if ON_ANDROID:
        _class()


def leave():
    """Call at the end of such a thread; Android stops an app whose thread ends attached."""
    if ON_ANDROID:
        from jnius import detach
        detach()


def _class():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.VaultCrypto")


def _java(encrypt, key, nonce, data, aad):
    out = _class().run(
        encrypt, bytes(key), bytes(nonce), bytes(data), bytes(aad))
    if out is None:
        raise WrongKey()
    if isinstance(out, (bytes, bytearray)):
        return bytes(out)
    return bytes(b & 0xFF for b in out)          # Java's bytes are signed
