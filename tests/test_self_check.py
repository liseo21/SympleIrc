# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""--check's look at the speech library, with a pretend library: a computer with nothing to
speak with passes on Windows, and a library that is missing or incomplete does not."""

import contextlib
import io
import sys
import types
import unittest
from unittest import mock

import support  # noqa: F401 (finds the program)

from simple_irc import __main__ as start
from simple_irc.ui import speech


class SpeechLoadsTests(unittest.TestCase):
    def loads(self, platform, known=None):
        """What speech_loads() says when no speaker was found. known: the names the library knows,
        or None if it does not load at all."""

        class Context:
            def id_of(self, name):
                return (known or {})[name]

        library = None if known is None else types.SimpleNamespace(Context=Context)
        said = io.StringIO()
        with (
            mock.patch.object(speech, "initialise"),
            mock.patch.object(speech, "PRISM_CONTEXT", None),
            mock.patch.object(speech, "SPEAK_ERROR", "no speaker"),
            mock.patch.object(start.sys, "platform", platform),
            mock.patch.dict(sys.modules, {"prism": library}),
            contextlib.redirect_stderr(said),
        ):
            return start.speech_loads(), said.getvalue()

    def test_windows_with_nothing_to_speak_with_passes_and_says_so(self):
        known = {name: 1 for _key, _label, name in speech.WINDOWS_CHOICES if name}
        passed, said = self.loads("win32", known)
        self.assertTrue(passed)
        self.assertIn("nothing here to speak with: no speaker", said)

    def test_a_library_that_does_not_know_nvda_fails(self):
        known = {name: 1 for _key, _label, name in speech.WINDOWS_CHOICES if name and name != "NVDA"}
        passed, said = self.loads("win32", known)
        self.assertFalse(passed)
        self.assertIn("NVDA", said)

    def test_a_missing_library_fails(self):
        self.assertFalse(self.loads("win32")[0])

    def test_linux_still_needs_something_to_speak_with(self):
        self.assertFalse(self.loads("linux", {"Orca": 1})[0])


if __name__ == "__main__":
    unittest.main()
