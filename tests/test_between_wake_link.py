"""Releases 5.5 to 5.7: following two people's conversation (/betweenback and
/betweennext, Control+Shift+1 and 2), "#test wakes up" after a quiet (channel_wakes,
off at first), and the link to the typing box (/linkthis, Control+Shift+3)."""

from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import Settings
from test_window import WindowTestCase, settle

MONOTONIC = "simple_irc.network.irc_events.time.monotonic"


class BetweenWakeLinkTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def said(self):
        return self.speaker.spoken[-1]

    def hear(self, who, text, where="#test"):
        self.conn.handle_line(f":{who}!u@h PRIVMSG {where} :{text}")
        settle()

    def test_between(self):
        self.hear("carol", "anyone know python?")
        self.hear("dave", "lunch time")
        self.hear("erin", "carol: yes")
        self.hear("erin", "elsewhere", "#other")
        self.hear("carol", "great, thanks")
        self.hear("dave", "last")
        review = self.frame.review
        review.chat_pos = None
        for _ in range(4):
            review.step("chat", -1)
        self.assertIn("erin: carol: yes", self.said())
        self.frame.commands.handle("/betweenback")
        self.assertIn("anyone know python?", self.said(), "dave is skipped")
        self.frame.commands.handle("/betweennext")
        self.assertIn("erin: carol: yes", self.said())
        self.frame.commands.handle("/betweennext")
        self.assertIn("great, thanks", self.said(), "#other is skipped")
        self.frame.commands.handle("/betweennext")
        self.assertEqual(self.said(), "No later message between erin and carol.")

    def test_between_needs_a_name(self):
        self.hear("carol", "no name here")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/betweennext")
        self.assertIn("Go to a message that starts with the name", self.said())

    def test_wakes_up(self):
        self.assertFalse(Settings().channel_wakes)
        with mock.patch(MONOTONIC, return_value=1000.0):
            self.hear("carol", "first")
        with mock.patch(MONOTONIC, return_value=1700.0):
            self.hear("carol", "after a quiet, but off")
        self.assertFalse(any("wakes up" in line for line in self.lines()), "off at first")
        self.frame.settings = replace(self.frame.settings, channel_wakes=True)
        with mock.patch(MONOTONIC, return_value=1800.0):
            self.hear("dave", "soon after")
        self.assertFalse(any("wakes up" in line for line in self.lines()), "not quiet long enough")
        with mock.patch(MONOTONIC, return_value=2500.0):
            self.hear("erin", "after a long quiet")
        self.assertIn("#test wakes up.", self.lines()[-2])
        self.assertIn("after a long quiet", self.lines()[-1])

    def test_link_this(self):
        self.hear("carol", "see https://example.com and https://example.org")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        box = self.frame.input_box
        box.SetValue("look: ")
        box.SetInsertionPointEnd()
        self.frame.commands.handle("/linkthis 2")
        self.assertEqual(box.GetValue(), "look: https://example.org")
        self.assertEqual(self.said(), "Link put in the typing box.")
        self.frame.commands.handle("/linkthis 3")
        self.assertEqual(self.said(), "That message has only 2 links.")
        self.hear("dave", "no link")
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/linkthis")
        self.assertEqual(self.said(), "That message has no link.")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+1"], "/betweenback")
        self.assertEqual(keys["Ctrl+Shift+2"], "/betweennext")
        self.assertEqual(keys["Ctrl+Shift+3"], "/linkthis")
