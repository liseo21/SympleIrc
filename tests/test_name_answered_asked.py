"""Releases 4.84 to 4.86: their name where you are typing (Shift+F9), the message a
message answers (Shift+F4), and questions to you (Alt+F3 and Alt+Shift+F3)."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase


class NameAnsweredAskedTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        review = self.frame.review
        for text, who, mention in (
            ("bob: is it working?", "bob", False),
            ("carol: Apple, can you help?", "carol", True),
            ("dave: hello", "dave", False),
            ("carol: bob: yes it is", "carol", False),
            ("bob: Apple: thanks", "bob", True),
        ):
            review.record(text, True, mention, who=who)

    def said(self):
        return self.speaker.spoken[-1]

    def test_name_this(self):
        box = self.frame.input_box
        box.SetValue("thanks  that worked")
        box.SetInsertionPoint(7)
        self.frame.commands.handle("/namethis")
        self.assertEqual(box.GetValue(), "thanks bob that worked")
        self.assertEqual(self.said(), "bob put in the typing box.")

    def test_answered(self):
        self.frame.review.chat_pos = 3  # carol: bob: yes it is
        self.frame.commands.handle("/answered")
        self.assertEqual(self.said(), "bob: is it working?")
        self.frame.commands.handle("/answered")
        self.assertEqual(self.said(), "That message does not start with a name.")
        self.frame.review.chat_pos = 4  # bob: Apple: thanks, and Apple has said nothing
        self.frame.commands.handle("/answered")
        self.assertEqual(self.said(), "No earlier message from Apple.")

    def test_asked(self):
        self.frame.commands.handle("/askedback")
        self.assertEqual(self.said(), "carol: Apple, can you help?")
        self.frame.commands.handle("/askedback")
        self.assertEqual(self.said(), "No earlier question to you.")
        self.frame.commands.handle("/askednext")
        self.assertEqual(self.said(), "No later question to you.")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Shift+F9"], "/namethis")
        self.assertEqual(keys["Shift+F4"], "/answered")
        self.assertEqual(keys["Alt+F3"], "/askedback")
        self.assertEqual(keys["Alt+Shift+F3"], "/askednext")
