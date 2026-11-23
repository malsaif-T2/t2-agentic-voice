"""A text's times, dates and numbers said by register (domain/text/spoken_text.py), what the
`tts.spoken_numbers` setting's `by_register` says once the output guard has read the digits.
Every text here is written for the test."""

from __future__ import annotations

import pytest
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.arabic_numbers import Register
from t2_agentic_voice.domain.text.speaking import speak_digits
from t2_agentic_voice.domain.text.spoken_text import speak_text


def test_a_time_and_an_amount_are_said_in_the_saudi_register() -> None:
    said = speak_text("رحلة 09:10 بـ 2450 ريال", language="ar-SA", register="saudi")
    assert said == "رحلة تسع وعشر دقايق الصبح بـ ألفين وأربع مية وخمسين ريال"


def test_an_ar_sa_reply_to_an_msa_caller_is_said_in_msa() -> None:
    said = speak_text("الرحلة 16:00 بـ 2450 ريال", language="ar-SA", register="msa")
    assert said == "الرحلة الرابعة عصرًا بـ ألفان وأربعمئة وخمسون ريال"


def test_with_no_register_the_tag_chooses_it() -> None:
    assert speak_text("21:30", language="ar-SA") == "تسع ونص بالليل"
    assert speak_text("21:30", language="ar") == "التاسعة والنصف مساءً"


def test_an_english_reply_has_one_form_and_keeps_num2words_numbers() -> None:
    said = speak_text("The 09:10 at 2450 riyals.", language="en", register="saudi")
    assert said == "The nine ten in the morning at two thousand four hundred and fifty riyals."


def test_an_amount_whose_thousands_a_space_parts_is_one_number() -> None:
    # Run F's f09 (f-dev-lean-4): "total 3 080." was said "three zero eight zero".
    for gap in (" ", "\u00a0", "\u2009", "\u202f"):
        said = speak_text(f"total 3{gap}080.", language="en")
        assert said == "total three thousand and eighty.", repr(gap)
    # f26 and f07 (riyals after it); al-majmuu' (the total); bi-3080 riyaal (for 3080 riyals)
    cases: list[tuple[str, str, LanguageTag]] = [
        ("the total is 5 140 SAR.", "the total is 5140 SAR.", "en"),
        ("the 5th at 1 140 riyals", "the 5th at 1140 riyals", "en"),
        ("flight T2 102 at 1 140 riyals", "flight T2 102 at 1140 riyals", "en"),
        ("المجموع 3 080", "المجموع 3080", "ar-SA"),
        ("بـ 3 080 ريال", "بـ 3080 ريال", "ar"),
    ]
    for spaced, whole, tag in cases:
        assert speak_text(spaced, language=tag) == speak_text(whole, language=tag), spaced


@pytest.mark.parametrize("language", ["en", "ar-SA", "ar"])
@pytest.mark.parametrize(
    "text",
    [
        "T2 401",  # a flight's name as the tools write it, never "T two thousand four hundred"
        "your flight is T2 102.",
        "the reference is 482 913.",  # a reference read in groups, beside no amount
        "flights 101 102",  # two numbers side by side
        "total 1 234 567",  # more than one group
        "call 800 123 456",
        "050 123 4567",  # a leading zero
        "total 3 0800",  # a group of four
    ],
)
def test_a_space_before_three_digits_parts_no_thousands_outside_an_amount(
    text: str, language: LanguageTag
) -> None:
    # Read as before: each run of digits on its own, in the tag's register.
    register: Register | None = {"en": None, "ar-SA": "saudi", "ar": "msa"}[language]
    said = speak_digits(text, language=language, register=register)
    assert speak_text(text, language=language) == said


def test_a_time_before_three_digits_is_said_as_a_time() -> None:
    said = speak_text("at 09:10 219 riyals", language="en")
    assert said == "at nine ten in the morning two hundred and nineteen riyals"


def test_an_iso_date_is_said_with_its_weekday_never_its_year() -> None:
    assert speak_text("يوم 2026-12-17", language="ar-SA") == "يوم الخميس سبعطعش ديسمبر"
    assert speak_text("on 2026-12-17", language="en") == "on Thursday the seventeenth of December"


