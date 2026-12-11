"""Releases 6.1 to 6.3: say a channel's name only when it changes (place_once, off
at first), /aboutthis says when the sender joined, and /myquestion."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import Settings
from test_window import WindowTestCase, settle


class PlaceOnceJoinedQuestionTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.conn.channel = "#test"

    def said(self):
        return self.speaker.spoken[-1]

    def hear(self, who, text, where="#test"):
        self.conn.handle_line(f":{who}!u@h PRIVMSG {where} :{text}")
        settle()

    def test_place_once(self):
        self.assertFalse(Settings().place_once)
        self.hear("bob", "one")
        self.hear("carol", "two")
        self.assertIn("test, carol: two", self.said(), "off at first: said every time")
        self.frame.settings = replace(self.frame.settings, place_once=True)
        self.hear("bob", "three")
        self.hear("carol", "four")
        self.assertTrue(self.said().endswith("carol: four"))
        self.assertNotIn("test,", self.said())
        self.assertIn("test, carol: four", self.lines()[-1], "the list still shows it")
        self.hear("dave", "elsewhere", "#other")
        self.assertIn("other, dave: elsewhere", self.said())
        self.hear("erin", "back here")
        self.assertIn("test, erin: back here", self.said())

    def test_about_this_says_joined(self):
        self.conn.handle_line(":dave!u@h JOIN #test")
        self.hear("dave", "hello all")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/aboutthis")
        self.assertIn("dave joined at", self.said())
        self.hear("carol", "never seen joining")
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/aboutthis")
        self.assertNotIn("joined", self.said())

    def test_my_question(self):
        self.frame.commands.handle("/myquestion")
        self.assertIn("You have not asked a question in #test", self.said())
        box = self.frame.input_box
        box.SetValue("does anyone use wx?")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.frame.commands.handle("/myquestion")
        self.assertIn("No one has answered yet. You asked at", self.said())
        self.assertIn("does anyone use wx?", self.said())
        self.hear("bob", "carol: not you")
        self.hear("dave", "Apple: yes, I do")
        self.frame.commands.handle("/myquestion")
        self.assertIn("dave answered:", self.said())
        self.assertIn("Apple: yes, I do", self.said())
