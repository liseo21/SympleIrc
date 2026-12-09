"""Releases 3.5 to 3.7: replying to a message, deleting one, and reacting to one
(message_refs.py, message_actions.py, message_choice.py; IRCv3)."""

import unittest
from dataclasses import replace
from unittest import mock

import wx

from support import FakeFrame, make_connection, registered

from simple_irc.network.message_refs import KEPT, MessageMemory, MessageRef, escape_tag
from simple_irc.protocol.message import Message
from simple_irc.settings.key_bindings import DEFAULT_KEYS, parse_key, refused
from simple_irc.ui.message_choice import REACTIONS
from test_window import WindowTestCase, press, settle

REDACT_CAP = "draft/message-redaction"


def connected(**settings):
    conn = make_connection(FakeFrame(**settings))
    registered(conn, ("#test",))
    conn.caps.enabled = {"message-tags", "batch", REDACT_CAP}
    conn.channel = "#test"
    return conn


class RefTests(unittest.TestCase):
    def test_short_and_whose(self):
        ref = MessageRef("s", "#test", "bob", "id1", "word " * 40)
        self.assertLessEqual(len(ref.short()), 60)
        self.assertTrue(ref.short().endswith("…"))
        self.assertEqual(ref.whose(), "bob's message")
        self.assertEqual(replace(ref, own=True).whose(), "your message")
        self.assertTrue(ref.same_place("s", "#TEST"))
        self.assertFalse(ref.same_place("t", "#test"))

    def test_escaping_a_tag_value_comes_back(self):
        value = "a b;c\\d"
        line = f"@+draft/react={escape_tag(value)} TAGMSG #test"
        self.assertEqual(Message.parse(line).tags["+draft/react"], value)

    def test_memory_is_kept_small(self):
        memory = MessageMemory()
        for n in range(KEPT + 10):
            memory.keep(MessageRef("s", "#t", "bob", f"id{n}", "hi"))
        self.assertEqual(len(memory.by_id), KEPT)
        self.assertIsNone(memory.find("id0"))
        self.assertIsNotNone(memory.find(f"id{KEPT + 9}"))


class ArrivingTests(unittest.TestCase):
    def test_a_message_keeps_its_id(self):
        conn = connected()
        conn.handle_line("@msgid=abc :bob!u@h PRIVMSG #test :hello")
        ref = conn.frame.last().ref
        self.assertEqual(
            (ref.msgid, ref.nick, ref.place, ref.text, ref.own), ("abc", "bob", "#test", "hello", False)
        )

    def test_a_private_message_belongs_to_the_person(self):
        conn = connected()
        conn.handle_line(f"@msgid=p1 :bob!u@h PRIVMSG {conn.nick} :psst")
        self.assertEqual(conn.frame.last().ref.place, "bob")

    def test_no_id_no_ref(self):
        conn = connected()
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        self.assertIsNone(conn.frame.last().ref)

    def test_replies_said_only_when_switched_on(self):
        for on, expected in ((False, "bob: yes"), (True, "bob, replying to carol: yes")):
            conn = connected(replies=on)
            conn.handle_line("@msgid=a1 :carol!u@h PRIVMSG #test :tea?")
            conn.handle_line("@msgid=a2;+draft/reply=a1 :bob!u@h PRIVMSG #test :yes")
            self.assertEqual(conn.frame.last().text, expected)

    def test_a_reply_to_you_and_to_something_unknown(self):
        conn = connected(replies=True, echo_messages=True)
        conn.caps.enabled.add("echo-message")
        conn.handle_line(f"@msgid=m1 :{conn.nick}!u@h PRIVMSG #test :tea?")
        self.assertTrue(conn.frame.last().ref.own)
        conn.handle_line("@msgid=m2;+draft/reply=m1 :bob!u@h PRIVMSG #test :yes please")
        self.assertEqual(conn.frame.last().text, "bob, replying to you: yes please")
        conn.handle_line("@msgid=m3;+draft/reply=gone :bob!u@h PRIVMSG #test :and")
        self.assertEqual(conn.frame.last().text, "bob, replying to an earlier message: and")

    def test_your_echoed_reply(self):
        conn = connected(replies=True, echo_messages=True)
        conn.caps.enabled.add("echo-message")
        conn.handle_line("@msgid=b1 :bob!u@h PRIVMSG #test :tea?")
        conn.handle_line(f"@msgid=b2;+draft/reply=b1 :{conn.nick}!u@h PRIVMSG #test :yes")
        self.assertEqual(conn.frame.last().text, "You, replying to bob: yes")