def test_the_part_of_the_day_said_right_after_a_time_is_not_said_twice() -> None:
    assert speak_text("09:10 الصبح", language="ar-SA") == "تسع وعشر دقايق الصبح"
    assert speak_text("at 21:30 in the evening", language="en") == ("at nine thirty in the evening")


@pytest.mark.parametrize(
    ("text", "register", "said"),
    [
        # The tanween after the alef, as G19's offline count found it (D-107's rule): MSA and
        # Saudi each said «صباحاً» once, never their own part before it too.
        ("09:10 صباحاً", "msa", "التاسعة وعشر دقائق صباحاً"),
        ("09:10 صباحاً", "saudi", "تسع وعشر دقايق صباحاً"),
        # The tanween before the alef, the register's own spelling, and the other register's.
        ("09:10 صباحًا", "msa", "التاسعة وعشر دقائق صباحًا"),
        ("09:10 صباحًا", "saudi", "تسع وعشر دقايق صباحًا"),
        ("09:10 الصبح", "msa", "التاسعة وعشر دقائق الصبح"),
        ("21:30 مساءً", "saudi", "تسع ونص مساءً"),
        ("16:00 العصر", "msa", "الرابعة العصر"),
    ],
)
def test_the_part_of_the_day_is_said_once_in_either_spelling_or_register(
    text: str, register: Register, said: str
) -> None:
    assert speak_text(text, language="ar-SA", register=register) == said


@pytest.mark.parametrize("text", ["25:10", "10:75", "2026-02-30", "10:30:15", "1:2:3"])
def test_what_is_no_time_or_date_is_read_as_the_speaking_rules_read_it(text: str) -> None:
    assert speak_text(text, language="en") == speak_digits(text, language="en")


def test_arabic_indic_digits_are_read_as_a_time() -> None:
    assert speak_text("٠٩:١٠", language="ar-SA") == "تسع وعشر دقايق الصبح"


def test_an_id_is_still_read_digit_by_digit() -> None:
    said = speak_text("حجزك 50912", language="ar-SA", register="saudi")
    assert said == speak_digits("حجزك 50912", language="ar-SA")


@pytest.mark.parametrize(
    ("text", "language", "register", "said"),
    [
        # G19's live text replay (2026-11-23): 6 of 72 Arabic clinic replies said a 4:30 PM
        # visit «فجرًا». The writer's word decides the hour and is the one part said.
        ("4:30 مساءً", "ar", "msa", "الرابعة والنصف مساءً"),
        ("4:30 مساءً", "ar-SA", "saudi", "أربع ونص مساءً"),
        ("4:30 م مساءً", "ar", "msa", "الرابعة والنصف مساءً"),
        ("4:30 م مساءً", "ar-SA", "saudi", "أربع ونص مساءً"),
        ("4:30 in the afternoon", "en", None, "four thirty in the afternoon"),
        # An abbreviation decides the hour and is dropped; the library's own part is said.
        ("7:45 PM", "en", None, "seven forty-five in the evening"),
        ("4:30 م", "ar", "msa", "الرابعة والنصف عصرًا"),
        ("4:30 م", "ar-SA", "saudi", "أربع ونص العصر"),
        ("4:30 PM", "ar", "msa", "الرابعة والنصف عصرًا"),
        ("7:45 pm.", "en", None, "seven forty-five in the evening."),
        ("7:45 p.m.", "en", None, "seven forty-five in the evening."),
        ("8:15 a.m.", "en", None, "eight fifteen in the morning."),
        ("9:15 ص", "ar", "msa", "التاسعة والربع صباحًا"),
        # Noon and just past midnight.
        ("12:15 PM", "en", None, "twelve fifteen in the afternoon"),
        ("12:30 AM", "en", None, "twelve thirty at night"),
        ("12:15 م", "ar-SA", "saudi", "اثنعش وربع الظهر"),
        ("12:30 ص", "ar", "msa", "الثانية عشرة والنصف فجرًا"),
        # A morning word keeps the hour, as before.
        ("9:00 صباحًا", "ar", "msa", "التاسعة صباحًا"),
        ("9:00 صباحًا", "ar-SA", "saudi", "تسع صباحًا"),
        ("9:00 AM", "en", None, "nine in the morning"),
        # The night word for 7 to 11 is the evening.
        ("7:30 الليل", "ar-SA", "saudi", "سبع ونص الليل"),
        ("7:30 الليل", "ar", "msa", "السابعة والنصف الليل"),
        ("1:00 الظهر", "ar-SA", "saudi", "واحدة الظهر"),
        # A 24-hour time keeps its hour and says its part once.
        ("16:30 مساءً", "ar", "msa", "الرابعة والنصف مساءً"),
        ("16:30 مساءً", "ar-SA", "saudi", "أربع ونص مساءً"),
        ("16:30 م", "ar", "msa", "الرابعة والنصف عصرًا"),
        # A time with no mark after it is said as before.
        ("4:30", "ar", "msa", "الرابعة والنصف فجرًا"),
        ("4:30 العيادة", "ar-SA", "saudi", "أربع ونص الفجر العيادة"),
        ("7:45 please", "en", None, "seven forty-five in the morning please"),
    ],
)
def test_a_part_of_the_day_written_after_a_twelve_hour_time_decides_its_hour(
    text: str, language: LanguageTag, register: Register | None, said: str
) -> None:
    assert speak_text(text, language=language, register=register) == said


