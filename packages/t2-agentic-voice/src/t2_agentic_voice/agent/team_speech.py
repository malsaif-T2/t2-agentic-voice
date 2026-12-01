"""A team's agent's words as the clauses the session says (D-150), for agent/team_talker.py: their
text made speakable by rules only, cut into clauses as it streams, each clause in the voice of its
script. Nothing is added to their words: no guard, no question limit, no translation.

- **Speakable.** Each piece goes through `DotRuns` (agent/plain_speech.py: a run of dots after a
  word one ellipsis, after a sentence's mark none), then agent/markdown_speech.py's rules
  (markdown, links, emoji, odd characters), then the streaming clause splitter (domain/text/
  clauses.py's `ClauseStream`, at no length limit: the session fits each clause to its voice), in
  whole sentences for a reply in English, as the library's talker cuts one (D-077). Each clause
  then has the invisible and markdown marks taken out (`spoken`), and a mark the rules left
  alone ("Steps ." of a heading's line, a table's "Name ,") joined to the word before it.
- **Its voice, by its script.** A clause holding an Arabic letter is said in the agent's Arabic
  tag (the call's own when the call is Arabic: agent/language.py's `tag_of`), with the caller's
  register for its numbers; a clause with Latin letters and none Arabic in `en`, when the agent
  speaks English; a clause with neither keeps the clause before it's, the reply's first the
  reply's tag. So an English voice never reads an Arabic letter (D-139's one way), and a Latin
  product name inside an Arabic sentence stays in the Arabic voice.
- **A line apart** (`line`): what is pending is said first, then the line's own clauses.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

from t2_agentic_voice.agent.events import SpokenClause
from t2_agentic_voice.agent.language import Register, script_words
from t2_agentic_voice.agent.markdown_speech import MarkdownSpeech
from t2_agentic_voice.agent.plain_speech import DotRuns, spoken
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.text.clauses import ClauseStream

# A mark the rules left standing alone, after a space: joined to the word before it, when a
# space or the clause's end follows it (so ".5" keeps its point).
_LONE_MARK: Final = re.compile(r"\s+([,.;:!?\u060c\u061b\u061f])(?=\s|$)")
# Commas in a row, the Arabic comma among them: one.
_COMMAS: Final = re.compile(r"([,\u060c])(?:\s*[,\u060c])+")
# What a clause never starts with: a comma, a semicolon or a colon, Arabic or not.
_OPENING: Final = ",;:\u060c\u061b "


class ScriptVoice:
    """The tag each clause of one reply is said in, by its script (the module's docstring): the
    reply's `first` tag until a clause says otherwise, `arabic` for a clause with an Arabic
    letter, `en` for one in Latin letters only when the agent speaks `english`."""

    def __init__(self, *, first: LanguageTag, arabic: LanguageTag, english: bool) -> None:
        self._arabic, self._english = arabic, english
        self.last = first

    def of(self, clause: str) -> LanguageTag:
        """The tag `clause`, the reply's next, is said in."""
        arabic, latin = script_words(clause)
        if arabic:
            self.last = self._arabic
        elif latin and self._english:
            self.last = "en"
        return self.last


class TeamSpeech:
    """One reply's text from a team's agent, as clauses to say (the module's docstring): in a
    reply tagged `language`, by an agent whose Arabic tag is `arabic` and that speaks `english`
    or not, its Arabic clauses' numbers in the caller's `register`."""

    def __init__(
        self, *, language: LanguageTag, arabic: LanguageTag, english: bool, register: Register
    ) -> None:
        self._dots = DotRuns()
        self._marks = MarkdownSpeech()
        self._clauses = ClauseStream(max_chars=None, whole_sentences=language == "en")
        self._voice = ScriptVoice(first=language, arabic=arabic, english=english)
        self._register = register

    @property
    def language(self) -> LanguageTag:
        """The tag of the last clause said, the reply's own before any."""
        return self._voice.last

    def feed(self, text: str) -> list[SpokenClause]:
        """The clauses a piece of their answer, `text`, ends."""
        return self._said(self._clauses.feed(self._marks.feed(self._dots.feed(text))))

    def close(self) -> list[SpokenClause]:
        """The clauses left at the end of what came so far."""
        rest = self._marks.feed(self._dots.close()) + self._marks.close()
        return self._said((*self._clauses.feed(rest), *self._clauses.close()))

    def line(self, text: str) -> list[SpokenClause]:
        """A line said apart: what is pending, then the line's own clauses."""
        return [*self.close(), *self.feed(text), *self.close()]

    def _said(self, clauses: Iterable[str]) -> list[SpokenClause]:
        said: list[SpokenClause] = []
        for clause in clauses:
            text = _COMMAS.sub(r"\1", _LONE_MARK.sub(r"\1", spoken(clause))).lstrip(_OPENING)
            if not any(char.isalnum() for char in text):
                continue  # never a clause said as silence
            tag = self._voice.of(text)
            register = None if tag == "en" else self._register
            said.append(SpokenClause(text=text, language=tag, caller_register=register))
        return said
