"""Releases 3.89 to 3.91: /closeall, /topwords and /clear."""

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class CloseAllTests(WindowTestCase):
    def test_close_all(self):
        self.frame.commands.handle("/closeall")
        self.assertEqual(self.speaker.spoken[-1], "You have no private conversations open.")
        conn = self.sign_in()
        conn.handle_line(f":dave!d@h PRIVMSG {conn.nick} :hi")
        conn.handle_line(f":erin!e@h PRIVMSG {conn.nick} :hello")
        settle()
        self.assertEqual(len(conn.queries), 2)
        self.frame.commands.handle("/closeall")
        self.assertEqual(self.speaker.spoken[-1], "Closed 2 private conversations.")
        self.assertEqual(conn.queries, [])
        self.assertIn("#test", conn.joined, "channels stay")


class TopWordsTests(WindowTestCase):
    def test_top_words(self):
        conn = self.sign_in()
        for text in (
            "the pizza is ready and the pizza is hot",
            "pizza with cheese, carol likes cheese",
            "see https://pizza.example.com/menu for pizza",
        ):
            conn.handle_line(f":carol!c@h PRIVMSG #test :{text}")
        settle()
        self.frame.commands.handle("/topwords")
        said = self.speaker.spoken[-1]
        self.assertRegex(said, r"^Most used in the latest \d+ messages in #test: pizza 4, cheese 2, ")
        self.assertNotIn("carol", said, "names are left out")
        self.assertNotIn("the ", said.split(": ", 1)[1], "little words are left out")

    def test_nothing(self):
        conn = self.sign_in()
        conn.channel = "dave"
        self.frame.commands.handle("/topwords")
        self.assertEqual(self.speaker.spoken[-1], "There are no words to count yet in dave.")


class ClearTests(WindowTestCase):
    def test_clear(self):
        self.sign_in()
        self.assertGreater(self.frame.messages.GetCount(), 0)
        self.frame.commands.handle("/clear")
        self.assertEqual(self.frame.messages.GetCount(), 0)
        self.assertEqual(self.frame.line_times, [])
        self.assertEqual(self.speaker.spoken[-1], "Cleared the message list here. Your chat logs are kept.")
