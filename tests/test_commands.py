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
        self.assertEqual(self.conn.frame.last().text, "Usage: /join #channel")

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
        # They are not chat from other people, so Ctrl+Left and Right and Ctrl+1 to 9 skip them.
        self.assertFalse(any(m.chat or m.mention for m in lines))
        self.assertTrue(all(m.sound is None for m in lines))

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
