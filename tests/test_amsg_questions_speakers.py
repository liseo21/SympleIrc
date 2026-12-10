"""Releases 4.52 to 4.54: /amsg to every channel you are in, stepping through
questions (Alt+Shift+F5 and F6), and on to the next person speaking (Alt+Shift+F7
and F8)."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class AmsgTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.conn.sent.clear()

    def test_sends_to_every_channel(self):
        self.frame.commands.handle("/amsg back soon")
        settle()
        sent = [line for line in self.conn.sent if line.startswith("PRIVMSG")]
        self.assertEqual(sorted(sent), ["PRIVMSG #other :back soon", "PRIVMSG #test :back soon"])
        self.assertIn("Sent to 2 channels.", self.lines()[-1])

    def test_needs_a_message(self):
        self.frame.commands.handle("/amsg")
        settle()
        self.assertEqual(self.conn.sent, [])
        self.assertIn("Usage: /amsg", self.lines()[-1])


class QuestionSpeakerTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        review = self.frame.review
        for who, text in (
            ("bob", "bob: anyone here?"),
            ("bob", "bob: hello"),
            ("carol", "carol: yes"),
            ("carol", "carol: why?"),
            ("bob", "bob: ok"),
        ):
            review.record(text, chat=True, mention=False, who=who)

    def said(self):
        return self.speaker.spoken[-1]

    def test_questions(self):
        review = self.frame.review
        review.step_question(-1)
        self.assertEqual(self.said(), "carol: why?")
        review.step_question(-1)
        self.assertEqual(self.said(), "bob: anyone here?")
        review.step_question(-1)
        self.assertEqual(self.said(), "No earlier question.")
        review.step_question(1)
        self.assertEqual(self.said(), "carol: why?")

    def test_no_questions(self):
        self.frame.review.history.clear()
        self.frame.review.step_question(-1)
        self.assertEqual(self.said(), "No questions yet.")

    def test_speakers(self):
        review = self.frame.review
        review.step_speaker(-1)  # from the end: bob's last run starts at "ok"
        self.assertEqual(self.said(), "bob: ok")
        review.step_speaker(-1)
        self.assertEqual(self.said(), "carol: yes")
        review.step_speaker(-1)
        self.assertEqual(self.said(), "bob: anyone here?")
        review.step_speaker(-1)
        self.assertEqual(self.said(), "Nobody else spoke before this.")
        review.step_speaker(1)
        self.assertEqual(self.said(), "carol: yes")
        review.step_speaker(1)
        self.assertEqual(self.said(), "bob: ok")
        review.step_speaker(1)
        self.assertEqual(self.said(), "Nobody else spoke after this.")

    def test_commands_and_keys(self):
        self.frame.commands.handle("/questionback")
        self.assertEqual(self.said(), "carol: why?")
        self.frame.commands.handle("/speakernext")
        self.assertEqual(self.said(), "bob: ok")
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+F5"], "/questionback")
        self.assertEqual(keys["Alt+Shift+F6"], "/questionnext")
        self.assertEqual(keys["Alt+Shift+F7"], "/speakerback")
        self.assertEqual(keys["Alt+Shift+F8"], "/speakernext")
