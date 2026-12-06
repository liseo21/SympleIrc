"""Reading IRC text: formatting codes, mentions, splitting long messages, tidying
channel names, and the plain-English reasons a join can fail. Whole lines from
the server are read by message.py."""

import re

# Bold, colour, italic and other formatting codes that chat programs put inside
# text: \x03 colours (with up to two numbers), \x04 hex colours, and the
# one-character codes for bold, plain, monospace, reverse, italic, strike and underline.
_CODES = re.compile(
    r"\x03(?:\d{1,2}(?:,\d{1,2})?)?|\x04(?:[0-9a-fA-F]{6}(?:,[0-9a-fA-F]{6})?)?|[\x02\x0f\x11\x16\x1d\x1e\x1f]"
)

# Characters you cannot see, which can fake a name or hide a word: other control
# characters (but not tab), zero-width spaces and joiners, the soft hyphen, the
# marks that turn text right to left (which can make "evil" show as "live"), and
# invisible tag characters. A screen reader may read them as nonsense, or not at all.
_HIDDEN = re.compile(
    "[\x00\x01\x05-\x08\x0a-\x0e\x10\x12-\x15\x17-\x1c\x7f\u00ad\u061c\u180e"
    "\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]"
)
# Line and paragraph separators would start a new line inside one message.
_BREAKS = re.compile("[\u2028\u2029]")


def strip_codes(text: str) -> str:
    """Take out formatting codes, so a screen reader does not read them aloud,
    and hidden characters, so nobody can fake a name or hide a word."""
    return _CODES.sub("", _HIDDEN.sub("", _BREAKS.sub(" ", text)))


_IRC_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\~", "abcdefghijklmnopqrstuvwxyz{}|^")


def irc_lower(nick: str) -> str:
    """A nickname in small letters, the way IRC servers compare them: there,
    [ ] \\ and ~ are the capitals of { } | and ^, so Bob[ and bob{ are one person."""
    return nick.translate(_IRC_LOWER)


def sendable(text: str) -> str:
    """text with anything that cannot be written as UTF-8 turned into ?. That is
    half of a character, which a broken paste or a script can produce: left in,
    it would stop the whole line from being sent."""
    return text.encode("utf-8", "replace").decode("utf-8")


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


MAX_REMEMBERED = 1000  # most places or people a per-connection note keeps (see remember)


def remember(notes: dict, key: str, value: object, limit: int = MAX_REMEMBERED) -> None:
    """notes[key] = value, forgetting the longest-unchanged notes past limit, so a
    server sending endless new names cannot make the program use ever more memory."""
    notes.pop(key, None)
    notes[key] = value
    while len(notes) > limit:
        del notes[next(iter(notes))]


MAX_NICK = 30  # longer than any server allows; each server may cut it shorter
_NICK_FIRST = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ[]\\`^{}|_"
_NICK_REST = _NICK_FIRST + "0123456789-"


def nick_problem(nick: str) -> str:
    """Why nick cannot be used as a nickname, in a sentence; "" if it can."""
    if not nick or " " in nick:
        return "Enter a nickname with no spaces."
    if len(nick) > MAX_NICK:
        return f"A nickname can be at most {MAX_NICK} characters."
    if nick[0] not in _NICK_FIRST or any(c not in _NICK_REST for c in nick):
        return (
            "A nickname can use letters, digits, and these: _ - [ ] \\ ` ^ { } |. "
            "It cannot start with a digit or -."
        )
    return ""


def user_line(nick: str) -> str:
    """The USER line sent when connecting: a user name made from the nickname
    (letters and digits, lower case, at most 10), and the nickname as real name."""
    user = "".join(c for c in nick.lower() if c.isascii() and c.isalnum())[:10] or "user"
    return f"USER {user} 0 * :{nick}"


def mentions(nick: str, text: str) -> bool:
    """Whether text says nick as a word of its own: "apple: hi" and "hi Apple!"
    do, "pineapple" does not."""
    if not nick:
        return False
    pattern = rf"(?<![{_NICK_CHARS}]){re.escape(nick)}(?![{_NICK_CHARS}])"
    return re.search(pattern, strip_codes(text), re.IGNORECASE) is not None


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


def parse_channel_keys(text: str) -> list[tuple[str, str]]:
    """A server's channels to join, with their passwords (keys, release 2.3).
    Channels are separated by commas, and a word after a channel's name that
    does not start with # or & is its password:
    '#linux, #secret hunter2' becomes [('#linux', ''), ('#secret', 'hunter2')].
    A channel is only listed once, keeping the first."""
    result: list[tuple[str, str]] = []
    for item in text.split(","):
        last: int | None = None  # the channel in this item still without a password
        after_name = False  # the word before was a channel's name, so this may be its password
        for word in item.split():
            if after_name and word[0] not in "#&":
                if last is not None:
                    result[last] = (result[last][0], word)
                last, after_name = None, False
                continue
            name = word if word[0] in "#&" else "#" + word
            after_name = True
            if name.lower() in [c.lower() for c, _ in result]:
                last = None  # listed already: this one, and its password, are left out
                continue
            result.append((name, ""))
            last = len(result) - 1
    return result


def channels_text(channels: list[tuple[str, str]]) -> str:
    """The other way: [('#linux', ''), ('#secret', 'hunter2')] becomes '#linux, #secret hunter2'."""
    return ", ".join(f"{name} {key}" if key else name for name, key in channels)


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
