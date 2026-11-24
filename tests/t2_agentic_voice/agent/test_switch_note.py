"""A switched turn's note (`llm.switch_note`; agent/switch_note.py, D-139's reply language, plan
012's G12): with it on, a turn whose reply language is not the language of the agent's last
reply the caller heard carries one note in its own message, after its words and any other note,
naming the reply's language in its register (held in either Arabic tag); none on a turn with no
reply heard before it, none when the languages match (a short turn held in the caller's last
language among them), none for an agent of one language (Saudi and MSA one), none with the
setting off (the default, GP-18); a switch the tool made makes it anew, and a later turn's
history, on the talker that made it, never repeats it. Every sentence is written for the
test."""

from __future__ import annotations

import pytest
from t2_agentic_voice.actions.language_tool import NAME, language_tool
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import (
    Conversation,
    PastTurn,
    SaidClause,
    SaidReply,
    TalkerTurn,
)
from t2_agentic_voice.core.settings.llm import LlmSettings
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import WordSettings
from t2_agentic_voice.domain.declaration import Language, VoiceAgent
from t2_agentic_voice.domain.ports.chat_model import ChatMessage, ChatRequest

from tests.t2_agentic_voice.agent.chat_support import (
    ENGLISH,
    INSTRUCTIONS,
    MSA,
    SAUDI,
    FakeChat,
    Step,
    agent,
    call,
    calls,
    reply,
    said,
    talker,
)

# The wording the lead's probe measured (English), and the Arabic ones by register.
ENGLISH_NOTE = "[The caller speaks English: reply in English.]"
SAUDI_NOTE = "[The caller speaks Arabic: reply in Arabic, in the Saudi dialect.]"
MSA_NOTE = "[The caller speaks Arabic: reply in Modern Standard Arabic.]"
ARABIC_NOTE = "[The caller speaks Arabic: reply in Arabic.]"
SAUDI_WORDS = "ابي موعد يوم الأحد الصبح"  # abi maw'id: I want an appointment; abi is Saudi
MSA_WORDS = "أريد موعدا يوم الأحد صباحا"  # ureed maw'idan: a form only MSA says
ENGLISH_WORDS = "Okay, which one is the earliest?"


def _on() -> VoiceSettings:
    """The library's settings with the note on."""
    return VoiceSettings(env="test", llm=LlmSettings(switch_note=True))


def _clause(text: str, fate: str = "played") -> SaidClause:
    share = {"played": 1.0, "unplayed": 0.0}.get(fate, 0.4)
    return SaidClause.model_validate({"text": text, "fate": fate, "played_fraction": share})


ARABIC_REPLY = SaidReply(reply_id=1, turn_id=0, clauses=(_clause("عندنا 09:30 أو 11:00."),))
ENGLISH_REPLY = SaidReply(reply_id=1, turn_id=0, clauses=(_clause("We have 09:30 or 11:00."),))


def _after(words: str, answer: SaidReply, *more: SaidReply) -> Conversation:
    """The call after one turn of the caller's, `words`, answered by `answer`, then `more`."""
    asked = PastTurn(turn_id=0, words=words, fate="answered", reply_id=answer.reply_id)
    return Conversation(turns=(asked,), replies=(answer, *more))


def _requests(
    turn: TalkerTurn,
    *entries: list[Step],
    language: LanguageTag = "ar-SA",
    settings: VoiceSettings | None = None,
    declared: VoiceAgent | None = None,
    switch: bool = False,
) -> list[ChatRequest]:
    """The requests of the reply to `turn` in a call in `language`, the model saying `entries`
    (one reply by default), with the `switch_language` tool when `switch`."""
    model = FakeChat(*(entries or (said("Fine."),)))
    chosen = [language_tool((SAUDI, ENGLISH))] if switch else []
    chosen_settings = settings or _on()
    chat = talker(model, *chosen, language=language, settings=chosen_settings, declared=declared)
    reply(chat, turn)
    return model.requests


def _caller(request: ChatRequest) -> ChatMessage:
    """The request's last user message: the turn's own."""
    return [m for m in request.messages if m.role == "user"][-1]


def test_an_english_turn_after_an_arabic_reply_carries_the_english_note() -> None:
    turn = TalkerTurn(
        turn_id=1,
        words=ENGLISH_WORDS,
        language="ar",
        conversation=_after(SAUDI_WORDS, ARABIC_REPLY),
    )
    [only] = _requests(turn)
    assert only.messages[-1] == ChatMessage.user(f"{ENGLISH_WORDS} {ENGLISH_NOTE}")
    assert INSTRUCTIONS["en"] in only.messages[0].content


