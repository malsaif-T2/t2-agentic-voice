"""A language a call can be held in (domain/declaration.py's docstring, which says what a phrase
may hold and how a declaration fails): `Language`, built with its preset (`saudi_arabic`,
`arabic`, `english`), which gives its tag, its echo frame and each notice's text in the
language's register, and the kinds of notice (`NoticeKind`) a caller may be told. Frozen, with
no IO. domain/declaration.py gives each name too, where it was.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self, get_args

from pydantic import AfterValidator, Field

from t2_agentic_voice.core.settings.base import FROZEN, PLAIN
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.core.settings.words import LanguageCode, primary_code
from t2_agentic_voice.domain.declaration_errors import FROM_PRESET, Declared
from t2_agentic_voice.domain.declared_phrases import Phrase, ProgressLine
from t2_agentic_voice.domain.presets import ECHO_FRAMES, NOTICES
from t2_agentic_voice.domain.talker_declaration import ProgressKey
from t2_agentic_voice.domain.words import PRESET_WORDS, Words

# A notice's kind (the design's 5.5), each told in the call's language: `busy`, a call that
# cannot be taken, which admission control answers at join, before a call has audio (the
# design's 10.5); `error`, a turn or an echo that failed; `ended`, a call the session ends
# itself, at a limit (plan 003, Q4); `cut_off`, a reply that failed after the caller heard some
# of it (D-077). The session sends all but `busy` as `t2v/1`'s `notice`, whose text the client
# shows, and speaks each as a reply (voice/session/call.py).
NoticeKind = Literal["busy", "error", "cut_off", "ended"]
NOTICE_KINDS: tuple[NoticeKind, ...] = get_args(NoticeKind)
# The notices a call speaks, so the phrase cache holds them: `busy` comes before any call.
SPOKEN_NOTICES: tuple[NoticeKind, ...] = ("error", "cut_off", "ended")


def _every_kind[T](value: Mapping[NoticeKind, T]) -> Mapping[NoticeKind, T]:
    """`value` when it has a text for every kind of notice."""
    missing = [kind for kind in NOTICE_KINDS if kind not in value]
    if missing:
        *rest, last = missing
        listed = f"{', '.join(rest)} or {last}" if rest else last
        raise ValueError(
            f"it has no text for {listed}; each of busy, error, cut_off and ended needs one"
        )
    return value


class Language(Declared):
    """One language a call can be held in: its `tag` (`ar-SA` Saudi Arabic, `ar` Modern Standard
    Arabic, `en` English), the `greeting` the agent opens a call with in it, the `echo_frame`
    the echo says before the words it heard, its `notices`, the text of each kind of notice
    (`NoticeKind`) the caller is told in it, and its `progress` lines, the text of each line a
    tool names by its key (`Tool(progress=...)`), or a list of its wordings, one said each time,
    spoken when the tool runs long (none by default). Build one with its preset:
    `Language.saudi_arabic(greeting=...)`, `Language.arabic(...)` or `Language.english(...)`,
    which gives the tag, the frame and each notice's text in the language's register (plan 003,
    Q5: Saudi for `ar-SA`, Modern Standard Arabic for `ar`); a team's own `notices` replace the
    kinds they name. Each tag is spoken in the model and voice `tts.languages` gives it."""

    tag: LanguageTag
    greeting: Phrase
    echo_frame: Phrase
    notices: Annotated[Mapping[NoticeKind, Phrase], AfterValidator(_every_kind), FROZEN, PLAIN]
    progress: Annotated[Mapping[ProgressKey, ProgressLine], FROZEN, PLAIN] = Field(
        default_factory=dict, validate_default=True
    )

    @classmethod
    def saudi_arabic(
        cls,
        *,
        greeting: str,
        notices: Mapping[NoticeKind, str] | None = None,
        progress: Mapping[str, str | Sequence[str]] | None = None,
    ) -> Self:
        """Saudi Arabic (`ar-SA`), opening each call with `greeting`; `notices` replaces the
        preset's text of each kind it names; `progress` gives the tools' progress lines."""
        return cls._preset("ar-SA", greeting, notices, progress)

    @classmethod
    def arabic(
        cls,
        *,
        greeting: str,
        notices: Mapping[NoticeKind, str] | None = None,
        progress: Mapping[str, str | Sequence[str]] | None = None,
    ) -> Self:
        """Modern Standard Arabic (`ar`), opening each call with `greeting`; `notices` replaces
        the preset's text of each kind it names; `progress` gives the tools' progress lines."""
        return cls._preset("ar", greeting, notices, progress)

    @classmethod
    def english(
        cls,
        *,
        greeting: str,
        notices: Mapping[NoticeKind, str] | None = None,
        progress: Mapping[str, str | Sequence[str]] | None = None,
    ) -> Self:
        """English (`en`), opening each call with `greeting`; `notices` replaces the preset's
        text of each kind it names; `progress` gives the tools' progress lines."""
        return cls._preset("en", greeting, notices, progress)

    @classmethod
    def _preset(cls, tag: LanguageTag, greeting: str, notices: object, progress: object) -> Self:
        texts: object = notices if notices is not None else NOTICES[tag]
        if isinstance(notices, Mapping):
            texts = {**NOTICES[tag], **notices}
        fields: dict[str, object] = {"tag": tag, "greeting": greeting}
        fields |= {"echo_frame": ECHO_FRAMES[tag], "notices": texts, "progress": progress or {}}
        return cls.model_validate(fields, context=FROM_PRESET)

    @property
    def primary(self) -> LanguageCode:
        """The tag's primary language, the code a speech-to-text provider is told (`ar` for
        both Arabic presets)."""
        return primary_code(self.tag)

    @property
    def words(self) -> Words:
        """The preset's word lists for its primary language (domain/words.py): what the agent's
        `phrases` start from, before a team's additions."""
        return PRESET_WORDS[self.primary]
