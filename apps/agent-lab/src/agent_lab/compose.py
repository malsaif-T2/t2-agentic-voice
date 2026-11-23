"""The library's `VoiceAgent` built from a saved agent's definition (D-142), with no IO, so every
saved agent is rebuilt at start whatever its tools' servers are doing.

- **Named** by its id, an agent name and an offer id at once (`lab-` and 8 lowercase letters and
  digits), its `version` `r<revision>`, stamped on its traces.
- **Opened as a general agent** (`framing` "general", D-141), not as a support call; its own
  instructions asked to be evidence for the output guard's rule on numbers
  (`instructions_as_evidence`), since the user wrote them, which the library reads from a text
  and never from instructions written for the day (agent/speech_guard.py), so with the calendar
  a number the user wrote is not evidence; a short overlap is judged by a model
  (`ask_on_uncertain_overlaps`, D-069); "Today is" in Riyadh (`TIME_ZONE`, +03:00), the day its
  instructions' calendar is written for.
- **Each language** from its preset, with its greeting and Agent Lab's own progress line
  (mock_tools.py's `WORKING`), three wordings said in turn (`WORKING_WORDINGS`, the owner's "Use
  the drafts" of 2026-11-23).
- **Its instructions** written for the day (the library's `Dated` kind, D-135; dated.py): the
  calendar of the prompt's day in the reply's language, written once a day and kept, so a request
  pays a lookup; then the instructions as the user wrote them, then, for a Saudi Arabic reply,
  the flight app's Najdi line (`NAJDI`, copied from its alpha's instructions, TD-167), and for an
  English one the other half of that pair, its "plain, warm English" (`PLAIN_ENGLISH`): G12's
  replay of 2026-11-23 had the clinic and the order desk, held "saudi", answer an English
  follow-up to an Arabic read in Arabic in 6 of 6 plays, their English prompt naming English only
  in the library's section and end line, while the flight line's, which has the line, was 0 of 6
  wrong on that shape in D-139's replay; then one
  line of Agent Lab's (`tools_line`): the tools it has, by name, and that it has no others, since
  a model told of a tool it lacks writes a call the provider refuses; for an agent of one
  language, last, its one-language line (`ONE_LANGUAGE`): it answers in that language whatever
  the caller speaks, as the page's note says ("Pick one language for an agent that always
  answers in it."). G12's replay of 2026-11-23 had an English-only agent write Arabic to an
  Arabic caller on 3 of 15 turns (one-ar-SA: 0 of 15), so the rule added this line (plan 012's
  G12).
- **Its tools**: each mock tool made a library `Tool` (mock_tools.py).

`register_of` gives the Arabic its calls are held in, whatever the caller speaks (the owner's
answer of 2026-11-23: one Arabic an agent): Saudi Najdi for `ar-SA`, MSA for `ar`. A definition
the library still refuses is a `ComposeError` naming the tool at fault (`tools[i]`) or the whole
definition (""), never a value.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from datetime import timedelta
from typing import Final, Literal

from pydantic import ValidationError
from t2_agentic_voice import ConfigurationError, Language, Tool, VoiceAgent

from agent_lab.dated import dated
from agent_lab.definition import Definition, Tag
from agent_lab.mock_tools import WORKING, Sleep, mock_tool

__all__ = [
    "NAJDI",
    "ONE_LANGUAGE",
    "PLAIN_ENGLISH",
    "TIME_ZONE",
    "WORKING_WORDINGS",
    "ComposeError",
    "Register",
    "compose",
    "register_of",
    "tools_line",
]

# The Arabic register a call is held in.
Register = Literal["saudi", "msa"]
REGISTERS: Final[Mapping[Tag, Register]] = {"ar-SA": "saudi", "ar": "msa"}
TIME_ZONE: Final = timedelta(hours=3)
# The progress line's wordings in each language, said in turn: lahza min fadlak, khallni ashoof,
# thawani bas; lahza min fadlak, da'ni atahaqqaq, thawanin faqat.
WORKING_WORDINGS: Final[Mapping[Tag, tuple[str, ...]]] = {
    "ar-SA": ("لحظة من فضلك.", "خلني أشوف.", "ثواني بس."),
    "ar": ("لحظة من فضلك.", "دعني أتحقق.", "ثوانٍ فقط."),
    "en": ("One moment.", "Let me check.", "Just a second."),
}
NAJDI: Final = (
    "In Saudi Arabic, talk as a friendly person from Riyadh does on the phone: Najdi, in the "
    "everyday words and natural phrasing a Najdi speaker uses, never formal Arabic, and never "
    "English carried word for word into Arabic or spelled in Arabic letters."
)
PLAIN_ENGLISH: Final = (
    "Talk as a friendly person does on the phone: plain, warm English, in everyday words."
)
# How a reply in each language is spoken, after the user's instructions (the module's docstring).
_MANNER: Final[Mapping[Tag, str]] = {"ar-SA": NAJDI, "en": PLAIN_ENGLISH}
# The last line of an agent of one language (the module's docstring), by that language; its
# Arabic register is left to the Najdi line and the library's held section.
_ONE: Final = (
    "You speak only {name}: answer in {name} in every reply of the call, whatever language the "
    "caller speaks."
)
ONE_LANGUAGE: Final[Mapping[Tag, str]] = {
    "ar-SA": _ONE.format(name="Arabic"),
    "ar": _ONE.format(name="Arabic"),
    "en": _ONE.format(name="English"),
}
_PRESETS: Final[Mapping[Tag, Callable[..., Language]]] = {
    "ar-SA": Language.saudi_arabic,
    "ar": Language.arabic,
    "en": Language.english,
}
_NOT_BUILT: Final = "The library cannot build an agent from this: change it and check again."


class ComposeError(Exception):
    """A definition the library refuses: the `field` at fault (`tools[i]`, or "" for the whole
    definition), and our words for it (`message`), which never hold a value."""

    def __init__(self, field: str) -> None:
        super().__init__(_NOT_BUILT)
        self.field, self.message = field, _NOT_BUILT


def register_of(definition: Definition) -> Register | None:
    """The Arabic register `definition`'s calls are held in; None for an agent with no Arabic."""
    found = [REGISTERS[tag] for tag in definition.languages if tag in REGISTERS]
    return found[0] if found else None


