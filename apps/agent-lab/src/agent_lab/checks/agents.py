"""The seam between the scenario checks and the agents they play (D-142): an `AgentSource` turns
a suite's `agent` entry into the library's `VoiceAgent`, its tools among it, as the runtime is
handed one, so a play calls exactly the agent a call would. The friend's suites gave their
stand-in tools in the suite file; here an agent's tools are its own (Agent Lab's mock tools, with
the replies their author wrote), so a suite names the agent alone.

`unwired` is the command line's source until Agent Lab's definitions are wired here: it refuses
every entry before anything is sent, so a run never plays an agent it cannot build. A test gives
its own source, of library agents built directly.
"""

from __future__ import annotations

from typing import Protocol

from t2_agentic_voice import VoiceAgent
from t2_agentic_voice.evals import run_refused


class AgentSource(Protocol):
    """Builds the agent a suite's `agent` entry names, with no IO but reading its definition;
    raises a T2VoiceError (an `InvalidRequestError` from `run_refused`) for one it cannot
    build."""

    def __call__(self, entry: str) -> VoiceAgent: ...


def unwired(entry: str) -> VoiceAgent:
    """The command line's source while none is wired: every entry refused."""
    raise run_refused(
        "no agent source is wired to build the suite's agent",
        "give `RunParts(agents=...)` a source of Agent Lab's agents",
    )
