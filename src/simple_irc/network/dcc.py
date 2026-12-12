"""DCC (release 1.2): sending files to people, receiving files from them, and
talking to them directly, without the server in between.

It is off until you switch it on (settings, DCC tab), because
the other person learns your computer's address, and it is never used on a
server you reach through a proxy such as Tor, as that would give your real
address away.

Nothing is ever taken without you: an offer is said, and waits for /dcc accept
(Control+Shift+Y) or /dcc close. A file you receive goes in Downloads\\SimpleIRC
under a cleaned-up name, never over a file that is already there, and is marked
as coming from the internet, so Windows warns before running it. Files that can
run programs are named as such when they are offered.

/dcc send name [file] offers someone a file (without a file, a window asks
which), and /dcc chat name offers to talk directly; the conversation is called
=name. /dcc on its own lists what is going on.

Resuming (release 1.7): when a file stops part way, the part is kept, as
name.part, with name.part.json beside it saying who sent it and how big it is.
If the same person offers a file of the same name and size again, the offer
says how much you have, and /dcc accept asks them to carry on from there (the
mIRC RESUME and ACCEPT messages). /dcc close on a stopped one deletes the part.
Files you send can be carried on the same way. Parts older than PART_DAYS are
deleted when the program starts (tidy_parts).

Everything that touches a socket runs on the network thread."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import ipaddress
import json
import os
import shutil
import struct
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from simple_irc.network import proxy
from simple_irc.network.event_loop import network
from simple_irc.protocol.irc_protocol import decode_line, irc_lower
from simple_irc.settings.dcc_choices import parse_ports

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

OFFER_WAIT = 300  # seconds: an offer not taken by then is forgotten
LISTEN_WAIT = 120  # seconds to wait for the other person to connect to you
CONNECT_TIMEOUT = 30  # seconds to reach the other person
IDLE_TIMEOUT = 120  # seconds with nothing arriving before a transfer is given up
LAST_ACK_WAIT = 30  # after the last of a file is sent, how long to wait for them to confirm it
CHUNK = 64 * 1024
MAX_OFFERS = 20  # offers waiting for you at once; the oldest is forgotten
MAX_GOING = 10  # transfers and chats at once
MAX_KEPT = 30  # finished ones kept, for /dcc
MAX_NAME = 120  # the longest file name kept
CHAT_LINE_LIMIT = 16 * 1024
CHAT_LINES_PER_SECOND = 20  # more than this in one second of a direct chat are left out
CHAT_SPOKEN_PER_SECOND = 2  # spoken, with a sound; the rest only shown (release 9.1)
CHAT_MENTION_EVERY = 5  # seconds: only the first line in this long counts as a mention
CHAT_QUIET_SUMMARY = 2  # seconds after a flood stops, how many came quietly is said
SPOKEN_OFFERS = 3  # at most this many offers are spoken...
SPOKEN_WINDOW = 10  # ...in this many seconds, so nobody can flood you with them
SPARE_SPACE = 10 * 1024 * 1024  # room left on the disk after a file
ALLOW_LOOPBACK = False  # the tests transfer files on this computer
RESUME_WAIT = 30  # seconds to wait for them to agree to carry on, before starting again
PART_DAYS = 7  # parts older than this are deleted when the program starts
MAX_PART_NOTES = 500  # part notes looked at in the downloads folder
PART_NOTE_SIZE = 4096  # the most of a part note read

# Kinds of file that can run programs, named when they are offered.
RISKY = frozenset(
    {
        ".exe",
        ".com",
        ".bat",
        ".cmd",
        ".scr",
        ".pif",
        ".msi",
        ".msp",
        ".msix",
        ".appx",
        ".appinstaller",
        ".application",
        ".vbs",
        ".vbe",
        ".js",
        ".jse",
        ".wsf",
        ".wsh",
        ".ps1",
        ".psm1",
        ".hta",
        ".lnk",
        ".url",
        ".reg",
        ".cpl",
        ".jar",
        ".dll",
        ".sys",
        ".inf",
        ".scf",
        ".iso",
        ".img",
        ".vhd",
        ".vhdx",
        ".docm",
        ".xlsm",
        ".pptm",
        # release 9.1
        ".msc",
        ".chm",
        ".hlp",
        ".one",
        ".xll",
        ".xlam",
        ".wsc",
        ".ps1xml",
        ".psd1",
        ".settingcontent-ms",
        ".library-ms",
        ".appref-ms",
        ".cab",
        ".diagcab",
        ".mht",
        ".mhtml",
    }
)
# Archives can have programs inside (release 9.1).
ARCHIVES = frozenset({".zip", ".7z", ".rar"})
RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + [f"{name}{n}" for name in ("COM", "LPT") for n in [*range(10), "\u00b9", "\u00b2", "\u00b3"]]
)
FORBIDDEN = set('<>:"/\\|?*')

GET, SEND, CHAT = "get", "send", "chat"
OFFERED, WAITING, CONNECTING, GOING, DONE, FAILED, CLOSED = (
    "offered",
    "waiting",
    "connecting",
    "going",
    "done",
    "failed",
    "closed",
)
LIVE = (OFFERED, WAITING, CONNECTING, GOING)

TURN_ON = "File transfers and direct chats (DCC) are off. Switch them on in settings, on the DCC tab."
PROXY_NOTE = (
    "File transfers and direct chats (DCC) are not used on servers you reach through a proxy, "
    "as they would show people your real address."
)


def downloads_folder(chosen: str = "") -> Path:
    """Where received files go: the folder chosen on the DCC tab of settings, or Downloads\\SimpleIRC."""
    if chosen:
        return Path(chosen)
    home = os.environ.get("USERPROFILE")
    return (Path(home) if home else Path.home()) / "Downloads" / "SimpleIRC"


def size_words(size: int) -> str:
    """A size in words, such as "2.1 megabytes"."""
    if size < 1024:
        return "1 byte" if size == 1 else f"{size} bytes"
    for unit, scale in (("gigabytes", 1024**3), ("megabytes", 1024**2), ("kilobytes", 1024)):
        if size >= scale:
            amount = size / scale
            return f"{amount:.1f} {unit}" if amount < 10 else f"{amount:.0f} {unit}"
    return f"{size} bytes"  # pragma: no cover


def safe_name(name: str) -> str:
    """A file name someone sent, made safe to save: no folders, nothing Windows
    refuses or hides, no invisible characters that disguise what it is."""
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if c.isprintable() and c not in FORBIDDEN)
    name = name.strip(" .")
    stem, dot, extension = name.rpartition(".")
    if not dot:
        stem, extension = name, ""
    if stem.split(".")[0].rstrip(" ").upper() in RESERVED:  # "CON .txt" too (release 9.1)
        name = "_" + name
    if len(name) > MAX_NAME:
        extension = ("." + extension)[: MAX_NAME // 2] if dot else ""
        name = name[: MAX_NAME - len(extension)].rstrip(" .") + extension
    return name or "file"


def risky_note(name: str) -> str:
    """A warning, if this kind of file can run programs."""
    extension = Path(name).suffix.lower()
    if extension in RISKY:
        return (
            f" Careful: {extension} files can run programs on your computer. Only open it if you trust them."
        )
    if extension in ARCHIVES:
        return f" Careful: {extension} files may have programs inside. Only open it if you trust them."
    return ""


def free_path(folder: Path, name: str) -> Path:
    """Where to save name in folder, without replacing a file that is there: report (2).pdf and so on."""
    path = folder / name
    stem, suffix = path.stem, path.suffix
    number = 1
    while path.exists() or path.with_name(path.name + ".part").exists():
        number += 1
        path = folder / f"{stem} ({number}){suffix}"
    return path


def mark_from_internet(path: Path) -> bool:
    """Mark a received file as coming from the internet, as browsers do, so Windows
    warns before running it. False where that cannot be done, such as on a USB stick
    formatted FAT32 or exFAT (release 9.1: then you are told)."""
    try:
        with open(str(path) + ":Zone.Identifier", "w", encoding="ascii") as mark:
            mark.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    except OSError:
        return False
    return True


def part_of(path: Path) -> Path:
    """Where a file is kept while it arrives: report.pdf.part."""
    return path.with_name(path.name + ".part")


def note_of(path: Path) -> Path:
    """The note beside a part: report.pdf.part.json, with who sent it and its size."""
    return path.with_name(path.name + ".part.json")


def write_note(path: Path, nick: str, name: str, size: int) -> None:
    with contextlib.suppress(OSError):
        note_of(path).write_text(json.dumps({"nick": nick, "name": name, "size": size}), encoding="utf-8")


def forget_part(path: Path) -> None:
    """Delete a part and its note."""
    for gone in (part_of(path), note_of(path)):
        with contextlib.suppress(OSError):
            gone.unlink()


def read_note(note: Path) -> dict[str, Any] | None:
    try:
        with open(note, encoding="utf-8") as file:
            data = json.loads(file.read(PART_NOTE_SIZE))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if not (isinstance(data.get("nick"), str) and isinstance(data.get("name"), str)):
        return None
    if not isinstance(data.get("size"), int) or isinstance(data.get("size"), bool):
        return None
    return data


def part_notes(folder: Path) -> list[tuple[Path, Path]]:
    """(the file a part becomes, its note) for each part note in the folder, and only there."""
    try:
        notes = sorted(folder.glob("*.part.json"))[:MAX_PART_NOTES]
    except OSError:
        return []
    return [(note.with_name(note.name[: -len(".part.json")]), note) for note in notes]


def find_part(folder: Path, nick: str, name: str, size: int, busy: set[Path]) -> tuple[Path, int] | None:
    """A part of this file from this person in the downloads folder: (the file it
    becomes, how much there is), or None. The name, size and person must all match."""
    found: list[tuple[float, Path, int]] = []
    for path, note in part_notes(folder):
        data = read_note(note)
        if data is None or path in busy or path.exists():
            continue
        if irc_lower(data["nick"]) != irc_lower(nick) or data["name"] != name or data["size"] != size:
            continue
        try:
            stat = part_of(path).stat()
        except OSError:
            continue
        if 0 < stat.st_size < size:
            found.append((stat.st_mtime, path, stat.st_size))
    if not found:
        return None
    _, path, have = max(found)
    return path, have


def tidy_parts(folder: Path, days: float = PART_DAYS) -> list[str]:
    """Delete parts older than days, and notes whose part is gone. Returns the
    names of the files whose parts were deleted. Only parts with a note are
    touched, so other programs' files are left alone."""
    gone: list[str] = []
    oldest = time.time() - days * 24 * 60 * 60
    for path, note in part_notes(folder):
        part = part_of(path)
        try:
            old = part.stat().st_mtime < oldest
        except FileNotFoundError:
            with contextlib.suppress(OSError):
                note.unlink()
            continue
        except OSError:
            continue
        if old:
            forget_part(path)
            gone.append(path.name)
    return gone


