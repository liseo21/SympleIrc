"""Version 28's everyday basics: who is in each channel (channel_members.py),
the new commands, private conversations, unread messages (places_support.py),
and typing help (typing_helpers.py)."""

import unittest
from types import SimpleNamespace
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network.channel_members import ChannelMembers
from simple_irc.network.irc_events import how_long
from simple_irc.ui.places_support import Places
from simple_irc.ui.typing_helpers import MAX_TYPED, TypedHistory, complete


def connected(channels=("#test",)):
    conn = registered(make_connection(), channels)
    conn.frame.active = conn
    return conn


class MembersTests(unittest.TestCase):
    def setUp(self):
        self.members = ChannelMembers()

    def test_the_servers_list(self):
        m = self.members
        m.add_names("#Test", "@alice +bob carol @+dave eve!e@host")
        m.add_names("#test", "frank")  # a second line of the same list
        m.end_names("#test")
        self.assertEqual(m.names("#TEST"), ["@alice", "@dave", "+bob", "carol", "eve", "frank"])
        self.assertEqual(m.nicks("#test"), ["alice", "bob", "carol", "dave", "eve", "frank"])

    def test_a_new_list_replaces_the_old_one(self):
        m = self.members
        m.add_names("#test", "alice bob")
        m.end_names("#test")
        m.add_names("#test", "carol")
        m.end_names("#test")
        self.assertEqual(m.names("#test"), ["carol"])

    def test_changes(self):
        m = self.members
        m.add_names("#a", "alice bob")
        m.end_names("#a")
        m.add_names("#b", "bob")
        m.end_names("#b")
        m.joined("#a", "carol")
        m.left("#a", "ALICE")
        m.renamed("bob", "Robert")
        self.assertEqual(m.nicks("#a"), ["carol", "Robert"])
        self.assertEqual(m.quit("robert"), ["#a", "#b"])
        self.assertEqual(m.nicks("#b"), [])
        m.forget("#a")
        self.assertFalse(m.known("#a"))
        m.clear()
        self.assertFalse(m.known("#b"))

    def test_modes_keep_the_marks_right(self):
        m = self.members
        m.add_names("#a", "alice bob carol")
        m.end_names("#a")
        # b and k take a parameter, l takes one only when set.
        m.mode("#a", "+obv", ["alice", "x!*@*", "bob"])
        self.assertEqual(m.names("#a"), ["@alice", "+bob", "carol"])
        m.mode("#a", "+l-o+v", ["10", "alice", "carol"])
        self.assertEqual(m.names("#a"), ["+bob", "+carol", "alice"])
        m.mode("#a", "-l+o", ["bob"])
        self.assertEqual(m.names("#a"), ["@bob", "+carol", "alice"])

    def test_the_server_can_name_its_own_marks(self):
        m = self.members
        m.set_prefixes("(Yov)!@+")
        m.add_names("#a", "!alice @bob +carol")
        m.end_names("#a")
        m.mode("#a", "+Y", ["carol"])
        self.assertEqual(m.names("#a"), ["!alice", "!carol", "@bob"])
        m.set_prefixes("broken")
        self.assertEqual(m.marks, "!@+")


