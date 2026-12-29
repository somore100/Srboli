# core/link_check.py - warning signs in a link, found without opening it.
# Pure Python, no Kivy, no network. No warnings does not mean a link is safe.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import ipaddress
import re
import unicodedata
import urllib.parse

from core.text_workbench_core import TextError

MAX_LINKS = 20
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly",
              "cutt.ly", "rb.gy", "rebrand.ly", "shorturl.at", "tiny.cc", "s.id", "t.ly",
              "lnkd.in", "v.gd", "qrco.de"}
PROGRAMS = (".exe", ".msi", ".scr", ".bat", ".cmd", ".com", ".apk", ".js", ".vbs", ".jar",
            ".ps1", ".sh", ".dmg", ".pkg", ".iso", ".lnk", ".appimage", ".deb", ".rpm")
_LINK = re.compile(r"(?i)\b(?:https?://|ftp://|www\.)[^\s<>\"']+|\b(?:javascript|data):[^\s<>\"']+")


def find_links(text):
    """The links in a text; a lone address such as example.com/a counts too."""
    found = [m.rstrip(".,;:!?)]}") for m in _LINK.findall(text)]
    alone = text.strip()
    if not found and alone and not any(c.isspace() for c in alone) and "." in alone:
        found = [alone]
    return list(dict.fromkeys(found))


def _is_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        # 3232235777 and 0xC0.0xA8.1.1 are addresses too
        return bool(re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}", host))


def _scripts(label):
    return {unicodedata.name(c, "?").split()[0] for c in label if c.isalpha()}


def _readable(host):
    """(the name as letters, the name as it travels)"""
    letters, wire = [], []
    for label in host.split("."):
        try:
            if label.startswith("xn--"):
                letters.append(label.encode("ascii").decode("idna"))
                wire.append(label)
            else:
                letters.append(label)
                wire.append(label if label.isascii() else label.encode("idna").decode("ascii"))
        except UnicodeError:
            letters.append(label)
            wire.append(label)
    return ".".join(letters), ".".join(wire)


def check(link):
    """(host or "", [warnings])"""
    link = link.strip()
    scheme = link.split(":", 1)[0].lower() if ":" in link else ""
    if scheme in ("javascript", "data"):
        return "", [f"This is not a web address: a {scheme}: link runs or shows what is "
                    "written inside it. Don't open it."]
    warnings = []
    if "\\" in link:
        warnings.append("It has a backslash, which browsers and people read differently.")
    if "://" not in link:
        link = "https://" + link
    try:
        parts = urllib.parse.urlsplit(link.replace("\\", "/"))
        port = parts.port
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return "", ["This address is broken (bad port or brackets)."]
    if not host:
        return "", ["There is no site name in it."]
    if parts.scheme == "http":
        warnings.append("Not encrypted (http): others on the network can read or change it.")
    elif parts.scheme not in ("https", ""):
        warnings.append(f"Not a web page: it starts with {parts.scheme}:")
    if "@" in parts.netloc:
        warnings.append(f"The part before @ is not the site. It really goes to {host}")
    if "%" in host:
        warnings.append("The site name is written in codes (%..), which hides it.")
    letters, wire = _readable(host)
    if _is_ip(host):
        warnings.append("It uses a number instead of a site name.")
    elif letters != wire:
        mixed = any(len(_scripts(label)) > 1 for label in letters.split("."))
        warnings.append(f"The name has letters outside A-Z: it shows as {letters} and is "
                        f"really {wire}." + (" Alphabets are mixed, a common way to copy "
                                             "a known name." if mixed else ""))
    labels = host.split(".")
    if host in SHORTENERS:
        warnings.append("A link shortener: you can't see where it ends up.")
    if len(labels) > 2 and {"com", "net", "org"} & set(labels[:-2]):
        warnings.append(f"It has another address inside the name. The site is the END: "
                        f"{'.'.join(labels[-2:])}")
    elif len(labels) > 4:
        warnings.append(f"Many dots in the name. The site is the END: {'.'.join(labels[-2:])}")
    if port not in (None, 80, 443):
        warnings.append(f"It uses an unusual port ({port}).")
    query = urllib.parse.unquote(parts.query)
    if re.search(r"(?i)https?://", query):
        warnings.append("It carries another link inside, and may send you on to it.")
    path = urllib.parse.unquote(parts.path).lower()
    if path.endswith(PROGRAMS):
        warnings.append("It points to a program or installer file.")
    if len(link) > 200:
        warnings.append("It is very long, which can hide the important part.")
    return host, warnings


def report(text):
    links = find_links(text)
    if not links:
        raise TextError("No link found. Paste a link, or a message that has one.")
    out = []
    for link in links[:MAX_LINKS]:
        host, warnings = check(link)
        out.append(link)
        if host:
            out.append(f"  goes to: {host}")
        out += [f"  ! {w}" for w in warnings] or ["  No warning signs found."]
        out.append("")
    if len(links) > MAX_LINKS:
        out.append(f"Only the first {MAX_LINKS} of {len(links)} links are shown.")
    out.append("Checked on this device, without opening anything. "
               "No warnings does not mean a link is safe.")
    return "\n".join(out)
