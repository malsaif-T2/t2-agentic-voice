"""The note a switched turn carries (`llm.switch_note`, off by default, GP-18; D-139's reply
language, plan 012's G12): a turn whose reply is in another language than the agent's last reply
the caller heard says so at the end of its own message, after its words and the history's other
notes (agent/context.py's `turn_message`), in their bracket style ("[The caller speaks English:
reply in English.]").

- **The last reply heard** is the conversation's last reply, by its number, the greeting and a
  notice among them, with a clause the caller heard (played, or cut as it played) whose heard
  clauses say a language by their script: more words in Arabic letters than in Latin ones is
  Arabic, more in Latin English (agent/language.py's `script_words`); a reply with as many of
  each (a time alone, "09:30.") says none, and the one before it counts. The heard history keeps
  no clause's tag, so its words tell its language, as the model reads them.
- **No note** on a turn with no such reply before it, on one whose reply is in that reply's
  language (Saudi and MSA are one, as `ar-SA` and `ar` are), on an agent that speaks one
  language (its only one is every reply's, and an Arabic reply may hold more Latin words than
  Arabic ones), or with the setting off. A short turn held in the caller's last language
  (`words.hold_reply_language`) most often is in it.
- **The wording** names the reply's language in the register its end line names
  (agent/prompt.py's `reply_line`): an `ar-SA` reply's the Saudi dialect, or MSA to an MSA
  caller; a call held in one register (`words.fixed_register`) asks for it in either Arabic tag;
  an `ar` reply not held, Arabic alone.

G12's examples replay answered the clinic's and the order desk's English follow-ups to an Arabic
call in Arabic 3 of 3 in every run, the request built as intended: the English prompt and
section, and "Reply in English, the caller's language." at its end. Sent 5 times each, those
requests were answered in Arabic 5 of 5 (the clinic's) as built, 4 of 5 with no tool offered or
with the line saying "Do not reply in Arabic." too, 2 of 5 with a stronger section, and 0 of 10
with the note in the caller's message, never echoed: the model weighs a trailing system line
little against an Arabic history, and the caller's own message most.

The note is the request's own: a later turn's history rebuilds each past turn from its heard
words alone (agent/context.py's `history`), so it never repeats one. A reply the
`switch_language` tool moved makes it anew, for the language moved to (agent/turn.py).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from t2_agentic_voice.agent.context import turn_message
from t2_agentic_voice.agent.language import Register, script_words
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.conversation import SaidReply, TalkerTurn
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import LanguageCode, primary_code
from t2_agentic_voice.domain.ports.chat_model import ChatMessage

# The note, by the reply language's tag: the English one is the wording the lead's probe
# measured (the module's docstring).
SWITCH_NOTES: Mapping[LanguageTag, str] = {
    "ar-SA": "[The caller speaks Arabic: reply in Arabic, in the Saudi dialect.]",
    "ar": "[The caller speaks Arabic: reply in Arabic.]",
    "en": "[The caller speaks English: reply in English.]",
}
# The note of an `ar-SA` reply to an MSA caller, or of a call held in MSA in either Arabic tag.
MSA_SWITCH_NOTE = "[The caller speaks Arabic: reply in Modern Standard Arabic.]"


def heard_in(reply: SaidReply) -> LanguageCode | None:
    """The language the caller heard `reply` in, by the script of its heard clauses' words (the
    module's docstring); None when none was heard, or its words say neither."""
    heard = " ".join(clause.text for clause in reply.clauses if clause.fate != "unplayed")
    arabic, latin = script_words(heard)
    if arabic == latin:
        return None
    return "ar" if arabic > latin else "en"


def last_heard(replies: Sequence[SaidReply]) -> LanguageCode | None:
    """The language of the last of `replies` heard in one (`heard_in`), None before any."""
    ordered = sorted(replies, key=lambda reply: reply.reply_id, reverse=True)
    return next((code for reply in ordered if (code := heard_in(reply)) is not None), None)


def switch_wording(language: LanguageTag, register: Register, *, held: bool) -> str:
    """The note of a reply in `language` to a caller whose Arabic is in `register`, `held` for
    the whole call or not: the register as `reply_line` picks it (the module's docstring)."""
    tag: LanguageTag = "ar-SA" if held and language != "en" else language
    return MSA_SWITCH_NOTE if (tag, register) == ("ar-SA", "msa") else SWITCH_NOTES[tag]


def switch_note(
    turn: TalkerTurn,
    language: LanguageTag,
    register: Register,
    settings: VoiceSettings,
    *,
    spoken: Sequence[LanguageTag],
) -> str | None:
    """The note of `turn`, answered in `language` and `register` on the call's `settings` by an
    agent that speaks `spoken`; None with `llm.switch_note` off, for an agent of one language,
    or when the last reply heard was in the reply's language or there is none (the module's
    docstring)."""
    if not settings.llm.switch_note or len({primary_code(tag) for tag in spoken}) == 1:
        return None
    last = last_heard(turn.conversation.replies)
    if last is None or last == primary_code(language):
        return None
    return switch_wording(language, register, held=settings.words.fixed_register is not None)


def said_now(
    turn: TalkerTurn,
    language: LanguageTag,
    register: Register,
    settings: VoiceSettings,
    *,
    spoken: Sequence[LanguageTag],
) -> ChatMessage:
    """The message of `turn` answered now (`turn_message`) by an agent that speaks `spoken`, its
    switch note, if any, then the turn's own `note`, if any (the waiting talker's board, D-158,
    or the agent's, agent/board_reader.py), last."""
    message = turn_message(turn)
    note = switch_note(turn, language, register, settings, spoken=spoken)
    notes = [each for each in (note, turn.note) if each is not None]
    return ChatMessage.user(" ".join((message.content, *notes))) if notes else message
