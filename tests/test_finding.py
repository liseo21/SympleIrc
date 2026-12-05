"""Version 32: finding things again. Searching the messages (finding_support.py),
saying when a line arrived, and chat logs (chat_logs.py)."""

import shutil
import unittest
from datetime import datetime, timedelta
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.settings import chat_logs
from simple_irc.settings.chat_logs import log_path, logs_folder, safe_name
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, settings_from_data
from simple_irc.ui.finding_support import find_index, how_long_ago
from simple_irc.ui.review_buffer import MAX_LINES, ReviewBuffer
from simple_irc.ui.typed_commands import HELP

LINES = ["hello there", "bob: Hi", "eve: lunch?", "bob: HELLO again", "nothing"]


class FindTests(unittest.TestCase):
    def test_older_from_the_newest(self):
        self.assertEqual(find_index(LINES, "hello", len(LINES), -1), (3, False))
        self.assertEqual(find_index(LINES, "hello", 3, -1), (0, False))

    def test_round_the_end(self):
        self.assertEqual(find_index(LINES, "hello", 0, -1), (3, True))
        self.assertEqual(find_index(LINES, "hello", 3, 1), (0, True))

    def test_newer(self):
        self.assertEqual(find_index(LINES, "BOB", -1, 1), (1, False))
        self.assertEqual(find_index(LINES, "bob", 1, 1), (3, False))

    def test_the_only_match_is_where_you_are(self):
        self.assertEqual(find_index(LINES, "lunch", 2, -1), (2, True))

    def test_not_there(self):
        self.assertIsNone(find_index(LINES, "zebra", 2, -1))
        self.assertIsNone(find_index([], "x", 0, -1))


class TimeTests(unittest.TestCase):
    def test_how_long_ago(self):
        now = datetime(2026, 12, 5, 15, 0, 0)
        self.assertEqual(how_long_ago(now - timedelta(seconds=20), now), "14:59:40, just now")
        self.assertEqual(how_long_ago(now - timedelta(minutes=1), now), "14:59:00, 1 minute ago")
        self.assertEqual(how_long_ago(now - timedelta(minutes=3, seconds=5), now), "14:56:55, 3 minutes ago")
        self.assertEqual(how_long_ago(now - timedelta(hours=2), now), "13:00:00, 2 hours ago")
        self.assertEqual(
            how_long_ago(now - timedelta(hours=1, minutes=1), now), "13:59:00, 1 hour and 1 minute ago"
        )

    def test_another_day(self):
        now = datetime(2026, 12, 5, 1, 0, 0)
        self.assertEqual(
            how_long_ago(datetime(2026, 12, 4, 23, 0, 0), now), "23:00:00 on 4 December 2026, 2 hours ago"
        )
        self.assertEqual(how_long_ago(datetime(2026, 11, 1, 9, 5, 0), now), "09:05:00 on 1 November 2026")

    def test_the_review_buffer_keeps_times_in_step(self):
        review = ReviewBuffer(mock.Mock())  # pyright: ignore[reportArgumentType]
        start = datetime(2026, 12, 5, 12, 0, 0)
        for n in range(MAX_LINES + 3):
            review.record(f"line {n}", chat=n % 2 == 0, mention=False, when=start + timedelta(seconds=n))
        self.assertEqual(len(review.all_lines), len(review.all_times))
        self.assertEqual(len(review.history), len(review.history_times))
        self.assertEqual(review.all_times[0], start + timedelta(seconds=3))
        self.assertEqual(review.all_lines[0], "line 3")

    def test_steps_remember_which_list(self):
        review = ReviewBuffer(mock.Mock())  # pyright: ignore[reportArgumentType]
        review.record("a", chat=True, mention=False)
        with mock.patch.object(review, "speak_now"):
            review.step("chat", -1)
            self.assertEqual(review.last_step, "chat")
            review.step("all", -1)
            self.assertEqual(review.last_step, "all")


class SettingsTests(unittest.TestCase):
    def test_off_unless_chosen(self):
        self.assertFalse(DEFAULT_SETTINGS.show_times)
        self.assertFalse(DEFAULT_SETTINGS.chat_logs)
        settings = settings_from_data({"show_times": True, "chat_logs": True})
        self.assertTrue(settings.show_times and settings.chat_logs)

    def test_in_the_help(self):
        for words in ("Control F", "F3", "Control T", "Slash logs", "slash find"):
            self.assertIn(words, HELP)