class EventTests(unittest.TestCase):
    def setUp(self):
        self.conn = connected()

    def texts(self):
        return self.conn.frame.texts()

    def test_names_arrive_quietly_and_follow_joins(self):
        conn = self.conn
        conn.handle_line(":irc.x 005 Apple PREFIX=(ov)@+ CHANTYPES=# :are supported")
        conn.handle_line(":irc.x 353 Apple = #test :@Apple bob")
        conn.handle_line(":irc.x 366 Apple #test :End of /NAMES list.")
        self.assertEqual(self.texts(), [])
        conn.handle_line(":carol!c@h JOIN #test")
        conn.handle_line(":bob!b@h MODE #test +o carol")
        self.assertEqual(conn.members.names("#test"), ["@Apple", "@carol", "bob"])
        self.assertIn("bob sets mode +o carol on #test.", self.texts())
        conn.handle_line(":bob!b@h NICK :robert")
        conn.handle_line(":carol!c@h PART #test")
        self.assertEqual(conn.members.names("#test"), ["@Apple", "robert"])
        conn.handle_line(":robert!b@h KICK #test Apple :bye")
        self.assertFalse(conn.members.known("#test"))

    def test_topic(self):
        conn = self.conn
        conn.handle_line(":bob!b@h TOPIC #test :Rules at https://example.com")
        conn.handle_line(":Apple!a@h TOPIC #test :")
        conn.handle_line(":irc.x 331 Apple #test :No topic is set")
        self.assertEqual(
            self.texts(),
            [
                "bob changed the topic of #test to: Rules at https://example.com",
                "You cleared the topic of #test.",
                "No topic is set for #test.",
            ],
        )
        self.assertEqual(conn.frame.links[0][0], ["https://example.com"])

    def test_modes_invites_and_away(self):
        conn = self.conn
        conn.handle_line(":irc.x 324 Apple #test +ntk secret")
        conn.handle_line(":irc.x 341 Apple bob #test")
        conn.handle_line(":Apple MODE Apple :+iw")
        conn.handle_line(":irc.x 306 Apple :You have been marked as being away")
        conn.handle_line(":irc.x 305 Apple :You are no longer marked as being away")
        self.assertEqual(
            self.texts(),
            [
                "Modes for #test: +ntk secret",
                "Invited bob to #test.",
                "Your modes changed: +iw.",
                "You are marked as away. Type /away on its own when you are back.",
                "You are no longer marked as away.",
            ],
        )
        self.assertFalse(conn.frame.messages[2].speak)  # your own modes are only shown

    def test_away_replies_are_spoken_only_when_new(self):
        conn = self.conn
        for _ in range(2):
            conn.handle_line(":irc.x 301 Apple bob :lunch")
        conn.handle_line(":irc.x 301 Apple bob :meeting")
        spoken = [m.speak for m in conn.frame.messages]
        self.assertEqual(spoken, [True, False, True])
        self.assertEqual(self.texts()[0], "bob is away: lunch")

    def test_whois_is_read_as_one_message(self):
        conn = self.conn
        for line in (
            ":irc.x 311 Apple bob ~b example.org * :Bob Smith",
            ":irc.x 319 Apple bob :@#test +#other",
            ":irc.x 312 Apple bob irc.x :A server",
            ":irc.x 301 Apple bob :lunch",
            ":irc.x 330 Apple bob bobby :is logged in as",
            ":irc.x 671 Apple bob :is using a secure connection",
            ":irc.x 317 Apple bob 300 1700000000 :seconds idle, signon time",
            ":irc.x 313 Apple bob :is an IRC operator",
        ):
            conn.handle_line(line)
        self.assertEqual(self.texts(), [])
        conn.handle_line(":irc.x 318 Apple bob :End of /WHOIS list.")
        self.assertEqual(
            self.texts(),
            [
                "bob: ~b@example.org, real name Bob Smith. in #test, #other. on server irc.x. "
                "away: lunch. signed in as bobby. using a secure connection. idle 5 minutes. "
                "a server operator."
            ],
        )
        self.assertEqual(conn.events.whois, {})

    def test_how_long(self):
        self.assertEqual(
            [how_long(s) for s in (1, 59, 60, 7200, 90000)],
            ["1 second", "59 seconds", "1 minute", "2 hours", "1 day"],
        )


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.conn = connected()

    def run_command(self, text):
        command, _, argument = text.partition(" ")
        self.assertTrue(self.conn.handle_command(command, argument), command)
        return self.conn.sent

    def last(self):
        return self.conn.frame.texts()[-1]

    def test_lines_sent(self):
        cases = [
            ("topic", "TOPIC #test"),
            ("topic New rules", "TOPIC #test :New rules"),
            ("topic #other New rules", "TOPIC #other :New rules"),
            ("whois bob extra", "WHOIS bob"),
            ("away lunch", "AWAY :lunch"),
            ("away", "AWAY"),
            ("invite bob", "INVITE bob #test"),
            ("invite bob #other", "INVITE bob #other"),
            ("mode", "MODE #test"),
            ("mode +o bob", "MODE #test +o bob"),
            ("mode #other +m", "MODE #other +m"),
            ("mode Apple +i", "MODE Apple +i"),
            ("raw PRIVMSG bob :hi", "PRIVMSG bob :hi"),
            ("quote VERSION", "VERSION"),
            ("notice bob hello there", "NOTICE bob :hello there"),
        ]
        for text, line in cases:
            self.conn.sent.clear()
            self.assertEqual(self.run_command(text), [line], text)
        self.assertEqual(self.last(), "Notice to bob: hello there")

    def test_usage(self):
        for text, answer in (
            ("whois", "Usage: /whois name"),
            ("notice bob", "Usage: /notice name message"),
            ("invite", "Usage: /invite name, or /invite name channel"),
            ("raw", "Usage: /raw line, which sends the line to the server as it is."),
            ("query #test", "Usage: /query name, or /query name message"),
            ("close #test", "That is a channel. Use /part to leave it."),
            ("close zed", "You have no private conversation with zed."),
            ("names #nowhere", "You are not in #nowhere, so its names list is not known."),
        ):
            self.run_command(text)
            self.assertEqual(self.last(), answer, text)
        self.assertEqual(self.conn.sent, [])

    def test_names(self):
        conn = self.conn
        conn.handle_line(":irc.x 353 Apple = #test :@Apple +bob carol")
        conn.handle_line(":irc.x 366 Apple #test :End")
        self.run_command("names")
        self.assertEqual(self.last(), "#test, 3 people: @Apple, +bob, carol.")

    def test_a_private_conversation(self):
        conn = self.conn
        self.run_command("query @bob hi there")
        self.assertEqual(conn.channel, "bob")
        self.assertEqual(conn.sent, ["PRIVMSG bob :hi there"])
        self.assertEqual(conn.queries, ["bob"])
        # Channel-only commands say so, instead of sending to bob.
        self.run_command("topic")
        self.assertEqual(self.last(), "You are not talking in a channel. Type the channel name too.")
        self.run_command("channels")
        self.assertEqual(self.last(), "You are in #test. Private conversations with bob. Talking in bob.")
        self.run_command("channel test")
        self.assertEqual(conn.channel, "#test")
        self.run_command("channel BOB")
        self.assertEqual(conn.channel, "bob")
        self.run_command("close")
        self.assertEqual(self.last(), "Closed the conversation with bob. Now talking in #test.")
        self.assertEqual((conn.channel, conn.queries), ("#test", []))


