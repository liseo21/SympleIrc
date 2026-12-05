"""Saying web addresses as just their site (version 44): links.short_links, and
the setting on the Speech tab. Only speech changes; the list keeps the whole address."""

import unittest
from dataclasses import replace

from simple_irc.protocol.links import short_links
from test_window import WindowTestCase, settle


class ShortLinkTests(unittest.TestCase):
    def test_said_as_the_site(self):
        for text, said in (
            ("see https://www.example.com/a/b?c=1.", "see link to example.com."),
            ("two: http://a.org and www.bbc.co.uk/news!", "two: link to a.org and link to bbc.co.uk!"),
            ("(https://x.io/p)", "(link to x.io)"),
            ("https://EXAMPLE.com:8080/x", "link to example.com"),
        ):
            with self.subTest(text):
                self.assertEqual(short_links(text), said)

    def test_lookalike_letters_are_warned_about(self):
        cyrillic = "https://pаypal.com/login"  # the a is Cyrillic
        said = short_links(cyrillic)
        self.assertTrue(said.startswith("link to xn--"), said)
        self.assertTrue(said.endswith("a site name in unusual letters"))
        self.assertIn("unusual letters", short_links("https://xn--pypal-4ve.com/"))

    def test_left_alone(self):
        for text in ("no link here", "http:// broken", "www.a", "email bob@example.com"):
            with self.subTest(text):
                self.assertEqual(short_links(text), text)


class SpeechTests(WindowTestCase):
    settings_changes = {"short_links": True}

    def test_spoken_short_but_shown_whole(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :look https://www.example.com/long/path?x=1")
        settle()
        self.assertEqual(self.speaker.spoken[-1], "Local, bob: look link to example.com")
        self.assertTrue(self.lines()[-1].endswith("bob: look https://www.example.com/long/path?x=1"))

    def test_repeating_is_short_too(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :https://example.org/page")
        settle()
        self.frame.review.repeat_message(1)
        self.assertEqual(self.speaker.spoken[-1], "Local, bob: link to example.org")

    def test_off_says_it_all(self):
        self.frame.settings = replace(self.frame.settings, short_links=False)
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :https://example.org/page")
        settle()
        self.assertEqual(self.speaker.spoken[-1], "Local, bob: https://example.org/page")


if __name__ == "__main__":
    unittest.main()
