"""The seam between the scenario checks and the agents they play (D-142): an `AgentSource` turns
a suite's `agent` entry into the library's `VoiceAgent`, its tools among it, and the Arabic
register its calls are held in (`PlayedAgent`), so a play calls exactly the agent a call would.
The friend's suites gave their stand-in tools in the suite file; here an agent's tools are its own
(Agent Lab's mock tools, with the replies their author wrote), so a suite names the agent alone.

`lab_agent` is the command line's source, Agent Lab's agents:

- **The entry** is a shipped example's slug (examples.py), else the path of an exported agent's
  file (absolute, or from the working folder), read as JSON through definition_format.py's
  `upgraded_text`, as an import reads one.
- **Built** as a saved agent is (compose.py's `compose`), under `CHECK_ID`, an agent name as a
  saved one's id is, at revision 0; its mock tools' delays waited on the system's clock, so a play
  on the virtual clock takes an agent whose tools wait 0 s.
- **Its register** (compose.py's `register_of`): a call of an agent with Arabic is held in it, as
  `CallAgents.put(agent, register=...)` holds every call of a saved agent (D-141), so a play's
  settings hold it too (`words.fixed_register`, `PlayedAgent.held`): Saudi Najdi for `ar-SA`, MSA
  for `ar`, whatever the caller speaks.
- **Its hook** (play.py's `PlayHook`) and what closes what it opened (`close`): none for
  `lab_agent`; the write replay's source (replay.py) gives both.
- **Refused before anything is sent** (`run_refused`, exit 2): an entry that names no example and
  no file that can be read, a file that is not a definition (its `FormatError`, or pydantic's
  ValidationError by the paths at fault, check.py's `problems`), and a definition the library
  refuses (its `ComposeError`); each message in our words, never a value.

A test gives its own source, of library agents built directly.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

from pydantic import ValidationError
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import run_refused

from agent_lab.check import problems
from agent_lab.checks.play import PlayHook
from agent_lab.compose import ComposeError, Register, compose, register_of
from agent_lab.definition import Definition
from agent_lab.definition_format import FormatError, upgraded_text
from agent_lab.examples import SLUGS, example

__all__ = ["CHECK_ID", "AgentSource", "PlayedAgent", "definition_of", "lab_agent"]

# The id a played agent is built under: an agent name, as a saved agent's id is (store.py's ID).
CHECK_ID: Final = "lab-check000"
_FIX_FILE: Final = "check the agent on Agent Lab's page, fix it there and export it again"


@dataclass(frozen=True)
class PlayedAgent:
    """The agent a suite plays, the Arabic register its calls are held in (None: none), each
    play's hook (None: none), and what closes what its source opened for the run (None:
    nothing)."""

    agent: VoiceAgent
    register: Register | None = None
    hook: PlayHook | None = None
    close: Callable[[], Coroutine[Any, Any, None]] | None = None

    def held(self, settings: VoiceSettings) -> VoiceSettings:
        """`settings` with the call held in the register (`words.fixed_register`), as a call of
        the agent put with it is (D-141); as they are with None."""
        if self.register is None:
            return settings
        words = settings.words.model_copy(update={"fixed_register": self.register})
        return settings.model_copy(update={"words": words})


class AgentSource(Protocol):
    """Builds the agent a suite's `agent` entry names, with no IO but reading its definition;
    raises a T2VoiceError (an `InvalidRequestError` from `run_refused`) for one it cannot
    build."""

    def __call__(self, entry: str) -> PlayedAgent: ...


def lab_agent(entry: str) -> PlayedAgent:
    """Agent Lab's agent of `entry` (the module's docstring): a shipped example's, else an
    exported file's; refused, by `run_refused`, when it cannot be built. Each refusal is raised
    once the error it reads is handled, so it carries none (nor the value that error holds)."""
    found = definition_of(entry)
    try:
        return PlayedAgent(compose(found, agent_id=CHECK_ID, revision=0), register_of(found))
    except ComposeError as error:
        at = _at(error.field)
    raise run_refused(f"the library cannot build the suite's agent{at}", _FIX_FILE)


def definition_of(entry: str) -> Definition:
    """The definition `entry` names (the module's docstring), refused by `run_refused` when its
    file cannot be read or is not a definition."""
    found = _definition(entry)
    if isinstance(found, str):
        raise run_refused(found, _FIX_FILE)
    return found


def _definition(entry: str) -> Definition | str:
    """The definition `entry` names, or why its file is refused, in our words."""
    shipped = example(entry)
    if shipped is not None:
        return shipped.definition
    text: bytes | None = None
    with contextlib.suppress(OSError, ValueError):  # no such file, a folder, a path none opens
        text = Path(entry).read_bytes()
    if text is None:
        raise run_refused(
            "the suite's agent names no shipped example and no agent file that can be read",
            f"name an example ({', '.join(SLUGS)}) or the path of an agent file Agent Lab exported",
        )
    try:
        return upgraded_text(text)
    except FormatError as error:
        return f"the suite's agent file is refused{_at(error.field)}: {error.message.rstrip('.')}"
    except ValidationError as error:
        at = ", ".join(sorted({p.path or "the whole definition" for p in problems(error)}))
        return f"the suite's agent file is refused at {at}"


def _at(field: str) -> str:
    """Where a refusal is, by its field: none for the whole definition."""
    return f" at {field}" if field else ""