class SendingTests(unittest.TestCase):
    def test_a_reply_carries_the_tag(self):
        conn = connected(replies=True)
        ref = MessageRef(conn.profile.id, "#test", "bob", "x;1", "tea?")
        self.assertEqual(conn.message_actions.send_reply(ref, "yes"), 1)
        self.assertEqual(conn.sent, ["@+draft/reply=x\\:1 PRIVMSG #test :yes"])

    def test_a_long_reply_tags_every_part(self):
        conn = connected(replies=True)
        ref = MessageRef(conn.profile.id, "#test", "bob", "x1", "tea?")
        parts = conn.message_actions.send_reply(ref, "word " * 200)
        self.assertGreater(parts, 1)
        self.assertTrue(all(line.startswith("@+draft/reply=x1 PRIVMSG") for line in conn.sent))

    def test_a_multiline_reply_tags_the_batch(self):
        conn = connected(replies=True, multiline=True)
        conn.caps.enabled.add("draft/multiline")
        conn.caps.offered = {"draft/multiline": "max-bytes=4096,max-lines=24"}
        ref = MessageRef(conn.profile.id, "#test", "bob", "x1", "tea?")
        self.assertEqual(conn.message_actions.send_reply(ref, "one\ntwo"), 1)
        self.assertTrue(conn.sent[0].startswith("@+draft/reply=x1 BATCH +"))

    def test_what_cannot_be_used(self):
        conn = connected()
        actions = conn.message_actions
        self.assertEqual(actions.problem("replies"), "")
        conn.caps.enabled = {"message-tags"}
        self.assertIn("does not let messages be deleted", actions.problem("deleting"))
        conn.caps.enabled = set()
        self.assertIn("does not offer reactions", actions.problem("reactions"))


class ReactionTests(unittest.TestCase):
    def test_sending_a_reaction(self):
        conn = connected(reactions=True)
        ref = MessageRef(conn.profile.id, "#test", "bob", "r1", "news")
        said = conn.message_actions.send_reaction(ref, "👍")
        self.assertEqual(conn.sent, ["@+draft/reply=r1;+draft/react=👍 TAGMSG #test"])
        self.assertEqual(said, "Reacted 👍 to bob's message: news")
        self.assertIn("Say what", conn.message_actions.send_reaction(ref, "  "))

    def test_hearing_a_reaction(self):
        conn = connected(reactions=True)
        conn.message_actions.memory.keep(
            MessageRef(conn.profile.id, "#test", conn.nick, "r1", "news", own=True)
        )
        conn.handle_line("@+draft/react=🎉;+draft/reply=r1 :bob!u@h TAGMSG #test")
        self.assertEqual(conn.frame.last().text, "bob reacted 🎉 to your message: news")
        self.assertTrue(conn.frame.last().speak)

    def test_reactions_off_say_nothing_and_are_not_typing(self):
        conn = connected(hear_typing=True)
        conn.handle_line("@+draft/react=🎉;+draft/reply=r1 :bob!u@h TAGMSG #test")
        self.assertEqual(conn.frame.messages, [])

    def test_typing_still_heard(self):
        conn = connected(hear_typing=True, reactions=True)
        conn.handle_line(f"@+typing=active :bob!u@h TAGMSG {conn.nick}")
        self.assertEqual(conn.frame.last().text, "bob is typing to you.")


