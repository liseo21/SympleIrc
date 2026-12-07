"""Servers whose own certificate you accept (release 3.2).

Most servers have a certificate that an authority your computer trusts vouches
for, and those are checked as always. Some small servers make their own
certificate, so nobody vouches for it, and the program refuses them.

With "Accept this server's own certificate" ticked for a server, such a
certificate is accepted the first time, and its fingerprint remembered here.
After that, the server must show the same certificate every time: if it ever
shows a different one, the program refuses to connect and says so, as someone
may be pretending to be the server. /forgetcertificate forgets it, for when the
server's owner tells you they really changed it.

The file is known_certificates.txt in the program's settings folder, one line
for each server: its address and port, then the fingerprint."""

from __future__ import annotations

import hashlib
import logging
import threading
from pathlib import Path

from simple_irc.settings.paths import data_folder, write_safely

log = logging.getLogger(__name__)

FILE_NAME = "known_certificates.txt"
MAX_SERVERS = 1000
lock = threading.Lock()


def fingerprint(der: bytes) -> str:
    """The SHA-256 fingerprint of a certificate, as AB:CD:... ."""
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i : i + 2] for i in range(0, len(digest), 2))


def key(host: str, port: int) -> str:
    return f"{host.strip().lower()}:{port}"


def path() -> Path:
    return data_folder() / FILE_NAME


def load() -> dict[str, str]:
    try:
        lines = path().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    known: dict[str, str] = {}
    for line in lines[:MAX_SERVERS]:
        words = line.split()
        if len(words) == 2 and len(words[1]) == 95:
            known[words[0].lower()] = words[1].upper()
    return known


def save(known: dict[str, str]) -> bool:
    text = "".join(f"{place} {print_}\n" for place, print_ in list(known.items())[:MAX_SERVERS])
    try:
        write_safely(path(), text)
    except OSError as error:
        log.warning("Could not save the known certificates: %s", error)
        return False
    return True


def check(host: str, port: int, der: bytes) -> tuple[str, str]:
    """Compare a server's certificate with the one remembered for it.
    Returns ("new", fingerprint) the first time, when it is remembered now;
    ("same", fingerprint) when it matches; ("changed", the remembered one) when not."""
    seen = fingerprint(der)
    with lock:
        known = load()
        remembered = known.get(key(host, port))
        if remembered is None:
            known[key(host, port)] = seen
            save(known)
            return "new", seen
    return ("same", seen) if remembered == seen else ("changed", remembered)


def forget(host: str, port: int) -> bool:
    """Forget the certificate remembered for a server. False if there was none."""
    with lock:
        known = load()
        if known.pop(key(host, port), None) is None:
            return False
        save(known)
    return True
