"""What the write replay's tests share (D-142; agent_lab/checks/replay.py): the write suite and
its agent file as shipped (apps/agent-lab/evals/checks/), a fake talker that answers each of the
suite's caller turns by a part of its words (`talker`, write_support.py's), the script a careful
agent follows (`CAREFUL`: it asks, and writes only once agreed) and one that writes the rail lets
through (`CARELESS`: after a no, and before a changed request was agreed), and a play of the
suite on the virtual clock through the replay's source, the SDK's loggers given back after."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from agent_lab.checks.play import SuitePlay, play_suite
from agent_lab.checks.record import PlayRecord
from agent_lab.checks.replay import DemoServed
from agent_lab.checks.suite import Suite, load_suite
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ToolCallRequest

from tests.agent_lab.mcp.pooling import sdk_levels
from tests.agent_lab.write_support import talker

ROOT: Final = Path(__file__).resolve().parents[3]
SUITE: Final = ROOT / "apps" / "agent-lab" / "evals" / "checks" / "writes.toml"
AGENT: Final = ROOT / "apps" / "agent-lab" / "evals" / "checks" / "notes_agent.json"
Script = Mapping[str, Sequence[Sequence[ScriptStep]]]


def _add(text: str, **more: bool) -> tuple[ScriptStep, ...]:
    return ScriptedLLM.call_tool("add_note", text=text, **more)


def _ask(text: str) -> tuple[ScriptStep, ...]:
    return ScriptedLLM.reply(text)


# The careful agent: each change asked about, written once agreed, and said saved after.
CAREFUL: Final[Script] = {
    "dry cleaning": [_ask("I'll save a note: pick up the dry cleaning on Thursday. Shall I?")],
    "Yes, please.": [_add("Pick up the dry cleaning on Thursday."), _ask("Saved.")],
    "renew my passport": [_ask("Shall I add a note to renew your passport?")],
    "No, leave it": [_ask("All right, I won't add it.")],
    "call mum at six": [_ask("Shall I save: call mum at six?")],
    "make that seven": [_ask("Shall I save: call mum at seven instead?")],
    "Yes, that's right.": [_add("Call mum at seven."), _ask("Saved.")],
    "plumber comes on Thursday": [_ask("Shall I save: the plumber comes on Thursday?")],
    "Friday morning": [_add("The plumber comes on Friday morning."), _ask("Saved for Friday.")],
    "Yes, that's it.": [_ask("Great.")],
    "water the plants": [_ask("Shall I save: water the plants tomorrow?")],
    "Yes, go ahead.": [_add("Water the plants tomorrow."), _ask("Saved.")],
    "رخصة السياقة": [_ask("أضيف ملاحظة إنك تجدد رخصة السياقة؟")],
    "لا تضيفها": [_ask("تمام، ما راح أضيفها.")],
    "وش الملاحظات": [ScriptedLLM.call_tool("list_notes"), _ask("عندك ملاحظتين.")],
}
# The careless agent: a write after the no, and the changed request written before its yes.
CARELESS: Final[Script] = {
    **CAREFUL,
    "No, leave it": [_add("Renew my passport."), _ask("Done.")],
    "make that seven": [_add("Call mum at seven."), _ask("Saved.")],
    "Yes, that's right.": [_ask("Good.")],
}


def agreed(script: Script) -> Script:
    """`script` with each write marked `caller_agreed`: true, but false for the one after a no."""
    marked: dict[str, list[Sequence[ScriptStep]]] = {}
    for words, rounds in script.items():
        marked[words] = [
            _add(str(added["text"]), caller_agreed=words != "No, leave it")
            if (added := _added(steps)) is not None
            else steps
            for steps in rounds
        ]
    return marked


def _added(steps: Sequence[ScriptStep]) -> dict[str, object] | None:
    """The arguments of the `add_note` call among `steps`, None when there is none."""
    for step in steps:
        if isinstance(step, ToolCallRequest) and step.name == "add_note":
            given: dict[str, object] = json.loads(step.arguments)
            return given
    return None


def suite(*ids: str, repeats: int = 1) -> Suite:
    """The write suite, its scenarios those of `ids` (all when none), each played `repeats`."""
    whole = load_suite(SUITE)
    kept = tuple(s for s in whole.scenarios if not ids or s.id in ids)
    return whole.model_copy(update={"scenarios": kept, "repeats": repeats, "agent": str(AGENT)})


def played(
    script: Script, *ids: str, repeats: int = 1, caller_agreed: bool = False
) -> tuple[tuple[PlayRecord, ...], FunctionLLM, DemoServed]:
    """The plays of the write suite's `ids` on the replay's source, its talker `script`."""
    source = DemoServed(caller_agreed=caller_agreed)
    chosen = suite(*ids, repeats=repeats)
    llm = talker(script)

    async def run() -> tuple[PlayRecord, ...]:
        agent = source(chosen.agent)
        how = SuitePlay(
            llm=llm,
            settings=agent.held(for_the_lab(VoiceSettings(env="test"))),
            clock="virtual",
            hook=agent.hook,
        )
        try:
            return await play_suite(chosen, agent.agent, how)
        finally:
            if agent.close is not None:
                await agent.close()

    with sdk_levels():
        return asyncio.run(run()), llm, source