class DeletingTests(unittest.TestCase):
    def test_asked_for_only_when_on(self):
        for on, expected in ((False, "CAP REQ :batch"), (True, f"CAP REQ :batch {REDACT_CAP}")):
            conn = make_connection(FakeFrame(redaction=on))
            conn.caps.start()
            conn.handle_line(f":srv CAP * LS :batch {REDACT_CAP}")
            self.assertEqual(conn.sent[-1], expected)

    def test_deleting_yours(self):
        conn = connected(redaction=True)
        ref = MessageRef(conn.profile.id, "#test", conn.nick, "d1", "oops", own=True)
        said = conn.message_actions.delete(ref, "typo")
        self.assertEqual(conn.sent, ["REDACT #test d1 :typo"])
        self.assertEqual(said, "Asked the server to delete your message: oops")
        self.assertIn("Only your own", conn.message_actions.delete(replace(ref, own=False)))

    def test_someone_deletes_theirs(self):
        conn = connected(redaction=True)
        conn.handle_line("@msgid=d2 :bob!u@h PRIVMSG #test :secret")
        conn.handle_line(":bob!u@h REDACT #test d2")
        self.assertEqual(conn.frame.replaced, [(conn.profile.id, "d2", "bob deleted this message.")])
        self.assertEqual(conn.frame.last().text, "bob deleted their message.")

    def test_an_operator_deletes_another(self):
        conn = connected(redaction=True)
        conn.handle_line("@msgid=d3 :carol!u@h PRIVMSG #test :spam")
        conn.handle_line(":bob!u@h REDACT #test d3 :spam")
        self.assertEqual(conn.frame.last().text, "bob deleted carol's message (reason: spam).")

    def test_off_says_nothing(self):
        conn = connected()
        conn.handle_line(":bob!u@h REDACT #test d4")
        self.assertEqual(conn.frame.messages, [])

    def test_could_not_delete(self):
        conn = connected(redaction=True)
        conn.handle_line(":srv FAIL REDACT REDACT_FORBIDDEN #test d1 :You cannot delete that")
        self.assertEqual(conn.frame.last().text, "The message could not be deleted: You cannot delete that")
        conn.handle_line(":srv FAIL CHATHISTORY INVALID_TARGET #x :No")
        self.assertEqual(len(conn.frame.messages), 1, "other FAIL lines are left unsaid, as before")


class KeyTests(unittest.TestCase):
    def test_keys(self):
        for key, command in (
            ("F2", "/reply"),
            ("Shift+F2", "/react"),
            ("Ctrl+Shift+Delete", "/deletemessage"),
        ):
            self.assertIn((key, command, ""), DEFAULT_KEYS)
            self.assertIsNone(refused(key))
        self.assertEqual(parse_key("control shift delete"), "Ctrl+Shift+Delete")

    def test_reactions_are_named_first(self):
        self.assertTrue(all(name.isascii() and not emoji.isascii() for name, emoji in REACTIONS))


