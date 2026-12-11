"""Releases 7.5 to 7.7: the emoji you used last first in the list (recent_emoji),
any emoji as a reaction ("Other emoji", /react fire), and Tab finishing :thu to
:thumbsup: with the emoji codes choice on."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import settings_from_data
from simple_irc.ui import emoji_support
from simple_irc.ui.emoji_support import EmojiDialog
from simple_irc.ui.message_choice import REACTIONS
from test_message_actions import WindowTests as ReactingWindow
from test_window import WindowTestCase


class RecentTests(WindowTestCase):
    def test_recent_first(self):
        self.sign_in()
        self.frame.commands.handle("/emoji tada")
        self.frame.commands.handle("/emoji fire")
        self.assertEqual(self.frame.settings.recent_emoji[:2], ("🔥", "🎉"))
        seen = []

        def look(dialog):
            seen.extend(dialog.found[:2])
            return wx.ID_CANCEL

        with mock.patch.object(EmojiDialog, "ShowModal", look):
            self.frame.commands.handle("/emoji")
        self.assertEqual([item[2] for item in seen], ["🔥", "🎉"])
        many = [chr(0x1F600 + n) for n in range(15)]
        loaded = settings_from_data({"recent_emoji": [*many, "abc", 5]}, [])
        self.assertEqual(loaded.recent_emoji, tuple(many[:10]))


class ReactAnyTests(WindowTestCase):
    settings_changes = ReactingWindow.settings_changes
    ready = ReactingWindow.ready
    enter = ReactingWindow.enter

    def test_react_by_name(self):
        conn = self.ready()
        self.enter("/react fire")
        self.assertEqual(conn.sent, ["@+draft/reply=w1;+draft/react=🔥 TAGMSG #test"])
        self.enter("/react zzzznothing")
        self.assertIn("No emoji called zzzznothing", self.speaker.spoken[-1])

    def test_other_emoji(self):
        conn = self.ready()

        def pick_other(dialog):
            dialog.SetSelection(len(REACTIONS))
            return wx.ID_OK

        def pick_heart(dialog):
            dialog.search_box.SetValue("party popper")
            dialog.put()
            return dialog.ended

        with (
            mock.patch.object(wx.SingleChoiceDialog, "ShowModal", pick_other),
            mock.patch.object(EmojiDialog, "ShowModal", pick_heart),
        ):
            self.enter("/react")
        self.assertEqual(conn.sent, ["@+draft/reply=w1;+draft/react=🎉 TAGMSG #test"])


class TabCodeTests(WindowTestCase):
    settings_changes = {"tab_words": False}

    def test_tab_codes(self):
        self.sign_in()
        box = self.frame.input_box
        typing = self.frame.typing
        box.SetValue("nice :thu")
        box.SetInsertionPointEnd()
        self.assertTrue(typing.tab())
        self.assertNotIn(":thumbsup:", box.GetValue(), "off at first: not an emoji code")
        self.frame.settings = replace(self.frame.settings, emoji_codes=True)
        box.SetValue("nice :thu")
        box.SetInsertionPointEnd()
        typing.tab()
        self.assertEqual(box.GetValue(), "nice :thumbsup: ")
        self.assertIn(":thumbsup: 👍", self.speaker.spoken[-1])
        typing.tab()
        self.assertEqual(box.GetValue(), "nice :thumbsdown: ")
        self.assertEqual(emoji_support.code_choices(":"), [])
