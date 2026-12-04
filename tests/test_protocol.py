"""Reading IRC lines, channel names and text decoding (message.py, irc_protocol.py)."""

import unittest

import support  # noqa: F401  (sets up the path and a safe APPDATA)

from simple_irc.protocol.irc_protocol import (
    decode_line,
    is_ctcp_request,
    mentions,
    parse_channels,
    split_text,
    strip_codes,
)
from simple_irc.protocol.message import Message


def parse_line(line):
    """The parts of a line that most code uses: (nick, command, params)."""
    message = Message.parse(line)
    return message.nick, message.command, list(message.params)


class ParseLineTests(unittest.TestCase):
    def test_full_line_with_prefix_and_trailing(self):
        self.assertEqual(
            parse_line(":bob!user@host PRIVMSG #chan :hello there"),
            ("bob", "PRIVMSG", ["#chan", "hello there"]),
        )

    def test_no_prefix(self):
        self.assertEqual(parse_line("PING :irc.example.net"), ("", "PING", ["irc.example.net"]))

    def test_command_is_upper_cased(self):
        self.assertEqual(parse_line("ping :x")[1], "PING")

    def test_server_prefix_keeps_whole_name(self):
        self.assertEqual(parse_line(":irc.example.net 001 Apple :Welcome")[0], "irc.example.net")

    def test_numeric_with_middle_params(self):
        self.assertEqual(
            parse_line(":srv 332 Apple #chan :the topic"),
            ("srv", "332", ["Apple", "#chan", "the topic"]),
        )

    def test_trailing_may_be_empty(self):
        self.assertEqual(parse_line(":a!b@c PRIVMSG #x :")[2], ["#x", ""])

    def test_trailing_keeps_colons_and_spaces(self):
        self.assertEqual(parse_line(":a PRIVMSG #x :a :b  c")[2], ["#x", "a :b  c"])

    def test_no_trailing(self):
        self.assertEqual(parse_line(":a!b@c JOIN #chan"), ("a", "JOIN", ["#chan"]))

    def test_empty_and_prefix_only_lines(self):
        self.assertEqual(parse_line(""), ("", "", []))
        self.assertEqual(parse_line(":onlyprefix"), ("", "", []))

    def test_message_tags_are_set_aside(self):
        # Version 19 read the tag block as the command. Now tags are kept apart.
        self.assertEqual(
            parse_line("@time=2026-01-01T00:00:00Z :a!b@c PRIVMSG #x :hi"),
            ("a", "PRIVMSG", ["#x", "hi"]),
        )


class MessageTests(unittest.TestCase):
    def test_parts(self):
        message = Message.parse(":bob!user@host PRIVMSG #chan :hello there")
        self.assertEqual(message.prefix, "bob!user@host")
        self.assertEqual(message.nick, "bob")
        self.assertEqual(message.command, "PRIVMSG")
        self.assertEqual(message.params, ("#chan", "hello there"))

    def test_param_past_the_end_is_blank(self):
        message = Message.parse("PING")
        self.assertEqual(message.param(0), "")

    def test_tags(self):
        message = Message.parse(r"@time=2026-01-01T00:00:00Z;msgid=a\sb\:c\\d;bot :a PRIVMSG #x :hi")
        self.assertEqual(message.tags, {"time": "2026-01-01T00:00:00Z", "msgid": "a b;c\\d", "bot": ""})
        self.assertEqual(message.command, "PRIVMSG")

    def test_tags_without_prefix(self):
        message = Message.parse("@a=1 PING :x")
        self.assertEqual((message.command, message.params), ("PING", ("x",)))

    def test_error_replies(self):
        self.assertTrue(Message.parse(":srv 401 Apple bob :No such nick").is_error_reply)
        self.assertTrue(Message.parse(":srv 502 Apple :no").is_error_reply)
        self.assertFalse(Message.parse(":srv 332 Apple #x :topic").is_error_reply)
        self.assertFalse(Message.parse(":a PRIVMSG #x :hi").is_error_reply)


