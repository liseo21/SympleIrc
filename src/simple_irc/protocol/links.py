"""Finding web addresses in chat text, and deciding which are safe to open."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from simple_irc.protocol.irc_protocol import strip_codes

# Something that starts like a web address, up to the next space or bracket-like quote.
_LINK = re.compile(r"(?i)(?:https?://|www\.)[^\s<>\"\x00-\x1f]+")
_TRAILING = ".,;:!?'\""
_PAIRS = {")": "(", "]": "[", "}": "{"}
MAX_LENGTH = 2000


@dataclass(frozen=True)
class LinkRecord:
    """A link someone posted: the address, who posted it, where and when."""

    url: str
    nick: str  # who posted it, or "the topic"
    where: str  # the channel, or "private message"
    server: str  # the server's name, such as Libera
    time: str  # when, as hours and minutes, such as 13:59


def _trim(url: str) -> str:
    """Take off punctuation that belongs to the sentence, not the address.
    A closing bracket is kept only if there is an opening one inside the address,
    so a link in (brackets) is trimmed but an address ending in (word) is not."""
    while url:
        last = url[-1]
        if last in _TRAILING or (last in _PAIRS and url.count(last) > url.count(_PAIRS[last])):
            url = url[:-1]
        else:
            break
    return url


def find_links(text: str) -> list[str]:
    """Return the web addresses in a piece of text, in order, without repeats.
    An address starting www. gets https:// put in front of it."""
    found: list[str] = []
    for match in _LINK.finditer(strip_codes(text)):
        url = _trim(match.group(0))
        if url.lower().startswith("www."):
            host = url.split("/", 1)[0]
            if host.count(".") < 2 or len(host) < 7:  # needs something like www.a.com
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


def domain_of(url: str) -> str:
    """The site an address belongs to, for saying aloud: example.com."""
    try:
        return urlsplit(url).hostname or url
    except ValueError:
        return url


def short_links(text: str) -> str:
    """text with each web address said as just its site: "see link to example.com"
    rather than the whole address, letter by letter (version 44, for speech only).
    A site whose name uses lookalike letters is said in plain letters, with a warning."""

    def shorten(match: re.Match[str]) -> str:
        whole = match.group(0)
        url = _trim(whole)
        found = find_links(url)
        if not found:
            return whole
        plain = lookalike(found[0])
        if plain:
            return f"link to {plain}, a site name in unusual letters{whole[len(url) :]}"
        site = domain_of(found[0])
        site = site[4:] if site.startswith("www.") else site
        return f"link to {site}{whole[len(url) :]}"

    return _LINK.sub(shorten, text)


def lookalike(url: str) -> str | None:
    """If the site's name uses letters from outside the plain a to z, which can
    look just like ordinary letters (a Cyrillic a in a fake paypal.com), return
    its real address in plain letters, the xn-- form. Otherwise None."""
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return None
    if host.isascii() and not any(label.startswith("xn--") for label in host.split(".")):
        return None
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host.encode("ascii", "backslashreplace").decode("ascii")


def is_openable(url: str) -> bool:
    """Only ordinary web pages are ever opened, never files or programs."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)
