"""Who is in each channel, for one server: the names list (Control+N and
/names), and finishing names with Tab.

The server sends the whole list when you join (lines numbered 353, ended by
366), then each join, part, kick, quit, nickname change and mode change keeps
it up to date. Names are compared the way IRC servers compare them (irc_lower).

Runs on the network thread, and is read from the window. Each change replaces
a whole entry in a dict, which Python does in one step, so reading is safe."""

from __future__ import annotations

from simple_irc.protocol.irc_protocol import irc_lower

# The marks in front of a name, highest rank first: owner, admin, operator,
# half-operator, voice. A server can say otherwise, in its 005 PREFIX line.
DEFAULT_PREFIXES = ("qaohv", "~&@%+")
MAX_AWAY = 20000  # most people remembered as away (a guard against a flood of AWAY lines)
# Channel modes that take a parameter, besides the rank ones, until the server
# says which in its 005 CHANMODES: always (ban, ban exception, invite
# exception, key), and only when set (the limit).
DEFAULT_ALWAYS, DEFAULT_WHEN_SET = "beIk", "l"


def chanmode_groups(token: str) -> tuple[str, str] | None:
    """CHANMODES=eIbq,k,flj,CFLMPQScgimnprstz: the letters that always take a
    parameter (the first two groups), and those that take one only when set (the
    third). None if the server's line is not in that shape."""
    groups = token.partition("=")[2].split(",")
    if len(groups) < 3:
        return None
    return groups[0] + groups[1], groups[2]


