"""The declaration of a use case: the agent a team declares and the languages its calls are held
in (the design's 4.3 and 5.2), frozen, with no IO.

An agent has a name, its languages, its pronunciation map and the words its interruption rule
reads (`phrases`, domain/words.py). With no instructions, the voice session answers in echo mode
(`session.mode`): each turn is said back, after a fixed frame in the turn's language,
«سمعتك تقول: …» or "I heard: …" (plan 003, Q3), so an echo agent stays a team's first audio
check. The talker's parts, all optional (domain/talker_declaration.py), are its instructions,
its tools, its vocabulary and its version; an agent that declares instructions runs the talker
(plan 006). Each language (domain/declared_language.py) is built from its preset, which gives
it its tag, its frame and a text for each notice the caller may be told; the team gives its
greeting, the phrase that opens a call, and may give its own notices and the progress lines its
tools name (`ProgressLine`). The
phrases a call speaks as written (domain/fixed_phrases.py) are synthesized once, at the
runtime's start, and played from the phrase cache.

A phrase (a greeting, the frame, a notice, a spoken form) says something, on one line, and holds
no character a reader cannot see but the no-break spaces, the joiners and the direction marks
that pasted text often carries (domain/text/invisible.py). A declaration the library cannot run
with is a ConfigurationError naming the field, with a FIX line (the design's 4.2), and never the
value it refused, however it is built: through a preset, the constructor, `model_validate` or
`model_validate_json` (a text that is not JSON included), and on a subclass of `Language` too;
only assigning to a built agent or language raises pydantic's ValidationError, as for every
frozen model. How it fails, and each field's FIX, is declaration_errors.py's.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import timedelta, timezone
from typing import Annotated, Literal, Self, final

from pydantic import (
    BeforeValidator,
    Field,
    PlainValidator,
    TypeAdapter,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.board import Board, a_board, board_needs_a_talker
from t2_agentic_voice.domain.brain_declaration import a_brain, brain_alone
from t2_agentic_voice.domain.brain_lines import with_waiting_lines
from t2_agentic_voice.domain.declaration_errors import Declared

# A language is apart, each module within the size a module may have (ARCH-SIZE); its names are
# given here too, where they were.
from t2_agentic_voice.domain.declared_language import NOTICE_KINDS as NOTICE_KINDS
from t2_agentic_voice.domain.declared_language import SPOKEN_NOTICES as SPOKEN_NOTICES
from t2_agentic_voice.domain.declared_language import Language as Language
from t2_agentic_voice.domain.declared_language import NoticeKind as NoticeKind
from t2_agentic_voice.domain.declared_phrases import DeclaredPronunciations
from t2_agentic_voice.domain.ports.brain import Brain, BrainFunction
from t2_agentic_voice.domain.talker_declaration import (
    DeclaredTool,
    Instructions,
    Vocabulary,
    a_tool,
    a_vocabulary,
    instructions_for,
    tools_for,
)
from t2_agentic_voice.domain.words import Phrases

# An agent's name: it names the agent's folder under `storage.var_dir` and its traces, so it is
# a lowercase word, with hyphens.
AGENT_NAME = re.compile(r"[a-z][a-z0-9-]{0,63}")
# The names Windows keeps for its devices, which no folder can take (CPython 3.12's `pathlib`
# lists the same, `_WIN_RESERVED_NAMES`); the owner develops on Windows (plan 003's review).
# How an offset given as an ISO 8601 duration is read (lax: only from a text).
_DURATION = TypeAdapter(timedelta)
# The farthest a time zone is from UTC, behind it and ahead of it: the world's span.
_MOST_OFFSET = (timedelta(hours=12), timedelta(hours=14))
_DEVICES = frozenset(
    {"con", "prn", "aux", "nul", *(f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10))}
)


def _offset_of(value: object) -> object:
    """`value`'s offset from UTC when it is a fixed `datetime.timezone`, or an ISO 8601 duration
    as `model_dump_json` writes one ("PT3H"); any other value as it is, for the field's own check
    (a zone by its name, which needs a zone database, is none)."""
    if isinstance(value, timezone):
        return value.utcoffset(None)
    if isinstance(value, str) and value.removeprefix("-").startswith("P"):
        try:
            return _DURATION.validate_python(value)
        except ValidationError:
            raise ValueError("the time zone is not a duration") from None
    return value


def _a_language(value: object) -> object:
    """`value` when it may be a `Language`: one built, or the fields of one."""
    if not isinstance(value, Language | Mapping):
        raise ValueError("an item is not a language")
    return value


@final
class VoiceAgent(Declared):
    """A use case, as a team declares it: its `name`; the `languages` its calls are held in, the
    first a call's when nothing picks another (`call_language`); and `pronounce`, its
    pronunciation map (the design's 4.3): each written form, as a text holds it, to how each
    language says it, keyed by the language's primary code (`ar` for both Arabic presets, `en`),
    as `pronounce={"LT-": {"ar": ..., "en": "L T"}}`, which the `languages` facade's
    `pronounce` applies; and `phrases`, the words its interruption rule reads
    (domain/words.py), the presets' unless the team extends them. The talker's parts, each
    optional (domain/talker_declaration.py): `instructions`, one text, one per language tag for
    each language, or written per day (D-135); `tools`, each name once, each progress line in every
    language, an action's texts in every language too; `vocabulary`, the product terms for the
    Whisper prompt; `version`, stamped on its traces; `ask_on_uncertain_overlaps`, whether a
    chat model decides the short overlaps of two or more words the rule would let go on (D-069;
    False, so an agent that does not ask for it, and any test script, sees no new request); and
    `ask_on_unlisted_answers`, whether a chat model judges an answer to an action's read-back
    that the yes rule's lists leave unplaced, within the rule's rails (D-082; False, likewise);
    and `time_zone`, its fixed offset from UTC (a `timedelta`, or a `datetime.timezone` of one;
    UTC unless given), whose date the talker's prompt says as "Today is"; `framing`, how its
    talker's prompt opens (D-141): "support" (the default) as "You are the voice of a support
    call.", or "general" as "You speak with the caller on a voice call.", for an agent that is
    no support desk (a tutor, a game), its "I cannot" kept for what needs a tool it lacks, every
    other rule kept (agent/prompt.py); and
    `instructions_as_evidence`, whether its own instructions count as evidence for the output
    guard's rule on numbers (False; on, a phone number or a price its team wrote in them is
    said, a `Dated` function's as it writes them for the call's day: agent/speech_guard.py).
    Or, in place of the talker's parts, a `brain` (D-150): a team's own agent, a `TeamAgent` or
    an async function (domain/ports/brain.py), which then writes every word the agent says and
    stands alone, with no `instructions` and no `tools`; each of its languages then has the
    waiting lines its brain's talker says while their agent works, the library's wording of each
    its team gave none of (domain/brain_lines.py); and `while_waiting` (D-158), what answers the
    caller's new words while their agent works: "lines" (the default, D-150's restart: new words
    cancel their run and start it again, joined, and only waiting lines are said) or "talker"
    (our own talker answers them, on the call's chat model, while their run goes on;
    agent/waiting_talker.py), which needs a brain. Or `board` (plan 020), beside the
    instructions: a function giving the app's note on what its worker is doing, read afresh for
    every turn of the talker's, for an app that puts our talker in front of a slow worker
    (domain/board.py). It runs the talker when it declares instructions or a brain (`talks`).
    Frozen, with no IO; built once and handed to the runtime."""

    name: str
    # Given as any sequence (a list, as the design writes it), kept as a tuple.
    languages: Sequence[Annotated[Language, BeforeValidator(_a_language)]]
    pronounce: DeclaredPronunciations = Field(default_factory=dict, validate_default=True)
    phrases: Phrases = Field(default_factory=Phrases.defaults)
    instructions: Instructions | None = None
    tools: Sequence[Annotated[DeclaredTool, PlainValidator(a_tool)]] = ()
    vocabulary: Annotated[Vocabulary, BeforeValidator(a_vocabulary)] = Vocabulary()
    version: str | None = Field(default=None, pattern=r"^[\x21-\x7e]{1,64}$")
    ask_on_uncertain_overlaps: bool = False
    ask_on_unlisted_answers: bool = False
    time_zone: Annotated[timedelta, BeforeValidator(_offset_of), Field(strict=True)] = timedelta(0)
    framing: Literal["support", "general"] = "support"
    instructions_as_evidence: bool = False
    brain: Annotated[Brain | BrainFunction | None, PlainValidator(a_brain)] = None
    while_waiting: Literal["lines", "talker"] = "lines"
    board: Annotated[Board | None, PlainValidator(a_board)] = None

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not AGENT_NAME.fullmatch(value):
            raise ValueError(
                "the name names the agent's folder and its traces, so it is a lowercase word of "
                "up to 64 characters"
            )
        if value in _DEVICES:
            raise ValueError(
                "the name is one Windows keeps for a device (con, prn, aux, nul, com1 to com9, "
                "lpt1 to lpt9), so no folder can take it"
            )
        return value

    @field_validator("languages")
    @classmethod
    def _spoken(cls, value: Sequence[Language]) -> tuple[Language, ...]:
        tags = [language.tag for language in value]
        if not tags or len(set(tags)) != len(tags):
            raise ValueError("an agent speaks at least one language, each once")
        return tuple(value)

    @field_validator("instructions")
    @classmethod
    def _instructed(cls, value: Instructions | None, info: ValidationInfo) -> Instructions | None:
        return instructions_for(value, [each.tag for each in info.data.get("languages", ())])

    @field_validator("tools")
    @classmethod
    def _tooled(cls, value: Sequence[DeclaredTool], info: ValidationInfo) -> Sequence[DeclaredTool]:
        lines = {each.tag: each.progress for each in info.data.get("languages", ())}
        return tools_for(value, lines)

    @field_validator("brain")
    @classmethod
    def _alone(
        cls, value: Brain | BrainFunction | None, info: ValidationInfo
    ) -> Brain | BrainFunction | None:
        brain_alone(value, info.data)
        return value

    @field_validator("while_waiting")
    @classmethod
    def _waits_on_a_brain(cls, value: str, info: ValidationInfo) -> str:
        if value == "talker" and info.data.get("brain") is None:
            raise ValueError("our talker answers while a team's agent works, so it needs a brain")
        return value

    @field_validator("board")
    @classmethod
    def _read_by_our_talker(cls, value: Board | None, info: ValidationInfo) -> Board | None:
        instructed = info.data.get("instructions") is not None
        board_needs_a_talker(value, instructed=instructed, brain=info.data.get("brain"))
        return value

    @model_validator(mode="after")
    def _waiting_lines(self) -> Self:
        if self.brain is not None:  # the languages are frozen tuples: set once, as built
            object.__setattr__(self, "languages", with_waiting_lines(self.languages))
        return self

    @field_validator("time_zone")
    @classmethod
    def _zoned(cls, value: timedelta) -> timedelta:
        if not -_MOST_OFFSET[0] <= value <= _MOST_OFFSET[1] or value % timedelta(minutes=1):
            raise ValueError(
                "the time zone is a fixed offset from UTC in whole minutes, from -12:00 to +14:00"
            )
        return value

    @property
    def zone(self) -> timezone:
        """Its time zone, `time_zone` as a `datetime.timezone`."""
        return timezone(self.time_zone)

    @property
    def instructed(self) -> bool:
        """Whether it declares instructions, the library's talker's own."""
        return self.instructions is not None

    @property
    def talks(self) -> bool:
        """Whether its calls run a talker (`session.mode`): it declares instructions, or a brain
        that writes its words (D-150)."""
        return self.instructions is not None or self.brain is not None

    def call_language(self, requested: LanguageTag | None, *, locale: str | None) -> Language:
        """The language a call is held in, fixed when it joins and kept to its end (the echo
        has no other; the talker picks each reply's, agent/language.py): the `requested` tag
        (the caller's pick in the client) when the agent speaks it; else the caller's `locale`
        (a BCP 47 tag, as the join token carries it), matched in any case, its exact tag first,
        then the first of the agent's languages whose primary language is the locale's primary
        subtag (`ar` for both Arabic presets); else the agent's first language."""
        for language in self.languages:
            if language.tag == requested:
                return language
        wanted = (locale or "").casefold()
        primary = wanted.partition("-")[0]
        found = [language for language in self.languages if language.tag.casefold() == wanted]
        found += [language for language in self.languages if language.primary == primary]
        return (found or list(self.languages))[0]
