"""Releases 4.58 to 4.60: stepping through messages with links (Alt+Shift+F1 and
F2), a refused message put back in the typing box (refused_back), and asking before
a message goes in several parts (ask_split). The two choices are off at first."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class LinkStepTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        review = self.frame.review
        for text in ("bob: see https://example.com", "carol: hi", "dave: www.python.org is good", "bob: ok"):
            review.record(text, chat=True, mention=False, who=text.split(":")[0])

    def said(self):
        return self.speaker.spoken[-1]

    def test_links(self):
        self.frame.commands.handle("/linkback")
        self.assertEqual(self.said(), "dave: www.python.org is good")
        self.frame.commands.handle("/linkback")
        self.assertEqual(self.said(), "bob: see https://example.com")
        self.frame.commands.handle("/linkback")
        self.assertEqual(self.said(), "No earlier message with a link.")
        self.frame.commands.handle("/linknext")
        self.assertEqual(self.said(), "dave: www.python.org is good")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+F1"], "/linkback")
        self.assertEqual(keys["Alt+Shift+F2"], "/linknext")


class RefusedAndSplitTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def refuse(self):
        self.conn.handle_line(":srv 404 Apple #test :Cannot send to channel")
        settle()

    def test_refused_off_at_first(self):
        self.assertFalse(self.frame.settings.refused_back)
        self.enter("hello all")
        self.refuse()
        self.assertEqual(self.frame.input_box.GetValue(), "")
        self.assertIn("Cannot send to channel", self.lines()[-1])

    def test_refused_goes_back(self):
        self.frame.settings = replace(self.frame.settings, refused_back=True)
        self.enter("hello all")
        self.refuse()
        self.assertEqual(self.frame.input_box.GetValue(), "hello all")
        self.assertIn("#test did not take your message: Cannot send to channel. It is back", self.lines()[-1])

    def test_refused_keeps_what_you_typed_since(self):
        self.frame.settings = replace(self.frame.settings, refused_back=True)
        self.enter("hello all")
        self.frame.input_box.SetValue("something new")
        self.refuse()
        self.assertEqual(self.frame.input_box.GetValue(), "something new")
        self.assertIn("Up brings it back", self.lines()[-1])

    def test_refused_leaves_fix_alone(self):
        self.frame.settings = replace(self.frame.settings, refused_back=True)
        self.enter("helo all")
        self.refuse()
        self.assertEqual(self.conn.last_sent.get("#test"), "helo all")  # /fix still knows it

    def test_split_off_at_first(self):
        self.assertFalse(self.frame.settings.ask_split)
        self.enter("word " * 200)
        self.assertTrue(any(line.startswith("PRIVMSG #test") for line in self.conn.sent))

    def test_ask_split(self):
        self.frame.settings = replace(self.frame.settings, ask_split=True)
        long = ("word " * 200).strip()
        self.enter(long)
        self.assertEqual(self.conn.sent, [])
        self.assertEqual(self.frame.input_box.GetValue(), long)
        self.assertRegex(self.speaker.spoken[-1], r"That will be sent in \d parts\. Press Enter again")
        self.enter(long)
        self.assertGreater(len([line for line in self.conn.sent if line.startswith("PRIVMSG #test")]), 1)

    def test_short_is_not_asked(self):
        self.frame.settings = replace(self.frame.settings, ask_split=True)
        self.enter("hi")
        self.assertIn("PRIVMSG #test :hi", self.conn.sent)
