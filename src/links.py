"""Finding web addresses in chat text, and deciding which are safe to open."""

import re
from urllib.parse import urlsplit

# Bold, colour and other formatting codes that chat programs put inside text.
_CODES = re.compile(r"\x03\d{1,2}(?:,\d{1,2})?|[\x02\x0f\x16\x1d\x1f\x03]")
# Something that starts like a web address, up to the next space or bracket-like quote.
_LINK = re.compile(r"(?i)(?:https?://|www\.)[^\s<>\"\x00-\x1f]+")
_TRAILING = ".,;:!?'\""
_PAIRS = {")": "(", "]": "[", "}": "{"}
MAX_LENGTH = 2000


def _trim(url):
    """Take off punctuation that belongs to the sentence, not the address.
    A closing bracket is kept only if there is an opening one inside the address,
    so a link in (brackets) is trimmed but an address ending in (word) is not."""
    while url:
        last = url[-1]
        if last in _TRAILING:
            url = url[:-1]
        elif last in _PAIRS and url.count(last) > url.count(_PAIRS[last]):
            url = url[:-1]
        else:
            break
    return url


def find_links(text):
    """Return the web addresses in a piece of text, in order, without repeats.
    An address starting www. gets https:// put in front of it."""
    found = []
    for match in _LINK.finditer(_CODES.sub("", text)):
        url = _trim(match.group(0))
        if url.lower().startswith("www."):
            host = url.split("/", 1)[0]
            if host.count(".") < 2 or len(host) < 7:   # needs something like www.a.com
                continue
            url = "https://" + url
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if not parts.hostname or len(url) > MAX_LENGTH:
            continue
        if url not in found:
            found.append(url)
    return found


def domain_of(url):
    """The site an address belongs to, for saying aloud: example.com."""
    try:
        return urlsplit(url).hostname or url
    except ValueError:
        return url


def is_openable(url):
    """Only ordinary web pages are ever opened, never files or programs."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)
