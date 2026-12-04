"""What the program does with each line from the server (irc_events.py, ctcp.py).

These call handle_line directly, with no network. Lines the program sends
back are collected in conn.sent."""

import unittest
from unittest import mock

from support import FakeFrame, make_connection, registered


class WelcomeTests(unittest.TestCase):
    def test_ping_is_answered(self):
        conn = make_connection()
        conn.handle_line("PING :irc.example.net")
        self.assertEqual(conn.sent, ["PONG :irc.example.net"])

    def test_welcome_joins_channels_and_fires_connect(self):
        conn = make_connection()
        conn.rejoin = ["#a", "#b"]
        conn.handle_line(":irc.example.net 001 Apple :Welcome")
        self.assertTrue(conn.connected)
        self.assertTrue(conn.registered)
        self.assertEqual(conn.sent, ["JOIN #a", "JOIN #b"])
        message = conn.frame.messages[0]
        self.assertEqual(message.text, "Connected as Apple.")
        self.assertEqual(message.sound, "connect")
        self.assertTrue(message.speak)
        self.assertEqual(conn.frame.script_events, [("CONNECT", {"server": "Libera"})])

    def test_taken_nickname_while_connecting(self):
        conn = make_connection()
        conn.handle_line(":srv 433 * Apple :Nickname is already in use")
        self.assertEqual(conn.nick, "Apple_")
        self.assertEqual(conn.sent, ["NICK Apple_"])

    def test_taken_nickname_after_connecting_keeps_your_nick(self):
        # Bug 2 in the audit: /nick bob when bob was taken renamed you to Apple_.
        conn = registered(make_connection())
        conn.handle_line(":srv 433 Apple bob :Nickname is already in use")
        self.assertEqual(conn.nick, "Apple")
        self.assertEqual(conn.sent, [])
        self.assertEqual(conn.frame.last().text, "bob is taken. You are still Apple.")
        self.assertTrue(conn.frame.last().speak)

    def test_welcome_gives_your_real_nickname(self):
        # The server may give you a different nickname, for example cut short.
        conn = make_connection()
        conn.handle_line(":srv 433 * Apple :Nickname is already in use")
        conn.handle_line(":srv 001 Apple0 :Welcome")
        self.assertEqual(conn.nick, "Apple0")
        self.assertIn("Connected as Apple0.", conn.frame.texts())
        conn.handle_line(":Apple0!u@h JOIN #test")
        self.assertEqual(conn.channel, "#test")
        self.assertEqual(conn.frame.last().text, "You joined #test.")

    def test_taken_nickname_on_a_server_that_cuts_names_short(self):
        # Adding _ would be cut off again, so a number replaces the last letters.
        conn = make_connection(nick="Apple")
        conn.handle_line(":srv 433 * Apple :Nickname is already in use")  # tries Apple_
        conn.handle_line(":srv 433 * Apple :Nickname is already in use")  # Apple_ was cut to Apple
        self.assertEqual(conn.nick_limit, 5)
        self.assertEqual(conn.sent, ["NICK Apple_", "NICK Appl2"])
        conn.handle_line(":srv 433 * Appl2 :Nickname is already in use")
        self.assertEqual(conn.sent[-1], "NICK Appl3")

    def test_unavailable_nickname_while_connecting(self):
        conn = make_connection()
        conn.handle_line(":srv 437 * Apple :Nick/channel is temporarily unavailable")
        self.assertEqual(conn.sent, ["NICK Apple_"])

    def test_nickname_not_allowed_while_connecting(self):
        conn = make_connection(nick="1Apple")
        conn.handle_line(":srv 432 * 1Apple :Erroneous Nickname")
        self.assertRegex(conn.nick, r"^Guest\d{4}$")
        self.assertEqual(conn.sent, ["NICK " + conn.nick])
        self.assertIn("does not accept the nickname 1Apple: Erroneous Nickname", conn.frame.last().text)
        self.assertTrue(conn.frame.last().speak)

    def test_nickname_not_allowed_after_connecting(self):
        conn = registered(make_connection())
        conn.handle_line(":srv 432 Apple 1bob :Erroneous Nickname")
        self.assertEqual(conn.nick, "Apple")
        self.assertEqual(conn.sent, [])
        self.assertEqual(
            conn.frame.last().text, "Cannot use the nickname 1bob: Erroneous Nickname. You are still Apple."
        )

    def test_error_line_keeps_the_reason(self):
        conn = make_connection()
        conn.handle_line("ERROR :Closing Link: 1.2.3.4 (K-Lined)")
        self.assertEqual(conn.server_said, "Closing Link: 1.2.3.4 (K-Lined)")

    def test_unknown_reply_numbers_are_ignored(self):
        conn = registered(make_connection())
        conn.handle_line(":srv 266 Apple :Current global users: 5")
        self.assertEqual(conn.frame.messages, [])
        self.assertEqual(conn.sent, [])


