# core/encode_core.py - encoding and decoding text, reading a JWT, estimating tokens.
# Pure Python, no Kivy. Nothing here is saved or sent anywhere.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import base64
import binascii
import codecs
import datetime
import html
import json
import re
import urllib.parse

from core.text_workbench_core import TextError, check_size


def _text(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise TextError(f"That decodes to {len(data):,} bytes that are not text.")


def _b64(text, urlsafe=False):
    data = "".join(text.split())
    if urlsafe:
        data = data.translate(str.maketrans("-_", "+/"))
    data += "=" * (-len(data) % 4)
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise TextError("That is not valid Base64.")


def _unhex(text):
    data = re.sub(r"0x|\\x|[\s:,-]", "", text)
    try:
        return bytes.fromhex(data)
    except ValueError:
        raise TextError("That is not valid hex (pairs of 0-9 and a-f).")


def _unescape(text):
    def one(m):
        return codecs.decode(m.group(0), "unicode_escape")
    out = re.sub(r"\\(u[0-9a-fA-F]{4}|U000[0-9a-fA-F]{5}|x[0-9a-fA-F]{2}|[ntr\\\"'])", one, text)
    # \ud83d\ude00 -> one character
    return out.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


# key -> (label, encode, decode)
KINDS = {
    "base64": ("Base64",
               lambda t: base64.b64encode(t.encode()).decode(),
               lambda t: _text(_b64(t))),
    "base64url": ("Base64 for links (URL-safe)",
                  lambda t: base64.urlsafe_b64encode(t.encode()).decode().rstrip("="),
                  lambda t: _text(_b64(t, urlsafe=True))),
    "url": ("URL (%20)",
            lambda t: urllib.parse.quote(t, safe=""),
            lambda t: urllib.parse.unquote(t)),
    "html": ("HTML (&amp;)",
             lambda t: html.escape(t),
             lambda t: html.unescape(t)),
    "hex": ("Hex",
            lambda t: t.encode().hex(" "),
            lambda t: _text(_unhex(t))),
    "escape": ("Escapes (\\n, \\u00e9)",
               lambda t: t.encode("unicode_escape").decode("ascii"),
               _unescape),
}


def convert(kind, text, decode=False):
    check_size(text)
    _label, enc, dec = KINDS[kind]
    try:
        return (dec if decode else enc)(text)
    except UnicodeError:
        raise TextError("That contains characters that can't be converted.")


# ── JWT ─────────────────────────────────────────────────────────────────────
TIMES = {"iat": "made", "nbf": "valid from", "exp": "expires"}


def jwt_report(text, now=None):
    """What a token says. The signature is never verified."""
    token = text.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    parts = token.split(".")
    if len(parts) == 5:
        raise TextError("This token is encrypted (JWE), so its contents can't be read.")
    if len(parts) != 3:
        raise TextError("A JWT is three parts separated by dots. Paste only the token.")
    try:
        head, body = (json.loads(_text(_b64(p, urlsafe=True))) for p in parts[:2])
    except (ValueError, TextError):
        raise TextError("The parts of this token are not Base64 JSON, so it is not a JWT.")
    out = ["The signature is NOT checked: this shows what the token says, "
           "not whether it is genuine.", ""]
    if str(head.get("alg", "") if isinstance(head, dict) else "").lower() == "none":
        out += ["WARNING: this token has no signature (alg: none). Anyone can make one.", ""]
    out += ["Header:", json.dumps(head, indent=2, ensure_ascii=False), "",
            "Contents:", json.dumps(body, indent=2, ensure_ascii=False)]
    now = now or datetime.datetime.now(datetime.timezone.utc)
    times = []
    for key, what in TIMES.items():
        value = body.get(key) if isinstance(body, dict) else None
        if not isinstance(value, (int, float)):
            continue
        try:
            when = datetime.datetime.fromtimestamp(value, datetime.timezone.utc)
        except (ValueError, OverflowError, OSError):
            continue
        note = "  (EXPIRED)" if key == "exp" and when < now else ""
        times.append(f"{what}: {when:%Y-%m-%d %H:%M:%S} UTC{note}")
    if times:
        out += [""] + times
    return "\n".join(out)


# ── tokens ──────────────────────────────────────────────────────────────────
WINDOWS = (4_000, 8_000, 32_000, 128_000, 200_000, 1_000_000)
_WIDE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\U0001f300-\U0001faff]")


def estimate_tokens(text):
    """A rough count: about 4 English characters a token, 2 in other alphabets,
    1 for each Chinese, Japanese or Korean character."""
    if not text:
        return 0
    wide = len(_WIDE.findall(text))
    plain = sum(1 for c in text if c < "\x80")
    other = len(text) - wide - plain
    return max(1, round(plain / 4 + other / 2 + wide))


def token_report(text, window=""):
    check_size(text)
    n = estimate_tokens(text)
    out = [f"About {n:,} tokens (an estimate: each model counts differently).",
           f"{len(text):,} characters, {len(text.split()):,} words.", ""]
    window = str(window).strip().lower().replace(",", "").replace(" ", "")
    sizes = list(WINDOWS)
    if window:
        m = re.fullmatch(r"(\d+(?:\.\d+)?)([km]?)", window)
        size = int(float(m.group(1)) * {"": 1, "k": 1000, "m": 1_000_000}[m.group(2)]) if m else 0
        if not size:
            raise TextError("The context size should be a number, such as 8000 or 128k.")
        sizes = [size]
    out.append("Share of a model's context window:")
    for size in sizes:
        share = 100 * n / size
        out.append(f"  {size:>9,}: {share:.1f} %" + ("  (does not fit)" if n > size else ""))
    out += ["", "Leave room for the answer: it uses the same window."]
    return "\n".join(out)