def percent_of(part: int, size: int) -> int:
    return int(part * 100 / size) if size else 0


def split_offer(text: str) -> list[str]:
    """The words of a DCC offer. A file name with spaces is in quotes."""
    text = text.strip()
    if text.startswith('"'):
        name, quote, rest = text[1:].partition('"')
        if quote:
            return [name, *rest.split()]
    return text.split()


def parse_address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address in an offer: a number for IPv4, as tradition has it, or written out."""
    try:
        if text.isdigit():
            return ipaddress.IPv4Address(int(text))
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def address_problem(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address | None, port: int, server_private: bool = False
) -> str:
    """Why an offer's address will not be connected to, or "" if it is fine.
    Your own computer and special addresses are refused, so nobody can use an
    offer to make the program talk to something it should not."""
    if address is None:
        return "its address makes no sense"
    if not 1024 <= port <= 65535:
        return "its port makes no sense"
    if address.is_loopback and ALLOW_LOOPBACK:
        return ""
    if address.is_loopback or address.is_unspecified or address.is_multicast or address.is_reserved:
        return "its address is not one the program connects to"
    if address.is_link_local:
        return "its address is not one the program connects to"
    if home_network(address) and not server_private:  # release 9.1
        return "it points at a computer on your own network, not at the person who sent it"
    return ""


SHARED = ipaddress.ip_network("100.64.0.0/10")  # a provider's shared network


def plain_address(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """An IPv4 address written as IPv6 (::ffff:1.2.3.4) as plain IPv4."""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def from_expected(
    writer: asyncio.StreamWriter,
    expected: ipaddress.IPv4Address | ipaddress.IPv6Address | None,
    local_ok: bool = False,
) -> bool:
    """Whether a connection to a port you opened comes from the person it was for. Unknown,
    or a different kind of address (IPv4 against IPv6), is let through, as before. One from
    your own network only when local_ok: there is reason to think they are on it (release 9.3),
    as on café or school Wi-Fi everyone else counts as local too."""
    if expected is None:
        return True
    peer = writer.get_extra_info("peername")
    try:
        far = plain_address(ipaddress.ip_address(str(peer[0]).split("%")[0])) if peer else None
    except ValueError:
        return False
    if far is None:
        return False
    if not far.is_global:
        return local_ok  # someone on your own network, such as a second computer at home
    return far.version != expected.version or far == expected


def local_reason(
    expected: ipaddress.IPv4Address | ipaddress.IPv6Address | None, shown: str, server_private: bool
) -> bool:
    """Whether the person you offered to may really be on your own network (release 9.3):
    the server sees them at a private address, the server itself is on your network, or the
    server sees them at the same public address as yours, so you share a router."""
    if expected is None or not expected.is_global or server_private:
        return True
    try:
        return plain_address(ipaddress.ip_address(shown)) == expected
    except ValueError:
        return False


def home_network(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Whether an address is on a home, office or provider network, not the internet."""
    return address.is_private or (address.version == 4 and address in SHARED)