class ChannelTests(unittest.TestCase):
    def test_you_join(self):
        conn = make_connection()
        conn.handle_line(":Apple!u@h JOIN #test")
        self.assertEqual(conn.joined, ["#test"])
        self.assertEqual(conn.channel, "#test")
        self.assertEqual(conn.frame.last().text, "You joined #test.")

    def test_first_channel_stays_current_unless_asked(self):
        conn = make_connection()
        conn.handle_line(":Apple!u@h JOIN #one")
        conn.handle_line(":Apple!u@h JOIN #two")
        self.assertEqual(conn.channel, "#one")

    def test_asked_for_channel_becomes_current(self):
        conn = make_connection()
        conn.handle_line(":Apple!u@h JOIN #one")
        conn.pending_switch = "#two"
        conn.handle_line(":Apple!u@h JOIN #Two")
        self.assertEqual(conn.channel, "#Two")
        self.assertIsNone(conn.pending_switch)

    def test_someone_joins(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h JOIN #test")
        message = conn.frame.last()
        self.assertEqual(message.text, "bob joined #test.")
        self.assertEqual(message.sound, "join")
        self.assertTrue(message.skippable)
        self.assertEqual(conn.frame.script_events[-1][0], "JOIN")

    def test_you_leave_and_move_to_another_channel(self):
        conn = registered(make_connection(), ["#one", "#two"])
        conn.handle_line(":Apple!u@h PART #one")
        self.assertEqual(conn.joined, ["#two"])
        self.assertEqual(conn.channel, "#two")
        self.assertEqual(conn.frame.texts(), ["You left #one.", "Now talking in #two."])

    def test_someone_leaves(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PART #test :bye")
        self.assertEqual(conn.frame.last().text, "bob left #test.")
        self.assertEqual(conn.frame.last().sound, "leave")

    def test_you_are_kicked(self):
        conn = registered(make_connection(), ["#one", "#two"])
        conn.channel = "#two"
        conn.handle_line(":op!u@h KICK #two Apple :behave")
        self.assertEqual(conn.joined, ["#one"])
        self.assertEqual(conn.channel, "#one")
        first = conn.frame.messages[0]
        self.assertEqual(first.text, "You were kicked from #two by op: behave")
        self.assertTrue(first.mention)
        self.assertEqual(first.sound, "disconnect")
        self.assertEqual(conn.sent, [])  # no automatic rejoin

    def test_kick_reason_that_repeats_the_kicker_is_dropped(self):
        conn = registered(make_connection())
        conn.handle_line(":op!u@h KICK #test bob :op")
        self.assertEqual(conn.frame.last().text, "bob was kicked from #test by op.")

    def test_invite(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h INVITE Apple :#secret")
        message = conn.frame.last()
        self.assertEqual(message.text, "bob invited you to #secret. Type /join #secret to go in.")
        self.assertTrue(message.mention)

    def test_join_failure_in_plain_words(self):
        conn = registered(make_connection())
        conn.pending_switch = "#closed"
        conn.handle_line(":srv 473 Apple #closed :Cannot join channel (+i)")
        self.assertIsNone(conn.pending_switch)
        self.assertEqual(
            conn.frame.last().text,
            "Could not join #closed: the channel is invite only. The server said: Cannot join channel (+i)",
        )

    def test_nick_changes(self):
        conn = registered(make_connection())
        conn.handle_line(":Apple!u@h NICK :Pear")
        self.assertEqual(conn.nick, "Pear")
        self.assertEqual(conn.frame.last().text, "You are now known as Pear.")
        conn.handle_line(":bob!u@h NICK bobby")
        self.assertEqual(conn.frame.last().text, "bob is now known as bobby.")
        self.assertTrue(conn.frame.last().skippable)

    def test_quit(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h QUIT :Client exited")
        self.assertEqual(conn.frame.last().text, "bob quit.")
        self.assertEqual(
            conn.frame.script_events[-1],
            ("QUIT", {"server": "Libera", "nick": "bob", "text": "Client exited"}),
        )

    def test_topic_is_spoken_and_its_links_kept(self):
        conn = registered(make_connection())
        conn.handle_line(":srv 332 Apple #test :Rules at https://example.com/rules")
        self.assertEqual(conn.frame.last().text, "Topic for #test: Rules at https://example.com/rules")
        self.assertEqual(conn.frame.links, [(["https://example.com/rules"], "the topic", "#test", "Libera")])

    def test_other_server_errors(self):
        conn = registered(make_connection())
        conn.handle_line(":srv 401 Apple nobody :No such nick/channel")
        self.assertEqual(conn.frame.last().text, "Server message: No such nick/channel")


class ChatTests(unittest.TestCase):
    def test_channel_message_in_one_channel_has_no_label(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        message = conn.frame.last()
        self.assertEqual(message.text, "bob: hello")
        self.assertTrue(message.chat)
        self.assertFalse(message.mention)
        self.assertEqual(message.sound, "message")
        self.assertTrue(message.skippable)
        self.assertEqual(
            conn.frame.script_events[-1],
            (
                "TEXT",
                {"server": "Libera", "nick": "bob", "chan": "#test", "target": "#test", "text": "hello"},
            ),
        )

    def test_label_with_several_channels(self):
        conn = registered(make_connection(), ["#one", "#two"])
        conn.handle_line(":bob!u@h PRIVMSG #two :hello")
        self.assertEqual(conn.frame.last().text, "two, bob: hello")

    def test_always_label_setting(self):
        conn = registered(make_connection(FakeFrame(always_label=True)))
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        self.assertEqual(conn.frame.last().text, "test, bob: hello")

    def test_server_name_in_front_with_several_servers(self):
        frame = FakeFrame()
        conn = registered(make_connection(frame))
        make_connection(frame, name="Oftc")
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        self.assertEqual(frame.last().text, "Libera, bob: hello")

    def test_mention(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG #test :hi apple")
        message = conn.frame.last()
        self.assertTrue(message.mention)
        self.assertEqual(message.sound, "mention")
        self.assertFalse(message.skippable)

    def test_mention_inside_a_longer_word_is_not_a_mention(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG #test :I like pineapple")
        self.assertFalse(conn.frame.last().mention)
        self.assertEqual(conn.frame.last().sound, "message")

    def test_mention_with_punctuation_and_codes(self):
        conn = registered(make_connection())
        for text in ("apple: hi", "hi Apple!", "is that \x02apple\x02?", "@apple"):
            conn.handle_line(":bob!u@h PRIVMSG #test :" + text)
            self.assertTrue(conn.frame.last().mention, text)
        conn.handle_line(":bob!u@h PRIVMSG #test :apple_ is someone else")
        self.assertFalse(conn.frame.last().mention)

    def test_long_message_is_sent_in_pieces(self):
        conn = registered(make_connection())
        text = " ".join(f"word{n:03d}" for n in range(150))  # about 1200 characters
        conn.handle_command("msg", "bob " + text)
        self.assertGreater(len(conn.sent), 1)
        for line in conn.sent:
            self.assertTrue(line.startswith("PRIVMSG bob :"))
            self.assertLessEqual(len(line.encode()), 510 - 80 - len(conn.nick))
        sent_text = " ".join(line[len("PRIVMSG bob :") :] for line in conn.sent)
        self.assertEqual(sent_text, text)
        self.assertEqual(conn.frame.last().text, "You to bob: " + text)

    def test_long_action_keeps_each_piece_an_action(self):
        conn = registered(make_connection())
        conn.handle_command("me", "waves " * 150)
        self.assertGreater(len(conn.sent), 1)
        for line in conn.sent:
            self.assertRegex(line, "^PRIVMSG #test :\x01ACTION .+\x01$")

    def test_formatting_codes_are_not_read_aloud(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG #test :\x0304,01red\x03 and \x02bold\x02 \x1ditalic\x1d")
        self.assertEqual(conn.frame.last().text, "bob: red and bold italic")
        # Scripts still get the text as it was sent.
        self.assertEqual(
            conn.frame.script_events[-1][1]["text"], "\x0304,01red\x03 and \x02bold\x02 \x1ditalic\x1d"
        )

    def test_formatting_codes_in_notices_and_topics(self):
        conn = registered(make_connection())
        conn.handle_line(":ChanServ!s@h NOTICE Apple :\x02Welcome\x02 to \x0312#test")
        self.assertEqual(conn.frame.last().text, "Notice from ChanServ: Welcome to #test")
        conn.handle_line(":srv 332 Apple #test :\x0303green\x0f topic")
        self.assertEqual(conn.frame.last().text, "Topic for #test: green topic")

    def test_private_message(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG Apple :psst https://example.com")
        message = conn.frame.last()
        self.assertEqual(message.text, "Private message from bob: psst https://example.com")
        self.assertTrue(message.mention)
        self.assertEqual(message.sound, "private")
        self.assertEqual(conn.frame.links[-1][2], "private message")
        self.assertEqual(conn.frame.script_events[-1][1]["target"], "bob")
        self.assertEqual(conn.frame.script_events[-1][1]["chan"], "")

    def test_action(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG #test :\x01ACTION waves\x01")
        self.assertEqual(conn.frame.last().text, "* bob waves")
        self.assertEqual(conn.frame.script_events[-1][0], "ACTION")
        self.assertEqual(conn.frame.script_events[-1][1]["text"], "waves")

    def test_notice_from_a_person_is_spoken(self):
        conn = registered(make_connection())
        conn.handle_line(":NickServ!s@services NOTICE Apple :You are now identified")
        message = conn.frame.last()
        self.assertEqual(message.text, "Notice from NickServ: You are now identified")
        self.assertTrue(message.speak)
        self.assertTrue(message.chat)
        self.assertEqual(conn.frame.script_events[-1][0], "NOTICE")

    def test_notice_from_the_server_is_quiet(self):
        conn = registered(make_connection())
        conn.handle_line(":irc.example.net NOTICE * :Looking up your hostname")
        message = conn.frame.last()
        self.assertEqual(message.text, "Notice from irc.example.net: Looking up your hostname")
        self.assertFalse(message.speak)
        self.assertFalse(message.chat)
        self.assertEqual(conn.frame.script_events, [])

    def test_notice_with_no_sender(self):
        conn = make_connection()
        conn.handle_line("NOTICE AUTH :hello")
        self.assertEqual(conn.frame.last().text, "Notice from server: hello")


class CtcpTests(unittest.TestCase):
    def test_version_is_answered_quietly(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG Apple :\x01VERSION\x01")
        self.assertEqual(len(conn.sent), 1)
        self.assertTrue(conn.sent[0].startswith("NOTICE bob :\x01VERSION Simple IRC Client "))
        message = conn.frame.last()
        self.assertEqual(message.text, "bob asked for your client version.")
        self.assertFalse(message.speak)
        self.assertFalse(message.chat)
        self.assertEqual(conn.frame.script_events, [])

    def test_ping_echoes_its_argument(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG Apple :\x01PING 12345\x01")
        self.assertEqual(conn.sent, ["NOTICE bob :\x01PING 12345\x01"])

    def test_unknown_request_is_noted_not_answered(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG Apple :\x01DCC SEND file.exe 1 2 3\x01")
        self.assertEqual(conn.sent, [])
        self.assertEqual(conn.frame.last().text, "bob sent a request we do not answer: DCC.")

    def test_at_most_three_replies_in_ten_seconds(self):
        conn = registered(make_connection())
        with mock.patch("simple_irc.network.ctcp.time.time", return_value=1000.0):
            for _ in range(5):
                conn.handle_line(":bob!u@h PRIVMSG Apple :\x01VERSION\x01")
        self.assertEqual(len(conn.sent), 3)
        with mock.patch("simple_irc.network.ctcp.time.time", return_value=1011.0):
            conn.handle_line(":bob!u@h PRIVMSG Apple :\x01VERSION\x01")
        self.assertEqual(len(conn.sent), 4)

    def test_reply_to_us_is_shown(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION mIRC 7\x01")
        self.assertEqual(conn.frame.last().text, "Reply from bob: VERSION mIRC 7")


if __name__ == "__main__":
    unittest.main()
