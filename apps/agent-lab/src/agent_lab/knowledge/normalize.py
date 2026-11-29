"""The keyword normalizer (D-149): one spelling of a text for the keyword index, applied to every
chunk as it is indexed and to every query as it is searched. The embedder never reads it: it is
given the text as written, NFKC-folded.

`for_keywords` applies, in order: NFKC; the library's `normalize_arabic` (the `languages`
facade: the harakat and the tatweel stripped, the alef forms, ta marbuta and alef maqsura
folded, punctuation read as spaces); then three steps of the lab's on top of it, which it does
not do: the Eastern Arabic digits read as 0 to 9; alef wasla (U+0671) folded to alef (U+0627);
and the definite article's prefixes (al-, wal-, bil-, kal-, fal- and lil-, plan 013's "Search,
hybrid and measured" spells them) stripped from a word that keeps at least two letters. A second
normalizer of the lab's own is set aside (GP-20): the library's is reused, never restated.
"""

from __future__ import annotations

import unicodedata
from typing import Final

from t2_agentic_voice.languages import normalize_arabic

__all__ = ["for_keywords"]

# The Arabic-Indic digits (U+0660 to U+0669) and the Extended Arabic-Indic, or Persian, digits
# (U+06F0 to U+06F9), each read as its ASCII digit; and alef wasla read as alef.
_FOLD: Final = str.maketrans(
    {chr(0x0660 + digit): str(digit) for digit in range(10)}
    | {chr(0x06F0 + digit): str(digit) for digit in range(10)}
    | {"\u0671": "\u0627"}
)

# The definite article's prefixes, as `normalize_arabic` writes them, the longer first so that
# wal- is stripped whole, never read as al- after a waw.
_PREFIXES: Final = (
    "\u0648\u0627\u0644",  # wal-: waw, alef, lam
    "\u0628\u0627\u0644",  # bil-: beh, alef, lam
    "\u0643\u0627\u0644",  # kal-: kaf, alef, lam
    "\u0641\u0627\u0644",  # fal-: feh, alef, lam
    "\u0627\u0644",  # al-: alef, lam
    "\u0644\u0644",  # lil-: lam, lam
)
# The fewest letters a word keeps once its prefix is stripped; one that would keep fewer is left
# whole.
_KEPT: Final = 2


def for_keywords(text: str) -> str:
    """`text` as the keyword index and its queries read it (the module's docstring): its words
    in one spelling, one space between them."""
    words = normalize_arabic(unicodedata.normalize("NFKC", text)).translate(_FOLD).split()
    return " ".join(_unprefixed(word) for word in words)


def _unprefixed(word: str) -> str:
    """`word` without the first of the article's prefixes it starts with, unless that would
    leave it fewer than `_KEPT` letters."""
    for prefix in _PREFIXES:
        if word.startswith(prefix):
            return word[len(prefix) :] if len(word) - len(prefix) >= _KEPT else word
    return word
