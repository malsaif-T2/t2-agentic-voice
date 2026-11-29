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

To build, with its tests: each step alone and in order, a word that would keep fewer than two
letters left whole, and the library's own folding unchanged. It holds no K4 count of its own
(the parsers' and the chunker's are parse.py's and chunk.py's).
"""

from __future__ import annotations

__all__ = ["for_keywords"]


def for_keywords(text: str) -> str:
    """`text` as the keyword index and its queries read it (the module's docstring)."""
    raise NotImplementedError