def server_is_private(conn: ServerConnection) -> bool:
    """Whether the IRC server itself is on your own network: then people on it may well
    offer files from addresses on that network too."""
    if conn.profile.proxy.strip():
        return False  # the address connected to is the proxy's, not the server's
    writer = conn.writer
    peer = writer.get_extra_info("peername") if writer is not None else None
    if not peer:
        return False
    try:
        address = plain_address(ipaddress.ip_address(str(peer[0]).split("%")[0]))
    except ValueError:
        return False
    # A server on this computer, such as a bouncer, says nothing about the network.
    return home_network(address) and not address.is_loopback


def offer_address(address: str) -> str:
    """An address as it goes in an offer: IPv4 as a number, IPv6 written out."""
    parsed = ipaddress.ip_address(address)
    return str(int(parsed)) if parsed.version == 4 else str(parsed)


def quoted(name: str) -> str:
    return f'"{name}"' if " " in name else name


@dataclass
class Transfer:
    """One file transfer or direct chat."""

    number: int
    kind: str  # GET (a file to you), SEND (a file from you) or CHAT
    nick: str
    name: str = ""  # the file's name, as it was offered
    size: int = 0
    path: Path | None = None  # the file sent, or where the one received is saved
    state: str = OFFERED
    done: int = 0  # bytes so far
    host: str = ""  # where to connect, for an offer to you
    port: int = 0
    token: str = ""  # for a passive offer: you listen, and they connect
    created: float = field(default_factory=time.time)
    started: float = 0.0
    why: str = ""  # why it failed
    offered: str = ""  # the file's name exactly as offered, to ask to carry on with it
    resume_from: int = 0  # bytes already here (or there), to carry on from
    kept: bool = False  # a file that stopped part way: its part is kept, to carry on later
    answer: concurrent.futures.Future[int] | None = None  # their ACCEPT, when you asked to carry on
    job: concurrent.futures.Future[None] | None = None
    writer: asyncio.StreamWriter | None = None  # a chat's connection

    def place(self) -> str:
        return "=" + self.nick

    def percent(self) -> int:
        return int(self.done * 100 / self.size) if self.size else 0

    def describe(self) -> str:
        """A line for /dcc."""
        what = f"{self.number}, "
        if self.kind == CHAT:
            states = {
                OFFERED: f"{self.nick} offers a direct chat. /dcc accept {self.number} starts it",
                WAITING: f"direct chat offered to {self.nick}, waiting for them",
                CONNECTING: f"direct chat with {self.nick}, connecting",
                GOING: f"direct chat with {self.nick}, open as {self.place()}",
                DONE: f"direct chat with {self.nick}, ended",
            }
        else:
            file = f"{self.name}, {size_words(self.size)}"
            to_from = f"from {self.nick}" if self.kind == GET else f"to {self.nick}"
            doing = "receiving" if self.kind == GET else "sending"
            have = percent_of(self.resume_from, self.size)
            offers = (
                f"{self.nick} offers {file} again, and you have {have} percent. "
                f"/dcc accept {self.number} carries on"
                if self.kind == GET and self.resume_from
                else f"{self.nick} offers {file}. /dcc accept {self.number} takes it"
            )
            states = {
                OFFERED: offers,
                WAITING: f"{file} {to_from}, waiting for {self.nick}",
                CONNECTING: f"{file} {to_from}, connecting",
                GOING: f"{doing} {self.name} {to_from}, {self.percent()} percent",
                DONE: f"{self.name} {to_from}, finished",
            }
        states[FAILED] = f"{self.name or 'direct chat'} with {self.nick}, failed: {self.why}"
        states[CLOSED] = f"{self.name or 'direct chat'} with {self.nick}, closed"
        if self.kept and self.state in (FAILED, CLOSED):
            return what + (
                f"{self.name} from {self.nick}, stopped at {self.percent()} percent. If they offer it "
                f"again, it carries on; /dcc close {self.number} deletes the part"
            )
        return what + states[self.state]


