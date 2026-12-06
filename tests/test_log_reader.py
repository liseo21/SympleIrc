"""Reading the chat logs in the program (release 1.9): ui/log_reader.py,
Control+O and /readlog."""

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import wx

import support

from simple_irc.settings import chat_logs
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui import log_reader
from simple_irc.ui.log_reader import LogFile, LogViewDialog, PickDialog, list_logs, read_log, search
from test_window import WindowTestCase, check_labels, settle


def make_logs():
    folder = Path(tempfile.mkdtemp(prefix="logs-", dir=support.TEST_APPDATA))
    (folder / "Libera").mkdir()
    (folder / "OFTC").mkdir()
    (folder / "Libera" / "#python 2026-12-05.txt").write_text(
        "10:00:01 bob: hello there\n10:00:05 carol: Hello again, Bob\n", encoding="utf-8"
    )
    (folder / "Libera" / "#python 2026-12-06.txt").write_text("09:00:00 dave: morning\n", encoding="utf-8")
    (folder / "Libera" / "bob 2026-12-04.txt").write_text("08:00:00 bob: psst\n", encoding="utf-8")
    (folder / "OFTC" / "#debian 2026-12-06.txt").write_text("11:00:00 eve: hello\n", encoding="utf-8")
    (folder / "Libera" / "notes.txt").write_text("not a log", encoding="utf-8")
    (folder / "Libera" / "#x 2026-13-45.txt").write_text("a bad date", encoding="utf-8")
    return folder


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.folder = make_logs()

    def test_newest_first(self):
        logs = list_logs(self.folder)
        self.assertEqual(
            [(log.server, log.place, str(log.day)) for log in logs],
            [
                ("Libera", "#python", "2026-12-06"),
                ("OFTC", "#debian", "2026-12-06"),
                ("Libera", "#python", "2026-12-05"),
                ("Libera", "bob", "2026-12-04"),
            ],
        )

    def test_one_channel(self):
        logs = list_logs(self.folder, "#Python")
        self.assertEqual([str(log.day) for log in logs], ["2026-12-06", "2026-12-05"])
        self.assertEqual(list_logs(self.folder, "#nowhere"), [])

    def test_no_folder(self):
        self.assertEqual(list_logs(self.folder / "missing"), [])

    def test_how_one_reads(self):
        log = LogFile("Libera", "#python", date(2026, 12, 5), Path("x"))
        self.assertEqual(
            log.describe(date(2026, 12, 6)), "#python on Libera, yesterday, Saturday 5 December 2026"
        )
        self.assertEqual(
            log.describe(date(2026, 12, 5)), "#python on Libera, today, Saturday 5 December 2026"
        )
        self.assertEqual(log.describe(date(2027, 1, 1)), "#python on Libera, Saturday 5 December 2026")


class ReadingTests(unittest.TestCase):
    def setUp(self):
        self.folder = make_logs()
        self.logs = list_logs(self.folder)

    def test_reading(self):
        self.assertEqual(
            read_log(self.logs[2], self.folder),
            ["10:00:01 bob: hello there", "10:00:05 carol: Hello again, Bob"],
        )

    def test_only_inside_the_logs_folder(self):
        outside = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA)) / "#secret 2026-12-06.txt"
        outside.write_text("private", encoding="utf-8")
        with self.assertRaises(OSError):
            read_log(LogFile("Libera", "#secret", date(2026, 12, 6), outside), self.folder)
        sneaky = self.folder / "Libera" / ".." / ".." / outside.parent.name / outside.name
        with self.assertRaises(OSError):
            read_log(LogFile("Libera", "#secret", date(2026, 12, 6), sneaky), self.folder)

    def test_a_long_log_is_cut(self):
        path = self.folder / "Libera" / "#big 2026-12-01.txt"
        path.write_text("x" * 50 + "\n" + "y" * 50 + "\n", encoding="utf-8")
        with mock.patch.object(log_reader, "MAX_READ", 60):
            lines = read_log(LogFile("Libera", "#big", date(2026, 12, 1), path), self.folder)
        self.assertEqual(lines[0], "x" * 50)
        self.assertIn("The rest of this log is not shown", lines[-1])

    def test_damaged_text_still_reads(self):
        path = self.folder / "Libera" / "#odd 2026-12-01.txt"
        path.write_bytes(b"10:00:00 bob: caf\xe9\n")
        self.assertEqual(len(read_log(LogFile("Libera", "#odd", date(2026, 12, 1), path), self.folder)), 1)

    def test_searching(self):
        hits = search(self.logs, "HELLO", self.folder)
        self.assertEqual(
            [(h.log.place, str(h.log.day), h.line) for h in hits],
            [("#debian", "2026-12-06", 0), ("#python", "2026-12-05", 0), ("#python", "2026-12-05", 1)],
        )
        self.assertEqual([h.line for h in search(self.logs, "again HELLO", self.folder)], [1], "every word")
        self.assertEqual(search(self.logs, "   ", self.folder), [])
        with mock.patch.object(log_reader, "MAX_HITS", 2):
            self.assertEqual(len(search(self.logs, "hello", self.folder)), 2)


