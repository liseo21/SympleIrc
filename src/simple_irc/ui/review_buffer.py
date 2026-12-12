"""The hidden review buffer: Ctrl+1 to 9 and Ctrl+0 repeat recent messages, and
Ctrl with the arrow keys steps through history."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.protocol.links import LinkRecord, find_links
from simple_irc.settings.say_as import has_any
from simple_irc.settings.settings_store import MAX_PLACE_NOTE, place_note, place_voice, with_place_note
from simple_irc.ui import links_support, speech, typed_kept
from simple_irc.ui.finding_support import how_long_ago

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

    Where = tuple[ServerConnection, str]  # the server and channel or conversation of a message

MAX_LINES = 2000  # lines kept for Ctrl+Up and Ctrl+Down
SHORT = 3  # messages this long or shorter, such as "ok" and "lol", can be skipped (release 4.56)
JUMP = 10  # how many messages Shift+F5 and F6 move (release 4.72)
LONG = 200  # messages longer than this are found by Alt+F7 and F8 (release 4.77)
GAP = 600  # seconds of quiet in a place before a message starts a new conversation (release 4.78)
# "* bob waves", at the start or after where it was (release 4.76).
ACTION = re.compile(r"(^|, )\* (?=\S)")
# "You: hi" or "You to bob: hi", at the start or after where it was (release 4.75).
# "bob: yes" or "bob, yes": the name a message starts with, the one it answers (release 4.85).
LEADING_NAME = re.compile(r"^([^\s:,]+)[:,]\s")
# "#python-help" in a message, not "C#" or "#1" on its own; a full stop after it is left off (release 4.82).
CHANNEL_NAME = re.compile(r"(?<![\w#&])[#&][^\s,:;!?'\"()<>\x07]*[^\s,:;!?'\"()<>\x07.]")
YOURS = re.compile(r"(^|, )You( to [^:]+)?: ")
MAX_HISTORY = 200  # chat messages kept for Ctrl+1 to 9 and Alt+Shift+Left and Right
MAX_MENTIONS = 50
MAX_READ_ON = 100  # messages Alt+Shift+G reads at most, the newest ones


def short_ago(when: datetime, now: datetime) -> str:
    """How long ago, the short way, after a message (release 4.51): "5 minutes ago"."""
    minutes = int((now - when).total_seconds()) // 60
    if minutes < 1:
        return "Just now"
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    return f"{days} day{'s' if days != 1 else ''} ago"


def quiet_for(seconds: float) -> str:
    """How long a quiet spell was, the short way (release 4.80): "25 minutes", "2 hours"."""
    minutes = int(seconds) // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''}"
    days = hours // 24
    return f"{days} day{'s' if days != 1 else ''}"


class ReviewBuffer:
    """Everything the window printed, and your reading places in it."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.all_lines: list[str] = []  # everything the client prints
        self.all_times: list[datetime] = []  # when each of them arrived, for Control+T
        self.history: list[str] = []  # recent chat messages from other people
        self.history_times: list[datetime] = []
        self.history_who: list[str] = []  # who sent each, for Alt+Shift+Up and Down (release 4.25)
        self.history_mention: list[bool] = []  # which name you, for Control+Shift+Page Up and Down (4.29)
        self.history_bot: list[bool] = []  # which came from a bot, for skipping them (release 4.50)
        self.history_where: list[Where | None] = []  # where each was said (release 4.34)
        self.mentions: list[str] = []  # messages that mention you, and private messages
        # Your reading places. None means "past the newest line", which is
        # where you are until you start stepping back.
        self.review_pos: int | None = None
        self.to_who = ""  # whose answers Control+F1 and F3 follow (release 4.79)
        self.to_place: int | None = None  # where they last landed
        # /betweenback and /betweennext (release 5.5): the two people, and where they last landed.
        self.between_pair: tuple[str, str] = ("", "")
        self.between_place: int | None = None
        self._chat_pos: int | None = None  # chat_pos, below
        self.arrived = 0  # chat messages that came while you were reading back (release 4.43)
        self.saved_places: dict[tuple[str, str], int | None] = {}  # each channel's place (4.44)
        self.spoke_at: dict[tuple[str, str], datetime] = {}  # when you last spoke in each place (4.63)
        self.asked: dict[tuple[str, str], tuple[datetime, str]] = {}  # your last question there (6.3)
        self.place_key: tuple[str, str] | None = None  # the channel whose place chat_pos is
        self.mark_pos: int | None = None  # the message you marked with Alt+Shift+X (release 4.31)
        self.before_jump: int | None = None  # where you were before a jump, for Alt+Shift+Z (4.39)
        self.jumped = False
        self.last_step: Literal["all", "chat"] | None = None  # which of them you used last

    @property
    def chat_pos(self) -> int | None:
        """Your place among the chat messages, for Alt+Shift+Left and Right and the other
        reading keys. Moving it moves the message list too, if you chose that (release 4.42)."""
        return self._chat_pos

    @chat_pos.setter
    def chat_pos(self, value: int | None) -> None:
        if self._chat_pos is None or value is None:
            self.arrived = 0  # leaving the newest, or back at it: start counting again
        self._chat_pos = value
        if value is not None:
            self.select_in_list(value)

    def select_in_list(self, place: int) -> None:
        """Select the message you are on in the message list, so the keys for the line you
        are on there act on it, if you chose that (release 4.42). Focus stays where it is."""
        if not self.frame.settings.list_follows or not 0 <= place < len(self.history):
            return
        frame = self.frame
        wanted = frame.with_time(self.history[place], self.history_times[place])
        messages = frame.messages
        for index in range(messages.GetCount() - 1, -1, -1):
            if messages.GetString(index) == wanted:
                messages.SetSelection(index)
                return

    def sync_place(self) -> None:
        """With the reading keys staying in the channel you are in and each channel keeping its
        own place, swap places when you have moved to another channel (release 4.44)."""
        settings = self.frame.settings
        if not (settings.review_here and settings.place_per_channel):
            return
        conn = self.frame.servers.active
        key = (conn.profile.id, irc_lower(conn.channel)) if conn is not None and conn.channel else None
        if key == self.place_key:
            return
        if self.place_key is not None:
            self.saved_places[self.place_key] = self._chat_pos
        self.place_key = key
        self._chat_pos = self.saved_places.get(key) if key else None
        self.arrived = 0

    def came_while(self) -> str:
        """ " 3 came while you were reading.", for "End of messages.", if you chose that (4.43),
        or chose not to hear new messages while reading back (4.64)."""
        settings = self.frame.settings
        if not (settings.say_arrived or settings.quiet_reading) or not self.arrived:
            return ""
        first = max(0, len(self.history) - self.arrived)
        count = sum(1 for place in range(first, len(self.history)) if self.in_view(place))
        return f" {count} came while you were reading." if count else ""

    def reading_back(self) -> bool:
        """Whether your reading place is on an older message, not past the newest."""
        return self._chat_pos is not None

    def record(
        self,
        text: str,
        chat: bool,
        mention: bool,
        when: datetime | None = None,
        who: str = "",
        where: Where | None = None,
    ) -> None:
        """Remember a line that was just shown. Your reading place stays on the same line."""
        when = when or datetime.now()
        self.all_lines.append(text)
        self.all_times.append(when)
        if len(self.all_lines) > MAX_LINES:
            self.all_lines.pop(0)
            self.all_times.pop(0)
            if self.review_pos is not None:
                self.review_pos = max(0, self.review_pos - 1)
        if chat:
            self.history.append(text)
            self.history_times.append(when)
            self.history_who.append(who)
            self.history_mention.append(mention)
            self.history_where.append(where)
            self.history_bot.append(bool(who and where and where[0].members.is_bot(who)))
            if self._chat_pos is not None:
                self.arrived += 1
            if len(self.history) > MAX_HISTORY:
                self.history.pop(0)
                self.history_times.pop(0)
                self.history_who.pop(0)
                self.history_mention.pop(0)
                self.history_where.pop(0)
                self.history_bot.pop(0)
                if self._chat_pos is not None:
                    self._chat_pos = max(0, self._chat_pos - 1)
                for key, saved in self.saved_places.items():
                    if saved is not None:
                        self.saved_places[key] = max(0, saved - 1)
                if self.mark_pos is not None:
                    self.mark_pos = self.mark_pos - 1 if self.mark_pos > 0 else None
                if self.before_jump is not None:
                    self.before_jump = max(0, self.before_jump - 1)
        if mention:
            self.mentions.append(text)
            self.mentions = self.mentions[-MAX_MENTIONS:]

    def speak_now(self, text: str, as_written: bool = False) -> None:
        """Speak right away, even if automatic speaking is switched off. as_written: not
        changed by the words you chose to say another way (release 3.22), for /sayas itself."""
        if speech.SPEAKER is None:
            self.frame.append_line("Speech is not available.")
            return
        try:
            said = text if as_written else self.frame.spoken(text)
            speech.say(said, interrupt=True, braille=self.frame.settings.braille)
        except Exception as error:
            self.frame.append_line("Speech error: " + str(error))

    def on_key(self, event: wx.KeyEvent) -> None:
        """Arrow keys step through the hidden review buffer. Control+Up and Down step
        through every line the client printed. Alt+Shift+Left and Right step through
        just the messages from other people (release 3.75: they were Control+Left and
        Right, which now always jump by word, as in any text box)."""
        if self.frame.key_help:  # release 6.9: say what the key does instead
            from simple_irc.ui import key_help_news

            if key_help_news.on_key(self.frame, event):
                return
        settings = self.frame.settings
        code = event.GetKeyCode()
        control, alt, shift = event.ControlDown(), event.AltDown(), event.ShiftDown()
        if settings.review_buffer and control and not alt and not shift and code in (wx.WXK_UP, wx.WXK_DOWN):
            self.step("all", -1 if code == wx.WXK_UP else 1)
            return
        chat_key = alt and shift and not control and code in (wx.WXK_LEFT, wx.WXK_RIGHT)
        if settings.review_buffer and settings.chat_arrows and chat_key:
            self.step("chat", -1 if code == wx.WXK_LEFT else 1)
            return
        person_key = alt and shift and not control and code in (wx.WXK_UP, wx.WXK_DOWN)
        if settings.review_buffer and person_key:  # release 4.25, also /follow
            self.follow(-1 if code == wx.WXK_UP else 1)
            return
        end_key = alt and shift and not control and code in (wx.WXK_HOME, wx.WXK_END)
        if settings.review_buffer and end_key:  # release 4.28, also /oldest and /newest
            self.go_to_end(code == wx.WXK_END)
            return
        event.Skip()

    def in_view(self, place: int) -> bool:
        """Whether a chat message counts for the reading keys: always, unless the setting
        to stay in the channel you are in is on and it came from somewhere else (release 4.34),
        or the setting to skip bots is on and a bot sent it (release 4.50)."""
        if self.frame.settings.skip_bots and self.history_bot[place]:
            return False
        if self.frame.settings.skip_short and len(self.body_of(place).strip()) <= SHORT:
            return False  # release 4.56
        if self.frame.settings.skip_hushed and self.hushed(place):
            return False  # release 4.69
        if self.frame.settings.skip_hidden and self.hidden_by_words(place):
            return False  # release 4.92
        if not self.frame.settings.review_here:
            return True
        where = self.history_where[place]
        conn = self.frame.servers.active
        if where is None or conn is None or not conn.channel:
            return False
        return where[0] is conn and irc_lower(where[1]) == irc_lower(conn.channel)

    def in_view_places(self) -> list[int]:
        self.sync_place()
        return [place for place in range(len(self.history)) if self.in_view(place)]

    def step(self, which: Literal["all", "chat"], direction: int) -> None:
        """Move one step older (-1) or newer (+1) and speak that line."""
        self.last_step = which
        if which == "all":
            items = self.all_lines
            position = self.review_pos
            shown = list(range(len(items)))
        else:
            items = self.history
            shown = self.in_view_places()  # first: it may swap in this channel's place
            position = self.chat_pos

        if not shown:
            self.speak_now("Nothing here yet.")
            return

        if position is None or position > len(items):
            position = len(items)
        new_position: int | None = position + direction
        assert new_position is not None
        while 0 <= new_position < len(items) and new_position not in shown:
            new_position += direction

        if new_position < 0:
            new_position = shown[0]
            self.speak_now("Oldest. " + items[new_position])
        elif new_position >= len(items):
            new_position = None
            self.speak_now("End of messages." + (self.came_while() if which == "chat" else ""))
        elif which == "chat" and (
            self.frame.settings.say_ago or self.frame.settings.say_number or self.frame.settings.say_gap
        ):
            extra = []
            quiet = self.gap_before(new_position) if self.frame.settings.say_gap else None
            if quiet is not None and quiet >= GAP:  # release 4.80
                extra.append(f"After {quiet_for(quiet)} of quiet")
            if self.frame.settings.say_ago:  # release 4.51
                extra.append(short_ago(self.history_times[new_position], datetime.now()))
            if self.frame.settings.say_number:  # release 4.68
                extra.append(f"{shown.index(new_position) + 1} of {len(shown)}")
            self.speak_now(f"{items[new_position]}. {'. '.join(extra)}." if extra else items[new_position])
        else:
            self.speak_now(items[new_position])

        if which == "all":
            self.review_pos = new_position
        else:
            self.chat_pos = new_position

    def follow(self, direction: int) -> None:
        """Alt+Shift+Up and Down, or /follow: the message before (-1) or after (+1)
        from the same person as the chat message you are on, or the newest if you
        are on none (release 4.25). It shares its place with Alt+Shift+Left and Right."""
        items = self.history
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        position = self.chat_pos
        if position is None or position >= len(items):
            position = len(items)  # past the newest: start from the newest message's sender
            who = self.history_who[shown[-1]]
        else:
            who = self.history_who[position]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        place = position + direction
        while 0 <= place < len(items) and (
            irc_lower(self.history_who[place]) != irc_lower(who) or place not in shown
        ):
            place += direction
        if not 0 <= place < len(items):
            self.speak_now(f"No {'earlier' if direction < 0 else 'later'} message from {who}.")
            return
        self.chat_pos = place
        self.last_step = "chat"
        self.speak_now(items[place])

    def go_to_end(self, newest: bool) -> None:
        """Alt+Shift+Home and End, or /oldest and /newest: jump to the oldest or newest
        message from other people, sharing the place of Alt+Shift+Left and Right (release 4.28)."""
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        place = shown[-1] if newest else shown[0]
        self.jumping()
        self.chat_pos = place
        self.last_step = "chat"
        self.speak_now(("Newest. " if newest else "Oldest. ") + self.history[place])

    def step_mention(self, direction: int) -> None:
        """Control+Shift+Page Up and Down, or /mentionback and /mentionnext: the message
        before (-1) or after (+1) the one you are on that names you, or is private, so
        you can then read around it (release 4.29)."""
        shown = [place for place in self.in_view_places() if self.history_mention[place]]
        self.step_among(shown, direction, "No messages that name you yet.", "message that names you")

    def step_question(self, direction: int) -> None:
        """Alt+Shift+F5 and F6, or /questionback and /questionnext: the message before (-1)
        or after (+1) the one you are on that ends with a question mark (release 4.53)."""
        shown = [place for place in self.in_view_places() if self.history[place].rstrip().endswith("?")]
        self.step_among(shown, direction, "No questions yet.", "question")

    def step_link(self, direction: int) -> None:
        """Alt+Shift+F1 and F2, or /linkback and /linknext: the message before (-1) or after
        (+1) the one you are on that has a web address; Alt+Shift+U opens it (release 4.58)."""
        shown = [place for place in self.in_view_places() if find_links(self.history[place])]
        self.step_among(shown, direction, "No messages with links yet.", "message with a link")

    def step_friend(self, direction: int) -> None:
        """Control+Shift+F1 and F2, or /friendback and /friendnext: the message before (-1)
        or after (+1) the one you are on from someone on your friends list (release 4.62)."""
        active = self.frame.servers.active

        def friend(place: int) -> bool:
            who = self.history_who[place]
            where = self.history_where[place]
            conn = where[0] if where else active
            return bool(who) and conn is not None and conn.notify.watching(who)

        shown = [place for place in self.in_view_places() if friend(place)]
        self.step_among(shown, direction, "No messages from your friends yet.", "message from a friend")

    def step_operator(self, direction: int) -> None:
        """Control+Shift+F4 and F5, or /opback and /opnext: the message before (-1) or after
        (+1) the one you are on from an operator of its channel (release 4.65)."""

        def operator(place: int) -> bool:
            who = self.history_who[place]
            where = self.history_where[place]
            return bool(who) and where is not None and where[0].members.is_operator(where[1], who)

        shown = [place for place in self.in_view_places() if operator(place)]
        self.step_among(shown, direction, "No messages from operators yet.", "message from an operator")

    def first_unread(self, conn: ServerConnection, place: str, count: int) -> str | None:
        """Control+J with "goes to the first unread message" on (release 4.66): put your
        reading place on the first of the count newest messages in place, and give it."""
        here = (conn, place)
        mine = [spot for spot in self.in_view_places() if self.same_place(self.history_where[spot], here)]
        if not mine or count < 1:
            return None
        first = mine[-min(count, len(mine))]
        self.jumping()
        self.chat_pos = first
        self.last_step = "chat"
        return self.history[first]

    def spoke(self, conn: ServerConnection, place: str, text: str = "") -> None:
        """You just sent a message in place, for /sincemine (release 4.63). A question
        is kept for /myquestion (release 6.3)."""
        self.spoke_at[(conn.profile.id, irc_lower(place))] = datetime.now()
        if text.rstrip().endswith("?"):
            self.asked[(conn.profile.id, irc_lower(place))] = (datetime.now(), text.strip())

    def my_question(self) -> None:
        """/myquestion: whether anyone answered the last question you asked in the place
        you are in, by starting a message with your name. The first answer becomes your
        reading place (release 6.3)."""
        conn = self.frame.servers.active
        if conn is None or not conn.channel:
            self.speak_now("Go to a channel or conversation first.")
            return
        asked = self.asked.get((conn.profile.id, irc_lower(conn.channel)))
        if asked is None:
            self.speak_now(f"You have not asked a question in {conn.channel} since the program started.")
            return
        when, question = asked
        ago = how_long_ago(when, datetime.now())
        for spot in range(len(self.history)):
            where = self.history_where[spot]
            if self.history_times[spot] < when or where is None or where[0] is not conn:
                continue
            if irc_lower(where[1]) != irc_lower(conn.channel):
                continue
            match = LEADING_NAME.match(self.body_of(spot))
            private = conn.channel[:1] not in ("#", "&")
            if private or (match and irc_lower(match.group(1)) == irc_lower(conn.nick)):
                self.jumping()
                self.chat_pos = spot
                self.last_step = "chat"
                self.speak_now(f"{self.history_who[spot]} answered: {self.history[spot]}")
                return
        self.speak_now(f"No one has answered yet. You asked at {ago}: {question}")

    def since_mine(self) -> None:
        """Control+Shift+F3, or /sincemine: go to the first message after the last thing you
        said in the channel or conversation you are in (release 4.63)."""
        conn = self.frame.servers.active
        if conn is None or not conn.channel:
            self.speak_now("You are not in a channel or conversation.")
            return
        when = self.spoke_at.get((conn.profile.id, irc_lower(conn.channel)))
        if when is None:
            self.speak_now("You have not said anything here since the program started.")
            return
        here = (conn, conn.channel)
        after = [
            place
            for place in self.in_view_places()
            if self.same_place(self.history_where[place], here) and self.history_times[place] > when
        ]
        if not after:
            self.speak_now("Nothing new here since you last spoke.")
            return
        self.jumping()
        self.chat_pos = after[0]
        self.last_step = "chat"
        count = len(after)
        self.speak_now(f"{count} since you last spoke. {self.history[after[0]]}")

    def step_ten(self, direction: int) -> None:
        """Shift+F5 and F6, or /tenback and /tennext: 10 messages back (-1) or on (+1)
        from your reading place (release 4.72)."""
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        position = self.chat_pos
        index = shown.index(position) if position in shown else len(shown)
        target = index + direction * JUMP
        if direction > 0 and index >= len(shown):
            self.speak_now("End of messages." + self.came_while())
            return
        self.jumping()
        self.last_step = "chat"
        if target >= len(shown):
            self.chat_pos = None
            self.speak_now("End of messages." + self.came_while())
            return
        target = max(0, target)
        self.chat_pos = shown[target]
        self.speak_now(("Oldest. " if target == 0 else "") + self.history[shown[target]])

    def step_first(self, direction: int) -> None:
        """Shift+F7 and F8, or /firstback and /firstnext: the message before (-1) or after
        (+1) the one you are on that is the first someone has said since the program
        started, such as a newcomer's hello (release 4.73)."""
        seen: set[str] = set()
        shown = []
        for place in self.in_view_places():
            who = irc_lower(self.history_who[place])
            if who and who not in seen:
                seen.add(who)
                shown.append(place)
        self.step_among(shown, direction, "No messages yet.", "first message from someone")

    def mine(self, text: str) -> bool:
        """Whether a printed line is a message you sent: "You: hi", "You to bob: hi",
        or your own action (release 4.75)."""
        if YOURS.search(text):
            return True
        conn = self.frame.servers.active
        match = ACTION.search(text)
        if conn is None or not conn.nick or not match:
            return False
        return irc_lower(text[match.end() :]).startswith(irc_lower(conn.nick) + " ")

    def step_mine(self, direction: int) -> None:
        """Alt+F1 and F2, or /mineback and /minenext: the line before (-1) or after (+1)
        that is a message you sent. Your own messages are among all the printed lines,
        so Control+Up and Down go on from there (release 4.75)."""
        shown = [place for place, text in enumerate(self.all_lines) if self.mine(text)]
        if not shown:
            self.speak_now("You have not said anything yet.")
            return
        position = self.review_pos if self.last_step == "all" else None
        if position is None or position > len(self.all_lines):
            position = len(self.all_lines)
        found = [place for place in shown if (place < position if direction < 0 else place > position)]
        if not found:
            self.speak_now(f"No {'earlier' if direction < 0 else 'later'} message of yours.")
            return
        place = found[-1] if direction < 0 else found[0]
        self.last_step = "all"
        self.review_pos = place
        self.speak_now(self.all_lines[place])

    def step_action(self, direction: int) -> None:
        """Alt+F5 and F6, or /actionback and /actionnext: the message before (-1) or after
        (+1) the one you are on that is an action, such as "* bob waves" (release 4.76)."""
        shown = [place for place in self.in_view_places() if ACTION.search(self.history[place])]
        self.step_among(shown, direction, "No actions yet.", "action")

    def step_long(self, direction: int) -> None:
        """Alt+F7 and F8, or /longback and /longnext: the message before (-1) or after (+1)
        the one you are on that is longer than LONG letters (release 4.77)."""
        shown = [place for place in self.in_view_places() if len(self.body_of(place)) > LONG]
        self.step_among(shown, direction, "No long messages yet.", "long message")

    def gap_before(self, place: int) -> float | None:
        """Seconds since the message before this one in the same place, or None if it
        is the first there (releases 4.78 and 4.80)."""
        where = self.history_where[place]
        key = (where[0], irc_lower(where[1])) if where else None
        for earlier in range(place - 1, -1, -1):
            other = self.history_where[earlier]
            if (other[0], irc_lower(other[1])) == key if other else key is None:
                return (self.history_times[place] - self.history_times[earlier]).total_seconds()
        return None

    def step_gap(self, direction: int) -> None:
        """Alt+F11 and F12, or /gapback and /gapnext: the message before (-1) or after (+1)
        the one you are on that came after GAP seconds or more of quiet in its place,
        where a new conversation often starts (release 4.78)."""
        shown = []
        for place in self.in_view_places():
            quiet = self.gap_before(place)
            if quiet is not None and quiet >= GAP:
                shown.append(place)
        self.step_among(shown, direction, "No quiet spells yet.", "message after a quiet spell")

    def step_to(self, direction: int) -> None:
        """Control+F1 and F3, or /toback and /tonext: the message before (-1) or after (+1)
        the one you are on that starts with the name of whoever sent the one you are on,
        such as "bob: yes", to follow what people said back to them (release 4.79)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        # On a message this found, keep following the same person.
        name = self.to_who if self.to_who and place == self.to_place else self.history_who[place]
        who = irc_lower(name)
        if not who:
            self.speak_now("That message is not from one person.")
            return
        # Only where the message you are on was said (release 5.1).
        where = self.history_where[place]
        shown = []
        for spot in self.in_view_places():
            body = irc_lower(self.body_of(spot))
            if (
                body.startswith(who)
                and body[len(who) : len(who) + 1] in (":", ",")
                and self.same_where(spot, where)
            ):
                shown.append(spot)
        self.step_among(
            shown,
            direction,
            f"No messages to {name} yet.",
            f"message to {name}",
        )
        self.to_who, self.to_place = name, self.chat_pos

    def words_of(self, place: int) -> str:
        """What a chat message said, without who said it, even for an action (release 4.83)."""
        text = self.history[place]
        who = self.history_who[place]
        match = ACTION.search(text)
        if match and who and text[match.end() :].startswith(who + " "):
            return text[match.end() + len(who) + 1 :]
        return self.body_of(place)

    def join_this(self) -> None:
        """Alt+F9, or /jointhis: join the channel named in the message you are on, on its
        server. If it names several, say them and join the first (release 4.82)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        names = list(dict.fromkeys(CHANNEL_NAME.findall(self.words_of(place))))
        if not names:
            self.speak_now("That message names no channel.")
            return
        where = self.history_where[place]
        conn = where[0] if where else self.frame.servers.active
        if conn is None:
            self.speak_now("Not connected.")
            return
        others = f" It also names {', '.join(names[1:])}." if len(names) > 1 else ""
        self.speak_now(f"Joining {names[0]}.{others}")
        conn.handle_command("join", names[0])

    def use_this(self) -> None:
        """Control+F9, or /usethis: put the words of the message you are on in the typing
        box, without who said them, to send on or change (release 4.83). What you had
        typed is kept: Up brings it back."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        words = self.words_of(place).strip()
        box = self.frame.input_box
        if box.GetValue().strip():
            typed_kept.add_to_history(self.frame, box.GetValue())
        box.SetValue(words)
        box.SetInsertionPointEnd()
        box.SetFocus()
        self.speak_now(f"In the typing box: {words}")

    def name_this(self) -> None:
        """Shift+F9, or /namethis: put the name of whoever sent the message you are on in
        the typing box, where the cursor is, partway through what you are typing
        (release 4.84)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        box = self.frame.input_box
        box.WriteText(who)
        box.SetFocus()
        self.speak_now(f"{who} put in the typing box.")

    def who_here(self) -> str:
        """Whoever sent the message you are on, or else whoever last spoke in the
        channel you are in; "" if no one (for phrases' {name}, release 6.8)."""
        place = self.reading_place()
        if place is not None and self.history_who[place]:
            return self.history_who[place]
        conn = self.frame.servers.active
        if conn is None or not conn.channel:
            return ""
        said = conn.said_lines.get(irc_lower(conn.channel), ())
        return next((nick for nick, _, _ in reversed(said) if irc_lower(nick) != irc_lower(conn.nick)), "")

    def name_last(self) -> None:
        """Control+Shift+4, or /namelast: the name of whoever last spoke in the channel you
        are in, to the typing box: "bob: " in an empty box, else just the name where the
        cursor is (release 6.5)."""
        conn = self.frame.servers.active
        if conn is None or not conn.channel:
            self.speak_now("Go to a channel or conversation first.")
            return
        said = conn.said_lines.get(irc_lower(conn.channel), ())
        who = next((nick for nick, _, _ in reversed(said) if irc_lower(nick) != irc_lower(conn.nick)), "")
        if not who:
            self.speak_now(f"No one has spoken in {conn.channel} since the program started.")
            return
        box = self.frame.input_box
        if box.GetValue().strip():
            box.WriteText(who)
        else:
            box.SetValue(f"{who}: ")
            box.SetInsertionPointEnd()
        box.SetFocus()
        self.speak_now(f"{who} put in the typing box.")

    def answered(self) -> None:
        """Shift+F4, or /answered: on a message starting with a name, such as "bob: yes",
        go to the last message from bob before it: the one it answers (release 4.85)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        match = LEADING_NAME.match(self.body_of(place))
        if not match:
            self.speak_now("That message does not start with a name.")
            return
        name = match.group(1)
        where = self.history_where[place]
        for spot in reversed([spot for spot in self.in_view_places() if spot < place]):
            if irc_lower(self.history_who[spot]) == irc_lower(name) and self.same_where(spot, where):
                self.jumping()
                self.chat_pos = spot
                self.last_step = "chat"
                self.speak_now(self.history[spot])
                return
        self.speak_now(f"No earlier message from {name}.")

    def step_asked(self, direction: int) -> None:
        """Alt+F3 and Alt+Shift+F3, or /askedback and /askednext: the message before (-1)
        or after (+1) the one you are on that is a question naming you, or a private one
        (release 4.86)."""
        shown = [
            place
            for place in self.in_view_places()
            if self.history_mention[place] and self.history[place].rstrip().endswith("?")
        ]
        self.step_among(shown, direction, "No questions to you yet.", "question to you")

    def unanswered(self) -> None:
        """Control+F5, or /unanswered: the questions naming you, or private ones, that
        came after you last spoke where they were asked (release 4.87)."""
        waiting: list[str] = []
        count = 0
        for place in self.in_view_places():
            if not (self.history_mention[place] and self.history[place].rstrip().endswith("?")):
                continue
            where = self.history_where[place]
            if where is not None:
                spoke = self.spoke_at.get((where[0].profile.id, irc_lower(where[1])))
                if spoke is not None and spoke >= self.history_times[place]:
                    continue
            count += 1
            who = self.history_who[place]
            if who and who not in waiting:
                waiting.append(who)
        if not count:
            self.speak_now("No questions to you waiting for an answer.")
            return
        names = f", from {' and '.join(waiting)}" if waiting else ""
        many = "question" if count == 1 else "questions"
        self.speak_now(f"{count} {many} to you not answered yet{names}. Alt+F3 goes to them.")

    def talkers(self) -> None:
        """Shift+F1, or /talkers: who spoke after the message you are on, and how many
        messages each, busiest first (release 4.88)."""
        shown = self.in_view_places()
        position = self.chat_pos
        if position is None or position >= len(self.history):
            self.speak_now("You are past the newest message.")
            return
        counts: dict[str, int] = {}
        names: dict[str, str] = {}
        for place in shown:
            who = self.history_who[place]
            if place > position and who:
                counts[irc_lower(who)] = counts.get(irc_lower(who), 0) + 1
                names.setdefault(irc_lower(who), who)
        if not counts:
            self.speak_now("Nobody has spoken since.")
            return
        busiest = sorted(counts, key=lambda key: -counts[key])
        self.speak_now("Since here: " + ", ".join(f"{names[key]} {counts[key]}" for key in busiest) + ".")

    def step_among(self, shown: list[int], direction: int, nothing: str, noun: str) -> None:
        """Go to the chat message in shown before (-1) or after (+1) your reading place."""
        if not shown:
            self.speak_now(nothing)
            return
        position = self.chat_pos
        if position is None or position > len(self.history):
            position = len(self.history)
        place = position + direction
        while 0 <= place < len(self.history) and place not in shown:
            place += direction
        if not 0 <= place < len(self.history):
            self.speak_now(f"No {'earlier' if direction < 0 else 'later'} {noun}.")
            return
        self.jumping()
        self.chat_pos = place
        self.last_step = "chat"
        self.speak_now(self.history[place])

    def step_between(self, direction: int) -> None:
        """Control+Shift+1 and 2, or /betweenback and /betweennext: on a message such as
        "erin: carol: yes", step through only erin's and carol's messages in that place,
        the one before (-1) or after (+1) (release 5.5). On a message this found, it
        keeps following the same two."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        if place == self.between_place and all(self.between_pair):
            pair = self.between_pair
        else:
            who = self.history_who[place]
            match = LEADING_NAME.match(self.body_of(place))
            if not who or not match or irc_lower(match.group(1)) == irc_lower(who):
                self.speak_now(
                    "Go to a message that starts with the name of whoever it is to, such as bob: yes."
                )
                return
            pair = (who, match.group(1))
        names = {irc_lower(pair[0]), irc_lower(pair[1])}
        where = self.history_where[place]
        shown = [
            spot
            for spot in self.in_view_places()
            if irc_lower(self.history_who[spot]) in names and self.same_where(spot, where)
        ]
        self.step_among(
            shown, direction, "Nothing between them yet.", f"message between {pair[0]} and {pair[1]}"
        )
        self.between_pair, self.between_place = pair, self.chat_pos

    def link_this(self, number: int = 1) -> None:
        """Control+Shift+3, or /linkthis: put the link in the message you are on in the
        typing box, where the cursor is; /linkthis 2 its second link (release 5.7)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        urls = find_links(self.history[place])
        if not urls:
            self.speak_now("That message has no link.")
            return
        if not 1 <= number <= len(urls):
            self.speak_now(f"That message has only {len(urls)} link{'s' if len(urls) != 1 else ''}.")
            return
        box = self.frame.input_box
        box.WriteText(urls[number - 1])
        box.SetFocus()
        more = (
            f" It has {len(urls)} links; /linkthis 2 puts the second."
            if number == 1 and len(urls) > 1
            else ""
        )
        self.speak_now(f"Link put in the typing box.{more}")

    def step_speaker(self, direction: int) -> None:
        """Alt+Shift+F7 and F8, or /speakerback and /speakernext: past the messages in a
        row from the person you are on, to where someone else starts talking (release 4.54).
        Back goes to the first of the previous person's messages in a row."""
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        position = self.chat_pos
        index = shown.index(position) if position in shown else len(shown)

        def who(spot: int) -> str:
            return irc_lower(self.history_who[shown[spot]])

        current = who(index) if index < len(shown) else None
        spot = index + direction
        while 0 <= spot < len(shown) and who(spot) == current:
            spot += direction
        if not 0 <= spot < len(shown):
            if direction > 0:
                self.speak_now("Nobody else spoke after this.")
            else:
                self.speak_now("Nobody else spoke before this.")
            return
        if direction < 0:
            while spot > 0 and who(spot - 1) == who(spot):
                spot -= 1
        self.jumping()
        self.chat_pos = shown[spot]
        self.last_step = "chat"
        self.speak_now(self.history[shown[spot]])

    def position_text(self, now: datetime | None = None) -> str:
        """Where your reading place is: "Message 12 of 40, from bob, 14:05:32, 3 minutes
        ago." Control+Up and Down's place counts lines instead (release 4.30)."""
        now = now or datetime.now()
        if self.last_step == "all" and self.review_pos is not None and self.review_pos < len(self.all_lines):
            place = self.review_pos
            return f"Line {place + 1} of {len(self.all_lines)}, {how_long_ago(self.all_times[place], now)}."
        shown = self.in_view_places()
        if not shown:
            return "Nothing here yet."
        place = self.chat_pos
        if place is None or place >= len(self.history) or place not in shown:
            return f"After the newest message. There are {len(shown)}."
        who = self.history_who[place]
        sender = f", from {who}" if who else ""
        when = how_long_ago(self.history_times[place], now)
        return f"Message {shown.index(place) + 1} of {len(shown)}{sender}, {when}."

    def reading_place(self) -> int | None:
        """The chat message your reading place is on, or the newest if you are on none."""
        shown = self.in_view_places()
        if not shown:
            return None
        if self.chat_pos is None or self.chat_pos >= len(self.history):
            return shown[-1]
        return self.chat_pos

    def mark(self) -> None:
        """Alt+Shift+X, or /mark: remember the message you are on (release 4.31)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        self.mark_pos = place
        self.speak_now("Marked. " + self.history[place])

    def go_to_mark(self) -> None:
        """Alt+Shift+J, or /gomark: go back to the message you marked (release 4.31)."""
        if self.mark_pos is None or self.mark_pos >= len(self.history):
            self.speak_now("No message is marked. Alt+Shift+X marks the one you are on.")
            return
        self.jumping()
        self.chat_pos = self.mark_pos
        self.last_step = "chat"
        self.speak_now(self.history[self.mark_pos])

    def answer_this(self) -> None:
        """Alt+Shift+Y, or /answerthis: put "bob: " in the typing box for whoever sent
        the message you are on (release 4.32)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        if self.frame.settings.answer_there and not self.go_there(quiet=True):
            return  # release 4.41: answer in the message's own place, or not at all
        box = self.frame.input_box
        box.SetValue(f"{who}: ")
        box.SetInsertionPointEnd()
        box.SetFocus()
        self.speak_now(f"Answering {who}.")

    def copy_this(self) -> None:
        """Alt+Shift+E, or /copythis: copy the message you are on (release 4.33)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        if not links_support.copy_to_clipboard(self.history[place]):
            self.speak_now("The clipboard could not be used. Try again.")
            return
        self.speak_now("Copied: " + self.history[place])

    def open_this(self, number: int = 1) -> None:
        """Alt+Shift+U, or /openthis: open the link in the message you are on, with the
        usual checks; /openthis 2 opens its second link (release 4.35)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        urls = find_links(self.history[place])
        if not urls:
            self.speak_now("That message has no link.")
            return
        if not 1 <= number <= len(urls):
            self.speak_now(f"That message has only {len(urls)} link{'s' if len(urls) != 1 else ''}.")
            return
        if number == 1 and len(urls) > 1:
            self.frame.append_line(f"That message has {len(urls)} links; /openthis 2 opens the second.")
        where = self.history_where[place]
        record = LinkRecord(
            url=urls[number - 1],
            nick=self.history_who[place],
            where=where[1] if where else "",
            server=where[0].name if where else "",
            time=f"{self.history_times[place]:%H:%M}",
        )
        self.frame.links.open_record(record)

    def hushed(self, place: int) -> bool:
        """Whether a chat message is from someone you hushed with /hush."""
        who = self.history_who[place]
        where = self.history_where[place]
        conn = where[0] if where else self.frame.servers.active
        return bool(who) and conn is not None and conn.is_hushed(who)

    def hidden_by_words(self, place: int) -> bool:
        """Whether /hidewords hides a message: a channel message, not naming you, with one
        of the words (release 4.92)."""
        where = self.history_where[place]
        private = where is not None and where[1][:1] not in ("#", "&")
        words = self.frame.settings.hidden_words
        return (
            bool(words)
            and not private
            and not self.history_mention[place]
            and has_any(words, self.body_of(place))
        )

    def answered_by(self) -> None:
        """Control+Shift+F11, or /answeredby: the next message after the one you are on that
        starts with its sender's name, such as "bob: yes": the answer to it (release 4.95)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        where = self.history_where[place]
        for spot in [spot for spot in self.in_view_places() if spot > place]:
            match = LEADING_NAME.match(self.body_of(spot))
            if match and irc_lower(match.group(1)) == irc_lower(who) and self.same_where(spot, where):
                self.jumping()
                self.chat_pos = spot
                self.last_step = "chat"
                self.speak_now(self.history[spot])
                return
        self.speak_now(f"Nobody has answered {who} after this.")

    def note_this(self, text: str = "") -> None:
        """Shift+F12, or /notethis: your /personnote for whoever sent the message you are
        on (release 4.93). /notethis and words saves a note about them (release 4.96)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        where = self.history_where[place]
        conn = where[0] if where else self.frame.servers.active
        text = " ".join(text.split())
        if text and conn is not None:
            notes = with_place_note(
                self.frame.settings.person_notes, conn.profile.id, who, text[:MAX_PLACE_NOTE]
            )
            conn.noted_people.discard(irc_lower(who))
            told = f"Saved a note about {who}."
            self.speak_now(
                told if self.frame.change_settings(person_notes=notes) else told + " This could not be saved."
            )
            return
        note = place_note(self.frame.settings.person_notes, conn.profile.id, who) if conn else ""
        if note:
            self.speak_now(f"Your note for {who}: {note}", as_written=True)
        else:
            self.speak_now(f"No note for {who}. /personnote {who} and words saves one.")

    def body_of(self, place: int) -> str:
        """What the sender of a chat message said, without the server, channel and name."""
        text = self.history[place]
        who = self.history_who[place]
        if who and f"{who}: " in text:
            return text.split(f"{who}: ", 1)[1]
        return text

    def private_this(self) -> None:
        """Alt+Shift+F9, or /privatethis: talk privately with whoever sent the message
        you are on, on its server (release 4.55)."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        if not who:
            self.speak_now("That message is not from one person.")
            return
        where = self.history_where[place]
        conn = where[0] if where else self.frame.servers.active
        if conn is None:
            self.speak_now("You are not connected to a server.")
            return
        if conn is not self.frame.servers.active:
            self.frame.servers.active = conn
        conn.handle_command("query", who)
        self.frame.buffers.follow()

    def forward_this(self, target: str) -> None:
        """/forwardthis bob: send the message you are on to bob, privately, as "carol said
        in #python: are you there?" (release 4.57)."""
        name = target.split()[0] if target.strip() else ""
        if not name:
            self.speak_now("Usage: /forwardthis and a name, such as /forwardthis bob.")
            return
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return
        who = self.history_who[place]
        where = self.history_where[place]
        conn = where[0] if where else self.frame.servers.active
        if conn is None or not conn.connected:
            self.speak_now("You are not connected to that message's server.")
            return
        body = self.body_of(place)
        if who and where and where[1][:1] in ("#", "&"):
            text = f"{who} said in {where[1]}: {body}"
        elif who:
            text = f"{who} said: {body}"
        else:
            text = body
        conn.handle_command("msg", f"{name} {text}")

    def about_this(self, now: datetime | None = None) -> None:
        """Alt+Shift+V, or /aboutthis: whether whoever sent the message you are on is
        still there, and how many of the kept messages are theirs (release 4.36)."""
        self.speak_now(self.about_text(now))

    def about_text(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        place = self.reading_place()
        if place is None:
            return "Nothing here yet."
        who = self.history_who[place]
        if not who:
            return "That message is not from one person."
        where = self.history_where[place]
        parts = []
        if where and where[1][:1] in ("#", "&"):
            conn, channel = where
            here = conn.members.channels.get(irc_lower(channel), {})
            state = "is still in" if irc_lower(who) in here else "is no longer in"
            parts.append(f"{who} {state} {channel}.")
        theirs = [
            spot
            for spot in range(len(self.history))
            if irc_lower(self.history_who[spot]) == irc_lower(who)
            and (where is None or self.same_place(self.history_where[spot], where))
        ]
        count = f"{len(theirs)} of the messages kept {'is' if len(theirs) == 1 else 'are'} from {who}"
        parts.append(f"{count}, the newest at {how_long_ago(self.history_times[theirs[-1]], now)}.")
        conn = where[0] if where else self.frame.servers.active
        if conn is not None:  # release 4.97: your note about them, and their own voice
            settings = self.frame.settings
            note = place_note(settings.person_notes, conn.profile.id, who)
            voice = place_voice(settings.person_voices, conn.profile.id, who)
            if note:
                parts.append(f"Your note: {note}.")
            if voice is not None:
                parts.append(f"Spoken by {voice[0]}.")
            if conn.members.is_away(irc_lower(who)):  # release 5.4, when the server says
                parts.insert(0, f"{who} is marked away.")
            if where and where[1][:1] in ("#", "&"):  # release 6.2: when they joined, if seen
                joins = [
                    seen
                    for seen, nick, what in conn.comings.get(irc_lower(where[1]), ())
                    if what == "joined" and irc_lower(nick) == irc_lower(who)
                ]
                if joins:
                    parts.append(f"{who} joined at {how_long_ago(datetime.fromtimestamp(joins[-1]), now)}.")
        return " ".join(parts)

    def same_where(self, spot: int, where: Where | None) -> bool:
        """Whether the message at spot was said in where; None (a line from no one place)
        matches only another such line (release 5.1)."""
        other = self.history_where[spot]
        return other is None if where is None else self.same_place(other, where)

    @staticmethod
    def same_place(one: Where | None, other: Where) -> bool:
        return one is not None and one[0] is other[0] and irc_lower(one[1]) == irc_lower(other[1])

    def go_there(self, quiet: bool = False) -> bool:
        """Alt+Shift+Enter, or /gothere: go to the channel or conversation the message you
        are on came from (release 4.40). True if you are there now."""
        place = self.reading_place()
        if place is None:
            self.speak_now("Nothing here yet.")
            return False
        where = self.history_where[place]
        if where is None:
            self.speak_now("That message is not from a channel or conversation.")
            return False
        conn, channel = where
        name = conn.find_place(channel) if conn in self.frame.connections else None
        if not name:
            self.speak_now(f"{channel} is not open any more.")
            return False
        if conn is not self.frame.servers.active:
            self.frame.servers.active = conn
        conn.switch_to(name)
        self.frame.buffers.follow()
        if not quiet:
            self.speak_now("Now in " + self.frame.places.where(conn, name) + ".")
        return True

    def last_go(self, name: str) -> None:
        """/lastgo bob: go to the channel or conversation where bob last spoke, with your
        reading place on that message, so the reading keys go on from there (release 5.3).
        The server you are on is looked at first."""
        name = name.strip().lstrip("@+%&~")
        if not name or " " in name:
            self.speak_now("Usage: /lastgo and a nickname, such as /lastgo bob.")
            return
        theirs = [
            spot for spot in range(len(self.history)) if irc_lower(self.history_who[spot]) == irc_lower(name)
        ]
        active = self.frame.servers.active
        here = [spot for spot in theirs if (self.history_where[spot] or (None,))[0] is active]
        spots = [spot for spot in (here or theirs) if self.history_where[spot] is not None]
        if not spots:
            self.speak_now(f"Nothing from {name} has been kept.")
            return
        spot = spots[-1]
        before = self.chat_pos
        self.chat_pos = spot
        if not self.go_there(quiet=True):
            self.chat_pos = before
            return
        self.in_view_places()  # first, as it may swap in that channel's own reading place
        self.before_jump, self.jumped = before, True
        self.chat_pos = spot
        self.last_step = "chat"
        conn, channel = self.history_where[spot] or (active, "")
        where = self.frame.places.where(conn, channel) if conn is not None else channel
        self.speak_now(f"Now in {where}. {self.history[spot]}")

    def jumping(self) -> None:
        """Remember where you were reading before a jump, for Alt+Shift+Z (release 4.39)."""
        self.before_jump = self.chat_pos
        self.jumped = True

    def go_back(self) -> None:
        """Alt+Shift+Z, or /return: back to where you were reading before the last jump.
        Pressed again, it goes back to where the jump took you (release 4.39)."""
        if not self.jumped:
            self.speak_now("No jump to go back from.")
            return
        place, self.before_jump = self.before_jump, self.chat_pos
        self.chat_pos = place
        self.last_step = "chat"
        if place is None or place >= len(self.history):
            self.speak_now("Back after the newest message.")
        else:
            self.speak_now(self.history[place])

    def read_on(self) -> None:
        """Alt+Shift+G, or /readon: read every message after the one you are on, up to the
        newest, as one long speech that any key stops (release 4.37)."""
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        position = self.chat_pos
        if position is None or position >= len(self.history):
            self.speak_now("You are after the newest message. Step back with Alt+Shift+Left first.")
            return
        after = [place for place in shown if place > position]
        if not after:
            self.speak_now("That is the newest message.")
            return
        after = after[-MAX_READ_ON:]
        self.chat_pos = after[-1]
        self.last_step = "chat"
        self.speak_now("\n".join(self.history[place] for place in after))

    def ago(self, seconds: int, now: datetime | None = None) -> None:
        """/ago 10m: move your reading place to the first message from that long ago or
        later (release 4.38)."""
        now = now or datetime.now()
        shown = self.in_view_places()
        if not shown:
            self.speak_now("Nothing here yet.")
            return
        since = now - timedelta(seconds=seconds)
        later = [place for place in shown if self.history_times[place] >= since]
        if not later:
            self.speak_now("Nothing has been said since then. Alt+Shift+Left reads the newest.")
            return
        self.jumping()
        self.chat_pos = later[0]
        self.last_step = "chat"
        oldest = "Oldest. " if later[0] == shown[0] else ""
        self.speak_now(oldest + self.history[later[0]])

    def repeat_message(self, number: int) -> None:
        """Control+1 repeats the newest message, Control+2 the one before, and so on."""
        if number <= len(self.history):
            self.speak_now(self.history[-number])
        else:
            self.speak_now("No message there yet.")

    def repeat_mention(self) -> None:
        """Control+0 repeats the last message that mentions you."""
        if self.mentions:
            self.speak_now(self.mentions[-1])
        else:
            self.speak_now("No mentions yet.")
