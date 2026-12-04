"""Reading IRC. Splitting a line from the server into its parts, tidying channel
names, and the plain-English reasons a join can fail."""

import re

from simple_irc.protocol.message import Message

# Bold, colour, italic and other formatting codes that chat programs put inside
# text: \x03 colours (with up to two numbers), \x04 hex colours, and the
# one-character codes for bold, plain, monospace, reverse, italic, strike and underline.
_CODES = re.compile(
    r"\x03(?:\d{1,2}(?:,\d{1,2})?)?|\x04(?:[0-9a-fA-F]{6}(?:,[0-9a-fA-F]{6})?)?|[\x02\x0f\x11\x16\x1d\x1e\x1f]"
)


def strip_codes(text: str) -> str:
    """Take out formatting codes, so a screen reader does not read them aloud."""
    return _CODES.sub("", text)


def split_text(text: str, limit: int) -> list[str]:
    """Cut text into pieces of at most limit bytes (in UTF-8), at spaces where
    possible, and never in the middle of a character."""
    pieces: list[str] = []
    while len(text.encode("utf-8")) > limit:
        used, cut = 0, 0
        for cut, char in enumerate(text):  # noqa: B007 - cut is used after the loop
            used += len(char.encode("utf-8"))
            if used > limit:
                break
        space = text.rfind(" ", 0, cut + 1)
        if space > cut // 2:
            pieces.append(text[:space])
            text = text[space + 1 :]
        else:
            pieces.append(text[:cut])
            text = text[cut:]
    if text or not pieces:
        pieces.append(text)
    return pieces


# Characters that can be part of a nickname, besides letters and numbers.
_NICK_CHARS = r"\w\[\]\\`^{}|-"


def mentions(nick: str, text: str) -> bool:
    """Whether text says nick as a word of its own: "apple: hi" and "hi Apple!"
    do, "pineapple" does not."""
    if not nick:
        return False
    pattern = rf"(?<![{_NICK_CHARS}]){re.escape(nick)}(?![{_NICK_CHARS}])"
    return re.search(pattern, strip_codes(text), re.IGNORECASE) is not None


def parse_line(line: str) -> tuple[str, str, list[str]]:
    """Split one IRC line into (nick, command, params). See Message for the details."""
    message = Message.parse(line)
    return message.nick, message.command, list(message.params)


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