@pytest.mark.parametrize(
    ("hour", "words"),
    [
        # The evening words, the noon words, the night words and the morning words; each in
        # the spellings a model writes.
        ("4", ("مساءً", "مساءاً", "مساء", "المساء", "العصر", "عصرًا", "عصراً")),
        ("1", ("الظهر", "ظهرًا", "ظهراً")),
        ("8", ("الليل", "ليلًا", "ليلاً", "بالليل")),
        ("9", ("صباحًا", "صباحاً", "الصبح", "الصباح", "الفجر", "فجرًا", "فجراً")),
    ],
)
def test_each_arabic_part_of_the_day_word_is_said_once_in_place_of_the_librarys(
    hour: str, words: tuple[str, ...]
) -> None:
    msa = {"4": "الرابعة", "1": "الواحدة", "8": "الثامنة", "9": "التاسعة"}[hour]
    saudi = {"4": "أربع", "1": "واحدة", "8": "ثمان", "9": "تسع"}[hour]
    for word in words:
        assert speak_text(f"{hour}:30 {word}", language="ar") == f"{msa} والنصف {word}", word
        assert speak_text(f"{hour}:30 {word}", language="ar-SA") == f"{saudi} ونص {word}", word


@pytest.mark.parametrize(
    "word", ["in the afternoon", "in the evening", "at night", "in the morning", "In the Evening"]
)
def test_each_english_part_of_the_day_is_said_once_in_place_of_the_librarys(word: str) -> None:
    assert speak_text(f"at 7:45 {word}", language="en") == f"at seven forty-five {word}"