class ChannelMembers:
    """The people in every channel you are in, on one server."""

    def __init__(self) -> None:
        # channel (irc_lower) -> {name (irc_lower) -> (marks, name as written)}
        self.channels: dict[str, dict[str, tuple[str, str]]] = {}
        self.loading: set[str] = set()  # channels whose list is being sent right now
        self.away: frozenset[str] = frozenset()  # who is away (irc_lower), when the server says (away-notify)
        # Release 3.19: who is a bot (irc_lower), from the bot tag on their messages or WHO,
        # and the letter WHO uses for one (the server's BOT=B), "" if it did not say.
        self.bots: frozenset[str] = frozenset()
        self.bot_flag = ""
        self.modes, self.marks = DEFAULT_PREFIXES
        self.always, self.when_set = DEFAULT_ALWAYS, DEFAULT_WHEN_SET

    def set_chanmodes(self, token: str) -> None:
        """From the server's CHANMODES in its 005 line: which modes take a parameter."""
        groups = chanmode_groups(token)
        if groups is not None:
            self.always, self.when_set = groups

    def set_prefixes(self, value: str) -> None:
        """From the server's PREFIX=(ov)@+ in its 005 line."""
        if value.startswith("(") and ")" in value:
            modes, marks = value[1:].split(")", 1)
            if modes and len(modes) == len(marks):
                self.modes, self.marks = modes, marks

    def clear(self) -> None:
        """The connection ended: nobody is known any more."""
        self.channels = {}
        self.loading = set()
        self.away = frozenset()
        self.bots = frozenset()

    def set_away(self, nick: str, away: bool) -> None:
        """nick went away, or came back."""
        key = irc_lower(nick)
        if not away:
            self.away = self.away - {key}
        elif len(self.away) < MAX_AWAY:
            self.away = self.away | {key}

    def is_away(self, nick: str) -> bool:
        return irc_lower(nick) in self.away

    def set_bot(self, nick: str) -> None:
        """nick is a bot (release 3.19)."""
        key = irc_lower(nick)
        if key not in self.bots and len(self.bots) < MAX_AWAY:
            self.bots = self.bots | {key}

    def is_bot(self, nick: str) -> bool:
        return irc_lower(nick) in self.bots

    # ---- the server's list ----------------------------------------------------

    def add_names(self, channel: str, names: str) -> None:
        """One 353 line: some of the people in channel, such as "@alice +bob carol"."""
        key = irc_lower(channel)
        if key not in self.loading:  # the start of a new list
            self.loading.add(key)
            self.channels[key] = {}
        people = dict(self.channels.get(key, {}))
        for word in names.split():
            name = word.lstrip(self.marks)
            marks = "".join(m for m in self.marks if m in word[: len(word) - len(name)])
            name = name.split("!")[0]  # some servers send nick!user@host (after the marks, as ! can be one)
            if name:
                people[irc_lower(name)] = (marks, name)
        self.channels[key] = people

    def end_names(self, channel: str) -> None:
        """366: the list for channel is complete."""
        key = irc_lower(channel)
        self.loading.discard(key)
        self.channels.setdefault(key, {})

    # ---- changes -----------------------------------------------------------------

    def joined(self, channel: str, nick: str) -> None:
        key = irc_lower(channel)
        people = dict(self.channels.get(key, {}))
        people[irc_lower(nick)] = ("", nick)
        self.channels[key] = people

    def left(self, channel: str, nick: str) -> None:
        """nick parted or was kicked from channel."""
        key = irc_lower(channel)
        if key in self.channels:
            people = dict(self.channels[key])
            people.pop(irc_lower(nick), None)
            self.channels[key] = people

    def forget(self, channel: str) -> None:
        """You left channel, so its list is no longer kept up to date."""
        self.channels.pop(irc_lower(channel), None)
        self.loading.discard(irc_lower(channel))

    def quit(self, nick: str) -> list[str]:
        """nick left the server. Returns the channels (as stored) they were in."""
        who = irc_lower(nick)
        self.away = self.away - {who}
        were_in = []
        for key, people in list(self.channels.items()):
            if who in people:
                were_in.append(key)
                people = dict(people)
                del people[who]
                self.channels[key] = people
        return were_in

    def renamed(self, old: str, new: str) -> None:
        before, after = irc_lower(old), irc_lower(new)
        if before in self.away:
            self.away = (self.away - {before}) | {after}
        for key, people in list(self.channels.items()):
            if before in people:
                marks, _ = people[before]
                people = dict(people)
                del people[before]
                people[after] = (marks, new)
                self.channels[key] = people

    def mode(self, channel: str, changes: str, parameters: list[str]) -> None:
        """A channel mode change, such as "+ov alice bob": keeps the marks right."""
        key = irc_lower(channel)
        if key not in self.channels:
            return
        people = dict(self.channels[key])
        adding = True
        remaining = list(parameters)
        for letter in changes:
            if letter in "+-":
                adding = letter == "+"
            elif letter in self.modes:
                if not remaining:
                    break
                who = irc_lower(remaining.pop(0))
                if who in people:
                    marks, name = people[who]
                    mark = self.marks[self.modes.index(letter)]
                    marks = marks.replace(mark, "")
                    if adding:
                        marks += mark
                    people[who] = ("".join(m for m in self.marks if m in marks), name)
            elif (letter in self.always or (letter in self.when_set and adding)) and remaining:
                remaining.pop(0)
        self.channels[key] = people

    # ---- reading -----------------------------------------------------------------

    def known(self, channel: str) -> bool:
        return irc_lower(channel) in self.channels

    def is_operator(self, channel: str, nick: str) -> bool:
        """Whether nick is an operator (or half-operator, admin or owner) in channel."""
        entry = self.channels.get(irc_lower(channel), {}).get(irc_lower(nick))
        if entry is None:
            return False
        ranks = {mark for mode, mark in zip(self.modes, self.marks, strict=True) if mode in "qaoh"}
        return any(mark in ranks for mark in entry[0])

    def names(self, channel: str) -> list[str]:
        """Everyone in channel, highest rank first, then in alphabetical order,
        each with their highest mark, such as ["@alice", "+bob", "carol"]."""
        people = self.channels.get(irc_lower(channel), {}).values()

        def order(entry: tuple[str, str]) -> tuple[int, str]:
            marks, name = entry
            rank = self.marks.index(marks[0]) if marks else len(self.marks)
            return rank, name.lower()

        return [(marks[:1] + name) for marks, name in sorted(people, key=order)]

    def nicks(self, channel: str) -> list[str]:
        """Everyone in channel, without marks, in alphabetical order."""
        people = self.channels.get(irc_lower(channel), {}).values()
        return sorted((name for _, name in people), key=str.lower)
