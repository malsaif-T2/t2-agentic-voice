"""How the help desk's approval step is spoken: the team's `on_pause` (D-150).

LangChain's `HumanInTheLoopMiddleware` pauses their agent before `create_ticket` with a request
that lists the tool and its arguments, a shape the voice layer cannot say by itself, so it hands
the request to the team's `on_pause`. `ticket_approval(judge)` makes that hook:
- **The line.** The pending ticket said in plain words, then the question: in Arabic when the
  summary is written in Arabic letters, else in English (the prompt asks for the summary in the
  caller's language).
- **The answer.** The caller's next words, as heard, go to `judge`, the example's own chat
  model, which says whether they agreed. Agreed: every ticket asked is approved. Anything else,
  a judge that fails among it: each is rejected with the caller's words as the message, so their
  agent reads what the caller said instead ("no, make it about the printer") and goes on from
  there. The hook's answer is a plain function the call waits on, so the judge's request is a
  blocking one: app.py gives it a short timeout and no retry.
- A request it does not know (no `create_ticket`, or a shape it cannot read) gets None: the
  voice layer then says its own fixed line and closes the pause.

Whether the caller agreed is the team's own rule: the voice layer has no yes rule for a team's
agent. This team asks a model, never a list of words.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from langchain.chat_models import BaseChatModel
from langchain.messages import HumanMessage, SystemMessage
from t2_agentic_voice import PauseVoice, get_logger

from team_agent_example.helpdesk import CREATE_TICKET

log = get_logger(__name__)

# What the judge is asked, about the question the caller heard.
JUDGE: Final = (
    "On a phone call, the caller was asked: {question} Below is what they answered, as "
    "speech-to-text heard it. Did they clearly agree to go ahead? Reply in English with one word, "
    "yes or no, whatever language they answered in. A refusal, a change, a question or a doubt "
    "is no."
)


def _arabic(text: str) -> bool:
    return any("؀" <= each <= "ۿ" for each in text)


def _summaries(value: object) -> list[str] | None:
    """The summaries of the tickets a pause asks to open, or None when it asks anything else."""
    if not isinstance(value, Mapping):
        return None
    asked = value.get("action_requests")
    if not isinstance(asked, Sequence) or not asked:
        return None
    summaries: list[str] = []
    for each in asked:
        if not isinstance(each, Mapping) or each.get("name") != CREATE_TICKET:
            return None
        args = each.get("args")
        summary = args.get("summary") if isinstance(args, Mapping) else None
        if not isinstance(summary, str):
            return None
        summaries.append(summary.strip().rstrip(".") or "your problem")
    return summaries


def question(summaries: Sequence[str]) -> str:
    """The line that asks the caller to confirm the tickets about `summaries`."""
    if _arabic(" ".join(summaries)):
        # "baftaH lak tadhkara bikhuSuuS: ... aftaHha?": I'll open you a ticket about: ...
        # Shall I open it?
        return f"بفتح لك تذكرة بخصوص: {' و'.join(summaries)}. أفتحها؟"
    return f"I'll open a ticket about: {' and '.join(summaries)}. Shall I go ahead?"


def agreed(judge: BaseChatModel, line: str, words: str) -> bool:
    """Whether `words`, said after `line`, agree, as `judge` reads them; no when it fails."""
    try:
        said = judge.invoke([SystemMessage(JUDGE.format(question=line)), HumanMessage(words)])
    except Exception as error:  # any failure of the model's request counts as no
        log.warning("ticket_judge_failed", error=type(error).__name__)
        return False
    verdict = said.text.strip().split(maxsplit=1)
    return bool(verdict) and verdict[0].strip(".,!").casefold() == "yes"


def ticket_approval(judge: BaseChatModel) -> Callable[[object], PauseVoice | None]:
    """The team's `on_pause` for the help desk's approval step (the module's docstring)."""

    def on_pause(value: object) -> PauseVoice | None:
        summaries = _summaries(value)
        if summaries is None:
            return None
        line = question(summaries)

        # The example team's own rule (D-150): its model decides whether the caller agreed.
        def answer(words: str) -> object:
            if agreed(judge, line, words):
                return {"decisions": [{"type": "approve"} for _ in summaries]}
            return {"decisions": [{"type": "reject", "message": words} for _ in summaries]}

        return PauseVoice(line=line, answer=answer)

    return on_pause
