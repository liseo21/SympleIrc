"""Long and pasted messages as one message (release 3.4, IRCv3 draft/multiline).

An IRC line can only hold about 400 characters of a message, so a longer one
goes out in parts, and lines you paste go out one by one: other people see
several messages. With "Send long and pasted messages as one message" ticked
(Window tab, off at first), on a server that offers multiline, they go out
together in a batch instead, and programs that know about it show one message.
Programs that do not are sent separate lines by the server, as before.

A part of a long message is marked to join straight on to the part before it
(multiline-concat); each pasted line starts on a new line. A message too big
for the server's limits goes out the old way.

Asking for multiline means the server also sends other people's messages of
several lines together, so those are put back together here, before they are
shown: a new line is shown as LINE_BREAK."""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from simple_irc.protocol.message import Message

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CAP = "draft/multiline"
CONCAT = "draft/multiline-concat"
LINE_BREAK = " / "  # how a new line inside one message is shown and spoken
MAX_LINES = 50  # the most lines sent in one batch, whatever the server allows
MAX_KEPT_LINES = 200  # the most lines of someone else's message put back together
MAX_KEPT_CHARS = 20000
MAX_OPEN = 10  # batches still arriving at once


def limits(value: str) -> tuple[int, int]:
    """The server's limits from "max-bytes=4096,max-lines=24": (bytes, lines).
    No byte limit means it cannot be used (0); no line limit means only ours."""
    found: dict[str, int] = {}
    for item in value.split(","):
        key, _, number = item.partition("=")
        if number.isdigit():
            found[key.strip()] = int(number)
    lines = found.get("max-lines", MAX_LINES)
    return found.get("max-bytes", 0), min(lines, MAX_LINES)


def split_keeping_spaces(pieces: list[str], text: str) -> list[str]:
    """split_text's pieces with the space it cut at put back on the end of the
    piece before, so joining them again gives the text back."""
    kept: list[str] = []
    at = 0
    for piece in pieces:
        at += len(piece)
        if at < len(text) and text[at] == " ":
            piece += " "
            at += 1
        kept.append(piece)
    return kept


class Multiline:
    """Sending and receiving messages of several lines, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        # Batches of someone's message still arriving: id -> (the BATCH line, the lines so far).
        self.arriving: dict[str, tuple[Message, list[Message]]] = {}

    def usable(self) -> bool:
        conn = self.conn
        return conn.frame.settings.multiline and conn.caps.has(CAP) and conn.caps.has("batch")

    # ---- sending ------------------------------------------------------------------

    def send(self, target: str, kind: str, lines: list[list[str]], tags: str = "") -> bool:
        """Send lines, each in parts that join together, as one message. False,
        sending nothing, if it cannot be used or does not fit the server's limits.
        tags, such as a reply's (release 3.5), go on the batch, so on the whole message."""
        if not self.usable():
            return False
        most_bytes, most_lines = limits(self.conn.caps.offered.get(CAP, ""))
        parts = [(index > 0, piece) for line in lines for index, piece in enumerate(line)]
        size = sum(len(piece.encode("utf-8")) for _join, piece in parts) + len(lines) - 1
        if not parts or len(parts) > most_lines or size > most_bytes:
            return False
        if any(join and not piece for join, piece in parts):
            return False  # a joined part cannot be empty
        ident = secrets.token_hex(4)
        self.conn.send_raw((f"@{tags} " if tags else "") + f"BATCH +{ident} {CAP} {target}")
        for join, piece in parts:
            tags = f"@batch={ident}" + (f";{CONCAT}" if join else "")
            self.conn.send_raw(f"{tags} {kind} {target} :{piece}")
        self.conn.send_raw(f"BATCH -{ident}")
        return True

    # ---- receiving -----------------------------------------------------------------

    def started(self, ident: str, message: Message) -> None:
        self.arriving[ident] = (message, [])
        if len(self.arriving) > MAX_OPEN:  # a server that never ends its batches
            self.arriving.pop(next(iter(self.arriving)))

    def collect(self, message: Message) -> bool:
        """A line of a message arriving in a batch: kept, not shown yet. True if it was."""
        found = self.arriving.get(message.tags.get("batch", ""))
        if found is None:
            return False
        if message.command in ("PRIVMSG", "NOTICE") and len(found[1]) < MAX_KEPT_LINES:
            found[1].append(message)
        return True

    def ended(self, ident: str) -> Message | None:
        """The whole message, once its batch ends, or None if there was nothing in it."""
        found = self.arriving.pop(ident, None)
        if found is None or not found[1]:
            return None
        opening, lines = found
        first = lines[0]
        text = ""
        for index, line in enumerate(lines):
            if index and CONCAT not in line.tags:
                text += LINE_BREAK
            text += line.param(1)
        tags = {key: value for key, value in first.tags.items() if key not in ("batch", CONCAT)}
        tags.update(opening.tags)  # the time and message id are on the BATCH line
        return Message(first.prefix, first.command, (first.param(0), text[:MAX_KEPT_CHARS]), tags)

    def forget(self) -> None:
        """A new connection: nothing is arriving."""
        self.arriving = {}
