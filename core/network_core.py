# core/network_core.py - simple network checks: this device's addresses, a name
# lookup, one port, one web page. No Kivy. Deliberately no port scanning.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import socket
import time
import urllib.error
import urllib.request

TIMEOUT = 8


def _host(text):
    """The site name out of whatever was typed (a link is fine)."""
    host = text.strip().split("://", 1)[-1].split("/", 1)[0].split("@")[-1]
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    if host.count(":") == 1:
        host = host.split(":")[0]
    if not host:
        raise ValueError("Type a site name first, such as example.com.")
    return host


def my_addresses():
    out = [f"This device's name: {socket.gethostname()}"]
    found = []
    # connecting a UDP socket sends nothing: it only asks which address would be used
    for family, far in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as s:
                s.connect((far, 9))
                found.append(s.getsockname()[0])
        except OSError:
            pass
    out += [f"Address on the network: {a}" for a in found]
    if not found:
        out.append("No network connection found.")
    out.append("The address the internet sees is usually different (your router's).")
    return "\n".join(out)


def lookup(text):
    host = _host(text)
    start = time.monotonic()
    try:
        info = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError) as e:
        return f"{host}: the name could not be found ({e})."
    ms = (time.monotonic() - start) * 1000
    addresses = list(dict.fromkeys(i[4][0] for i in info))
    return "\n".join([f"{host} ({ms:.0f} ms):"] + [f"  {a}" for a in addresses])


def connect(text, port):
    host = _host(text)
    try:
        port = int(str(port).strip() or 443)
    except ValueError:
        raise ValueError("The port should be a number, such as 443.")
    if not 0 < port < 65536:
        raise ValueError("A port is a number from 1 to 65535.")
    start = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT):
            pass
    except (socket.timeout, TimeoutError):
        return f"{host} port {port}: no answer in {TIMEOUT} seconds."
    except (OSError, UnicodeError) as e:
        return f"{host} port {port}: can't connect ({getattr(e, 'strerror', None) or e})."
    ms = (time.monotonic() - start) * 1000
    return f"{host} port {port}: connected in {ms:.0f} ms."


def web(text):
    url = text.strip()
    if not url:
        raise ValueError("Type a web address first.")
    if "://" not in url:
        url = "https://" + url
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("Only http and https addresses can be checked.")
    start = time.monotonic()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Srboli"})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
            code, end = reply.status, reply.geturl()
    except urllib.error.HTTPError as e:
        code, end = e.code, e.geturl()
    except (urllib.error.URLError, OSError, ValueError) as e:
        return f"{url}: no reply ({getattr(e, 'reason', e)})."
    ms = (time.monotonic() - start) * 1000
    out = [f"{url}: replied {code} in {ms:.0f} ms."]
    if code >= 400:
        out.append("The site is reachable but refused or could not serve this page.")
    if end and end != url:
        out.append(f"It sent us on to {end}")
    return "\n".join(out)
