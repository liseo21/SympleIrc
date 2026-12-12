"""Keeping what you typed between runs (release 8.7): with "Remember what I typed after the
program closes" ticked on the Keys tab, the lines Up and Down bring back are saved when the
program closes and are there again at the next start.

Commands that can carry a password or a private message are never kept, such as /msg,
/nickserv, /identify, /join (which can carry a channel password) and /quote."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

NEVER_KEPT = {
    "amsg",
    "auth",
    "bind",
    "ghost",
    "mode",
    "recover",
    "regain",
    "chanserv",
    "connect",
    "cs",
    "ctcp",
    "identify",
    "join",
    "login",
    "msg",
    "nickserv",
    "notice",
    "ns",
    "oper",
    "pass",
    "privmsg",
    "query",
    "quote",
    "raw",
    "register",
    "sasl",
    "server",
    "verify",
}


def keepable(line: str) -> bool:
    """Whether a typed line may be saved: not a command that can carry a secret. A line
    starting with a services word, such as IDENTIFY typed in a NickServ window, is not kept
    either, with or without a slash (release 9.1)."""
    if "password" in line.lower():
        return False
    words = line.removeprefix("/").split(maxsplit=1)
    command = words[0].lower() if words else ""
    if line.startswith("/"):
        return command not in NEVER_KEPT
    return command not in SERVICES_WORDS  # "join us at 5" is still kept


# Words that start a line typed straight to a services nick (release 9.1).
SERVICES_WORDS = frozenset({"identify", "ghost", "recover", "regain", "register", "release", "auth", "login"})


def is_services(place: str) -> bool:
    """Whether a place is a conversation with a services nick, such as NickServ: nothing
    typed there is kept (release 9.1), as chat logs leave them out too."""
    return bool(place) and place[:1] not in ("#", "&") and place.lower().endswith("serv")


def add_to_history(frame: MainFrame, line: str) -> None:
    """Put a line in the typing history, for Up and Down. Every way in comes through here
    (release 9.3), so a line typed to NickServ is never kept, however it got there."""
    frame.typing.history.add(line)
    note_typed(frame, line)


def note_typed(frame: MainFrame, line: str) -> None:
    """A line was typed: remember not to keep it if it was typed to a services nick."""
    conn = frame.servers.active
    if conn is not None and is_services(conn.channel or ""):
        frame.typing.never_kept.add(line)


def load(frame: MainFrame) -> None:
    """Starting: put the kept lines back, if you chose that."""
    if frame.settings.keep_typed:
        frame.typing.shared.lines = list(frame.settings.typed_lines)


def save(frame: MainFrame) -> None:
    """Closing: keep the lines, if you chose that. Untick it and they are forgotten."""
    never = frame.typing.never_kept
    lines = (
        tuple(line for line in frame.typing.shared.lines if keepable(line) and line not in never)
        if frame.settings.keep_typed
        else ()
    )
    if lines != frame.settings.typed_lines:
        frame.change_settings(typed_lines=lines)