class UnreadTests(unittest.TestCase):
    def setUp(self):
        self.conn = connected(channels=("#test", "#other"))
        self.conn.switch_to("#test")

    def test_counted_where_you_are_not(self):
        conn = self.conn
        conn.handle_line(":bob!b@h PRIVMSG #test :here")
        conn.handle_line(":bob!b@h PRIVMSG #other :one")
        conn.handle_line(":bob!b@h PRIVMSG #other :Apple: two")
        conn.handle_line(":eve!e@h PRIVMSG Apple :psst")
        self.assertEqual(conn.unread, {"#other": (2, 1, "#other"), "eve": (1, 1, "eve")})
        self.assertEqual(conn.queries, ["eve"])  # a private message opens a conversation
        conn.switch_to("eve")
        self.assertNotIn("eve", conn.unread)

    def test_a_server_you_are_not_on_counts_everything(self):
        conn = self.conn
        conn.frame.active = None
        conn.handle_line(":bob!b@h PRIVMSG #test :hi")
        self.assertEqual(conn.unread, {"#test": (1, 0, "#test")})

    def test_nickname_changes_move_the_conversation(self):
        conn = self.conn
        conn.handle_line(":eve!e@h PRIVMSG Apple :psst")
        conn.switch_to("eve")  # read it
        conn.switch_to("#test")
        conn.handle_line(":eve!e@h PRIVMSG Apple :again")
        conn.handle_line(":eve!e@h NICK :Eva")
        self.assertEqual(conn.queries, ["Eva"])
        self.assertEqual(conn.unread, {"eva": (1, 1, "Eva")})
        conn.switch_to("Eva")
        conn.handle_line(":Eva!e@h NICK :eve")
        self.assertEqual(conn.channel, "eve")  # typing follows them to the new name

    def test_a_reconnect_goes_back_to_the_conversation(self):
        conn = self.conn
        conn.open_query("eve")
        conn.pending_switch = "eve"
        conn.handle_line(":irc.x 001 Apple :Welcome")
        self.assertEqual(conn.channel, "eve")
        self.assertIsNone(conn.pending_switch)


class ServersFrame(FakeFrame):
    """A window with a server list, whose active server is the list's, as in the real one."""

    def __init__(self):
        self.servers = SimpleNamespace(active=None)
        super().__init__()

    @property
    def active(self):  # pyright: ignore[reportIncompatibleVariableOverride]
        return self.servers.active

    @active.setter
    def active(self, value):
        self.servers.active = value


class PlacesTests(unittest.TestCase):
    def make(self):
        frame = ServersFrame()
        one = registered(make_connection(frame, name="One"), ("#a",))
        two = registered(make_connection(frame, name="Two"), ("#b",))
        frame.active = one
        return frame, one, two

    def test_summary_and_jump(self):
        frame, one, two = self.make()
        places = Places(frame)  # pyright: ignore[reportArgumentType]
        places.summary()
        self.assertEqual(frame.texts()[-1], "Nothing unread.")
        two.handle_line(":bob!b@h PRIVMSG #b :hello")
        one.handle_line(":eve!e@h PRIVMSG Apple :Apple, psst")
        places.summary()
        self.assertEqual(
            frame.texts()[-1],
            "Unread. One, eve: 1 new, 1 mentioning you. Two, #b: 1 new. Control J goes to the first.",
        )
        places.jump()
        self.assertEqual(frame.texts()[-1], "Now talking in One, eve. It had 1 new: eve: Apple, psst.")
        self.assertEqual(one.channel, "eve")
        places.jump()
        self.assertIs(frame.servers.active, two)
        self.assertEqual(frame.texts()[-1], "Now talking in Two, #b. It had 1 new: bob: hello.")
        places.jump()
        self.assertEqual(frame.texts()[-1], "Nothing unread.")