class WindowLabelTests(unittest.TestCase):
    def test_labels(self):
        pick = PickDialog(None, "Chat logs", "&Logs, newest first", ["a", "b"], search=True)
        self.addCleanup(pick.Destroy)
        check_labels(self, pick)
        view = LogViewDialog(None, "A log", ["one", "two", "three"], line=2)
        self.addCleanup(view.Destroy)
        check_labels(self, view)
        self.assertEqual(view.text.PositionToXY(view.text.GetInsertionPoint())[2], 2, "on the line wanted")


class ReadlogCommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.answers = []  # what each window does, in turn
        self.viewed = []  # (title, line the cursor is on) for each log opened

    def show_modal(self, dialog):
        if isinstance(dialog, PickDialog):
            answer = self.answers.pop(0)
            self.shown.append("Pick: " + dialog.GetTitle())
            if answer == "search":
                dialog.wants_search = True
                return wx.ID_OK
            if isinstance(answer, int):
                dialog.choices.SetSelection(answer)
                dialog.opened = answer
                return wx.ID_OK
            return wx.ID_CANCEL
        if isinstance(dialog, LogViewDialog):
            text = dialog.text
            self.viewed.append(
                (dialog.GetTitle(), text.PositionToXY(text.GetInsertionPoint())[2], text.GetValue())
            )
            return wx.ID_CANCEL
        if isinstance(dialog, wx.TextEntryDialog):
            dialog.SetValue(self.answers.pop(0))
            return wx.ID_OK
        return super().show_modal(dialog)

    def write_logs(self):
        today = datetime.now()
        chat_logs.write("Local", "#test", "bob: hello world", today - timedelta(days=1))
        chat_logs.write("Local", "#test", "carol: nothing much", today)
        chat_logs.write("Local", "#test", "dave: hello again", today)
        chat_logs.write("Local", "bob", "bob: psst", today)

    def last(self):
        return self.lines()[-1].split(" ", 1)[-1]

    def test_no_logs(self):
        self.frame.commands.handle("/readlog")
        settle()
        self.assertEqual(self.last(), log_reader.NO_LOGS)

    def test_opening_one(self):
        self.write_logs()
        self.answers = [0, "close"]
        self.frame.commands.handle("/readlog")
        settle()
        title, line, text = self.viewed[0]
        self.assertTrue(title.startswith("#test on Local, today"), title)
        self.assertIn("carol: nothing much", text)
        self.assertEqual(line, 0)

    def test_searching_goes_to_the_line(self):
        self.write_logs()
        self.answers = ["search", "HELLO", 0, "close", "close"]
        self.frame.commands.handle("/readlog")
        settle()
        title, line, text = self.viewed[0]
        self.assertTrue(title.startswith("#test on Local, today"))
        self.assertEqual(line, 1, "dave's line, the second of today's")
        self.assertIn("Pick: HELLO in the logs", self.shown)

    def test_nothing_found(self):
        self.write_logs()
        self.answers = ["search", "zebra", "close"]
        self.frame.commands.handle("/readlog")
        settle()
        self.assertTrue(any(line.endswith("zebra is not in any log.") for line in self.lines()))

    def test_one_channel(self):
        self.write_logs()
        self.answers = ["close"]
        self.frame.commands.handle("/readlog bob")
        settle()
        self.assertEqual(self.shown[-1], "Pick: Logs of bob")
        self.frame.commands.handle("/readlog #nowhere")
        settle()
        self.assertEqual(self.last(), "There are no chat logs for #nowhere.")

    def test_the_key(self):
        self.assertIn(("Ctrl+O", "/readlog", ""), DEFAULT_KEYS)


if __name__ == "__main__":
    unittest.main()
