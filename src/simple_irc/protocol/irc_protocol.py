"""Reading IRC. Splitting a line from the server into its parts, tidying channel
names, and the plain-English reasons a join can fail."""

import re


def parse_line(line: str) -> tuple[str, str, list[str]]:
    """Split one IRC line into (nick, command, params)."""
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
        return "", "", []
    nick = prefix.split("!")[0]
    return nick, parts[0].upper(), parts[1:]


# Reasons a join can fail, in plain words. The key is the server's number for it.
JOIN_FAILURES = {
    "471": "the channel is full",
    "473": "the channel is invite only",
    "474": "you are banned from that channel",
    "475": "the channel key is wrong, or a key is needed",
    "476": "that is not a valid channel name",
    "405": "you are already in too many channels",
    "477": "you need to be logged in to NickServ to join that channel",
}


def parse_channels(text: str) -> list[str]:
    """Turn 'linux, python  ##test' into ['#linux', '#python', '##test']."""
    result: list[str] = []
    for name in re.split(r"[,\s]+", text):
        if not name:
            continue
        if name[0] not in "#&":
            name = "#" + name
        if name.lower() not in [c.lower() for c in result]:
            result.append(name)
    return result


def decode_line(raw: bytes) -> str:
    """Turn one line of bytes from the server into text. Most servers use UTF-8,
    but some older clients send Windows text, so fall back to that."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def is_ctcp_request(text: str) -> bool:
    """CTCP is how clients ask each other things, such as which client you use.
    Actions (/me) are also sent this way, but they are handled as chat."""
    return text.startswith("\x01") and not text.startswith("\x01ACTION")