def tools_line(names: Sequence[str]) -> str:
    """The line that tells the model its tools by name, and that it has no others."""
    if not names:
        return "You have no tools."
    if len(names) == 1:
        return f"Your one tool is {names[0]}; you have no others."
    return f"Your tools are {', '.join(names[:-1])} and {names[-1]}; you have no others."


def compose(
    definition: Definition, *, agent_id: str, revision: int, sleep: Sleep = asyncio.sleep
) -> VoiceAgent:
    """The agent `definition` declares, saved as `agent_id` at `revision` (the module's
    docstring), its mock tools' delays waited by `sleep`; a ComposeError naming the field the
    library refuses."""
    tools: list[Tool] = []
    for index, mock in enumerate(definition.tools):
        try:
            tools.append(mock_tool(mock, sleep=sleep))
        except (ConfigurationError, ValidationError):
            raise ComposeError(f"tools[{index}]") from None
    line = tools_line([tool.name for tool in tools])
    try:
        return VoiceAgent(
            name=agent_id,
            version=f"r{revision}",
            languages=[_language(definition, tag) for tag in definition.languages],
            instructions=dated({tag: _told(definition, tag, line) for tag in definition.languages}),
            tools=tools,
            ask_on_uncertain_overlaps=True,
            time_zone=TIME_ZONE,
            framing="general",
            instructions_as_evidence=True,
        )
    except (ConfigurationError, ValidationError):
        raise ComposeError("") from None


def _language(definition: Definition, tag: Tag) -> Language:
    """`tag`'s preset, with the agent's greeting and the progress line's wordings."""
    progress = {WORKING: WORKING_WORDINGS[tag]}
    return _PRESETS[tag](greeting=definition.greetings[tag], progress=progress)


def _told(definition: Definition, tag: Tag, line: str) -> str:
    """The instructions of a reply in `tag`, after the day's calendar (dated.py): the user's, the
    Najdi line for Saudi Arabic or the English line for English, the tools line, then for an agent
    of one language its one-language line."""
    manner = [_MANNER[tag]] if tag in _MANNER else []
    alone = [ONE_LANGUAGE[tag]] if len(definition.languages) == 1 else []
    return "\n\n".join([definition.instructions.rstrip(), *manner, line, *alone])
