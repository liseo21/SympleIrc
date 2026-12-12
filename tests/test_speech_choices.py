"""Version 31: your own mention words, choosing what is spoken in each channel
or conversation (/speak), and Control+J reading the messages you missed."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from support import FakeFrame, make_connection, registered

from simple_irc.settings.settings_store import (
    MAX_MENTION_WORDS,
    MAX_PLACE_SPEECH,
    clean_mention_words,
    clean_place_speech,
    settings_from_data,
    with_place_speech,
)
from simple_irc.ui.places_support import Places
from simple_irc.ui.typed_commands import HELP, TypedCommands


class SpeechFrame(FakeFrame):
    """A window with a server list and a /speak that saves, as in the real one."""

    def __init__(self, **settings):
        self.servers = SimpleNamespace(active=None)
        super().__init__(**settings)
        self.saves = 0

    @property
    def active(self):  # pyright: ignore[reportIncompatibleVariableOverride]
        return self.servers.active

    @active.setter
    def active(self, value):
        self.servers.active = value

    def set_place_speech(self, server, place, mode):
        self.settings = replace(
            self.settings, place_speech=with_place_speech(self.settings.place_speech, server, place, mode)
        )
        self.saves += 1
        return True


def connected(channels=("#a", "#b"), **settings):
    frame = SpeechFrame(**settings)
    conn = registered(make_connection(frame), channels)
    frame.active = conn
    return frame, conn


class SettingsTests(unittest.TestCase):
    def test_cleaning_mention_words(self):
        self.assertEqual(clean_mention_words(" Lisa ,  lisa,, apple  pie ,LISA"), ("Lisa", "apple pie"))
        self.assertEqual(clean_mention_words(["a", "", "b", 5]), ("a", "b"))
        self.assertEqual(clean_mention_words(None), ())
        self.assertEqual(clean_mention_words(42), ())
        self.assertEqual(len(clean_mention_words([str(n) for n in range(80)])), MAX_MENTION_WORDS)
        self.assertEqual(clean_mention_words(["x" * 300]), ("x" * 100,))

    def test_cleaning_place_speech(self):
        raw = [
            ["s1", "#Chan", "off"],
            ["s1", "#x", "loud"],  # not a choice
            ["s1", "#y"],  # too short
            "nonsense",
            ["s2", "Bob", "mentions"],
        ]
        self.assertEqual(clean_place_speech(raw), (("s1", "#chan", "off"), ("s2", "bob", "mentions")))
        self.assertEqual(clean_place_speech("nonsense"), ())

    def test_changing_one_place(self):
        speech = with_place_speech((), "s1", "#Chan", "off")
        self.assertEqual(speech, (("s1", "#chan", "off"),))
        speech = with_place_speech(speech, "s1", "#CHAN", "mentions")
        self.assertEqual(speech, (("s1", "#chan", "mentions"),))
        self.assertEqual(with_place_speech(speech, "s1", "#chan", "all"), ())
        many: tuple[tuple[str, str, str], ...] = ()
        for n in range(MAX_PLACE_SPEECH + 10):
            many = with_place_speech(many, "s1", f"#c{n}", "off")
        self.assertEqual(len(many), MAX_PLACE_SPEECH)
        self.assertEqual(list(many)[-1], ("s1", f"#c{MAX_PLACE_SPEECH + 9}", "off"))  # the newest kept

    def test_read_from_the_settings_file(self):
        settings = settings_from_data(
            {"mention_words": ["Lisa", "lisa"], "place_speech": [["s1", "#A", "off"], ["bad"]]}
        )
        self.assertEqual(settings.mention_words, ("Lisa",))
        self.assertEqual(settings.place_speech, (("s1", "#a", "off"),))
        old = settings_from_data({})  # a settings file from before version 31
        self.assertEqual((old.mention_words, old.place_speech), ((), ()))


class MentionWordTests(unittest.TestCase):
    def test_your_words_count_as_mentions(self):
        frame, conn = connected(mention_words=("Lisa", "apple pie"))
        conn.handle_line(":bob!b@h PRIVMSG #a :ask lisa about it")
        self.assertTrue(frame.last().mention)
        self.assertEqual(frame.last().sound, "mention")
        conn.handle_line(":bob!b@h PRIVMSG #a :I like Apple Pie.")
        self.assertTrue(frame.last().mention)
        conn.handle_line(":bob!b@h PRIVMSG #a :Lisanne is here")  # a whole word only
        self.assertFalse(frame.last().mention)
        conn.handle_line(":bob!b@h PRIVMSG #a :Apple, hi")  # your nickname still counts
        self.assertTrue(frame.last().mention)

    def test_no_words_means_nickname_only(self):
        frame, conn = connected()
        conn.handle_line(":bob!b@h PRIVMSG #a :ask lisa about it")
        self.assertFalse(frame.last().mention)


class PlaceSpeechTests(unittest.TestCase):
    def test_off_keeps_a_channel_silent(self):
        frame, conn = connected(place_speech=(("test0001", "#a", "off"),))
        conn.handle_line(":bob!b@h PRIVMSG #a :Apple, hello")
        message = frame.last()
        self.assertEqual(message.text, "a, bob: Apple, hello")  # still shown
        self.assertFalse(message.speak)
        self.assertIsNone(message.sound)
        conn.handle_line(":bob!b@h PRIVMSG #b :hello")  # other channels are not affected
        self.assertTrue(frame.last().speak)
        self.assertEqual(frame.last().sound, "message")

    def test_mentions_only(self):
        frame, conn = connected(place_speech=(("test0001", "#a", "mentions"),))
        conn.handle_line(":bob!b@h PRIVMSG #a :hello")
        self.assertFalse(frame.last().speak)
        self.assertIsNone(frame.last().sound)
        conn.handle_line(":bob!b@h PRIVMSG #A :Apple, hello")
        self.assertTrue(frame.last().speak)
        self.assertEqual(frame.last().sound, "mention")
        for line in (
            ":eve!e@h JOIN #a",
            ":eve!e@h PART #a",
            ":bob!b@h MODE #a +v eve",
            ":bob!b@h TOPIC #a :new topic",
            ":bob!b@h KICK #a eve :bye",
            ":bob!b@h NOTICE #a :a channel notice",
        ):
            conn.handle_line(line)
            self.assertFalse(frame.last().speak, line)

    def test_a_private_conversation(self):
        frame, conn = connected(place_speech=(("test0001", "bob", "off"),))
        conn.handle_line(":Bob!b@h PRIVMSG Apple :psst")
        self.assertFalse(frame.last().speak)
        conn.handle_line(":eve!e@h PRIVMSG Apple :psst")
        self.assertTrue(frame.last().speak)

    def test_only_on_its_own_server(self):
        frame, conn = connected(place_speech=(("another1", "#a", "off"),))
        conn.handle_line(":bob!b@h PRIVMSG #a :hello")
        self.assertTrue(frame.last().speak)

    def test_your_own_events_are_still_spoken(self):
        frame, conn = connected(place_speech=(("test0001", "#a", "off"),))
        conn.handle_line(":Apple!u@h PART #a")
        self.assertEqual(frame.messages[0].text, "You left #a.")
        self.assertTrue(frame.messages[0].speak)


class SpeakCommandTests(unittest.TestCase):
    def typed(self, frame, text):
        TypedCommands(frame).handle(text)  # pyright: ignore[reportArgumentType]
        return frame.last().text

    def test_choosing_and_asking(self):
        frame, conn = connected()
        conn.switch_to("#a")
        self.assertEqual(
            self.typed(frame, "/speak"),
            "Everything in #a is spoken. Change it with /speak all, mentions, friends or off.",
        )
        self.assertEqual(
            self.typed(frame, "/speak MENTIONS"), "In #a, only messages that mention you are spoken."
        )
        self.assertEqual(frame.settings.place_speech, (("test0001", "#a", "mentions"),))
        self.assertEqual(self.typed(frame, "/speak off"), "Nothing in #a is spoken.")
        self.assertEqual(conn.speech_mode("#A"), "off")
        self.assertEqual(self.typed(frame, "/speak all"), "Everything in #a is spoken.")
        self.assertEqual(frame.settings.place_speech, ())
        self.assertEqual(frame.saves, 3)

    def test_mistakes(self):
        frame, conn = connected()
        conn.switch_to("#a")
        self.assertEqual(
            self.typed(frame, "/speak loud"),
            "Usage: /speak all, /speak mentions, /speak friends, /speak off, /speak next, or /speak toggle",
        )
        conn.channel = None
        self.assertEqual(
            self.typed(frame, "/speak off"), "You are not in a channel or conversation. Join one first."
        )
        frame.active = None
        self.assertEqual(
            self.typed(frame, "/speak off"), "No server is set up. Press Control+comma to add one."
        )
        self.assertEqual(frame.saves, 0)

    def test_in_the_help(self):
        self.assertIn("slash speak mentions", HELP.lower())


class MissedLinesTests(unittest.TestCase):
    def test_jump_reads_what_you_missed(self):
        frame, conn = connected()
        conn.switch_to("#a")
        conn.handle_line(":bob!b@h PRIVMSG #b :hello")
        conn.handle_line(":eve!e@h PRIVMSG #b :\x02anyone\x02 here?")
        Places(frame).jump()  # pyright: ignore[reportArgumentType]
        self.assertEqual(frame.last().text, "Now talking in #b. It had 2 new: bob: hello. eve: anyone here?")
        self.assertEqual(conn.unread_lines, {})

    def test_only_the_latest_five(self):
        frame, conn = connected()
        conn.switch_to("#a")
        for n in range(1, 8):
            conn.handle_line(f":bob!b@h PRIVMSG #b :line {n}")
        self.assertEqual(len(conn.unread_lines["#b"]), 5)
        Places(frame).jump()  # pyright: ignore[reportArgumentType]
        text = frame.last().text
        self.assertTrue(text.startswith("Now talking in #b. It had 7 new. The latest 5: bob: line 3."), text)
        self.assertTrue(text.endswith(" bob: line 7."), text)

    def test_kept_through_a_new_nickname_and_dropped_on_close(self):
        frame, conn = connected()
        conn.switch_to("#a")
        conn.handle_line(":bob!b@h PRIVMSG Apple :psst")
        conn.handle_line(":bob!b@h NICK robert")
        self.assertIn("robert", conn.unread_lines)
        self.assertNotIn("bob", conn.unread_lines)
        conn.close_query("robert")
        self.assertEqual(conn.unread_lines, {})

    def test_nothing_kept_where_you_are_typing(self):
        frame, conn = connected()
        conn.switch_to("#b")
        conn.handle_line(":bob!b@h PRIVMSG #b :hello")
        self.assertEqual(conn.unread_lines, {})


if __name__ == "__main__":
    unittest.main()
