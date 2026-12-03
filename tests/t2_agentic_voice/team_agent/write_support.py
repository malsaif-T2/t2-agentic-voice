"""What the tests of writes and pauses after a restart share (plan 015, track A; D-152).

- **`Minded`** is a `FakeAgent` whose model call is chosen by a rule over the messages it is
  shown, as a model reads its thread, not by how many calls came before. So a test sees whether
  their agent was shown the caller's earlier words again (a roll back) or the thread as it was
  (a kept one), whatever ran in between. Its calls are recorded and its tools named as
  `FakeAgent`'s are.
- **The rules**: `until_answered`, a model that calls a tool until its thread holds a tool's
  result, then answers (a "Stopped" result included: it was told to check); `by_words`, a model
  whose reply is chosen by the words of the newest human message.
- **`repairs`**: the repair's log lines a test caught, in order.
- **`without_starts`**: a graph's stream with the start parts of the steps named left out, as
  when a cut lands before they reach us.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from typing import Any

import pytest
from langchain_core.messages import BaseMessage

from tests.t2_agentic_voice.team_agent.fake_agent import FakeAgent, FakeCall, FakeReply

type Rule = Callable[[Sequence[BaseMessage]], FakeReply | str]
# The repair's log lines (adapters/langgraph_repair.py).
REPAIRS = ("team_agent_thread_kept", "team_agent_rolled_back")


class Minded(FakeAgent):
    """A fake agent whose model call `rule` chooses (the module's docstring)."""

    def __init__(self, rule: Rule, **options: Any) -> None:
        super().__init__(["(chosen by the rule)"], **options)
        self._rule = rule

    def take(self, messages: Sequence[BaseMessage]) -> tuple[int, FakeReply]:
        number, _ = super().take(messages)
        chosen = self._rule(messages)
        return number, chosen if isinstance(chosen, FakeReply) else FakeReply(text=chosen)


def until_answered(call: FakeCall, then: str | None = None) -> Rule:
    """A model that makes `call` until its messages hold a tool's result, then says `then`, or
    the last result's text when `then` is None."""

    def rule(messages: Sequence[BaseMessage]) -> FakeReply | str:
        results = [each for each in messages if each.type == "tool"]
        if not results:
            return FakeReply(calls=(call,))
        return then if then is not None else results[-1].text

    return rule


def by_words(choices: Mapping[str, FakeReply | str], otherwise: FakeReply | str) -> Rule:
    """A model whose reply is the first of `choices` whose key is in the newest human message's
    words (lowercased), else `otherwise`."""

    def rule(messages: Sequence[BaseMessage]) -> FakeReply | str:
        humans = [each.text.lower() for each in messages if each.type == "human"]
        newest = humans[-1] if humans else ""
        return next((reply for key, reply in choices.items() if key in newest), otherwise)

    return rule


def repairs(caplog: pytest.LogCaptureFixture) -> list[str]:
    """The repair's log lines `caplog` caught, in order."""
    return [each.getMessage() for each in caplog.records if each.getMessage() in REPAIRS]


def without_starts(call: Any, *names: str) -> None:
    """Leave out of the call's stream the `tasks` parts that start the steps `names`."""
    astream = call._graph.astream

    def lossy(given: Any, config: Any, **options: Any) -> AsyncIterator[Any]:
        async def parts() -> AsyncIterator[Any]:
            async for part in astream(given, config, **options):
                data = part["data"] if part["type"] == "tasks" else None
                if not (isinstance(data, Mapping) and "input" in data and data["name"] in names):
                    yield part

        return parts()

    call._graph.astream = lossy