class FileNameTests(unittest.TestCase):
    def test_safe_names(self):
        self.assertEqual(safe_name("#python"), "#python")
        self.assertEqual(safe_name('a/b\\c:d*e?f"g<h>i|j'), "a_b_c_d_e_f_g_h_i_j")
        self.assertEqual(safe_name("con"), "_con")
        self.assertEqual(safe_name("COM1.txt"), "_COM1.txt")
        self.assertEqual(safe_name("console"), "console")
        self.assertEqual(safe_name("dots..."), "dots")
        self.assertEqual(safe_name("..."), "_")
        self.assertEqual(safe_name(""), "_")
        self.assertEqual(safe_name("tab\there"), "tab_here")
        self.assertEqual(len(safe_name("x" * 300)), chat_logs.MAX_NAME)

    def test_one_file_per_place_per_day(self):
        when = datetime(2026, 12, 5, 9, 0)
        path = log_path("Libera", "#Python", when)
        self.assertEqual(path, logs_folder() / "Libera" / "#python 2026-12-05.txt")
        self.assertEqual(log_path("Libera", "#PYTHON", when), path)  # capitals do not matter
        self.assertNotEqual(log_path("Libera", "#python", when + timedelta(days=1)), path)


class ChatLogTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(logs_folder(), ignore_errors=True)
        self.addCleanup(shutil.rmtree, logs_folder(), True)

    def read(self, server, place):
        path = log_path(server, place, datetime.now())
        if not path.exists():
            return []
        return [line.split(" ", 1)[1] for line in path.read_text(encoding="utf-8").splitlines()]

    def connected(self, **settings):
        frame = FakeFrame(**settings)
        conn = registered(make_connection(frame, name="Libera"), ("#a", "#b"))
        frame.active = conn
        conn.connected = True
        return conn

    def test_write_adds_lines_with_the_time(self):
        when = datetime(2026, 12, 5, 9, 8, 7)
        self.assertIsNone(chat_logs.write("Libera", "#a", "bob: one", when))
        self.assertIsNone(chat_logs.write("Libera", "#a", "bob: two\nlines", when))
        text = log_path("Libera", "#a", when).read_text(encoding="utf-8")
        self.assertEqual(text, "09:08:07 bob: one\n09:08:07 bob: two lines\n")

    def test_messages_go_in_their_place(self):
        conn = self.connected(chat_logs=True)
        conn.handle_line(":bob!b@h PRIVMSG #a :\x02hello\x02")
        conn.handle_line(":bob!b@h PRIVMSG #A :\x01ACTION waves\x01")
        conn.handle_line(":eve!e@h PRIVMSG Apple :psst")
        conn.handle_line(":bob!b@h NOTICE #b :heads up")
        conn.handle_line(":bob!b@h TOPIC #b :new topic")
        conn.handle_line(":bob!b@h JOIN #a")  # joins are not logged
        self.assertEqual(self.read("Libera", "#a"), ["bob: hello", "* bob waves"])
        self.assertEqual(self.read("Libera", "eve"), ["eve: psst"])
        self.assertEqual(
            self.read("Libera", "#b"), ["Notice from bob: heads up", "bob changed the topic to: new topic"]
        )

    def test_your_own_messages(self):
        conn = self.connected(chat_logs=True)
        conn.handle_command("msg", "#a hi all")
        conn.handle_command("me", "waves")  # in the channel you are talking in
        conn.handle_command("msg", "Eve hello")
        conn.handle_command("notice", "#b careful")
        self.assertEqual(self.read("Libera", "#a"), ["Apple: hi all", "* Apple waves"])
        self.assertEqual(self.read("Libera", "eve"), ["Apple: hello"])
        self.assertEqual(self.read("Libera", "#b"), ["Notice from Apple: careful"])

    def test_services_are_never_logged(self):
        conn = self.connected(chat_logs=True)
        conn.handle_command("msg", "NickServ IDENTIFY secret")
        conn.handle_line(":NickServ!s@services PRIVMSG Apple :You are now identified")
        self.assertFalse((logs_folder() / "Libera").exists())

    def test_off_by_default(self):
        conn = self.connected()
        conn.handle_line(":bob!b@h PRIVMSG #a :hello")
        conn.handle_command("msg", "#a hi")
        self.assertFalse(logs_folder().exists())

    def test_ignored_people_are_not_logged(self):
        conn = self.connected(chat_logs=True, ignored=("bob",))
        conn.handle_line(":bob!b@h PRIVMSG #a :hello")
        self.assertEqual(self.read("Libera", "#a"), [])

    def test_a_problem_is_said_once(self):
        conn = self.connected(chat_logs=True)
        with mock.patch.object(chat_logs, "write", return_value="Access is denied"):
            conn.handle_line(":bob!b@h PRIVMSG #a :one")
            conn.handle_line(":bob!b@h PRIVMSG #a :two")
        said = [t for t in conn.frame.texts() if "chat log" in t]
        self.assertEqual(said, ["The chat log could not be written: Access is denied."])


if __name__ == "__main__":
    unittest.main()