class WindowTests(WindowTestCase):
    settings_changes = {"replies": True, "reactions": True, "redaction": True}

    def ready(self):
        conn = self.sign_in()
        conn.caps.enabled = {"message-tags", REDACT_CAP}
        conn.handle_line("@msgid=w1 :bob!u@h PRIVMSG #test :tea anyone?")
        settle()
        conn.sent.clear()
        return conn

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def test_reply_then_type(self):
        conn = self.ready()
        self.enter("/reply")
        self.assertIn("Replying to bob's message: tea anyone?", self.speaker.spoken[-1])
        self.enter("yes please")
        self.assertEqual(conn.sent, ["@+draft/reply=w1 PRIVMSG #test :yes please"])
        self.assertTrue(self.lines()[-1].endswith("You, replying to bob: yes please"))
        self.enter("and cake")
        self.assertEqual(conn.sent[-1], "PRIVMSG #test :and cake", "only the next message replies")

    def test_reply_at_once_and_off(self):
        conn = self.ready()
        self.enter("/reply sure")
        self.assertEqual(conn.sent, ["@+draft/reply=w1 PRIVMSG #test :sure"])
        self.enter("/reply")
        self.enter("/reply off")
        self.enter("plain")
        self.assertEqual(conn.sent[-1], "PRIVMSG #test :plain")

    def test_the_line_you_are_on_in_the_list(self):
        conn = self.ready()
        conn.handle_line("@msgid=w2 :carol!u@h PRIVMSG #test :later one")
        settle()
        index = next(i for i, ref in enumerate(self.frame.line_refs) if ref and ref.msgid == "w1")
        self.frame.messages.SetSelection(index)
        self.frame.message_choice.menu_line = index  # as the message list's menu does
        self.frame.commands.handle("/react 👍")
        self.frame.message_choice.menu_line = None
        self.assertEqual(conn.sent, ["@+draft/reply=w1;+draft/react=👍 TAGMSG #test"])

    def test_react_offers_a_list(self):
        conn = self.ready()
        self.enter("/react")
        self.assertIn("SingleChoiceDialog", self.shown)
        self.assertEqual(conn.sent, [], "cancelling sends nothing")

    def test_delete_asks_first(self):
        conn = self.ready()
        conn.caps.enabled.add("echo-message")
        self.frame.settings = replace(self.frame.settings, echo_messages=True)
        conn.handle_line("@msgid=w3 :Apple!u@h PRIVMSG #test :oops")
        settle()
        self.enter("/deletemessage")
        self.assertIn("MessageBox: Delete message", self.shown)
        self.assertEqual(conn.sent, ["REDACT #test w3"])

    def test_a_deleted_message_is_replaced_in_the_list(self):
        conn = self.ready()
        conn.handle_line(":bob!u@h REDACT #test w1")
        settle()
        self.assertFalse(any("tea anyone?" in line for line in self.lines()))
        self.assertTrue(any(line.endswith("bob deleted this message.") for line in self.lines()))
        self.assertTrue(self.lines()[-1].endswith("bob deleted their message."))

    def test_the_message_lists_menu(self):
        conn = self.ready()
        index = next(i for i, ref in enumerate(self.frame.line_refs) if ref and ref.msgid == "w1")
        self.frame.messages.SetSelection(index)
        labels = []

        def popup(menu):
            labels.extend(item.GetItemLabel() for item in menu.GetMenuItems())
            first = menu.GetMenuItems()[0]
            menu.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, first.GetId()))  # chooses Reply
            return True

        with mock.patch.object(self.frame.messages, "PopupMenu", popup):
            self.frame.message_choice.on_menu(mock.Mock())
        settle()
        self.assertEqual(
            labels,
            [
                "&Reply to this message\tF2",
                "Show the &conversation\tCtrl+F2",
                "Re&act to this message...\tShift+F2",
                "&Delete my message...\tCtrl+Shift+Delete",
                "&Save this message\tCtrl+F11",
            ],
        )
        self.assertIn("Replying to bob's message", self.speaker.spoken[-1])
        self.enter("ok")
        self.assertEqual(conn.sent, ["@+draft/reply=w1 PRIVMSG #test :ok"])

    def test_nothing_to_delete(self):
        self.ready()
        self.enter("/deletemessage")
        self.assertIn("No message of yours", self.speaker.spoken[-1])


class OffTests(WindowTestCase):
    def test_each_says_how_to_switch_it_on(self):
        self.sign_in()
        for command, said in (
            ("/reply", "Replies are off"),
            ("/react", "Reactions are off"),
            ("/deletemessage", "Deleting messages is off"),
        ):
            self.frame.commands.handle(command)
            settle()
            self.assertIn(said, self.speaker.spoken[-1])


# ---- releases 3.8 to 3.11 -------------------------------------------------------------


def with_echo(**settings):
    conn = connected(echo_messages=True, **settings)
    conn.caps.enabled.add("echo-message")
    conn.handle_line(f"@msgid=mine :{conn.nick}!u@h PRIVMSG #test :my news")
    conn.frame.messages.clear()
    return conn


class MentionTests(unittest.TestCase):
    """Release 3.8: replies and reactions to your messages count as mentions."""

    def test_off_at_first(self):
        conn = with_echo()
        conn.handle_line("@msgid=n1;+draft/reply=mine :bob!u@h PRIVMSG #test :nice")
        self.assertFalse(conn.frame.last().mention)
        self.assertFalse(FakeFrame().settings.reply_mentions)

    def test_a_reply_to_you_is_a_mention(self):
        conn = with_echo(reply_mentions=True)
        conn.handle_line("@msgid=n1;+draft/reply=mine :bob!u@h PRIVMSG #test :nice")
        message = conn.frame.last()
        self.assertTrue(message.mention)
        self.assertFalse(message.skippable)

    def test_a_reply_to_someone_else_is_not(self):
        conn = with_echo(reply_mentions=True)
        conn.handle_line("@msgid=c1 :carol!u@h PRIVMSG #test :hi")
        conn.handle_line("@msgid=n2;+draft/reply=c1 :bob!u@h PRIVMSG #test :hey")
        self.assertFalse(conn.frame.last().mention)

    def test_a_reaction_to_you_is_a_mention(self):
        conn = with_echo(reply_mentions=True, reactions=True)
        conn.handle_line("@+draft/react=👍;+draft/reply=mine :bob!u@h TAGMSG #test")
        message = conn.frame.last()
        self.assertEqual(message.text, "bob reacted 👍 to your message: my news")
        self.assertTrue(message.mention and message.chat, "so Control+M lists it")