@pytest.mark.parametrize(
    ("words", "held", "languages", "note"),
    [
        (SAUDI_WORDS, WordSettings(), (SAUDI, MSA, ENGLISH), SAUDI_NOTE),
        (MSA_WORDS, WordSettings(), (SAUDI, MSA, ENGLISH), MSA_NOTE),
        (SAUDI_WORDS, WordSettings(fixed_register="msa"), (SAUDI, MSA, ENGLISH), MSA_NOTE),
        (MSA_WORDS, WordSettings(fixed_register="saudi"), (SAUDI, MSA, ENGLISH), SAUDI_NOTE),
        (MSA_WORDS, WordSettings(fixed_register="saudi"), (MSA, ENGLISH), SAUDI_NOTE),
        (SAUDI_WORDS, WordSettings(fixed_register="msa"), (MSA, ENGLISH), MSA_NOTE),
        (SAUDI_WORDS, WordSettings(), (MSA, ENGLISH), ARABIC_NOTE),
    ],
    ids=[
        "ar-SA-saudi",
        "ar-SA-msa",
        "ar-SA-held-msa",
        "ar-SA-held-saudi",
        "ar-held-saudi",
        "ar-held-msa",
        "ar",
    ],
)
def test_an_arabic_turn_after_an_english_reply_carries_its_registers_note(
    words: str, held: WordSettings, languages: tuple[Language, ...], note: str
) -> None:
    settings = _on().model_copy(update={"words": held})
    turn = TalkerTurn(
        turn_id=1,
        words=words,
        language="en",
        conversation=_after("What times do you have?", ENGLISH_REPLY),
    )
    declared = agent(languages=languages)
    [only] = _requests(turn, language="en", settings=settings, declared=declared)
    assert only.messages[-1] == ChatMessage.user(f"{words} {note}")


def test_a_turn_with_no_reply_heard_before_it_carries_none() -> None:
    first = TalkerTurn(turn_id=0, words=ENGLISH_WORDS, language="ar")
    unheard = Conversation(
        replies=(SaidReply(reply_id=0, clauses=(_clause("هلا والله.", "unplayed"),)),)
    )
    for turn in (first, first.model_copy(update={"conversation": unheard})):
        [only] = _requests(turn)
        assert only.messages[-1] == ChatMessage.user(ENGLISH_WORDS)


def test_a_turn_in_the_last_replys_language_carries_none() -> None:
    english = TalkerTurn(
        turn_id=1,
        words=ENGLISH_WORDS,
        language="ar",
        conversation=_after("What times do you have?", ENGLISH_REPLY),
    )
    msa = TalkerTurn(turn_id=1, words=MSA_WORDS, conversation=_after(SAUDI_WORDS, ARABIC_REPLY))
    for turn in (english, msa):  # Saudi and MSA are one language
        [only] = _requests(turn)
        assert only.messages[-1] == ChatMessage.user(turn.words)


def test_a_short_turn_held_in_the_callers_last_language_carries_none() -> None:
    thanks = SaidReply(reply_id=2, turn_id=1, clauses=(_clause("The earliest is 09:30."),))
    so_far = _after(SAUDI_WORDS, ARABIC_REPLY, thanks)
    asked = PastTurn(turn_id=1, words=ENGLISH_WORDS, fate="answered", reply_id=2)
    so_far = so_far.model_copy(update={"turns": (*so_far.turns, asked)})
    short = TalkerTurn(
        turn_id=2, words="تمام", language="ar", hold_language=True, conversation=so_far
    )
    [only] = _requests(short)
    assert INSTRUCTIONS["en"] in only.messages[0].content  # held in English, the last reply's
    assert only.messages[-1] == ChatMessage.user("تمام")


def test_the_last_reply_with_a_heard_clause_that_says_a_language_counts() -> None:
    unheard = SaidReply(reply_id=2, clauses=(_clause("عندنا موعد ثاني.", "unplayed"),))
    cut = SaidReply(reply_id=2, clauses=(_clause("عندنا موعد ثاني الساعة 10:00.", "cut"),))
    times = SaidReply(reply_id=2, clauses=(_clause("09:30."),))
    cases = [(ENGLISH_REPLY, unheard, None), (ENGLISH_REPLY, cut, ENGLISH_NOTE)]
    cases.append((ARABIC_REPLY, times, ENGLISH_NOTE))  # a time alone says no language
    for before, last, note in cases:
        conversation = _after("What times do you have?", before, last)
        turn = TalkerTurn(turn_id=1, words=ENGLISH_WORDS, conversation=conversation)
        [only] = _requests(turn)
        heard = ENGLISH_WORDS if note is None else f"{ENGLISH_WORDS} {note}"
        assert only.messages[-1] == ChatMessage.user(heard), last


