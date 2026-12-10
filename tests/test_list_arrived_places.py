"""Releases 4.42 to 4.44: the message list following the reading keys
(list_follows), how many messages came while you read back (say_arrived), and a
reading place for each channel (place_per_channel). All are off at first."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class ListArrivedPlacesTests(WindowTestCase):
    def talk(self, conn, *lines):
        for line in lines:
            conn.handle_line(line)
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def choose(self, **changes):
        self.frame.settings = replace(self.frame.settings, **changes)

    def test_all_off_at_first(self):
        settings = self.frame.settings
        self.assertFalse(settings.list_follows or settings.say_arrived or settings.place_per_channel)

    def test_the_list_follows(self):
        conn = self.sign_in()
        self.talk(conn, ":carol!u@h PRIVMSG #test :first", ":bob!u@h PRIVMSG #test :second")
        messages = self.frame.messages
        before = messages.GetSelection()
        self.frame.review.step("chat", -1)
        self.assertEqual(messages.GetSelection(), before, "off at first: the list stays")
        self.choose(list_follows=True)
        self.frame.review.step("chat", -1)  # carol's
        self.assertTrue(messages.GetString(messages.GetSelection()).endswith("carol: first"))
        self.frame.review.step("chat", 1)
        self.assertTrue(messages.GetString(messages.GetSelection()).endswith("bob: second"))

    def test_how_many_came(self):
        conn = self.sign_in()
        self.talk(conn, ":carol!u@h PRIVMSG #test :first")
        review = self.frame.review
        review.step("chat", -1)
        self.talk(conn, ":bob!u@h PRIVMSG #test :new one", ":bob!u@h PRIVMSG #test :new two")
        review.step("chat", 1)
        review.step("chat", 1)
        review.step("chat", 1)
        self.assertEqual(self.said(), "End of messages.", "off at first")
        self.choose(say_arrived=True)
        review.step("chat", -1)
        self.talk(conn, ":bob!u@h PRIVMSG #test :new three")
        review.step("chat", 1)
        review.step("chat", 1)
        self.assertEqual(self.said(), "End of messages. 1 came while you were reading.")
        review.step("chat", 1)  # still at the end: nothing more to count
        self.assertEqual(self.said(), "End of messages.")

    def test_a_place_for_each_channel(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        self.talk(
            conn,
            ":carol!u@h PRIVMSG #test :test one",
            ":carol!u@h PRIVMSG #test :test two",
            ":bob!u@h PRIVMSG #other :other one",
            ":bob!u@h PRIVMSG #other :other two",
        )
        self.choose(review_here=True, place_per_channel=True)
        review = self.frame.review
        conn.switch_to("#test")
        review.step("chat", -1)
        review.step("chat", -1)
        self.assertTrue(self.said().endswith("test one"))
        conn.switch_to("#other")
        review.step("chat", -1)  # #other starts from its newest
        self.assertTrue(self.said().endswith("other two"))
        conn.switch_to("#test")
        review.step("chat", 1)  # #test carries on from "test one"
        self.assertTrue(self.said().endswith("test two"))
