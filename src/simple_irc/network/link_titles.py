"""Saying what a link is (release 3.42).

If you chose it (Privacy tab, off at first), when someone posts a web address
in a channel or a private message, the program asks that site for the page,
reads only its title, and says it: "Link: Python 3.15 released". Asking
contacts the site, which then learns your computer's address, so it is off
until you tick it.

Only the first address in a message is looked up, only http and https, and
only a web page (HTML). It reads at most MAX_BYTES of the page, waits at most
TIMEOUT seconds, and says nothing if anything goes wrong. It is done away from
the window, so nothing waits for it."""

from __future__ import annotations

import html
import re
import ssl
import threading
import urllib.request
from typing import TYPE_CHECKING

from simple_irc import app_info

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

TIMEOUT = 6  # seconds
MAX_BYTES = 256 * 1024
MAX_TITLE = 150  # characters said
TITLE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)


def title_in(page: str) -> str:
    """The page's title, tidied, or "" if it has none."""
    found = TITLE.search(page)
    if found is None:
        return ""
    title = " ".join(html.unescape(found.group(1)).split())
    return title if len(title) <= MAX_TITLE else title[: MAX_TITLE - 3].rstrip() + "..."


def fetch_title(url: str) -> str:
    """Ask the site for the page at url, and return its title. Raises OSError or
    ValueError if it cannot be had."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("not a web address")
    request = urllib.request.Request(
        url, headers={"User-Agent": f"SimpleIRC/{app_info.VERSION}", "Accept": "text/html"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl.create_default_context()) as answer:
        kind = answer.headers.get_content_type()
        if kind not in ("text/html", "application/xhtml+xml"):
            raise ValueError("not a web page")
        data = answer.read(MAX_BYTES)
        charset = answer.headers.get_content_charset() or "utf-8"
    try:
        page = data.decode(charset, errors="replace")
    except LookupError:
        page = data.decode("utf-8", errors="replace")
    return title_in(page)


def say_title(conn: ServerConnection, url: str, place: str | None) -> None:
    """Look up url's title away from the window, then say it there."""

    def work() -> None:
        try:
            title = fetch_title(url)
        except (OSError, ValueError):
            return
        if title:
            conn.add_message(f"Link: {title}", speak=True, skippable=True, place=place)

    threading.Thread(target=work, name="link title", daemon=True).start()