def test_off_the_turns_message_is_its_words_alone() -> None:
    turn = TalkerTurn(
        turn_id=1,
        words=ENGLISH_WORDS,
        language="ar",
        conversation=_after(SAUDI_WORDS, ARABIC_REPLY),
    )
    assert not VoiceSettings(env="test").llm.switch_note  # GP-18
    [only] = _requests(turn, settings=VoiceSettings(env="test"))
    assert only.messages[-1] == ChatMessage.user(ENGLISH_WORDS)


def test_the_note_comes_after_the_turns_other_notes() -> None:
    cut = SaidReply(reply_id=1, turn_id=0, clauses=(_clause("عندنا 09:30 أو 11:00.", "cut"),))
    turn = TalkerTurn(
        turn_id=1,
        words=ENGLISH_WORDS,
        over_reply=1,
        cut_reply=1,
        conversation=_after(SAUDI_WORDS, cut),
    )
    [only] = _requests(turn)
    over = "[said over your reply 1, which it cut]"
    assert only.messages[-1] == ChatMessage.user(f"{ENGLISH_WORDS} {over} {ENGLISH_NOTE}")


def test_a_later_turns_history_holds_a_past_turns_words_alone() -> None:
    model = FakeChat(said("The earliest is 09:30."), said("Fine."))
    chat = talker(model, language="ar-SA", settings=_on())
    first = _after(SAUDI_WORDS, ARABIC_REPLY)
    reply(chat, TalkerTurn(turn_id=1, words=ENGLISH_WORDS, language="ar", conversation=first))
    assert model.requests[0].messages[-1] == ChatMessage.user(f"{ENGLISH_WORDS} {ENGLISH_NOTE}")
    answer = SaidReply(reply_id=2, turn_id=1, clauses=(_clause("The earliest is 09:30."),))
    so_far = _after(SAUDI_WORDS, ARABIC_REPLY, answer)
    asked = PastTurn(turn_id=1, words=ENGLISH_WORDS, fate="answered", reply_id=2)
    so_far = so_far.model_copy(update={"turns": (*so_far.turns, asked)})
    later = TalkerTurn(turn_id=2, words="And the latest one?", language="ar", conversation=so_far)
    reply(chat, later)  # on the talker that made turn 1's note
    _, then = model.requests
    assert not [m for m in then.messages if ENGLISH_NOTE in m.content]  # of any role
    users = [m.content for m in then.messages if m.role == "user"]
    assert users == [SAUDI_WORDS, ENGLISH_WORDS, "And the latest one?"]  # no note, none now


LATIN_REPLY = SaidReply(  # an Arabic sentence of more Latin words than Arabic ones
    reply_id=1,
    turn_id=0,
    clauses=(_clause("ايميلك john.smith@example.com وطلبك ORD-4821 iPhone 15 Pro Max"),),
)


@pytest.mark.parametrize(
    ("languages", "call_in", "words", "heard", "before"),
    [
        ((SAUDI,), "ar-SA", ENGLISH_WORDS, "en", ENGLISH_REPLY),
        ((SAUDI,), "ar-SA", SAUDI_WORDS, "ar", ENGLISH_REPLY),
        ((SAUDI,), "ar-SA", SAUDI_WORDS, "ar", LATIN_REPLY),
        ((SAUDI, MSA), "ar-SA", MSA_WORDS, "ar", ENGLISH_REPLY),
        ((ENGLISH,), "en", ENGLISH_WORDS, "en", ARABIC_REPLY),
    ],
    ids=["ar-SA-english-caller", "ar-SA", "ar-SA-latin-reply", "ar-SA-and-ar", "en"],
)
def test_an_agent_of_one_language_carries_none(
    languages: tuple[Language, ...],
    call_in: LanguageTag,
    words: str,
    heard: str,
    before: SaidReply,
) -> None:
    conversation = _after("What times do you have?", before)
    turn = TalkerTurn(turn_id=1, words=words, language=heard, conversation=conversation)
    [only] = _requests(turn, language=call_in, declared=agent(languages=languages))
    assert only.messages[-1] == ChatMessage.user(words)  # its only language: nothing to switch


def test_a_switch_the_tool_made_makes_the_note_anew() -> None:
    words = "Please keep going in Arabic with me"
    turn = TalkerTurn(turn_id=1, words=words, conversation=_after(SAUDI_WORDS, ARABIC_REPLY))
    first, second = _requests(
        turn,
        calls(call(NAME, language="ar")),
        said("أبشر، أكمل معك بالعربي."),
        declared=agent(languages=(SAUDI, ENGLISH)),
        switch=True,
    )
    assert _caller(first) == ChatMessage.user(f"{words} {ENGLISH_NOTE}")
    assert _caller(second) == ChatMessage.user(words)  # moved into the last reply's Arabic
    assert INSTRUCTIONS["ar-SA"] in second.messages[0].content
