"""A team's agent's text made speakable (D-150), by rules only, as it streams: what their model
writes for a screen, said as speech. Nothing is added to their words but the marks speech needs,
and no model reads it; agent/team_speech.py runs it after `DotRuns` (agent/plain_speech.py) and
before the clause splitter, and takes the clauses' marks out with `spoken`.

- **Markdown marks out.** Bold and italic marks (`*`, and `_` at a word's edges: "snake_case"
  keeps its own), inline code marks and a code fence's line ("```python"); at a line's start, a
  heading's `#`s, a list's bullet (`-`, `*`, `+`, `•`), a numbered list's marker ("1.", "2)") and a
  quote's `>`; a horizontal rule ("---").
- **Tables.** A row's bars between its cells become commas, its outer bars go, and a separator
  row ("|---|:---:|") goes whole.
- **Links.** A markdown link (`[text](url)`, an image's `![text](url)` too) becomes its text, and
  a bare URL ("https://...", "www....", "<https://...>") is said as its site (D-156): its host,
  lowercased, without the scheme, "www.", a user, a port, a path or a query, a mark after it
  kept ("More at https://help.example.com." says "More at help.example.com."); lowercase keeps
  the clause splitter from cutting inside it. A URL with no host is dropped.
- **Characters.** The bidi marks (LRM, RLM, ALM, the embeddings, overrides and isolates) go
  before any other rule (D-156); curly quotes become straight ones; an en dash, a figure dash
  and a minus sign become "-", and an em dash a comma (a pause in speech); the ellipsis
  character becomes "..."; a no-break, narrow or other fixed-width space a space; emoji go.
- **Lines.** A line that said something and ends with no clause's mark ends with a full stop, so a
  list's items, a heading and a table's rows are each said as a clause, never run together.
- **`<br>`.** "<br>", "<br/>" and "<br />", in any case, as a model writes a line break in a
  table's cell, are a line break, there and in any text; any other "<", or tag, is text.

**As it streams** (`feed`, `close`): nothing waits for a line or the answer to end. A piece is
given on up to its last space: only a word not yet ended is held, which the clause splitter
would hold anyway, a link from its "[" until its ")" (at most `MAX_LINK` characters, past
which its "[" is plain text), and a "<" that may open a `<br>` ("<", "<b", "<br", "<br ",
"<br/") until the next piece tells it, or as it is at the end. A table's bar is given once a
word follows it on its line.
"""

from __future__ import annotations

import re
from typing import Final

from t2_agentic_voice.domain.text.clauses import CLOSERS

# The longest a link is held, from its "[", waiting for its ")": past it, the "[" is plain text.
MAX_LINK: Final = 300
# The characters made plain (the module's docstring): the bidi marks (LEFT-TO-RIGHT MARK,
# RIGHT-TO-LEFT MARK, ARABIC LETTER MARK, the embeddings, PDF and overrides U+202A to U+202E,
# and the isolates U+2066 to U+2069), taken out; LEFT and RIGHT SINGLE QUOTATION MARK,
# SINGLE LOW-9 and SINGLE HIGH-REVERSED-9 QUOTATION MARK; their double ones; EN DASH, FIGURE
# DASH, MINUS SIGN; EM DASH and HORIZONTAL BAR; HORIZONTAL ELLIPSIS; NO-BREAK SPACE, NARROW
# NO-BREAK SPACE, EN SPACE to HAIR SPACE (but ZERO WIDTH SPACE, which `spoken` takes out); and
# the markdown mark `*`, which no word keeps (a code mark goes from each word, once a fence's line
# was told by its own).
_PLAIN: Final = str.maketrans(
    {
        **dict.fromkeys("\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"),
        **dict.fromkeys("\u2018\u2019\u201a\u201b", "'"),
        **dict.fromkeys("\u201c\u201d\u201e\u201f", '"'),
        **dict.fromkeys("\u2013\u2012\u2212", "-"),
        **dict.fromkeys("\u2014\u2015", " , "),
        "\u2026": "...",
        **dict.fromkeys("\u00a0\u202f\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a", " "),
        "*": None,
    }
)
# Emoji: the pictographs, symbols and flags (U+1F000 to U+1FAFF), the miscellaneous symbols and
# dingbats (U+2600 to U+27BF), the technical ones the emoji take (U+2300 to U+23FF), the stars and
# arrows of U+2B00 to U+2BFF, and what joins or styles them: VARIATION SELECTOR-16, ZERO WIDTH
# JOINER, COMBINING ENCLOSING KEYCAP and the tag characters.
_EMOJI: Final = re.compile(
    "[\U0001f000-\U0001faff\u2600-\u27bf\u2300-\u23ff"
    "\u2b00-\u2bff\ufe0f\u200d\u20e3\U000e0020-\U000e007f]"
)
# A link, whole (an image's too), with an optional title: its text is said.
_LINK: Final = re.compile(r"!?\[([^\]\n]*)\]\([^)\s]*(?:\s+\"[^\"\n]*\")?\)")
# A link not yet whole at the text's end: held until it is.
_OPEN_LINK: Final = re.compile(r"!?\[[^\]\n]*(?:\]\([^)\n]*)?\]?\Z")
# A line break written as HTML, in any case: a line break.
_BREAK: Final = re.compile(r"<br[ \t]*/?>", re.IGNORECASE)
# What may yet be a `_BREAK` at the text's end: held until the next piece tells it.
_OPEN_BREAK: Final = re.compile(r"<(?:b(?:r[ \t]*/?)?)?\Z", re.IGNORECASE)
# A word or a line's end.
_TOKEN: Final = re.compile(r"[^\s]+|\n")
# What starts a line and is not said: a heading's #s, a bullet, a quote, a numbered marker.
_LINE_MARK: Final = re.compile(r"#{1,6}|[-+>\u2022\u25e6\u25aa\u2023\u00b7]|\d{1,3}[.)]")
# A bare URL, the marks after it kept.
_URL: Final = re.compile(r"<?(?:https?://|www\.)\S*?>?([.,;:!?]*)", re.IGNORECASE)
# What a URL holds before its host, and its host: a scheme, a user; then the host, its letters,
# digits, dots and hyphens, up to a port, a path, a query or a fragment.
_HOST: Final = re.compile(r"<?(?:https?://)?(?:[^/?#@\s]*@)?(?:www\.)?([\w.-]*)", re.IGNORECASE)
# Underscores at a word's start, after what opens it, and at its end, before its marks.
_LEAD: Final = re.compile(r"^(\W*)_+")
_TRAIL: Final = re.compile(r"_+(?=\W*$)")
# The marks that end a clause (domain/text/clauses.py's), after which a line needs no full stop.
_ENDS: Final = frozenset("\u060c\u061b\u061f\u06d4,;:.?!\u2026")


