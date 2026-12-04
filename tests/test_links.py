"""Finding links in chat text, and deciding which may be opened (links.py)."""

import unittest
from unittest import mock

import support  # noqa: F401

from simple_irc.protocol.links import LinkRecord, domain_of, find_links, is_openable, lookalike


class FindLinksTests(unittest.TestCase):
    def check(self, text, expected):
        self.assertEqual(find_links(text), expected, text)

    def test_plain_link(self):
        self.check("see https://example.com/page", ["https://example.com/page"])

    def test_http(self):
        self.check("http://example.com", ["http://example.com"])

    def test_sentence_punctuation_is_trimmed(self):
        for end in ".,;:!?'\"":
            self.check("look at https://example.com/a" + end, ["https://example.com/a"])

    def test_several_trailing_marks(self):
        self.check("wow https://example.com/a!!!", ["https://example.com/a"])

    def test_link_in_brackets(self):
        self.check("(see https://example.com/a)", ["https://example.com/a"])

    def test_brackets_that_belong_to_the_address(self):
        url = "https://en.wikipedia.org/wiki/Python_(programming_language)"
        self.check("read " + url, [url])
        self.check("(read " + url + ")", [url])

    def test_formatting_codes_are_ignored(self):
        self.check("\x02https://example.com\x02", ["https://example.com"])
        self.check("\x0304,01https://example.com\x0f", ["https://example.com"])

    def test_www_gets_https(self):
        self.check("go to www.example.com/x", ["https://www.example.com/x"])

    def test_too_short_www_is_ignored(self):
        self.check("www.com", [])
        self.check("www.a", [])

    def test_bare_domain_is_not_a_link(self):
        self.check("example.com", [])

    def test_not_links(self):
        self.check("mail me at bob@example.com", [])
        self.check("open notes.txt", [])
        self.check("ftp://example.com/file", [])
        self.check("file:///C:/Windows", [])
        self.check("javascript:alert(1)", [])

    def test_repeats_kept_once_in_order(self):
        self.check(
            "https://b.example https://a.example https://b.example",
            ["https://b.example", "https://a.example"],
        )

    def test_case_insensitive_scheme(self):
        self.check("HTTPS://Example.com", ["HTTPS://Example.com"])

    def test_broken_ipv6_address_is_skipped(self):
        self.check("http://[::1", [])

    def test_very_long_address_is_skipped(self):
        self.check("https://example.com/" + "a" * 3000, [])


class OpenableTests(unittest.TestCase):
    def test_web_pages(self):
        self.assertTrue(is_openable("https://example.com"))
        self.assertTrue(is_openable("http://example.com/x?y=1"))

    def test_other_schemes(self):
        for url in ("ftp://example.com", "file:///C:/x", "javascript:alert(1)", "https://"):
            self.assertFalse(is_openable(url), url)

    def test_lookalike(self):
        # A Cyrillic a, which looks the same as an ordinary one.
        self.assertEqual(lookalike("https://p\u0430ypal.com/login"), "xn--pypal-4ve.com")
        self.assertEqual(lookalike("https://xn--pypal-4ve.com/"), "xn--pypal-4ve.com")
        self.assertEqual(lookalike("https://m\u00fcnchen.de"), "xn--mnchen-3ya.de")
        for url in ("https://paypal.com", "http://Example.COM/x", "not a url", "https://[::1]/"):
            self.assertIsNone(lookalike(url), url)

    def test_domain_of(self):
        self.assertEqual(domain_of("https://Example.COM/page"), "example.com")
        self.assertEqual(domain_of("not a url"), "not a url")


class LinkWindowTests(unittest.TestCase):
    def test_how_a_link_reads(self):
        from simple_irc.ui.links_dialog import describe

        record = LinkRecord("https://example.com", "bob", "#python", "Libera", "13:59")
        self.assertEqual(describe(record, False), "bob in #python, 13:59: https://example.com")
        self.assertEqual(describe(record, True), "Libera, bob in #python, 13:59: https://example.com")


class OpeningLookalikeTests(unittest.TestCase):
    """A link with lookalike letters is only opened after a warning, and you choose."""

    def setUp(self):
        from simple_irc.ui.links_support import LinkList

        self.frame = mock.Mock()
        self.links = LinkList(self.frame)
        browser = mock.patch("simple_irc.ui.links_support.webbrowser.open")
        self.browser = browser.start()
        self.addCleanup(browser.stop)

    def said(self):
        return [c.args[0] for c in self.frame.add_message.call_args_list]

    def open(self, url, answer):
        with mock.patch.object(self.links, "open_lookalike_anyway", return_value=answer) as asked:
            self.links.open_record(LinkRecord(url, "bob", "#test", "Libera", "12:00"))
        return asked

    def test_ordinary_link_opens_without_asking(self):
        asked = self.open("https://paypal.com", answer=False)
        asked.assert_not_called()
        self.browser.assert_called_once_with("https://paypal.com")

    def test_lookalike_link_asks_and_no_means_not_opened(self):
        asked = self.open("https://p\u0430ypal.com", answer=False)
        asked.assert_called_once_with("https://p\u0430ypal.com", "xn--pypal-4ve.com")
        self.browser.assert_not_called()
        self.assertEqual(self.said(), ["The link was not opened."])

    def test_lookalike_link_opens_if_you_say_yes(self):
        self.open("https://p\u0430ypal.com", answer=True)
        self.browser.assert_called_once_with("https://p\u0430ypal.com")

    def test_copying_a_lookalike_link_warns(self):
        from simple_irc.ui import links_support

        with mock.patch.object(links_support, "copy_to_clipboard", return_value=True):
            self.links.copy_record(LinkRecord("https://p\u0430ypal.com", "bob", "#test", "Libera", "12:00"))
        self.assertEqual(
            self.said(),
            [
                "Copied the link to p\u0430ypal.com. Careful: it uses lookalike letters. "
                "Its real address is xn--pypal-4ve.com."
            ],
        )


if __name__ == "__main__":
    unittest.main()
