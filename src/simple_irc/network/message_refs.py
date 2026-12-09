"""Which message is which (releases 3.5 to 3.7, IRCv3 message IDs).

A server with message-tags gives each message an ID (the msgid tag). Replying
to a message (3.5), deleting one (3.6) and reacting to one (3.7) all name the
message by its ID, so each chat line in the message list keeps a MessageRef:
the server, the channel or conversation, who wrote it, its ID and its words.

MessageMemory keeps the most recent messages on one server by ID, so that when
someone replies to a message, reacts to it or deletes it, the program can say
whose message it was and what it said."""

from __future__ import annotations

from dataclasses import dataclass

from simple_irc.protocol.irc_protocol import irc_lower

MSGID = "msgid"
REPLY_TAGS = ("+draft/reply", "+reply")  # the draft name first: it is the one servers pass on today
REACT_TAGS = ("+draft/react", "+react")
UNREACT_TAGS = ("+draft/unreact", "+unreact")  # taking a reaction back (release 3.11)
MAX_THREAD = 200  # messages shown in one conversation's window (release 3.10)
MAX_DEPTH = 50  # replies to replies followed back, at most
REDACTION_CAPS = ("draft/message-redaction", "message-redaction")
KEPT = 2000  # messages remembered on each server
SHORT = 60  # characters of a message said when naming it


@dataclass(frozen=True)
class MessageRef:
    server: str  # the server's profile id
    place: str  # the channel, or the other person in a private conversation, as written
    nick: str  # who wrote it
    msgid: str
    text: str  # what it said, as shown
    own: bool = False  # you wrote it
    reply_to: str = ""  # the ID of the message it replies to, if it is a reply (release 3.10)

    def short(self) -> str:
        """The start of what it said, for naming it."""
        text = " ".join(self.text.split())
        return text if len(text) <= SHORT else text[: SHORT - 1].rstrip() + "…"

    def whose(self) -> str:
        """ "your message" or "Sam's message"."""
        return "your message" if self.own else f"{self.nick}'s message"

    def same_place(self, server: str, place: str) -> bool:
        return self.server == server and irc_lower(self.place) == irc_lower(place)


def escape_tag(value: str) -> str:
    """A tag value written so it cannot end the tag (the opposite of message.py's)."""
    out = value.replace("\\", "\\\\").replace(";", "\\:").replace(" ", "\\s")
    return out.replace("\r", "\\r").replace("\n", "\\n")


def first_tag(tags: dict[str, str], names: tuple[str, ...]) -> str:
    """The value of the first of names found in tags, or ""."""
    return next((tags[name] for name in names if tags.get(name)), "")


class MessageMemory:
    """The most recent messages on one server, by ID."""

    def __init__(self) -> None:
        self.by_id: dict[str, MessageRef] = {}

    def keep(self, ref: MessageRef) -> None:
        self.by_id.pop(ref.msgid, None)
        self.by_id[ref.msgid] = ref
        while len(self.by_id) > KEPT:
            self.by_id.pop(next(iter(self.by_id)))

    def find(self, msgid: str) -> MessageRef | None:
        return self.by_id.get(msgid)

    def forget(self, msgid: str) -> MessageRef | None:
        return self.by_id.pop(msgid, None)

    def first_of(self, ref: MessageRef) -> str:
        """The ID of the message a run of replies started with, as far back as is known."""
        msgid = ref.msgid
        for _ in range(MAX_DEPTH):
            found = self.by_id.get(msgid)
            if found is None or not found.reply_to or found.reply_to not in self.by_id:
                return msgid
            msgid = found.reply_to
        return msgid

    def thread(self, ref: MessageRef) -> list[MessageRef]:
        """ref's conversation (release 3.10): the message it started with, and every reply
        to it or to its replies that is remembered, oldest first."""
        first = self.first_of(ref)
        found = [kept for kept in self.by_id.values() if self.first_of(kept) == first]
        return found[-MAX_THREAD:]
