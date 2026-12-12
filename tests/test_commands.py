"""Commands for one server, and settings changes made while connected
(connection_commands.py, server_connection.py apply_connection_changes)."""

import unittest
from dataclasses import replace
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network.connection_commands import CONNECTION_COMMANDS


def run(conn, command, argument=""):
    handled = conn.handle_command(command, argument)
    return handled


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.conn = registered(make_connection())

    def test_not_ours(self):
        self.assertFalse(run(self.conn, "servers"))

    def test_join_adds_hash_and_key(self):
        run(self.conn, "join", "python secretkey")
        self.assertEqual(self.conn.sent, ["JOIN #python secretkey"])
        self.assertEqual(self.conn.pending_switch, "#python")

    def test_join_needs_a_name(self):
        run(self.conn, "join")
        self.assertEqual(self.conn.sent, [])
        self.assertEqual(self.conn.frame.last().text, "Usage: /join #channel, or /join #channel password")

    def test_part_current_channel(self):
        run(self.conn, "part")
        self.assertEqual(self.conn.sent, ["PART #test"])

    def test_part_named_channel_is_sent_as_typed(self):
        # Recorded as it is today: unlike /join, no # is added.
        run(self.conn, "part", "linux")
        self.assertEqual(self.conn.sent, ["PART linux"])

    def test_msg(self):
        run(self.conn, "msg", "bob  hi there ")
        self.assertEqual(self.conn.sent, ["PRIVMSG bob :hi there"])
        self.assertEqual(self.conn.frame.last().text, "You to bob: hi there")

    def test_msg_needs_text(self):
        run(self.conn, "msg", "bob")
        self.assertEqual(self.conn.sent, [])

    def test_me(self):
        run(self.conn, "me", "waves")
        self.assertEqual(self.conn.sent, ["PRIVMSG #test :\x01ACTION waves\x01"])
        self.assertEqual(self.conn.frame.last().text, "* Apple waves")

    def test_kick(self):
        run(self.conn, "kick", "bob go away")
        self.assertEqual(self.conn.sent, ["KICK #test bob :go away"])
        self.conn.sent.clear()
        run(self.conn, "kick", "bob")
        self.assertEqual(self.conn.sent, ["KICK #test bob"])

    def test_nick(self):
        run(self.conn, "nick", "Pear extra")
        self.assertEqual(self.conn.sent, ["NICK Pear"])

    def test_channel_switch(self):
        self.conn.handle_line(":Apple!u@h JOIN #other")
        run(self.conn, "channel", "other")
        self.assertEqual(self.conn.channel, "#other")
        run(self.conn, "channel", "nowhere")
        self.assertEqual(self.conn.frame.last().text, "You are not in #nowhere.")

    def test_channels(self):
        run(self.conn, "channels")
        self.assertEqual(self.conn.frame.last().text, "You are in #test. Talking in #test.")

    def test_reconnect_when_not_running(self):
        run(self.conn, "reconnect")
        self.assertEqual(
            self.conn.frame.last().text,
            "This server is not connected. Type /connect to connect it.",
        )

    def test_commands_needing_a_channel(self):
        conn = registered(make_connection(), channels=())
        for command, argument in (("me", "waves"), ("kick", "bob"), ("part", "")):
            run(conn, command, argument)
            self.assertEqual(conn.frame.last().text, "You are not in a channel.", command)
        self.assertEqual(conn.sent, [])


class SpeakOwnTests(unittest.TestCase):
    """Your own sent messages are spoken only when "Speak your own messages" is on."""

    def own_lines(self, speak_own, **settings):
        conn = registered(make_connection(FakeFrame(speak_own=speak_own, **settings)))
        run(conn, "msg", "bob hello there")
        run(conn, "me", "waves")
        return conn.frame.messages

    def test_off_by_default(self):
        lines = self.own_lines(speak_own=False)
        self.assertEqual([m.text for m in lines], ["You to bob: hello there", "* Apple waves"])
        self.assertFalse(any(m.speak for m in lines))

    def test_spoken_when_on(self):
        lines = self.own_lines(speak_own=True)
        self.assertTrue(all(m.speak for m in lines))
        # They are not chat from other people, so Alt+Shift+Left and Right and Ctrl+1 to 9 skip them.
        self.assertFalse(any(m.chat or m.mention for m in lines))
        # The sent sound: it plays nothing until you choose one (release 1.11).
        self.assertTrue(all(m.sound == "sent" for m in lines))

    def test_quiet_mode_speaks_them_unless_told_otherwise(self):
        # Off (the start): quiet mode leaves your own messages alone, as in version 21.
        lines = self.own_lines(speak_own=True, quiet_mode=True)
        self.assertFalse(any(m.skippable for m in lines))
        # "Quiet mode also silences your own messages": quiet mode may skip them.
        lines = self.own_lines(speak_own=True, quiet_mode=True, quiet_own=True)
        self.assertTrue(all(m.skippable and m.speak for m in lines))

    def test_other_peoples_messages_are_unchanged(self):
        conn = registered(make_connection(FakeFrame(speak_own=True)))
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        self.assertTrue(conn.frame.last().chat)


