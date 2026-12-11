"""Releases 4.87 to 4.90: questions you have not answered (Control+F5), who talked
since here (Shift+F1), Enter reading on (enter_reads, off at first), and telling your
channels when you go away (away_announce, off at first)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, settings_from_data
from test_window import WindowTestCase, settle


class UnansweredTalkersTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def hear(self, who, text):
        self.conn.handle_line(f":{who}!u@h PRIVMSG #test :{text}")
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_unanswered(self):
        self.frame.commands.handle("/unanswered")
        self.assertEqual(self.said(), "No questions to you waiting for an answer.")
        self.hear("carol", "Apple, are you there?")
        self.hear("dave", "Apple: what time is it?")
        self.hear("erin", "is anyone there?")  # not to you
        self.frame.commands.handle("/unanswered")
        self.assertEqual(
            self.said(), "2 questions to you not answered yet, from carol and dave. Alt+F3 goes to them."
        )
        self.frame.commands.send_text("yes, here")
        settle()
        self.frame.commands.handle("/unanswered")
        self.assertEqual(self.said(), "No questions to you waiting for an answer.")

    def test_talkers(self):
        self.frame.commands.handle("/talkers")
        self.assertEqual(self.said(), "You are past the newest message.")
        self.hear("carol", "one")
        here = len(self.frame.review.history) - 1
        for who in ("dave", "erin", "dave", "Dave"):
            self.hear(who, "words")
        self.frame.review.chat_pos = here
        self.frame.commands.handle("/talkers")
        self.assertEqual(self.said(), "Since here: dave 3, erin 1.")
        self.frame.review.chat_pos = len(self.frame.review.history) - 1
        self.frame.commands.handle("/talkers")
        self.assertEqual(self.said(), "Nobody has spoken since.")

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def test_enter_reads(self):
        self.hear("carol", "first")
        self.hear("dave", "second")
        self.frame.review.chat_pos = len(self.frame.review.history) - 2
        spoken = len(self.speaker.spoken)
        self.enter("")
        self.assertEqual(len(self.speaker.spoken), spoken, "off at first: Enter on nothing does nothing")
        self.frame.settings = replace(self.frame.settings, enter_reads=True)
        self.enter("")
        self.assertTrue(self.said().endswith("dave: second"), self.said())
        self.enter("")
        self.assertTrue(self.said().startswith("End of messages."), self.said())

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+F5"], "/unanswered")
        self.assertEqual(keys["Shift+F1"], "/talkers")


class AwayAnnounceTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def actions(self):
        return [line for line in self.conn.sent if "\x01ACTION" in line]

    def test_off_at_first(self):
        self.assertFalse(DEFAULT_SETTINGS.away_announce)
        self.frame.commands.handle("/away sleeping")
        self.frame.commands.handle("/away")
        self.assertEqual(self.actions(), [])

    def test_announce(self):
        self.frame.settings = replace(self.frame.settings, away_announce=True)
        self.frame.commands.handle("/away")  # not away: nothing to say
        self.assertEqual(self.actions(), [])
        self.frame.commands.handle("/away sleeping")
        self.assertEqual(self.actions(), ["PRIVMSG #test :\x01ACTION is now away: sleeping\x01"])
        self.frame.commands.handle("/away")
        self.assertEqual(self.actions()[-1], "PRIVMSG #test :\x01ACTION is back\x01")
        settle()
        self.assertIn("* Apple is back", "\n".join(self.lines()[-3:]))

    def test_own_wording(self):
        self.frame.settings = replace(
            self.frame.settings, away_announce=True, away_said="has gone ({reason})", back_said="returns"
        )
        self.frame.commands.handle("/away dinner")
        self.frame.commands.handle("/away")
        self.assertEqual(
            self.actions(),
            ["PRIVMSG #test :\x01ACTION has gone (dinner)\x01", "PRIVMSG #test :\x01ACTION returns\x01"],
        )

    def test_auto_away_is_quiet(self):
        self.frame.settings = replace(self.frame.settings, away_announce=True)
        self.frame.auto_away.mark(self.conn)
        self.assertEqual(self.actions(), [])

    def test_settings_file(self):
        loaded = settings_from_data({"away_said": "is \x02off\x02\nnow", "back_said": 5}, [])
        self.assertNotIn("\n", loaded.away_said)
        self.assertEqual(loaded.back_said, "")
