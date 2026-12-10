"""Releases 4.31 to 4.33: mark your place (Alt+Shift+X and J), answer the message
you are on (Alt+Shift+Y) and copy it (Alt+Shift+E)."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui import review_buffer
from test_window import WindowTestCase, settle


class MarkAnswerCopyTests(WindowTestCase):
    def talk(self, conn):
        for line in (
            ":carol!u@h PRIVMSG #test :carol says one",
            ":bob!u@h PRIVMSG #test :bob says two",
            ":carol!u@h PRIVMSG #test :carol says three",
        ):
            conn.handle_line(line)
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_mark_and_go_back(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.commands.handle("/gomark")
        self.assertIn("No message is marked", self.said())
        self.frame.review.step("chat", -1)
        self.frame.review.step("chat", -1)  # on bob's
        self.frame.commands.handle("/mark")
        self.assertEqual(self.said(), "Marked. Local, bob: bob says two")
        self.frame.commands.handle("/oldest")
        self.frame.commands.handle("/gomark")
        self.assertEqual(self.said(), "Local, bob: bob says two")
        self.frame.review.step("chat", 1)  # reading goes on from the mark
        self.assertEqual(self.said(), "Local, carol: carol says three")

    def test_mark_on_nothing_marks_the_newest(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.commands.handle("/mark")
        self.assertEqual(self.said(), "Marked. Local, carol: carol says three")

    def test_the_mark_moves_as_old_messages_go(self):
        review = self.frame.review
        with_limit = review_buffer.MAX_HISTORY
        for number in range(with_limit):
            review.record(f"line {number}", chat=True, mention=False, who="bob")
        review.chat_pos = 1
        review.mark()
        review.record("one more", chat=True, mention=False, who="bob")
        self.assertEqual(review.mark_pos, 0)
        review.go_to_mark()
        self.assertEqual(self.said(), "line 1")
        review.record("and another", chat=True, mention=False, who="bob")
        self.assertIsNone(review.mark_pos)  # the marked line is no longer kept

    def test_answer_this(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.review.step("chat", -1)
        self.frame.review.step("chat", -1)
        self.frame.commands.handle("/answerthis")
        self.assertEqual(self.frame.input_box.GetValue(), "bob: ")
        self.assertEqual(self.said(), "Answering bob.")

    def test_answer_needs_one_person(self):
        self.frame.review.record("Someone joined", chat=True, mention=False)
        self.frame.commands.handle("/answerthis")
        self.assertEqual(self.said(), "That message is not from one person.")

    def test_copy_this(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.review.step("chat", -1)
        self.frame.review.step("chat", -1)
        self.frame.commands.handle("/copythis")
        self.assertEqual(self.copied[-1], "Local, bob: bob says two")
        self.assertEqual(self.said(), "Copied: Local, bob: bob says two")

    def test_nothing_yet(self):
        for command in ("/mark", "/answerthis", "/copythis"):
            with self.subTest(command):
                self.frame.commands.handle(command)
                self.assertEqual(self.said(), "Nothing here yet.")

    def test_keys_are_bound(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+X"], "/mark")
        self.assertEqual(keys["Alt+Shift+J"], "/gomark")
        self.assertEqual(keys["Alt+Shift+Y"], "/answerthis")
        self.assertEqual(keys["Alt+Shift+E"], "/copythis")
