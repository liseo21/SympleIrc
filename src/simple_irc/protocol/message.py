"""One line from an IRC server, split into its parts."""

from __future__ import annotations

from dataclasses import dataclass, field

# How IRCv3 tag values write characters that would otherwise end the tag.
_TAG_ESCAPES = {":": ";", "s": " ", "\\": "\\", "r": "\r", "n": "\n"}


def _unescape_tag(value: str) -> str:
    out = []
    i = 0
    while i < len(value):
        char = value[i]
        if char == "\\" and i + 1 < len(value):
            i += 1
            out.append(_TAG_ESCAPES.get(value[i], value[i]))
        elif char != "\\":  # a backslash at the very end is dropped
            out.append(char)
        i += 1
    return "".join(out)


@dataclass(frozen=True)
class Message:
    """A line such as ":bob!u@host PRIVMSG #chan :hello there" is
    prefix "bob!u@host", command "PRIVMSG" and params ("#chan", "hello there").

    A line may start with IRCv3 tags, such as "@time=2026-01-01T00:00:00Z". They
    are kept in tags, so they never get mistaken for the command."""

    prefix: str = ""  # who it is from: nick!user@host, or a server name. Blank if not given.
    command: str = ""  # in capitals, such as PRIVMSG, or a number such as 001
    params: tuple[str, ...] = ()  # the last one may contain spaces
    tags: dict[str, str] = field(default_factory=dict, compare=False, hash=False)

    @classmethod
    def parse(cls, line: str) -> Message:
        tags = {}
        if line.startswith("@"):
            block, _, line = line[1:].partition(" ")
            line = line.lstrip(" ")
            for item in block.split(";"):
                if item:
                    key, _, value = item.partition("=")
                    tags[key] = _unescape_tag(value)
        prefix = ""
        if line.startswith(":"):
            prefix, line = line[1:].split(" ", 1) if " " in line else (line[1:], "")
        if " :" in line:
            head, trailing = line.split(" :", 1)
            parts = head.split()
            parts.append(trailing)
        else:
            parts = line.split()
        if not parts:
            return cls()
        return cls(prefix, parts[0].upper(), tuple(parts[1:]), tags)

    @property
    def nick(self) -> str:
        """Who sent it: the part of the prefix before the "!"."""
        return self.prefix.split("!")[0]

    def param(self, index: int) -> str:
        """One of the params, or "" if there are not that many."""
        return self.params[index] if index < len(self.params) else ""

    @property
    def is_error_reply(self) -> bool:
        """A numbered reply from 400 to 599, such as "no such nick"."""
        return self.command.isdigit() and self.command[0] in "45"