class Dcc:
    """File transfers and direct chats, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.transfers: list[Transfer] = []
        self.last_number = 0
        self.spoken_at: list[float] = []  # when offers were last spoken
        # Offers arrive on the network thread while commands look on the window's.
        self.lock = threading.Lock()

    # ---- checks ------------------------------------------------------------------------

    def enabled(self) -> bool:
        return self.conn.frame.settings.dcc

    def through_proxy(self) -> bool:
        try:
            return proxy.parse_proxy(self.conn.profile.proxy) is not None
        except proxy.ProxyError:
            return True

    def refusal(self) -> str:
        """Why DCC cannot be used on this server now, or ""."""
        if not self.enabled():
            return TURN_ON
        if self.through_proxy():
            return PROXY_NOTE
        return ""

    def say(self, text: str, speak: bool = True, sound: str | None = None) -> None:
        self.conn.add_message(text, speak=speak, sound=sound)

    def new(self, kind: str, nick: str, **details: Any) -> Transfer:
        with self.lock:
            self.last_number += 1
            transfer = Transfer(self.last_number, kind, nick, **details)
            self.transfers.append(transfer)
        self.tidy()
        return transfer

    def tidy(self) -> None:
        """Forget old offers, and finished transfers past the newest few."""
        with self.lock:
            self.tidy_now()

    def tidy_now(self) -> None:
        now = time.time()
        for transfer in self.transfers:
            if transfer.state == OFFERED and now - transfer.created > OFFER_WAIT:
                transfer.state = CLOSED
        offers = [t for t in self.transfers if t.state == OFFERED]
        for transfer in offers[:-MAX_OFFERS]:
            transfer.state = CLOSED
        live = [t for t in self.transfers if t.state in LIVE]
        ended = [t for t in self.transfers if t.state not in LIVE][-MAX_KEPT:]
        self.transfers = sorted(live + ended, key=lambda t: t.number)

    def going(self) -> int:
        return sum(t.state in (WAITING, CONNECTING, GOING) for t in self.transfers)

    def find(self, which: str, states: tuple[str, ...]) -> Transfer | None:
        """A transfer by number or nickname, or the newest one, in one of these states."""
        self.tidy()
        found = [t for t in self.transfers if t.state in states]
        if which.isdigit():
            found = [t for t in found if t.number == int(which)]
        elif which:
            found = [t for t in found if irc_lower(t.nick) == irc_lower(which)]
        return found[-1] if found else None

    def chat_with(self, nick: str) -> Transfer | None:
        key = irc_lower(nick.lstrip("="))
        for transfer in reversed(self.transfers):
            if transfer.kind == CHAT and transfer.state == GOING and irc_lower(transfer.nick) == key:
                return transfer
        return None

    def listen_address(self) -> tuple[str, str] | None:
        """(where to listen, the address to put in an offer), or None when not connected.
        The address you chose on the DCC tab of settings, if you did; otherwise the
        address the server sees, if it showed it and it is a public one; otherwise
        this computer's own address on the network."""
        writer = self.conn.writer
        name = writer.get_extra_info("sockname") if writer is not None else None
        if not name:
            return None
        local = str(name[0])
        chosen = self.conn.frame.settings.dcc_address
        with contextlib.suppress(ValueError):
            if chosen and ipaddress.ip_address(chosen).version == ipaddress.ip_address(local).version:
                return local, chosen  # yours, whatever it is
        shown = self.conn.own_host
        with contextlib.suppress(ValueError):
            public = ipaddress.ip_address(shown)
            if public.is_global and public.version == ipaddress.ip_address(local).version:
                return local, str(public)
        return local, local

    def run(self, transfer: Transfer, work: Callable[[Transfer], Coroutine[Any, Any, None]]) -> None:
        """Start a transfer's work on the network thread."""
        transfer.job = network.submit(self.guarded(transfer, work))

    async def guarded(
        self, transfer: Transfer, work: Callable[[Transfer], Coroutine[Any, Any, None]]
    ) -> None:
        """Do the work, turning any problem into words."""
        try:
            await work(transfer)
        except asyncio.CancelledError:
            if transfer.state in LIVE:
                transfer.state = CLOSED
            raise
        except TimeoutError as error:
            self.fail(transfer, str(error) or "no answer")
        except OSError as error:
            self.fail(transfer, error.strerror or str(error) or type(error).__name__)
        finally:
            if transfer.writer is not None:
                transfer.writer.close()
                transfer.writer = None

    def fail(self, transfer: Transfer, why: str) -> None:
        transfer.state, transfer.why = FAILED, why
        what = transfer.name or "the direct chat"
        kept = (
            f" The {transfer.percent()} percent received is kept: if {transfer.nick} offers it again, "
            "it carries on from there."
            if transfer.kept
            else ""
        )
        self.say(f"{what} with {transfer.nick} failed: {why}.{kept}")

    def busy_paths(self) -> set[Path]:
        return {t.path for t in self.transfers if t.kind == GET and t.state in LIVE and t.path}

    # ---- offers to you -------------------------------------------------------------------

    def on_request(self, nick: str, argument: str) -> None:
        """A DCC request in a CTCP message: an offer of a file or a chat."""
        kind, _, rest = argument.partition(" ")
        kind = kind.upper()
        words = split_offer(rest)
        if kind in ("RESUME", "ACCEPT") and len(words) >= 3:
            self.on_resume(nick, kind, words)
            return
        if kind not in ("SEND", "CHAT") or len(words) < 3:
            self.say(f"{nick} sent a DCC request the program does not understand.", speak=False)
            return
        name = safe_name(words[0]) if kind == "SEND" else ""
        what = f"a file, {name}" if kind == "SEND" else "a direct chat"
        refusal = self.refusal()
        if refusal:
            self.say(f"{nick} offered you {what}. {refusal}", speak=False)
            return
        try:
            port = int(words[2])
            size = int(words[3]) if kind == "SEND" else 0
        except (ValueError, IndexError):
            self.say(f"{nick} offered you {what}, but the offer makes no sense.", speak=False)
            return
        # A passive offer adds a token at the end, and port 0: you listen, and they connect.
        extra = words[4:] if kind == "SEND" else words[3:]
        token = extra[0] if extra else ""
        address = parse_address(words[1])
        if port == 0 and token:
            problem = "" if address is not None else "its address makes no sense"  # passive: you listen
        else:
            problem = address_problem(address, port, server_is_private(self.conn))
        if not problem and kind == "SEND" and size <= 0:
            problem = "it gives no size"
        if problem:
            self.say(f"{nick} offered you {what}, but {problem}, so it was turned down.", speak=False)
            return
        if kind == "SEND":
            folder = downloads_folder(self.conn.frame.settings.dcc_folder)
            part = find_part(folder, nick, name, size, self.busy_paths())
            self.new(
                GET,
                nick,
                name=name,
                size=size,
                host=str(address),
                port=port,
                token=token,
                offered=words[0],
                path=part[0] if part else None,
                resume_from=part[1] if part else 0,
            )
            if part:
                text = (
                    f"{nick} offers {name} again. You have {percent_of(part[1], size)} percent of it. "
                    f"Control+Shift+Y or /dcc accept carries on from there, /dcc close turns it down."
                    f"{risky_note(name)}"
                )
            else:
                text = (
                    f"{nick} offers you a file: {name}, {size_words(size)}. "
                    f"Control+Shift+Y or /dcc accept takes it, /dcc close turns it down.{risky_note(name)}"
                )
        else:
            self.new(CHAT, nick, host=str(address), port=port, token=token)
            text = (
                f"{nick} offers to chat with you directly. "
                "Control+Shift+Y or /dcc accept starts it, /dcc close turns it down."
            )
        if self.may_speak():
            self.say(text, sound="dcc")
        else:
            self.say(text, speak=False)

    def on_resume(self, nick: str, kind: str, words: list[str]) -> None:
        """RESUME: they ask to carry on with a file you offered, from a point.
        ACCEPT: they agree to carry on with one you asked to."""
        try:
            port, position = int(words[1]), int(words[2])
        except ValueError:
            self.say(f"{nick} sent a DCC request the program does not understand.", speak=False)
            return
        token = words[3] if len(words) > 3 else ""
        key = irc_lower(nick)
        if kind == "RESUME":
            sending = next(
                (
                    t
                    for t in reversed(self.transfers)
                    if t.kind == SEND and t.state == WAITING and irc_lower(t.nick) == key and t.port == port
                ),
                None,
            )
            if sending is None or port == 0:
                self.say(f"{nick} asked to carry on with a file you are not offering them.", speak=False)
                return
            if not 0 < position < sending.size:
                self.say(
                    f"{nick} asked to carry on with {sending.name} from past its end, so that was refused.",
                    speak=False,
                )
                return
            sending.resume_from = position
            name = quoted(sending.name.replace('"', ""))
            self.conn.send_raw(f"PRIVMSG {nick} :\x01DCC ACCEPT {name} {port} {position}\x01")
            have = percent_of(position, sending.size)
            self.say(f"{nick} is carrying on with {sending.name} from {have} percent.", speak=False)
            return
        for getting in reversed(self.transfers):
            answer = getting.answer
            if getting.kind != GET or getting.state != CONNECTING or irc_lower(getting.nick) != key:
                continue
            if answer is None or answer.done():
                continue
            if port == getting.port and (port != 0 or token == getting.token):
                answer.set_result(position)
                return
        self.say(f"{nick} agreed to carry on with a file the program did not ask about.", speak=False)

    def may_speak(self) -> bool:
        now = time.time()
        self.spoken_at = [t for t in self.spoken_at if now - t < SPOKEN_WINDOW]
        if len(self.spoken_at) >= SPOKEN_OFFERS:
            return False
        self.spoken_at.append(now)
        return True

    def on_notice(self, nick: str, argument: str) -> None:
        """A DCC answer in a notice: they turned your offer down."""
        words = argument.split(None, 2)
        if len(words) >= 2 and words[0].upper() == "REJECT":
            for transfer in reversed(self.transfers):
                if irc_lower(transfer.nick) == irc_lower(nick) and transfer.state == WAITING:
                    kind = CHAT if words[1].upper() == "CHAT" else SEND
                    if transfer.kind == kind:
                        self.close(transfer, quiet=True)
                        what = transfer.name or "your direct chat"
                        self.say(f"{nick} turned down {what}.")
                        return
        self.say(f"{nick} answered about DCC: {argument}", speak=False)

    def accept(self, which: str) -> None:
        """/dcc accept: take an offer of a file, or start a chat you were offered."""
        refusal = self.refusal()
        if refusal:
            self.say(refusal)
            return
        transfer = self.find(which, (OFFERED,))
        if transfer is None:
            self.say(
                "There is no offer waiting." if not which else f"There is no offer from {which} waiting."
            )
            return
        if self.going() >= MAX_GOING:
            self.say(f"{MAX_GOING} transfers and chats are going already. Wait for one to finish.")
            return
        if transfer.kind == CHAT:
            transfer.state = CONNECTING
            self.say(f"Starting the direct chat with {transfer.nick}.")
            self.run(transfer, self.join_chat)
            return
        folder = downloads_folder(self.conn.frame.settings.dcc_folder)
        if transfer.resume_from and transfer.path is not None:
            try:
                have = part_of(transfer.path).stat().st_size
            except OSError:
                have = 0
            if have != transfer.resume_from:
                transfer.path, transfer.resume_from = None, 0  # the part changed: start again
        try:
            folder.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(folder).free
        except OSError as error:
            self.say(f"The downloads folder {folder} could not be used: {error.strerror or error}.")
            return
        if free < transfer.size - transfer.resume_from + SPARE_SPACE:
            self.say(
                f"There is not enough room on the disk for {transfer.name}, {size_words(transfer.size)}."
            )
            return
        if transfer.resume_from and transfer.path is not None:
            transfer.state = CONNECTING
            transfer.answer = concurrent.futures.Future()
            token = f" {transfer.token}" if transfer.token and transfer.port == 0 else ""
            asked = (
                f"{quoted(transfer.offered or transfer.name)} {transfer.port} {transfer.resume_from}{token}"
            )
            self.conn.send_raw(f"PRIVMSG {transfer.nick} :\x01DCC RESUME {asked}\x01")
            have = percent_of(transfer.resume_from, transfer.size)
            self.say(f"Carrying on with {transfer.name} from {transfer.nick}, from {have} percent.")
            self.run(transfer, self.resume_file)
            return
        transfer.path = free_path(folder, transfer.name)
        part_of(transfer.path).touch()  # so nothing else takes its name
        write_note(transfer.path, transfer.nick, transfer.name, transfer.size)
        transfer.state = CONNECTING
        self.say(f"Receiving {transfer.name} from {transfer.nick}. /dcc says how far it has got.")
        self.run(transfer, self.get_file)

    # ---- offering ----------------------------------------------------------------------------

    def offer_file(self, nick: str, path: Path) -> None:
        """/dcc send: offer someone a file."""
        refusal = self.refusal()
        if refusal:
            self.say(refusal)
            return
        if not path.is_file():
            self.say(f"There is no file called {path}.")
            return
        try:
            size = path.stat().st_size
        except OSError as error:
            self.say(f"{path.name} could not be read: {error.strerror or error}.")
            return
        if size == 0:
            self.say(f"{path.name} is empty, so there is nothing to send.")
            return
        if self.can_offer() is None:
            return
        transfer = self.new(SEND, nick, name=path.name, size=size, path=path, state=WAITING)
        self.say(f"Offering {path.name}, {size_words(size)}, to {nick}. Waiting for them to take it.")
        self.run(transfer, self.send_file)

    def offer_chat(self, nick: str) -> None:
        """/dcc chat: offer someone a direct chat, or start the one they offered."""
        offered = self.find(nick, (OFFERED,))
        if offered is not None and offered.kind == CHAT:
            self.accept(str(offered.number))
            return
        refusal = self.refusal()
        if refusal:
            self.say(refusal)
            return
        if self.chat_with(nick):
            self.say(f"You already have a direct chat with {nick}, called ={nick}.")
            return
        if self.can_offer() is None:
            return
        transfer = self.new(CHAT, nick, state=WAITING)
        self.say(f"Offering {nick} a direct chat. Waiting for them to take it.")
        self.run(transfer, self.serve_chat)

    def can_offer(self) -> tuple[str, str] | None:
        if not self.conn.registered:
            self.say("Not connected right now.")
            return None
        if self.going() >= MAX_GOING:
            self.say(f"{MAX_GOING} transfers and chats are going already. Wait for one to finish.")
            return None
        address = self.listen_address()
        if address is None:
            self.say("Not connected right now.")
        return address

    # ---- closing ---------------------------------------------------------------------------

    def close_command(self, which: str) -> None:
        """/dcc close: turn an offer down, or stop a transfer or chat, or delete
        the part of one that stopped."""
        transfer = self.find(which, LIVE)
        if transfer is None:
            stopped = self.find(which, (FAILED, CLOSED))
            if stopped is not None and stopped.kept and stopped.path is not None:
                forget_part(stopped.path)
                stopped.kept = False
                self.say(
                    f"Deleted the {stopped.percent()} percent of {stopped.name} you had from {stopped.nick}."
                )
                return
            self.say("Nothing is going on." if not which else f"Nothing is going on with {which}.")
            return
        self.close(transfer)

    def close(self, transfer: Transfer, quiet: bool = False) -> None:
        was = transfer.state
        transfer.state = CLOSED
        if transfer.job is not None:
            transfer.job.cancel()
        if transfer.writer is not None:
            network.call(transfer.writer.close)
        if quiet:
            return
        if was == OFFERED:
            kind = "CHAT" if transfer.kind == CHAT else "SEND"
            if self.conn.registered:
                self.conn.send_raw(
                    f"NOTICE {transfer.nick} :\x01DCC REJECT {kind} {transfer.name or 'chat'}\x01"
                )
            self.say(f"Turned down {transfer.name or 'the direct chat'} from {transfer.nick}.")
        elif transfer.kind == CHAT:
            self.say(f"Ended the direct chat with {transfer.nick}.")
        elif transfer.kind == GET and transfer.done > 0:
            self.say(
                f"Stopped {transfer.name} at {transfer.percent()} percent. The part is kept: if "
                f"{transfer.nick} offers it again, it carries on from there. "
                f"/dcc close {transfer.number} deletes it."
            )
        else:
            self.say(f"Stopped {transfer.name}.")

    def close_all(self) -> None:
        """The program is closing."""
        for transfer in self.transfers:
            if transfer.state in LIVE:
                self.close(transfer, quiet=True)

    def listing(self) -> list[str]:
        self.tidy()
        return [t.describe() for t in self.transfers]

    # ---- on the network thread --------------------------------------------------------------

    async def listen(
        self, transfer: Transfer, offer: Callable[[str, int], str]
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Listen on a port the computer chooses, send the offer offer(address, port)
        makes, and wait for the other person to connect."""
        address = self.listen_address()
        if address is None:
            raise OSError("not connected to the server")
        here, shown = address
        arrived: asyncio.Future[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = (
            asyncio.get_running_loop().create_future()
        )

        expected = self.expected_address(transfer.nick)
        local_ok = local_reason(expected, shown, server_is_private(self.conn))
        refused_said = [False]

        def on_connect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            if arrived.done():
                writer.close()  # only the first one
                return
            if not from_expected(writer, expected, local_ok):  # release 9.1
                writer.close()
                if not refused_said[0]:
                    refused_said[0] = True
                    what = "the file" if transfer.kind == SEND else "the direct chat"
                    self.say(f"Someone other than {transfer.nick} tried to take {what} and was refused.")
                return
            arrived.set_result((reader, writer))

        server = await self.open_port(on_connect, here)
        try:
            port = server.sockets[0].getsockname()[1]
            if transfer.kind == SEND:
                transfer.port = port  # so a RESUME for it can be matched
            self.conn.send_raw(f"PRIVMSG {transfer.nick} :\x01{offer(offer_address(shown), port)}\x01")
            try:
                return await asyncio.wait_for(arrived, LISTEN_WAIT)
            except TimeoutError:
                raise TimeoutError(
                    f"{transfer.nick} did not connect within {LISTEN_WAIT // 60} minutes. Their program may "
                    "have turned it down, or a router may be in the way: people outside your home network "
                    "can only connect to you if your router lets them"
                ) from None
        finally:
            server.close()

    def expected_address(self, nick: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
        """The address nick's messages come from, if the server shows a real one; None when
        it is hidden (a cloak) or not known, and then anyone may connect, as before."""
        host = self.conn.hosts.get(irc_lower(nick), "")
        try:
            return plain_address(ipaddress.ip_address(host))
        except ValueError:
            return None

    async def open_port(
        self, on_connect: Callable[[asyncio.StreamReader, asyncio.StreamWriter], None], here: str
    ) -> asyncio.Server:
        """Listen on one of the ports chosen on the DCC tab of settings, the first that
        is free, or else on any port the computer chooses."""
        ports = parse_ports(self.conn.frame.settings.dcc_ports)
        if ports is None:
            return await asyncio.start_server(on_connect, host=here, port=0, limit=CHAT_LINE_LIMIT)
        low, high = ports
        for port in range(low, high + 1):
            with contextlib.suppress(OSError):
                return await asyncio.start_server(on_connect, host=here, port=port, limit=CHAT_LINE_LIMIT)
        which = f"port {low}" if low == high else f"every port from {low} to {high}"
        raise OSError(f"{which} is in use. Choose other ports on the DCC tab of settings")

    async def reach(self, transfer: Transfer) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Connect to the other person, or for a passive offer, have them connect to you."""
        if transfer.token and transfer.port == 0:
            if transfer.kind == CHAT:

                def offer(address: str, port: int) -> str:
                    return f"DCC CHAT chat {address} {port} {transfer.token}"

            else:

                def offer(address: str, port: int) -> str:
                    name = quoted(transfer.name)
                    return f"DCC SEND {name} {address} {port} {transfer.size} {transfer.token}"

            return await self.listen(transfer, offer)
        try:
            return await asyncio.wait_for(
                asyncio.open_connection(transfer.host, transfer.port, limit=CHAT_LINE_LIMIT), CONNECT_TIMEOUT
            )
        except TimeoutError:
            raise TimeoutError(f"{transfer.nick}'s computer could not be reached") from None

    async def resume_file(self, transfer: Transfer) -> None:
        """Carry on with a file: wait for them to agree (ACCEPT), then receive the rest.
        If they do not agree in time, it starts again from the beginning."""
        assert transfer.answer is not None
        try:
            position = await asyncio.wait_for(asyncio.wrap_future(transfer.answer), RESUME_WAIT)
        except TimeoutError:
            position = -1
        if position != transfer.resume_from:
            self.say(
                f"{transfer.nick} did not agree to carry on, so {transfer.name} starts from the beginning.",
                speak=False,
            )
            transfer.resume_from = 0
        await self.get_file(transfer)

    async def get_file(self, transfer: Transfer) -> None:
        """Receive a file you accepted, from resume_from on."""
        assert transfer.path is not None
        part = part_of(transfer.path)
        transfer.done = transfer.resume_from
        try:
            reader, writer = await self.reach(transfer)
            transfer.writer = writer
            transfer.state, transfer.started = GOING, time.time()
            with open(part, "r+b" if transfer.done else "wb") as file:
                file.truncate(transfer.done)
                file.seek(transfer.done)
                while transfer.done < transfer.size:
                    try:
                        data = await asyncio.wait_for(reader.read(CHUNK), IDLE_TIMEOUT)
                    except TimeoutError:
                        raise TimeoutError("nothing arrived for too long") from None
                    if not data:
                        break
                    data = data[: transfer.size - transfer.done]
                    file.write(data)
                    transfer.done += len(data)
                    writer.write(struct.pack("!I", transfer.done & 0xFFFFFFFF))  # how much has arrived
            if transfer.done < transfer.size:
                raise OSError(f"{transfer.nick} stopped sending at {transfer.percent()} percent")
            os.replace(part, transfer.path)
        except BaseException:
            if transfer.done > 0:
                transfer.kept = True  # to carry on, if they offer it again
            else:
                forget_part(transfer.path)
            raise
        with contextlib.suppress(OSError):
            note_of(transfer.path).unlink()
        marked = mark_from_internet(transfer.path)
        transfer.state = DONE
        unmarked = (
            ""
            if marked
            else " Windows could not be told this file came from the internet, so be careful opening it."
        )
        self.say(
            f"Received {transfer.path.name} from {transfer.nick}, {size_words(transfer.size)}. "
            f"/downloads opens the folder.{unmarked}"
        )

    async def send_file(self, transfer: Transfer) -> None:
        """Send a file you offered, once they connect."""
        assert transfer.path is not None
        name = quoted(transfer.name.replace('"', ""))

        def offer(address: str, port: int) -> str:
            return f"DCC SEND {name} {address} {port} {transfer.size}"

        reader, writer = await self.listen(transfer, offer)
        transfer.writer = writer
        transfer.state, transfer.started = GOING, time.time()
        self.say(f"{transfer.nick} is taking {transfer.name}.", speak=False)
        expected = transfer.size & 0xFFFFFFFF
        confirmed = asyncio.Event()

        async def read_confirmations() -> None:
            # They say how much has arrived, 4 bytes at a time. Read so the
            # connection does not fill up, and notice the last one.
            while True:
                data = await reader.read(4096)
                if not data:
                    break
                if len(data) >= 4 and struct.unpack("!I", data[-4:])[0] == expected:
                    break
            confirmed.set()

        reading = asyncio.ensure_future(read_confirmations())
        transfer.done = transfer.resume_from  # they asked to carry on from there (RESUME)
        try:
            with open(transfer.path, "rb") as file:
                file.seek(transfer.done)
                while chunk := file.read(CHUNK):
                    writer.write(chunk)
                    try:
                        await asyncio.wait_for(writer.drain(), IDLE_TIMEOUT)
                    except TimeoutError:
                        raise TimeoutError(f"{transfer.nick} stopped taking it") from None
                    transfer.done += len(chunk)
                    if confirmed.is_set() and transfer.done < transfer.size:
                        raise OSError(f"{transfer.nick} stopped at {transfer.percent()} percent")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(confirmed.wait(), LAST_ACK_WAIT)
        finally:
            reading.cancel()
        transfer.state = DONE
        self.say(f"Sent {transfer.name} to {transfer.nick}.")

    async def serve_chat(self, transfer: Transfer) -> None:
        """A direct chat you offered: wait for them, then talk."""
        reader, writer = await self.listen(transfer, lambda address, port: f"DCC CHAT chat {address} {port}")
        await self.chat(transfer, reader, writer)

    async def join_chat(self, transfer: Transfer) -> None:
        """A direct chat you were offered and accepted."""
        reader, writer = await self.reach(transfer)
        await self.chat(transfer, reader, writer)

    async def chat(
        self, transfer: Transfer, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        conn = self.conn
        transfer.writer = writer
        transfer.state, transfer.started = GOING, time.time()
        place = conn.open_query(transfer.place())
        self.say(f"Direct chat with {transfer.nick} started. It is called {place}; type there to talk.")
        second, count, said_too_fast = 0, 0, False
        spoken_second, spoken, last_mention, quiet = 0, 0, 0.0, [0]
        loop = asyncio.get_running_loop()
        summary: list[asyncio.TimerHandle] = []

        def say_quiet() -> None:
            if quiet[0]:
                many = "1 more line" if quiet[0] == 1 else f"{quiet[0]} more lines"
                self.say(f"{many} from {transfer.nick} in the direct chat.")
                quiet[0] = 0

        while True:
            try:
                raw = await reader.readline()
            except ValueError:
                continue  # a line too long, thrown away
            if not raw.endswith(b"\n"):
                break
            text = decode_line(raw.rstrip(b"\r\n"))
            if not text:
                continue
            # No server slows a direct chat down, so a flood of lines is left out here.
            now = int(time.monotonic())
            if now != second:
                second, count = now, 0
            count += 1
            if count > CHAT_LINES_PER_SECOND:
                if not said_too_fast:
                    said_too_fast = True
                    self.say(
                        f"{transfer.nick} is sending lines too fast in the direct chat; some are left out."
                    )
                continue
            action = text.startswith("\x01ACTION ")
            if action:
                text = text[len("\x01ACTION ") :].rstrip("\x01")
            short = f"* {transfer.nick} {text}" if action else f"{transfer.nick}: {text}"
            # Release 9.1: a flood of lines is shown, but only a few are spoken.
            if now != spoken_second:
                spoken_second, spoken = now, 0
            spoken += 1
            loud = spoken <= CHAT_SPOKEN_PER_SECOND
            mention = loud and time.monotonic() - last_mention >= CHAT_MENTION_EVERY
            if mention:
                last_mention = time.monotonic()
            if not loud:
                quiet[0] += 1
                for handle in summary:
                    handle.cancel()
                summary[:] = [loop.call_later(CHAT_QUIET_SUMMARY, say_quiet)]
            conn.add_message(
                "Direct chat from " + short,
                speak=loud,
                chat=True,
                mention=mention,
                sound="private" if loud else None,
                place=place,
            )
            conn.note_unread(place, True, short)  # every line counts as unread
            conn.log_chat(place, short)
            conn.note_links(text, transfer.nick, "direct chat")
        for handle in summary:
            handle.cancel()
        say_quiet()
        if transfer.state == GOING:
            transfer.state = DONE
            self.say(f"{transfer.nick} ended the direct chat.")

    def send_chat(self, place: str, text: str, action: bool = False) -> bool:
        """Send a line in a direct chat. Returns False if there is no such chat."""
        transfer = self.chat_with(place)
        writer = transfer.writer if transfer is not None else None
        if writer is None:
            self.say(f"The direct chat with {place.lstrip('=')} is not open. /dcc chat starts one.")
            return False
        line = text.replace("\r", " ").replace("\n", " ")
        if action:
            line = f"\x01ACTION {line}\x01"
        data = (line + "\n").encode("utf-8")
        network.call(writer.write, data)
        return True