def plain_characters(text: str) -> str:
    """`text` with its characters made plain and its emoji out (the module's docstring)."""
    return _EMOJI.sub("", text.translate(_PLAIN))


def _rule(word: str) -> bool:
    """Whether `word` is a table's separator or a horizontal rule: bars, colons and dashes only,
    a dash among them, and a bar or three characters."""
    return bool(word) and set(word) <= set("|:-") and "-" in word and ("|" in word or len(word) > 2)


def _ends(word: str) -> bool:
    return word.rstrip(CLOSERS)[-1:] in _ENDS


class MarkdownSpeech:
    """The module's rules on a text that comes in pieces: `feed` each piece, and it gives the
    text up to the piece's last space, its rules applied; `close` gives the rest."""

    def __init__(self) -> None:
        self._held = ""  # a word not yet ended, a link not yet whole, or a `<br>` not yet told
        self._line_start = True  # the next word is the first of its line, but for its marks
        self._last = ""  # the last word given on the line, "" when none was
        self._bar = False  # a table's bar given on the line, said once a word follows it

    def feed(self, piece: str) -> str:
        text = _BREAK.sub("\n", self._held + plain_characters(piece))  # a `<br>`: a line break
        text = _LINK.sub(r"\1", text)  # a whole link: its text
        cut = len(text)
        while cut > 0 and not text[cut - 1].isspace():
            cut -= 1
        link = _OPEN_LINK.search(text)
        if link is not None and link.start() < cut and len(text) - link.start() <= MAX_LINK:
            cut = link.start()
        tag = _OPEN_BREAK.search(text)
        if tag is not None and tag.start() < cut:
            cut = tag.start()
        self._held = text[cut:]
        return self._said(text[:cut])

    def close(self) -> str:
        text, self._held = self._held, ""
        return self._said(text)

    def _said(self, text: str) -> str:
        out: list[str] = []
        for word in _TOKEN.findall(text):
            if word == "\n":
                if self._last and not _ends(self._last):
                    out.append(".")
                self._line_start, self._last, self._bar = True, "", False
                continue
            out += self._word(word)
        return "".join(f"{word} " for word in out)

    def _word(self, word: str) -> list[str]:
        """What `word` says, as its line stands (the module's rules)."""
        if word.startswith("```") or _rule(word):
            return []
        if self._line_start and _LINE_MARK.fullmatch(word):
            return []
        out: list[str] = []
        for at, part in enumerate(word.split("|")):
            if at:
                self._bar = bool(self._last)
            said = _said_part(part)
            if not said or not (self._last or any(char.isalnum() for char in said)):
                continue  # nothing, or a mark with nothing said before it on its line
            if self._bar:
                out.append(",")
                self._bar = False
            out.append(said)
            self._line_start, self._last = False, said
        return out


def _said_part(word: str) -> str:
    """`word`, a part between a table's bars, as said: a bare URL as its site, a mark after it
    kept; a code mark out; underscores at its edges out."""
    url = _URL.fullmatch(word)
    if url is not None:
        return _site(word[: url.start(1)]) + url.group(1)
    return _TRAIL.sub("", _LEAD.sub(r"\1", word.replace("`", "")))


def _site(url: str) -> str:
    """The site a bare `url` names, as said: its host, lowercased, with no "www." (the module's
    docstring); "" when it names none."""
    host = _HOST.match(url)
    return "" if host is None else host.group(1).lower().strip(".")