class TypingTests(unittest.TestCase):
    def test_history(self):
        history = TypedHistory()
        self.assertIsNone(history.older("draft"))
        for line in ("one", "two", "two", "three"):
            history.add(line)
        self.assertEqual(history.lines, ["one", "two", "three"])
        self.assertEqual([history.older("draft") for _ in range(4)], ["three", "two", "one", None])
        self.assertEqual([history.newer() for _ in range(4)], ["two", "three", "draft", None])

    def test_history_is_limited(self):
        history = TypedHistory()
        for number in range(MAX_TYPED + 20):
            history.add(str(number))
        self.assertEqual(len(history.lines), MAX_TYPED)
        self.assertEqual(history.lines[-1], str(MAX_TYPED + 19))

    def test_finishing_names(self):
        names = ["Bob", "bobby", "carol", "[x]"]
        self.assertEqual(complete("bo", 2, names), ["Bob: ", "bobby: "])
        self.assertEqual(complete("hi CA", 5, names), ["hi carol "])
        self.assertEqual(complete("hi {X", 5, names), ["hi [x] "])  # IRC capitals
        self.assertEqual(complete("hi @bo there", 6, names), ["hi Bob ", "hi bobby "])
        self.assertEqual(complete("hi ", 3, names), [])
        self.assertEqual(complete("zz", 2, names), [])


class FakeBox:
    """The typing box: its text and cursor."""

    def __init__(self):
        self.value, self.cursor = "", 0

    def GetValue(self):
        return self.value

    def SetValue(self, value):
        self.value, self.cursor = value, len(value)

    def GetInsertionPoint(self):
        return self.cursor

    def SetInsertionPoint(self, position):
        self.cursor = position


class TabTests(unittest.TestCase):
    def setUp(self):
        from simple_irc.ui.typing_helpers import TypingHelpers

        self.conn = connected()
        for line in (":irc.x 353 Apple = #test :@Apple bob bobby carol", ":irc.x 366 Apple #test :End"):
            self.conn.handle_line(line)
        frame = mock.Mock()
        frame.active = self.conn
        frame.input_box = self.box = FakeBox()
        frame.settings.tab_words = False  # off at first (release 6.0)
        self.helpers = TypingHelpers(frame)
        self.spoken = frame.review.speak_now

    def tab(self, text=None):
        if text is not None:
            self.box.SetValue(text)
        handled = self.helpers.tab()
        return self.box.value if handled else None

    def test_cycles_through_matches_but_never_you(self):
        self.assertEqual([self.tab("bo"), self.tab(), self.tab()], ["bob: ", "bobby: ", "bob: "])
        self.spoken.assert_called_with("bob, 1 of 2")
        self.assertEqual(self.tab("ap"), "ap")  # yourself is left out
        self.spoken.assert_called_with("No name starts with ap.")

    def test_starts_again_when_the_box_changed_another_way(self):
        self.tab("bo")
        self.assertEqual(self.tab("ca"), "carol: ")

    def test_nothing_to_finish_lets_tab_move_on(self):
        self.assertIsNone(self.tab(""))
        self.assertIsNone(self.tab("hi "))

    def test_conversations_can_be_finished_too(self):
        self.conn.open_query("zed")
        self.assertEqual(self.tab("hi z"), "hi zed ")


class TypedLineTests(unittest.TestCase):
    """Pressing Enter: history, and messages to a private conversation."""

    def enter(self, text, conn):
        from simple_irc.ui.typed_commands import TypedCommands

        frame = mock.Mock()
        frame.input_box.GetValue.return_value = text
        frame.servers.active = conn
        frame.scripting.engine = None
        frame.buffers.in_status_window.return_value = False
        frame.several.take.return_value = []  # no lines kept with Control+Enter
        frame.message_choice.take_reply.return_value = None  # not replying (release 3.5)
        frame.settings.wait_to_send = False  # sent at once (release 8.0)
        frame.settings.auto_fixes = ()  # nothing fixed (release 8.1)
        frame.settings.capital_start = False  # as typed (release 8.2)
        TypedCommands(frame).on_enter(mock.Mock())
        frame.typing.history.add.assert_called_once_with(text)
        return frame

    def test_typing_to_a_conversation(self):
        conn = connected()
        conn.switch_to(conn.open_query("bob"))
        self.enter("hello", conn)
        self.assertEqual(conn.sent, ["PRIVMSG bob :hello"])
        self.assertEqual(conn.frame.texts()[-1], "You to bob: hello")


if __name__ == "__main__":
    unittest.main()
