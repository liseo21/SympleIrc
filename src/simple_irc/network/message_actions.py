"""Replying to a message, deleting one, and reacting to one (IRCv3), on one server.

Release 3.5, replies: with "Show which message a message replies to, and let
me reply to one" ticked (Window tab, off at first), a message that replies to
another says so ("Sam, replying to Ann: yes"), and /reply (F2) sends yours as a
reply to the message you chose. The +draft/reply tag carries the other
message's ID; programs that do not know it show an ordinary message.

Release 3.6, deleting: with "Let me delete my messages, and say when someone
deletes one" ticked, the program asks servers for message-redaction. Then
/deletemessage (Control+Shift+Delete) deletes a message of yours, after asking,
and a message someone deletes is replaced by "Sam deleted this message" in
the message list, and that is said. Programs that do not know about it still
show the message: deleting is not a promise nobody saw it.

Release 3.7, reactions: with "Show reactions to messages, and let me react to
one" ticked, someone reacting to a message is said ("Sam reacted 👍 to your
message: hello"), and /react (Shift+F2) sends yours. A reaction is a TAGMSG
with +draft/react, naming the message with +draft/reply.

All three need the server to give messages IDs (message-tags); a server that
does not is said to, plainly, and nothing is sent."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.network.message_refs import (
    MSGID,
    REACT_TAGS,
    REDACTION_CAPS,
    REPLY_TAGS,
    UNREACT_TAGS,
    MessageMemory,
    MessageRef,
    escape_tag,
    first_tag,
)
from simple_irc.protocol.irc_protocol import irc_lower, sendable

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.protocol.message import Message

MAX_REACTION = 30  # characters in a reaction you send
MAX_GIVEN = 500  # your reactions remembered, so sending one again takes it back
MAX_REASON = 200


def in_channel(target: str) -> bool:
    return target[:1] in ("#", "&")


class MessageActions:
    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.memory = MessageMemory()
        self.given: dict[tuple[str, str], None] = {}  # (msgid, reaction) you reacted with (release 3.11)

    # ---- what can be used --------------------------------------------------------

    def problem(self, feature: str) -> str:
        """Why replies, reactions or deleting cannot be used on this server now, or "".
        feature: "replies", "reactions" or "deleting"."""
        conn = self.conn
        if not conn.registered:
            return "Not connected right now."
        if feature == "deleting" and not conn.caps.has(*REDACTION_CAPS):
            return "This server does not let messages be deleted (message-redaction, IRCv3)."
        if not conn.caps.has("message-tags"):
            return f"This server does not offer {feature} (it gives messages no IDs: message-tags, IRCv3)."
        return ""

    # ---- remembering messages ----------------------------------------------------

    def ref(self, message: Message, nick: str, place: str, text: str, own: bool = False) -> MessageRef | None:
        """The MessageRef for a message that arrived, kept for later, or None if it has no ID."""
        msgid = message.tags.get(MSGID, "")
        if not msgid or not place:
            return None
        reply_to = first_tag(message.tags, REPLY_TAGS)
        ref = MessageRef(self.conn.profile.id, place, nick, msgid, text, own, reply_to)
        self.memory.keep(ref)
        return ref

    def to_you(self, message: Message) -> bool:
        """Whether message replies to, or reacts to, a message of yours (releases 3.8, 3.9).
        Your messages are only known by their ID with echo on."""
        found = self.memory.find(first_tag(message.tags, REPLY_TAGS))
        return found is not None and found.own and not self.conn.events.is_me(message.nick)

    def counts_as_mention(self, message: Message) -> bool:
        """A reply or reaction to your message, with "count as mentions" ticked (release 3.8)."""
        return self.conn.frame.settings.reply_mentions and self.to_you(message)

    def reply_note(self, message: Message) -> str:
        """ ", replying to Ann" for a message that replies to another, if you chose to
        hear that; otherwise ""."""
        if not self.conn.frame.settings.replies:
            return ""
        msgid = first_tag(message.tags, REPLY_TAGS)
        if not msgid:
            return ""
        found = self.memory.find(msgid)
        if found is None:
            return ", replying to an earlier message"
        return ", replying to you" if found.own else f", replying to {found.nick}"

    # ---- replies (release 3.5) ---------------------------------------------------

    def send_reply(self, ref: MessageRef, text: str, action: bool = False) -> int:
        """Send text as a reply to ref, in ref's channel or conversation. Returns how
        many parts it went in, as send_chat does."""
        return self.conn.send_chat(
            ref.place, text, action=action, tags=f"+draft/reply={escape_tag(ref.msgid)}"
        )

    # ---- reactions (release 3.7) ---------------------------------------------------

    def gave(self, ref: MessageRef, reaction: str) -> bool:
        """Whether you reacted to ref with reaction, and have not taken it back."""
        return (ref.msgid, reaction) in self.given

    def note_given(self, msgid: str, reaction: str, on: bool) -> None:
        if on:
            self.given[(msgid, reaction)] = None
            while len(self.given) > MAX_GIVEN:
                self.given.pop(next(iter(self.given)))
        else:
            self.given.pop((msgid, reaction), None)

    def send_reaction(self, ref: MessageRef, reaction: str) -> str:
        """React to ref, or take the reaction back if you already gave it (release 3.11).
        Returns what to say: what was sent, or why nothing was."""
        reaction = " ".join(sendable(reaction).split())[:MAX_REACTION]
        if not reaction:
            return "Say what to react with, such as /react 👍"
        if self.gave(ref, reaction):
            return self.take_back(ref, reaction)
        tags = f"+draft/reply={escape_tag(ref.msgid)};+draft/react={escape_tag(reaction)}"
        self.conn.send_raw(f"@{tags} TAGMSG {ref.place}")
        self.note_given(ref.msgid, reaction, True)
        return f"Reacted {reaction} to {ref.whose()}: {ref.short()}"

    def take_back(self, ref: MessageRef, reaction: str = "") -> str:
        """Take back a reaction you gave to ref (release 3.11): reaction, or the latest one."""
        reaction = " ".join(sendable(reaction).split())[:MAX_REACTION]
        if not reaction:
            yours = [given for msgid, given in self.given if msgid == ref.msgid]
            if not yours:
                return f"You have not reacted to {ref.whose()}: {ref.short()}"
            reaction = yours[-1]
        tags = f"+draft/reply={escape_tag(ref.msgid)};+draft/unreact={escape_tag(reaction)}"
        self.conn.send_raw(f"@{tags} TAGMSG {ref.place}")
        self.note_given(ref.msgid, reaction, False)
        return f"Took back {reaction} from {ref.whose()}: {ref.short()}"

    def on_reaction(self, message: Message) -> bool:
        """A TAGMSG that reacts to a message, or takes a reaction back (release 3.11).
        True if it was one (shown or not)."""
        reaction = first_tag(message.tags, REACT_TAGS)
        taken_back = first_tag(message.tags, UNREACT_TAGS)
        if not (reaction or taken_back):
            return False
        conn = self.conn
        nick, target = message.nick, message.param(0)
        msgid = first_tag(message.tags, REPLY_TAGS)
        own = conn.events.is_me(nick)
        if own and msgid:  # yours, echoed back, perhaps from another of your devices
            self.note_given(msgid, reaction or taken_back, bool(reaction))
        if not conn.frame.settings.reactions or not target:
            return True
        who = "You" if own else nick
        found = self.memory.find(msgid)
        about = f"{found.whose()}: {found.short()}" if found else "an earlier message"
        if found and found.own and not own:
            about = f"your message: {found.short()}"
        if reaction:
            line = f"{who} reacted {reaction} to {about}"
        else:
            line = f"{who} took back {taken_back} from {about}"
        mention = bool(reaction) and self.counts_as_mention(message)  # release 3.8
        sound = "reaction" if reaction and self.to_you(message) else None  # release 3.9
        place = target if in_channel(target) else conn.open_query(target if own else nick)
        conn.add_message(
            conn.channel_label(target, line) if in_channel(target) else line,
            speak=True,
            chat=mention,
            mention=mention,
            sound=sound,
            skippable=not (own or mention),
            place=place,
        )
        return True

    # ---- deleting (release 3.6) ----------------------------------------------------

    def delete(self, ref: MessageRef, reason: str = "") -> str:
        """Ask the server to delete ref, one of your messages. Returns what to say."""
        if not ref.own:
            return "Only your own messages can be deleted."
        reason = " ".join(sendable(reason).split())[:MAX_REASON]
        self.conn.send_raw(f"REDACT {ref.place} {ref.msgid}" + (f" :{reason}" if reason else ""))
        return f"Asked the server to delete your message: {ref.short()}"

    def on_redact(self, message: Message) -> None:
        """REDACT target msgid [reason]: someone, or you, deleted a message."""
        conn = self.conn
        target, msgid = message.param(0), message.param(1)
        if not conn.frame.settings.redaction or not target or not msgid:
            return
        nick = message.nick
        own = conn.events.is_me(nick)
        found = self.memory.forget(msgid)
        who = "You" if own else nick
        if found is None:
            whose = "a message"
        elif found.own:
            whose = "your message"
        elif irc_lower(found.nick) == irc_lower(nick):
            whose = "their message"
        else:
            whose = found.whose()
        reason = message.param(2)
        conn.frame.replace_message(conn.profile.id, msgid, f"{who} deleted this message.")
        line = f"{who} deleted {whose}" + (f": {found.short()}" if found and own else "")
        line += f" (reason: {reason})" if reason else ""
        line += "."
        if in_channel(target):
            conn.add_message(conn.channel_label(target, line), speak=True, skippable=not own, place=target)
        else:
            conn.add_message(
                line, speak=True, skippable=not own, place=conn.open_query(target if own else nick)
            )

    def on_fail(self, message: Message) -> None:
        """FAIL REDACT code ... description: a message could not be deleted. Other FAIL
        lines are server_notes.py's (release 3.12)."""
        if message.param(0).upper() != "REDACT":
            return
        why = message.params[-1] if len(message.params) > 2 else "no reason given"
        self.conn.add_message(f"The message could not be deleted: {why}", speak=True)
