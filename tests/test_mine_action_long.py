"""Releases 4.75 to 4.77: step through your own messages (Alt+F1 and F2), actions
(Alt+F5 and F6) and long messages (Alt+F7 and F8)."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle

LONG_TEXT = "word " * 50


class MineActionLongTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        review = self.frame.review
        review.record("You: my first", False, False)
        review.record("carol: hello", True, False, who="carol")
        review.record("* carol waves", True, False)
        review.record(f"carol: {LONG_TEXT}", True, False, who="carol")
        review.record("* Apple smiles", False, False)
        review.record("* Apple smiles", True, False)  # how an action you sent with echo may come back
        review.record("carol: bye", True, False, who="carol")
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_mine(self):
        self.frame.commands.handle("/mineback")
        self.assertEqual(self.said(), "* Apple smiles")
        self.frame.commands.handle("/mineback")
        self.frame.commands.handle("/mineback")
        self.assertEqual(self.said(), "You: my first")
        self.frame.commands.handle("/mineback")
        self.assertEqual(self.said(), "No earlier message of yours.")
        self.frame.commands.handle("/minenext")
        self.assertEqual(self.said(), "* Apple smiles")

    def test_typed(self):
        self.frame.commands.send_text("typed by me")
        settle()
        self.conn.handle_line(":carol!c@h PRIVMSG #test :after")
        settle()
        self.frame.commands.handle("/mineback")
        self.assertTrue(self.said().endswith("typed by me"), self.said())

    def test_action(self):
        self.frame.commands.handle("/actionback")
        self.assertEqual(self.said(), "* Apple smiles")
        self.frame.commands.handle("/actionback")
        self.assertEqual(self.said(), "* carol waves")

    def test_long(self):
        self.frame.commands.handle("/longback")
        self.assertEqual(self.said(), f"carol: {LONG_TEXT}")
        self.frame.commands.handle("/longback")
        self.assertEqual(self.said(), "No earlier long message.")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+F1"], "/mineback")
        self.assertEqual(keys["Alt+F2"], "/minenext")
        self.assertEqual(keys["Alt+F5"], "/actionback")
        self.assertEqual(keys["Alt+F6"], "/actionnext")
        self.assertEqual(keys["Alt+F7"], "/longback")
        self.assertEqual(keys["Alt+F8"], "/longnext")
