"""Separate windows (buffers), if you switch them on in settings: one for each
server's status, one for each channel and one for each private conversation,
with "All messages" first, which is the single list the program has always had.

Every line goes into All messages and into its own window, whether separate
windows are on or not, so switching them on shows what came before. The
message list shows the window you are in. Choosing a window also makes it
where you type; and going somewhere else to type (/channel, /query, Control+J,
Control+Page Down) takes you to its window, unless you are in All messages.

You move between them with the Windows list (Alt+N), Control+Tab and
Control+Shift+Tab, Alt+1 to 9, or /window. A line that belongs to no channel or
conversation, such as a reply to /whois, goes to the window you are in if it is
the same server's, and otherwise to that server's status window."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.message_refs import MessageRef
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

Key = tuple[str, str]  # (the server's id, the place in small letters); "" for the status window
ALL: Key = ("", "")
MAX_LINES = 5000  # lines kept in each window, the same as the message list
TRIM_BY = 1000  # how many of the oldest go once it is full


@dataclass
class Buffer:
    key: Key
    place: str = ""  # the channel or conversation as written, or "" for a status window
    lines: list[str] = field(default_factory=list)  # as shown, with the time if you chose it
    times: list[datetime] = field(default_factory=list)
    refs: list[MessageRef | None] = field(
        default_factory=list
    )  # which message each line is (message_refs.py)
    new: int = 0  # messages from other people since you were last here
    mentions: int = 0  # how many of those mention you

    def add(self, text: str, when: datetime, ref: MessageRef | None = None) -> None:
        self.lines.append(text)
        self.times.append(when)
        self.refs.append(ref)
        if len(self.lines) > MAX_LINES:
            del self.lines[:TRIM_BY]
            del self.times[:TRIM_BY]
            del self.refs[:TRIM_BY]

    def replace(self, server: str, msgid: str, shown: Callable[[datetime], str]) -> None:
        """Put new words in place of a message (one that was deleted, release 3.6)."""
        for index, ref in enumerate(self.refs):
            if ref is not None and ref.server == server and ref.msgid == msgid:
                self.lines[index] = shown(self.times[index])
                self.refs[index] = None


class Buffers:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.all = Buffer(ALL)
        self.others: dict[Key, Buffer] = {}  # every other window, in the order they were made
        self.shown: Key = ALL
        self.synced: Key | None = None  # where you were typing when the window last followed you

    @property
    def enabled(self) -> bool:
        return self.frame.settings.buffers

    # ---- which window a line belongs to ---------------------------------------------

    def connection(self, server_id: str) -> ServerConnection | None:
        for conn in self.frame.connections:
            if conn.profile.id == server_id:
                return conn
        return None

    def key_for(self, source: ServerConnection | None, place: str | None) -> Key:
        """The window for a line. place None means it belongs to no channel or
        conversation; "" means the server's status window."""
        if source is None:
            return self.shown
        server = source.profile.id
        if place:
            return (server, irc_lower(place))
        if place is None and self.shown != ALL and self.shown[0] == server:
            return self.shown
        return (server, "")

    def buffer(self, key: Key, place: str = "") -> Buffer:
        if key == ALL:
            return self.all
        found = self.others.get(key)
        if found is None:
            found = self.others[key] = Buffer(key, place)
        elif place and not found.place:
            found.place = place
        return found

    def add(
        self,
        key: Key,
        place: str | None,
        text: str,
        when: datetime,
        chat: bool,
        mention: bool,
        ref: MessageRef | None = None,
    ) -> bool:
        """Keep a line, in All messages and in its own window. True if it belongs
        in the message list now."""
        self.all.add(text, when, ref)
        if key == ALL:
            return True
        buffer = self.buffer(key, place or "")
        buffer.add(text, when, ref)
        if key != self.shown and self.shown != ALL and chat:
            buffer.new += 1
            buffer.mentions += mention
            self.refresh_list()
        elif len(self.others) != self.frame.windows_list.GetCount() - 1:
            self.refresh_list()  # a new window
        return self.shown == ALL or key == self.shown

    def heard(self, key: Key, mention: bool) -> bool:
        """Whether a line may be spoken, if you chose to hear only the window you are in."""
        settings = self.frame.settings
        if not (self.enabled and settings.speak_shown_only) or self.shown == ALL:
            return True
        return mention or key == self.shown

    # ---- the order and names of the windows ------------------------------------

    def ordered(self) -> list[Buffer]:
        """All messages, then each server in the order of your settings: its status
        window first, then its channels and conversations, as they began."""
        found = [self.all]
        servers = [conn.profile.id for conn in self.frame.connections]
        gone = [b for b in self.others.values() if b.key[0] not in servers]
        for server in servers:
            mine = [b for b in self.others.values() if b.key[0] == server]
            found += sorted(mine, key=lambda b: b.key[1] != "")  # the status window first, else as made
        return found + gone

    def label(self, buffer: Buffer) -> str:
        if buffer.key == ALL:
            return "All messages"
        conn = self.connection(buffer.key[0])
        server = conn.name if conn else "A removed server"
        if not buffer.place:
            name = f"{server} status"
        else:
            kind = "" if buffer.place[:1] in "#&" else ", private"
            name = buffer.place + kind
            if len(self.frame.connections) > 1:
                name = f"{server}, {name}"
        if buffer.new:
            name += f", {buffer.new} new"
        if buffer.mentions:
            name += f", {buffer.mentions} mention{'' if buffer.mentions == 1 else 's'}"
        return name

    def refresh_list(self) -> None:
        """Bring the Windows list up to date, changing only what changed, so a
        screen reader is not sent back to the top of it."""
        listbox = self.frame.windows_list
        labels = [self.label(b) for b in self.ordered()]
        if listbox.GetCount() != len(labels):
            listbox.Set(labels)
        else:
            for index, label in enumerate(labels):
                if listbox.GetString(index) != label:
                    listbox.SetString(index, label)
        keys = [b.key for b in self.ordered()]
        if self.shown in keys and listbox.GetSelection() != keys.index(self.shown):
            listbox.SetSelection(keys.index(self.shown))

    # ---- showing a window ----------------------------------------------------------

    def show(self, key: Key, take_typing: bool = True) -> None:
        """Show a window in the message list. take_typing also makes it where you type."""
        frame = self.frame
        buffer = self.buffer(key)
        buffer.new = buffer.mentions = 0
        self.shown = key
        frame.messages.Set(buffer.lines)
        frame.line_times = list(buffer.times)
        frame.line_refs = list(buffer.refs)
        if take_typing and key != ALL:
            conn = self.connection(key[0])
            if conn is not None:
                frame.servers.active = conn
                found = conn.find_place(buffer.place) if buffer.place else None
                if found:
                    conn.switch_to(found)
        self.synced = self.typing_key()
        self.refresh_list()
        frame.people.moved()

    def typing_key(self) -> Key | None:
        """The window for where your typing goes now."""
        conn = self.frame.servers.active
        if conn is None:
            return None
        return (conn.profile.id, irc_lower(conn.channel) if conn.channel else "")

    def follow(self) -> None:
        """If where you type has changed since the window last followed you, go to its window."""
        if not self.enabled:
            return
        now = self.typing_key()
        if now is None or now == self.synced:
            return
        self.synced = now
        if self.shown != ALL:
            conn = self.frame.servers.active
            self.buffer(now, conn.channel or "" if conn else "")
            self.show(now, take_typing=False)

    def apply_setting(self) -> None:
        """Separate windows were switched on or off in settings."""
        frame = self.frame
        frame.show_windows_list(self.enabled)
        if not self.enabled and self.shown != ALL:
            self.show(ALL, take_typing=False)
        self.synced = self.typing_key()
        self.refresh_list()

    # ---- moving between them -------------------------------------------------------

    def go(self, buffer: Buffer) -> None:
        self.show(buffer.key)
        self.frame.review.speak_now(self.label(buffer) if buffer.key == ALL else self.label_after(buffer))

    def label_after(self, buffer: Buffer) -> str:
        """A window's name once you are in it, with how many lines it has."""
        count = len(buffer.lines)
        return f"{self.label(buffer)}, {count} line{'' if count == 1 else 's'}"

    def step(self, direction: int) -> None:
        """Control+Tab goes to the next window, Control+Shift+Tab to the one before."""
        windows = self.ordered()
        keys = [b.key for b in windows]
        index = keys.index(self.shown) if self.shown in keys else 0
        self.go(windows[(index + direction) % len(windows)])

    def jump(self, number: int) -> None:
        """Alt+1 to 9: straight to that window in the list."""
        windows = self.ordered()
        if number > len(windows):
            self.frame.review.speak_now(f"There are only {len(windows)} windows.")
            return
        self.go(windows[number - 1])

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def command(self, command: str, argument: str) -> None:
        """/windows lists them; /window name or number goes to one."""
        if not self.enabled:
            self.say("Separate windows are off. Switch them on in settings, with Control+comma.")
            return
        windows = self.ordered()
        if command == "windows" or not argument:
            names = "; ".join(f"{n}, {self.label(b)}" for n, b in enumerate(windows, 1))
            self.say(f"{len(windows)} windows: {names}.")
            return
        wanted = argument.strip()
        if wanted.lower() in ("next", "previous"):
            self.step(1 if wanted.lower() == "next" else -1)  # Control+Tab, Control+Shift+Tab
            return
        if wanted.isdigit() and int(wanted) >= 1:
            self.jump(int(wanted))  # Alt+1 to 9
            return
        lowered = wanted.lower()
        matches = [b for b in windows if self.label(b).lower().startswith(lowered)]
        matches = matches or [b for b in windows if lowered in self.label(b).lower()]
        if len(matches) == 1:
            self.go(matches[0])
        elif matches:
            self.say("That matches more than one window: " + "; ".join(self.label(b) for b in matches) + ".")
        else:
            self.say(f"No window called {wanted}. Type /windows to list them.")

    def close_shown(self) -> bool:
        """/close in a window: close it. True if this dealt with /close; False
        leaves it to the server (ending a private conversation, which also
        closes its window)."""
        if not self.enabled or self.shown == ALL:
            return False
        buffer = self.buffer(self.shown)
        conn = self.connection(self.shown[0])
        if not buffer.place:
            self.say("A server's status window stays open. Use /disconnect to stop the server.")
            return True
        if buffer.place[:1] in "#&" and conn is not None and conn.find_place(buffer.place):
            self.say(f"You are still in {buffer.place}. Leave it with /part, then close its window.")
            return True
        open_query = buffer.place[:1] not in "#&" and conn is not None and conn.find_place(buffer.place)
        self.forget(self.shown)
        if open_query and conn is not None:
            conn.handle_command("close", buffer.place)  # says so, in the window you are in now
        return True

    def in_status_window(self) -> bool:
        return self.enabled and self.shown != ALL and not self.shown[1]

    def rename(self, server: str, old: str, new: str) -> None:
        """A channel was renamed (release 3.13): its window keeps its place in the
        list and its lines, under the new name."""
        before, after = (server, irc_lower(old)), (server, irc_lower(new))
        if before not in self.others or after in self.others:
            return
        self.others = {(after if key == before else key): buffer for key, buffer in self.others.items()}
        buffer = self.others[after]
        buffer.key, buffer.place = after, new
        if self.shown == before:
            self.shown = after
        if self.synced == before:
            self.synced = after
        self.refresh_list()

    def forget(self, key: Key) -> None:
        """Close a window, and go to the one before it in the list."""
        keys = [b.key for b in self.ordered()]
        before = keys[max(keys.index(key) - 1, 0)] if key in keys else ALL
        self.others.pop(key, None)
        self.show(before, take_typing=True)
        self.frame.review.speak_now(self.label(self.buffer(before)))