class IgnoreTests(unittest.TestCase):
    """Nothing an ignored person sends is shown, spoken, answered or passed to scripts."""

    def setUp(self):
        self.conn = registered(make_connection(FakeFrame(ignored=("Bob", "Weird[nick]"))))

    def nothing_from(self, line):
        self.conn.handle_line(line)
        self.assertEqual(self.conn.frame.messages, [], line)
        self.assertEqual(self.conn.frame.script_events, [], line)
        self.assertEqual(self.conn.sent, [], line)
        self.assertEqual(self.conn.frame.links, [], line)

    def test_everything_they_send_is_hidden(self):
        for line in (
            ":bob!u@h PRIVMSG #test :hello everyone https://example.com",
            ":BOB!u@h PRIVMSG Apple :a private message",
            ":bob!u@h PRIVMSG #test :\x01ACTION waves\x01",
            ":bob!u@h PRIVMSG Apple :\x01VERSION\x01",  # not answered either
            ":bob!u@h NOTICE Apple :a notice",
            ":bob!u@h INVITE Apple #spam",
        ):
            self.nothing_from(line)

    def test_names_match_the_way_servers_compare_them(self):
        # On IRC, [ ] are the capitals of { }.
        self.nothing_from(":weird{NICK}!u@h PRIVMSG #test :hi")

    def test_other_people_are_unchanged(self):
        self.conn.handle_line(":eve!u@h PRIVMSG #test :hi bob")
        self.assertEqual(self.conn.frame.last().text, "eve: hi bob")
        self.assertTrue(self.conn.frame.last().speak)

    def test_joining_and_leaving_are_still_shown(self):
        self.conn.handle_line(":bob!u@h JOIN #test")
        self.assertTrue(self.conn.frame.messages)

    def test_the_server_itself_is_never_ignored(self):
        conn = registered(make_connection(FakeFrame(ignored=("irc.example.net",))))  # an old or edited list
        conn.handle_line(":irc.example.net NOTICE * :maintenance soon")
        self.assertTrue(conn.frame.messages)


class IgnoreCommandTests(unittest.TestCase):
    """/ignore and /unignore, typed in the box."""

    def typed(self, text, ignored=()):
        from simple_irc.ui.typed_commands import TypedCommands

        frame = mock.Mock()
        frame.settings = replace(FakeFrame().settings, ignored=ignored)
        frame.servers.active.nick = "Apple"
        frame.set_ignored.return_value = True
        frame.connections = []  # the window always has its servers (timed ignoring, release 3.67)
        TypedCommands(frame).handle(text)
        return frame

    def said(self, frame):
        return frame.add_message.call_args.args[0]

    def test_ignore_someone(self):
        frame = self.typed("/ignore @bob", ignored=("eve",))  # a name copied from the names list
        frame.set_ignored.assert_called_once_with(("eve", "bob"))
        self.assertTrue(self.said(frame).startswith("Ignoring bob. Nothing they send you"))

    def test_already_ignored(self):
        frame = self.typed("/ignore BOB", ignored=("bob",))
        frame.set_ignored.assert_not_called()
        self.assertEqual(self.said(frame), "BOB is already ignored.")

    def test_only_plain_nicknames(self):
        for text, answer in (
            ("/ignore bob!*@*", "Type just the nickname, like /ignore bob."),
            ("/ignore *bob*", "Type just the nickname, like /ignore bob."),
            (
                "/ignore irc.libera.chat",
                "That is a server, not a person. Messages from the server itself are never hidden.",
            ),
        ):
            frame = self.typed(text)
            frame.set_ignored.assert_not_called()
            self.assertEqual(self.said(frame), answer)

    def test_not_yourself(self):
        frame = self.typed("/ignore apple")
        frame.set_ignored.assert_not_called()
        self.assertEqual(self.said(frame), "That is you, so you cannot ignore it.")

    def test_list(self):
        self.assertEqual(
            self.said(self.typed("/ignore")), "You are not ignoring anyone. Type /ignore and a name to start."
        )
        self.assertEqual(
            self.said(self.typed("/ignore", ignored=("bob", "eve"))), "You are ignoring: bob, eve."
        )

    def test_unignore(self):
        frame = self.typed("/unignore Bob", ignored=("eve", "bob"))
        frame.set_ignored.assert_called_once_with(("eve",))
        self.assertEqual(self.said(frame), "No longer ignoring Bob.")
        frame = self.typed("/unignore zed", ignored=("bob",))
        frame.set_ignored.assert_not_called()
        self.assertEqual(self.said(frame), "zed is not on your ignore list.")
        self.assertIn("Usage: /unignore", self.said(self.typed("/unignore")))

    def test_could_not_save_says_so(self):
        from simple_irc.ui.typed_commands import TypedCommands

        frame = mock.Mock()
        frame.settings = FakeFrame().settings
        frame.set_ignored.return_value = False
        frame.connections = []
        TypedCommands(frame).handle("/ignore bob")
        self.assertIn("could not be saved", self.said(frame))


