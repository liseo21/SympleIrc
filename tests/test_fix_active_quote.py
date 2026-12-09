"""Releases 3.51 to 3.53: fixing a typo (/fix), who is talking now (/active) and
quoting a message (/cite), in fix_quote_active.py."""

import time
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from test_window import WindowTestCase, settle


class FixTests(WindowTestCase):
    def test_fix(self):
        self.frame.commands.handle("/fix the")
        self.assertIn("Go to a channel", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/fix teh the")
        self.assertIn("You have not sent anything in #test", self.speaker.spoken[-1])
        self.frame.commands.send_text("I saw teh cat")
        self.frame.commands.handle("/fix dog cat")
        self.assertEqual(self.speaker.spoken[-1], 'Your last message in #test has no "dog".')
        self.frame.commands.handle("/fix TEH the")
        self.assertEqual(conn.sent[-1], "PRIVMSG #test :*the")
        self.frame.commands.handle("/fix")
        self.assertIn("Usage: /fix", self.speaker.spoken[-1])


class ActiveTests(WindowTestCase):
    def test_active(self):
        self.frame.commands.handle("/active")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])
        conn = self.sign_in()
        for nick in ("carol", "carol", "dave"):
            conn.handle_line(f":{nick}!u@h PRIVMSG #test :hi")
        settle()
        self.frame.commands.handle("/active")
        self.assertEqual(
            self.speaker.spoken[-1], "3 people spoke in #test in the last 10 minutes: carol 2, bob 1, dave 1."
        )
        later = time.time() + 3600
        with mock.patch("simple_irc.ui.fix_quote_active.time.time", return_value=later):
            self.frame.commands.handle("/active")
        self.assertEqual(self.speaker.spoken[-1], "No one has spoken in #test in the last 10 minutes.")
        self.frame.commands.handle("/active soon")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])


class QuoteTests(WindowTestCase):
    def test_quote(self):
        self.frame.commands.handle("/cite")
        self.assertIn("no message here to quote", self.speaker.spoken[-1])
        conn = self.sign_in()
        conn.handle_line(":carol!u@h PRIVMSG #test :is the  meetup   on Friday?")
        settle()
        self.frame.commands.handle("/cite")
        value = self.frame.input_box.GetValue()
        self.assertTrue(value.startswith('"') and value.endswith('on Friday?" '), value)
        self.assertIn("carol", value)
        self.assertTrue(self.speaker.spoken[-1].startswith("Quoted in the typing box:"))

    def test_key(self):
        self.assertIn(("Alt+Shift+Q", "/cite", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+Q"))