class ParseChannelsTests(unittest.TestCase):
    def test_adds_hash_and_splits_on_commas_and_spaces(self):
        self.assertEqual(parse_channels("linux, python  ##test"), ["#linux", "#python", "##test"])

    def test_keeps_ampersand_channels(self):
        self.assertEqual(parse_channels("&local"), ["&local"])

    def test_drops_repeats_ignoring_case(self):
        self.assertEqual(parse_channels("#A, #a, a"), ["#A"])

    def test_empty(self):
        self.assertEqual(parse_channels(""), [])
        self.assertEqual(parse_channels(" , ,"), [])


class DecodeLineTests(unittest.TestCase):
    def test_utf8(self):
        self.assertEqual(decode_line("café 👍".encode()), "café 👍")

    def test_windows_text_falls_back(self):
        self.assertEqual(decode_line("café".encode("cp1252")), "café")

    def test_undecodable_bytes_do_not_raise(self):
        self.assertIsInstance(decode_line(b"\x81\x8d\x8f"), str)


class CtcpTests(unittest.TestCase):
    def test_request(self):
        self.assertTrue(is_ctcp_request("\x01VERSION\x01"))

    def test_action_is_not_a_request(self):
        self.assertFalse(is_ctcp_request("\x01ACTION waves\x01"))

    def test_plain_text(self):
        self.assertFalse(is_ctcp_request("hello"))


if __name__ == "__main__":
    unittest.main()


class TextTests(unittest.TestCase):
    def test_short_text_is_one_piece(self):
        self.assertEqual(split_text("hello", 100), ["hello"])
        self.assertEqual(split_text("", 100), [""])

    def test_split_at_spaces(self):
        self.assertEqual(split_text("aaaa bbbb cccc", 9), ["aaaa bbbb", "cccc"])

    def test_one_long_word_is_cut(self):
        self.assertEqual(split_text("abcdefghij", 4), ["abcd", "efgh", "ij"])

    def test_never_cut_inside_a_character(self):
        text = "\u00e9" * 10  # two bytes each
        pieces = split_text(text, 5)
        self.assertEqual("".join(pieces), text)
        self.assertTrue(all(len(p.encode()) <= 5 for p in pieces))

    def test_strip_codes(self):
        self.assertEqual(
            strip_codes("\x0304,12red\x03 \x02b\x0f \x04ff0000hex\x04 \x1estrike"), "red b hex strike"
        )
        self.assertEqual(strip_codes("10\x03 = 10"), "10 = 10")

    def test_hidden_characters_are_taken_out(self):
        # Right-to-left marks that would show "gnp.exe" as "exe.png", and so on.
        self.assertEqual(strip_codes("photo\u202egnp.exe"), "photognp.exe")
        self.assertEqual(strip_codes("\u2066evil\u2069 \u200fname\u200e"), "evil name")
        # Zero-width characters inside a word, so it can be found and read.
        self.assertEqual(
            strip_codes("pay\u200bpal ad\u200dmin no\u2060w so\u00adft \ufeffhi"), "paypal admin now soft hi"
        )
        # Invisible tag characters, and control characters such as the bell.
        self.assertEqual(strip_codes("hi\U000e0041\U000e0042 there\x07\x00\x7f"), "hi there")
        # A line separator does not start a new line inside a message.
        self.assertEqual(strip_codes("one\u2028two\u2029three"), "one two three")

    def test_ordinary_text_is_left_alone(self):
        for text in (
            "caf\u00e9 na\u00efve",
            "\u05e9\u05dc\u05d5\u05dd",
            "a\tb",
            "\U0001f44d\ufe0f",
            "\u65e5\u672c",
        ):
            self.assertEqual(strip_codes(text), text)

    def test_hidden_characters_do_not_dodge_a_mention(self):
        self.assertTrue(mentions("Apple", "hi Ap\u200bple"))

    def test_mentions(self):
        self.assertTrue(mentions("Apple", "hi apple"))
        self.assertTrue(mentions("[Apple]", "hi [apple]!"))
        self.assertFalse(mentions("Apple", "pineapple"))
        self.assertFalse(mentions("Apple", "apples"))
        self.assertFalse(mentions("", "anything"))