class SoundTests(unittest.TestCase):
    """Release 3.9: the reply and reaction sounds."""

    def test_the_events(self):
        from simple_irc.settings.sound_choices import EVENT_WORDS, EVENTS, FALLBACK, SPOKEN
        from simple_irc.ui.sounds import SOUND_NOTES

        for event in ("reply", "reaction"):
            self.assertIn(event, EVENTS)
            self.assertEqual(FALLBACK[event], "", "nothing of its own until chosen")
            self.assertIn(event, SPOKEN)
            self.assertIn(event, SOUND_NOTES)
        self.assertEqual(EVENT_WORDS["replies"], "reply")

    def test_a_reply_to_you_asks_for_the_reply_sound_first(self):
        conn = with_echo()
        conn.handle_line("@msgid=s1;+draft/reply=mine :bob!u@h PRIVMSG #test :nice")
        self.assertEqual(conn.frame.last().sound, "reply|message")
        conn.handle_line("@msgid=s2 :bob!u@h PRIVMSG #test :plain")
        self.assertEqual(conn.frame.last().sound, "message")

    def test_a_reaction_to_you_plays_the_reaction_sound(self):
        conn = with_echo(reactions=True)
        conn.handle_line("@+draft/react=👍;+draft/reply=mine :bob!u@h TAGMSG #test")
        self.assertEqual(conn.frame.last().sound, "reaction")
        conn.handle_line("@+draft/react=👍;+draft/reply=other :bob!u@h TAGMSG #test")
        self.assertIsNone(conn.frame.last().sound)


class ThreadTests(unittest.TestCase):
    """Release 3.10: a message and its replies."""

    def test_a_thread_in_order(self):
        memory = MessageMemory()
        refs = [
            MessageRef("s", "#t", "ann", "a", "tea?"),
            MessageRef("s", "#t", "bob", "x", "unrelated"),
            MessageRef("s", "#t", "bob", "b", "yes", reply_to="a"),
            MessageRef("s", "#t", "me", "c", "me too", own=True, reply_to="b"),
            MessageRef("s", "#t", "carol", "d", "no", reply_to="a"),
        ]
        for ref in refs:
            memory.keep(ref)
        self.assertEqual([r.msgid for r in memory.thread(refs[3])], ["a", "b", "c", "d"])
        self.assertEqual([r.msgid for r in memory.thread(refs[1])], ["x"])

    def test_the_lines(self):
        from simple_irc.ui.thread_window import thread_lines

        refs = [
            MessageRef("s", "#t", "ann", "a", "tea?"),
            MessageRef("s", "#t", "bob", "b", "yes", reply_to="a"),
            MessageRef("s", "#t", "me", "c", "me too", own=True, reply_to="a"),
        ]
        self.assertEqual(thread_lines(refs), ["ann: tea?", "bob: yes", "You, replying to ann: me too"])

    def test_replies_remember_what_they_answer(self):
        conn = connected(replies=True)
        conn.handle_line("@msgid=t2;+draft/reply=t1 :bob!u@h PRIVMSG #test :yes")
        self.assertEqual(conn.frame.last().ref.reply_to, "t1")


