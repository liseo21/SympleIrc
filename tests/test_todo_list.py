"""Release 4.8: your to-do list (/todo), in todo_list.py."""

import unittest

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import MAX_TODO, MAX_TODOS, clean_todos, load_settings, save_settings
from test_window import WindowTestCase


class CleanTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(clean_todos(["  buy   milk ", "", 5, "x" * 300]), ("buy milk", "x" * MAX_TODO))
        self.assertEqual(clean_todos("not a list"), ())
        self.assertEqual(len(clean_todos(["a"] * 80)), MAX_TODOS)


class TodoTests(WindowTestCase):
    def test_add_read_and_cross_off(self):
        self.frame.commands.handle("/todo")
        self.assertIn("Your to-do list is empty.", self.speaker.spoken[-1])
        self.frame.commands.handle("/todo buy   milk")
        self.assertEqual(self.speaker.spoken[-1], "Added, number 1: buy milk")
        self.frame.commands.handle("/todo call the bank")
        self.frame.commands.handle("/todo")
        self.assertEqual(self.speaker.spoken[-1], "2 things to do: 1, buy milk; 2, call the bank.")
        self.frame.commands.handle("/todo done 3")
        self.assertEqual(self.speaker.spoken[-1], "Give the number of one to cross off, from 1 to 2.")
        self.frame.commands.handle("/todo done 1")
        self.assertEqual(self.speaker.spoken[-1], "Crossed off buy milk. 1 left.")
        self.frame.commands.handle("/todo")
        self.assertEqual(self.speaker.spoken[-1], "1 thing to do: 1, call the bank.")
        self.frame.commands.handle("/todo done 1")
        self.assertEqual(self.speaker.spoken[-1], "Crossed off call the bank. Nothing left to do.")
        self.frame.commands.handle("/todo done 1")
        self.assertEqual(self.speaker.spoken[-1], "Nothing to cross off.")

    def test_done_all_and_kept_between_runs(self):
        self.frame.commands.handle("/todo one")
        self.frame.commands.handle("/todo two")
        self.assertEqual(load_settings().todos, ("one", "two"))
        self.frame.commands.handle("/todo done all")
        self.assertEqual(self.speaker.spoken[-1], "Crossed off all 2. Your to-do list is empty.")
        self.assertEqual(load_settings().todos, ())
        self.frame.commands.handle("/todo done all")
        self.assertEqual(self.speaker.spoken[-1], "Your to-do list is already empty.")

    def test_full(self):
        from dataclasses import replace

        self.frame.settings = replace(self.frame.settings, todos=tuple(f"item {n}" for n in range(MAX_TODOS)))
        save_settings(self.frame.settings)
        self.frame.commands.handle("/todo one more")
        self.assertIn("Your to-do list is full", self.speaker.spoken[-1])
