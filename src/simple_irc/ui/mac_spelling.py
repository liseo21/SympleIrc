"""Adapt the macOS spell checker to Python string offsets."""

from simple_irc.ui.windows_spelling import Misspelt


class MacSpelling:
    problem = ""

    def __init__(self) -> None:
        try:
            from AppKit import NSSpellChecker

            self.checker = NSSpellChecker.sharedSpellChecker()
        except Exception as error:
            self.checker = None
            self.problem = str(error)

    @property
    def ready(self) -> bool:
        return self.checker is not None

    def check(self, text: str) -> list[Misspelt]:
        if self.checker is None:
            return []
        utf16 = text.encode("utf-16-le")
        offset = 0
        found = []
        while offset < len(utf16) // 2:
            span = self.checker.checkSpellingOfString_startingAt_(text, offset)
            if span.length == 0:
                break
            start = len(utf16[: span.location * 2].decode("utf-16-le"))
            offset = span.location + span.length
            length = len(utf16[span.location * 2 : offset * 2].decode("utf-16-le"))
            found.append(Misspelt(start, length))
        return found

    def suggest(self, word: str) -> list[str]:
        return list(self.checker.guessesForWord_(word) or ()) if self.checker is not None else []