@pytest.mark.parametrize(
    ("text", "language", "register", "said"),
    [
        # Two skeptics' readings of 2026-11-23: a part of the day glued to the time, spelled
        # with a bare alef, with «في» or «بعد» before it, or a few words on, was said with the
        # library's part too, at the wrong part of the day.
        ("4:30مساءً", "ar", "msa", "الرابعة والنصف مساءً"),
        ("4:30مساءً", "ar-SA", "saudi", "أربع ونص مساءً"),
        ("at 7:45in the evening", "en", None, "at seven forty-five in the evening"),
        ("4:30 مساءا", "ar", "msa", "الرابعة والنصف مساءا"),
        ("4:30 مساءا", "ar-SA", "saudi", "أربع ونص مساءا"),
        ("4:30 عصرا", "ar", "msa", "الرابعة والنصف عصرا"),
        ("1:30 ظهرا", "ar", "msa", "الواحدة والنصف ظهرا"),
        ("8:00 ليلا", "ar", "msa", "الثامنة ليلا"),
        ("8:00 ليلا", "ar-SA", "saudi", "ثمان ليلا"),
        ("9:00 صباحا", "ar", "msa", "التاسعة صباحا"),
        ("5:00 فجرا", "ar", "msa", "الخامسة فجرا"),
        ("4:30 بعد الظهر", "ar", "msa", "الرابعة والنصف بعد الظهر"),
        ("4:30 بعد الظهر", "ar-SA", "saudi", "أربع ونص بعد الظهر"),
        ("4:30 عصر اليوم", "ar-SA", "saudi", "أربع ونص عصر اليوم"),
        ("4:30 في المساء", "ar", "msa", "الرابعة والنصف في المساء"),
        ("10:00 في الليل", "ar", "msa", "العاشرة في الليل"),
        ("9:00 صباح الغد", "ar", "msa", "التاسعة صباح الغد"),
        ("6:30 المغرب", "ar-SA", "saudi", "ست ونص المغرب"),
        ("8:00 العشاء", "ar-SA", "saudi", "ثمان العشاء"),
        # The night words past midnight, and midnight and noon.
        ("12:30 بالليل", "ar-SA", "saudi", "اثنعش ونص بالليل"),
        ("12:00 ليلًا", "ar", "msa", "الثانية عشرة ليلًا"),
        ("12:00 منتصف الليل", "ar", "msa", "الثانية عشرة منتصف الليل"),
        ("2:00 بالليل", "ar-SA", "saudi", "ثنتين بالليل"),
        ("2:00 ليلًا", "ar", "msa", "الثانية ليلًا"),
        ("at 7:45 tonight", "en", None, "at seven forty-five tonight"),
        ("at 7:45 this evening", "en", None, "at seven forty-five this evening"),
        ("at 3:00 this afternoon", "en", None, "at three this afternoon"),
        ("at 9:00 this morning", "en", None, "at nine this morning"),
        ("at 4:30 on Thursday afternoon", "en", None, "at four thirty on Thursday afternoon"),
        ("at 4:30 tomorrow afternoon", "en", None, "at four thirty tomorrow afternoon"),
        ("at 12:00 midnight", "en", None, "at twelve midnight"),
        ("at 12:00 noon", "en", None, "at twelve noon"),
        ("at 7:45 p. m.", "en", None, "at seven forty-five in the evening."),
    ],
)
def test_a_part_of_the_day_in_any_form_a_reply_writes_it_is_said_once(
    text: str, language: LanguageTag, register: Register | None, said: str
) -> None:
    assert speak_text(text, language=language, register=register) == said


@pytest.mark.parametrize(
    ("text", "language", "register", "said"),
    [
        # A time that runs to a later one with its part of the day takes that half of the
        # day: "4:00 to 6:00 PM" was said "four at night to six in the evening".
        ("from 4:00 to 6:00 PM", "en", None, "from four in the afternoon to six in the evening"),
        (
            "between 4:00 and 6:00 PM",
            "en",
            None,
            "between four in the afternoon and six in the evening",
        ),
        ("4:00\u20136:00 PM", "en", None, "four in the afternoon \u2013 six in the evening"),
        ("4:00-6:00 PM", "en", None, "four in the afternoon - six in the evening"),
        (
            "at 4:30 or 5:00 PM",
            "en",
            None,
            "at four thirty in the afternoon or five in the afternoon",
        ),
        ("4:00 - 6:00 مساءً", "ar", "msa", "الرابعة عصرًا - السادسة مساءً"),
        ("4:00 - 6:00 مساءً", "ar-SA", "saudi", "أربع العصر - ست مساءً"),
        ("من 4:00 إلى 6:00 مساءً", "ar", "msa", "من الرابعة عصرًا إلى السادسة مساءً"),
        ("8:00 - 10:00 مساءً", "ar-SA", "saudi", "ثمان بالليل - عشر مساءً"),
        ("4:30 أو 5:30 مساءً", "ar-SA", "saudi", "أربع ونص العصر أو خمس ونص مساءً"),
        ("4:00-6:00 مساءً", "ar", "msa", "الرابعة عصرًا - السادسة مساءً"),
        ("4:30-5:30 م", "ar", "msa", "الرابعة والنصف عصرًا - الخامسة والنصف عصرًا"),
        # Unless that puts it after the later one.
        ("from 9:00 to 5:00 PM", "en", None, "from nine in the morning to five in the afternoon"),
    ],
)
def test_a_time_running_to_a_later_one_takes_its_half_of_the_day(
    text: str, language: LanguageTag, register: Register | None, said: str
) -> None:
    assert speak_text(text, language=language, register=register) == said