class TakeBackTests(unittest.TestCase):
    """Release 3.11: taking a reaction back."""

    def test_the_same_reaction_again_takes_it_back(self):
        conn = connected(reactions=True)
        ref = MessageRef(conn.profile.id, "#test", "bob", "r1", "news")
        actions = conn.message_actions
        actions.send_reaction(ref, "👍")
        said = actions.send_reaction(ref, "👍")
        self.assertEqual(conn.sent[-1], "@+draft/reply=r1;+draft/unreact=👍 TAGMSG #test")
        self.assertEqual(said, "Took back 👍 from bob's message: news")
        self.assertFalse(actions.gave(ref, "👍"))
        actions.send_reaction(ref, "👍")
        self.assertTrue(conn.sent[-1].endswith("+draft/react=👍 TAGMSG #test"), "given again")

    def test_unreact_takes_back_the_latest(self):
        conn = connected(reactions=True)
        ref = MessageRef(conn.profile.id, "#test", "bob", "r1", "news")
        actions = conn.message_actions
        self.assertIn("You have not reacted", actions.take_back(ref))
        actions.send_reaction(ref, "👍")
        actions.send_reaction(ref, "🎉")
        self.assertEqual(actions.take_back(ref), "Took back 🎉 from bob's message: news")

    def test_hearing_someone_take_one_back(self):
        conn = with_echo(reactions=True)
        conn.handle_line("@+draft/unreact=👍;+draft/reply=mine :bob!u@h TAGMSG #test")
        self.assertEqual(conn.frame.last().text, "bob took back 👍 from your message: my news")

    def test_your_echoed_reaction_is_remembered(self):
        conn = with_echo(reactions=True)
        conn.handle_line(f"@+draft/react=🎉;+draft/reply=r9 :{conn.nick}!u@h TAGMSG #test")
        ref = MessageRef(conn.profile.id, "#test", "bob", "r9", "x")
        self.assertTrue(conn.message_actions.gave(ref, "🎉"))


class ThreadWindowTests(WindowTestCase):
    settings_changes = {"replies": True, "reactions": True}

    def show_modal(self, dialog):
        from simple_irc.ui.thread_window import ThreadDialog

        if isinstance(dialog, ThreadDialog):
            self.shown.append("ThreadDialog")
            self.thread_lines = [
                dialog.message_list.GetString(i) for i in range(dialog.message_list.GetCount())
            ]
            self.thread_title = dialog.GetTitle()
            dialog.message_list.SetSelection(0)
            press(dialog.reply_button)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_thread_then_reply_from_it(self):
        conn = self.sign_in()
        conn.caps.enabled = {"message-tags"}
        conn.handle_line("@msgid=a :bob!u@h PRIVMSG #test :tea?")
        conn.handle_line("@msgid=b;+draft/reply=a :carol!u@h PRIVMSG #test :yes")
        settle()
        conn.sent.clear()
        self.frame.commands.handle("/thread")
        settle()
        self.assertEqual(self.thread_lines, ["bob: tea?", "carol: yes"])
        self.assertEqual(self.thread_title, "Conversation in #test, 2 messages")
        self.assertIn("Replying to bob's message: tea?", self.speaker.spoken[-1])

    def test_no_replies(self):
        conn = self.sign_in()
        conn.caps.enabled = {"message-tags"}
        conn.handle_line("@msgid=a :bob!u@h PRIVMSG #test :alone")
        settle()
        self.frame.commands.handle("/thread")
        settle()
        self.assertIn("No replies", self.speaker.spoken[-1])
        self.assertNotIn("ThreadDialog", self.shown)

    def test_the_reaction_list_marks_yours(self):
        conn = self.sign_in()
        conn.caps.enabled = {"message-tags"}
        conn.handle_line("@msgid=a :bob!u@h PRIVMSG #test :tea?")
        settle()
        self.frame.commands.handle("/react 👍")
        with mock.patch.object(wx, "SingleChoiceDialog", wraps=wx.SingleChoiceDialog) as made:
            self.frame.commands.handle("/react")  # the list, cancelled
        names = made.call_args.args[3]
        self.assertEqual(names[0], "thumbs up: 👍, yours, choose it to take it back")
        self.assertEqual(names[1], "heart: ❤️")


class SoundWindowTests(WindowTestCase):
    def test_reply_sound_only_once_chosen(self):
        from simple_irc.ui import sounds

        played = []
        self.frame.settings = replace(self.frame.settings, sounds=True)
        self.frame.sound_files = sounds.make_sound_files()  # in the tests' own folder
        with (
            mock.patch.object(sounds, "play_file", side_effect=played.append),
            mock.patch.object(sounds, "at_volume", lambda path, percent: path),
        ):
            self.frame.play_sound("reply|message")
            self.assertTrue(played and played[-1].name.startswith("message"), played)
            self.frame.settings = replace(self.frame.settings, event_sounds=(("reply", "standard"),))
            self.frame.play_sound("reply|message")
            self.assertTrue(played[-1].name.startswith("reply"), played)


if __name__ == "__main__":
    unittest.main()
