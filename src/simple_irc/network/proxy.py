"""Connecting to a server through a proxy, such as Tor, if you set one for it
in its settings. The proxy box takes one of:
    tor                       Tor running on this computer (port 9050)
    socks5://host:port        a SOCKS5 proxy (Tor Browser's is socks5://127.0.0.1:9150)
    http://host:port          a web proxy that allows CONNECT
    host:port                 the same as socks5://host:port

The server's name is always handed to the proxy, never looked up on this
computer, so the lookup does not leak around Tor. The secure connection to the
server is made through the proxy afterwards (server_connection.open_stream), so
the proxy cannot read what is sent. Proxies that need a login are not supported,
so no proxy password is ever saved."""

from __future__ import annotations

import asyncio
import ipaddress
import struct
from dataclasses import dataclass
from urllib.parse import urlsplit

TOR_PORT = 9050


class ProxyError(Exception):
    """The proxy could not be used. The message says why, in plain words."""


@dataclass(frozen=True)
class Proxy:
    kind: str  # "socks5" or "http"
    host: str
    port: int
    tor: bool = False  # typed as "tor", so a failure can suggest checking Tor is running

    def __str__(self) -> str:
        if self.tor:
            return "Tor"
        name = "SOCKS proxy" if self.kind == "socks5" else "web proxy"
        return f"the {name} at {self.host} port {self.port}"


SCHEMES = {"socks5": "socks5", "socks5h": "socks5", "socks": "socks5", "http": "http"}
EXAMPLE = "tor, socks5://127.0.0.1:9050 or http://proxy.example.com:8080"


def parse_proxy(text: str) -> Proxy | None:
    """What was typed in a server's proxy box. None when it is blank (no proxy).
    Raises ProxyError, saying what is wrong, when it cannot be used."""
    text = text.strip()
    if not text:
        return None
    if text.lower() == "tor":
        return Proxy("socks5", "127.0.0.1", TOR_PORT, tor=True)
    if "://" not in text:
        text = "socks5://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ProxyError(
            f"The proxy is not written in a way the program understands. Use {EXAMPLE}."
        ) from None
    kind = SCHEMES.get(parts.scheme.lower())
    if kind is None:
        raise ProxyError(f"Only SOCKS5 and web (http) proxies are supported. Use {EXAMPLE}.")
    if parts.username is not None or parts.password is not None:
        raise ProxyError("Proxies that need a login name or password are not supported.")
    if not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ProxyError(f"The proxy is not written in a way the program understands. Use {EXAMPLE}.")
    if port is None:
        raise ProxyError("Put the proxy's port at the end, for example socks5://127.0.0.1:9050.")
    return Proxy(kind, parts.hostname, port)


def check(text: str) -> str | None:
    """None if text is a usable proxy (or blank), or what is wrong with it."""
    try:
        parse_proxy(text)
    except ProxyError as error:
        return str(error)
    return None


# What a SOCKS5 proxy's reply codes mean. 0xF0 and up are Tor's own.
SOCKS_REPLIES = {
    1: "it failed",
    2: "it is not allowed to connect there",
    3: "the network cannot be reached",
    4: "the server cannot be reached",
    5: "the server refused the connection",
    6: "the server took too long to answer",
    7: "it does not support connecting",
    8: "it does not support that kind of address",
    0xF0: "the onion service could not be found",
    0xF1: "the onion service address is not valid",
    0xF2: "the onion service could not be reached",
    0xF3: "the onion service did not answer",
    0xF4: "the onion service address is not valid",
    0xF5: "the onion service needs a login, which is not supported",
    0xF6: "the onion service address is not valid",
    0xF7: "the onion service took too long to answer",
}


def socks_address(host: str) -> bytes:
    """The server's address as a SOCKS5 request carries it. A name is sent as it
    is, for the proxy to look up."""
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        name = host.encode("idna")
        if len(name) > 255:
            raise ProxyError("the server address is too long for the proxy") from None
        return b"\x03" + bytes([len(name)]) + name
    return (b"\x01" if address.version == 4 else b"\x04") + address.packed


async def socks5(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, host: str, port: int) -> None:
    """Ask a SOCKS5 proxy to connect to host and port (RFC 1928), without a login."""
    writer.write(b"\x05\x01\x00")  # version 5, one way of signing in offered: none
    await writer.drain()
    version, method = await reader.readexactly(2)
    if version != 5:
        raise ProxyError("it is not a SOCKS5 proxy")
    if method != 0:
        raise ProxyError("it needs a login, which is not supported")
    writer.write(b"\x05\x01\x00" + socks_address(host) + struct.pack(">H", port))
    await writer.drain()
    version, reply, _, kind = await reader.readexactly(4)
    if version != 5:
        raise ProxyError("it gave an answer the program does not understand")
    if reply != 0:
        raise ProxyError(SOCKS_REPLIES.get(reply, f"it refused (code {reply})"))
    # Read past the address the proxy connected from, which is not needed.
    if kind == 1:
        await reader.readexactly(4 + 2)
    elif kind == 4:
        await reader.readexactly(16 + 2)
    elif kind == 3:
        length = (await reader.readexactly(1))[0]
        await reader.readexactly(length + 2)
    else:
        raise ProxyError("it gave an answer the program does not understand")


async def http_connect(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, host: str, port: int
) -> None:
    """Ask a web proxy to connect to host and port, with CONNECT."""
    name = host if ":" in host else host.encode("idna").decode("ascii")
    where = f"[{name}]:{port}" if ":" in name else f"{name}:{port}"
    writer.write(f"CONNECT {where} HTTP/1.1\r\nHost: {where}\r\n\r\n".encode("ascii"))
    await writer.drain()
    try:
        head = await reader.readuntil(b"\r\n\r\n")
    except asyncio.LimitOverrunError:
        raise ProxyError("it gave an answer the program does not understand") from None
    status = head.split(b"\r\n", 1)[0].decode("latin-1").split(None, 2)
    if len(status) < 2 or not status[0].startswith("HTTP/"):
        raise ProxyError("it is not a web proxy")
    if status[1] != "200":
        reason = status[2].strip() if len(status) > 2 else ""
        raise ProxyError(f"it refused, saying {status[1]} {reason}".rstrip())


async def open_through(
    proxy: Proxy, host: str, port: int, limit: int
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """A plain connection to host and port, made through proxy. The caller makes it
    secure. Raises ProxyError with the reason if the proxy cannot do it."""
    try:
        reader, writer = await asyncio.open_connection(proxy.host, proxy.port, limit=limit)
    except OSError as error:
        hint = " Check that Tor is running." if proxy.tor else " Check the proxy in this server's settings."
        raise ProxyError(f"{proxy} did not answer ({error.strerror or error}).{hint}") from None
    try:
        if proxy.kind == "socks5":
            await socks5(reader, writer, host, port)
        else:
            await http_connect(reader, writer, host, port)
    except ProxyError as error:
        writer.close()
        raise ProxyError(f"{proxy} could not connect to {host}: {error}.") from None
    except (asyncio.IncompleteReadError, ConnectionError):
        writer.close()
        raise ProxyError(f"{proxy} closed the connection without connecting to {host}.") from None
    except BaseException:
        writer.close()
        raise
    return reader, writer
