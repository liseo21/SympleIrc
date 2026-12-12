"""Saying what a link is (release 3.42).

If you chose it (Privacy tab, off at first), when someone posts a web address
in a channel or a private message, the program asks that site for the page,
reads only its title, and says it: "Link: Python 3.15 released". Asking
contacts the site, which then learns your computer's address, so it is off
until you tick it.

Only the first address in a message is looked up, only http and https, and
only a web page (HTML). It reads at most MAX_BYTES of the page, waits at most
TIMEOUT seconds, and says nothing if anything goes wrong. It is done away from
the window, so nothing waits for it.

Release 9.1 made it safer. A server reached through a proxy or Tor gets no titles, as
fetching one would show your real address. Only public internet addresses are visited,
never your own computer or a device on your home network, checked on the address actually
connected to, so a redirect or a name that changes cannot get round it. At most
MAX_REDIRECTS redirects, only to http and https; the whole fetch stops after DEADLINE
seconds; and at most MAX_AT_ONCE are fetched at a time, the rest left out."""

from __future__ import annotations

import contextlib
import html
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.request
from typing import TYPE_CHECKING, Any

from simple_irc import app_info
from simple_irc.network import proxy

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

TIMEOUT = 6  # seconds for each step
DEADLINE = 8  # seconds for the whole fetch (release 9.1)
MAX_REDIRECTS = 3
MAX_AT_ONCE = 2  # fetches at a time; more links are left out
PROXY_NOTE = (
    "Link titles are not fetched on this server, because it goes through a proxy "
    "and fetching would show your real address."
)
BUSY = threading.BoundedSemaphore(MAX_AT_ONCE)
_sockets = threading.local()  # the connections of this thread's fetch, cut at DEADLINE (9.3)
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


def public(address: str) -> bool:
    """Whether an address is on the public internet: not your own computer, your home or
    office network, a shared provider network (100.64.0.0/10) or anything special."""
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def checked_connection(address: tuple[str, int], *args: Any, **kwargs: Any) -> socket.socket:
    """Connect as http.client does, then refuse unless the far end is a public address.
    Nothing is sent before this check."""
    sock = socket.create_connection(address, *args, **kwargs)
    try:
        far = sock.getpeername()[0]
    except OSError:
        far = ""
    if not public(far):
        sock.close()
        raise OSError("not a public address")
    opened = getattr(_sockets, "open", None)
    if opened is not None:
        opened.append(sock)
    return sock


def cut(opened: list[socket.socket]) -> None:
    """Time is up: close a fetch's connections, so a read that is waiting, even for the
    site's first reply, stops at once (release 9.3)."""
    for sock in list(opened):
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            sock.close()


class CheckedHTTP(http.client.HTTPConnection):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # http.client sets its own on each connection, so it is replaced here, after that
        # (release 9.3: in 9.1 it was set on the class, and so never used).
        self._create_connection = checked_connection


class CheckedHTTPS(http.client.HTTPSConnection):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._create_connection = checked_connection


class CheckedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(CheckedHTTP, req)


class CheckedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(CheckedHTTPS, req, context=ssl.create_default_context())


class FewRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        if not newurl.lower().startswith(("http://", "https://")):
            raise ValueError("a redirect to something other than a web page")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener() -> urllib.request.OpenerDirector:
    """Fetching that checks every address, with no proxy from the system's settings."""
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), CheckedHTTPHandler(), CheckedHTTPSHandler(), FewRedirects()
    )


def fetch_title(url: str) -> str:
    """Ask the site for the page at url, and return its title. Raises OSError or
    ValueError if it cannot be had."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("not a web address")
    request = urllib.request.Request(
        url, headers={"User-Agent": f"SimpleIRC/{app_info.VERSION}", "Accept": "text/html"}
    )
    opened: list[socket.socket] = []
    _sockets.open = opened
    timer = threading.Timer(DEADLINE, cut, args=(opened,))
    timer.daemon = True
    timer.start()
    try:
        return read_title(request)
    except (OSError, ValueError, http.client.HTTPException):
        raise
    except Exception as error:  # a connection cut part way can fail in odd ways
        raise OSError("the fetch was stopped") from error
    finally:
        timer.cancel()
        _sockets.open = None


def read_title(request: urllib.request.Request) -> str:
    """The fetching itself, for fetch_title, which stops it at DEADLINE."""
    stop = time.monotonic() + DEADLINE
    with opener().open(request, timeout=TIMEOUT) as answer:
        kind = answer.headers.get_content_type()
        if kind not in ("text/html", "application/xhtml+xml"):
            raise ValueError("not a web page")
        data = b""
        # read1 returns what has arrived, so a site sending a byte at a time cannot
        # hold one read open past the deadline, as read would.
        read = getattr(answer, "read1", answer.read)
        while len(data) < MAX_BYTES:
            if time.monotonic() > stop:
                raise OSError("too slow")
            part = read(min(16384, MAX_BYTES - len(data)))
            if not part:
                break
            data += part
        charset = answer.headers.get_content_charset() or "utf-8"
    try:
        page = data.decode(charset, errors="replace")
    except LookupError:
        page = data.decode("utf-8", errors="replace")
    return title_in(page)


def through_proxy(conn: ServerConnection) -> bool:
    try:
        return proxy.parse_proxy(conn.profile.proxy) is not None
    except proxy.ProxyError:
        return True


def say_title(conn: ServerConnection, url: str, place: str | None) -> None:
    """Look up url's title away from the window, then say it there."""
    if through_proxy(conn):  # release 9.1
        if not conn.titles_proxy_said:
            conn.titles_proxy_said = True
            conn.add_message(PROXY_NOTE, speak=False)
        return
    if not BUSY.acquire(blocking=False):
        return  # two are being fetched already: this one is left out

    def work() -> None:
        try:
            title = fetch_title(url)
        except (OSError, ValueError, http.client.HTTPException):
            return
        finally:
            BUSY.release()
        if title:
            conn.add_message(f"Link: {title}", speak=True, skippable=True, place=place)

    try:
        threading.Thread(target=work, name="link title", daemon=True).start()
    except RuntimeError:
        BUSY.release()
