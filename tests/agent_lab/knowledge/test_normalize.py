"""The keyword normalizer (normalize.py, D-149): each of its steps alone and in order, a word
that would keep fewer than two letters left whole, and the library's own folding unchanged."""

from __future__ import annotations

import pytest
from agent_lab.knowledge.normalize import for_keywords
from t2_agentic_voice.languages import normalize_arabic


@pytest.mark.parametrize(
    ("text", "keywords"),
    [
        ("ﻻ ﺗﺄﺧﻴﺮ", "لا تاخير"),  # NFKC: presentation forms read as letters
        ("الرِّحْلَـــة", "رحله"),  # the library's: harakat, tatweel, ta marbuta; then al-
        ("أحمد إلى آخر", "احمد الي اخر"),  # the library's: the alef forms, alef maqsura
        ("Bags, 23 KG!", "bags 23 kg"),  # the library's: case and punctuation
        ("٢١ يومًا و۳۰", "21 يوما و30"),  # the lab's: Eastern digits as 0 to 9
        ("ٱلحمد", "حمد"),  # the lab's: alef wasla as alef, then al-
        ("والإجازات", "اجازات"),  # wal-, whole, never al- after a waw
        ("بالرسوم كالعادة فالمريض للمرضى", "رسوم عاده مريض مرضي"),  # bil-, kal-, fal-, lil-
        ("الحقيبة", "حقيبه"),  # al-
    ],
)
def test_each_step_in_order(text: str, keywords: str) -> None:
    assert for_keywords(text) == keywords


@pytest.mark.parametrize("word", ["الف", "الا", "بالغ", "للة"])
def test_a_word_that_would_keep_fewer_than_two_letters_is_left_whole(word: str) -> None:
    assert for_keywords(word) == normalize_arabic(word)


def test_a_prefix_is_stripped_once_and_only_at_a_words_start() -> None:
    assert for_keywords("الالتزام سؤال") == "التزام سوال"


def test_the_librarys_folding_is_unchanged() -> None:
    """With nothing of the lab's three steps in it, a text reads as the library's normalizer
    writes it."""
    text = "Cabin bag: 7 kg, Économie; مرحبا بكم"
    assert for_keywords(text) == normalize_arabic(text)


def test_index_and_query_meet() -> None:
    """A clitic or an article on either side: the same keywords."""
    assert for_keywords("للرحلات") == for_keywords("رحلات")
    assert for_keywords("بحقيبة") != for_keywords("حقيبة")  # bi- alone is no article's prefix
    assert for_keywords("بالحقيبة") == for_keywords("حقيبة")