class SpeakOwnCommandTests(unittest.TestCase):
    """/speakown, typed in the box."""

    def typed(self, text, speak_own=False):
        from simple_irc.ui.typed_commands import TypedCommands

        frame = mock.Mock()
        frame.settings = replace(FakeFrame().settings, speak_own=speak_own)
        TypedCommands(frame).handle(text)
        return frame

    def test_toggles(self):
        self.typed("/speakown").set_speak_own.assert_called_once_with(True, announce=True)
        self.typed("/speakown", speak_own=True).set_speak_own.assert_called_once_with(False, announce=True)

    def test_on_and_off(self):
        self.typed("/speakown on", speak_own=True).set_speak_own.assert_called_once_with(True, announce=True)
        self.typed("/speakown OFF").set_speak_own.assert_called_once_with(False, announce=True)

    def test_anything_else_shows_how_to_use_it(self):
        frame = self.typed("/speakown maybe")
        frame.set_speak_own.assert_not_called()
        self.assertIn("Usage: /speakown", frame.add_message.call_args.args[0])

    def test_typed_chat_follows_the_setting(self):
        from simple_irc.ui.typed_commands import TypedCommands

        for speak_own in (False, True):
            conn = registered(make_connection(FakeFrame(speak_own=speak_own)))
            frame = mock.Mock()
            frame.input_box.GetValue.return_value = "hello all"
            frame.scripting.engine = None
            frame.servers.active = conn
            frame.buffers.in_status_window.return_value = False
            frame.several.take.return_value = []  # no lines kept with Control+Enter
            frame.message_choice.take_reply.return_value = None  # not replying (release 3.5)
            frame.settings.wait_to_send = False  # sent at once (release 8.0)
            frame.settings.auto_fixes = ()  # nothing fixed (release 8.1)
            frame.settings.capital_start = False  # as typed (release 8.2)
            TypedCommands(frame).on_enter(None)  # pyright: ignore[reportArgumentType]
            self.assertEqual(conn.sent, ["PRIVMSG #test :hello all"])
            self.assertEqual(conn.frame.last().text, "You: hello all")
            self.assertEqual(conn.frame.last().speak, speak_own)


class CommandTableTests(unittest.TestCase):
    def test_every_listed_command_has_a_handler(self):
        # The main window sends exactly these to the server, so they must match.
        conn = make_connection()
        self.assertEqual(sorted(conn.commands.table), sorted(CONNECTION_COMMANDS))

    def test_other_commands_are_not_ours(self):
        conn = make_connection()
        self.assertFalse(conn.handle_command("settings", ""))


class SettingsChangeTests(unittest.TestCase):
    def setUp(self):
        self.conn = registered(make_connection(channels="#a, #b"), ["#a", "#b"])
        self.old = self.conn.profile

    def test_new_nick_and_channels_apply_at_once(self):
        self.conn.profile = replace(self.conn.profile, nick="Pear", channels="#b, #c")
        self.conn.apply_connection_changes(self.old)
        self.assertEqual(self.conn.sent, ["NICK Pear", "JOIN #c", "PART #a"])

    def test_new_address_reconnects(self):
        self.conn.profile = replace(self.conn.profile, server="irc.other.net")
        with mock.patch.object(self.conn, "request_reconnect") as reconnect:
            self.conn.apply_connection_changes(self.old)
        reconnect.assert_called_once_with("settings")

    def test_new_password_waits_for_next_connection(self):
        self.conn.profile = replace(self.conn.profile, password="secret")
        self.conn.apply_connection_changes(self.old)
        self.assertEqual(self.conn.sent, [])
        self.assertEqual(
            self.conn.frame.last().text,
            "Sign-in details changed. They are used the next time this server connects.",
        )


if __name__ == "__main__":
    unittest.main()
