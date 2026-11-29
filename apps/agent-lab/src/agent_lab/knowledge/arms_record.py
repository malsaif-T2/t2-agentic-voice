"""K1's model queries, recorded once (plan 013's K1, *Metrics*; `poe lab-knowledge --record`,
whose run is arms_record_run.py's): every question of the set put to the set's recording agent
as the one turn of a call of its own, and the searches the model made in it kept, the first of
them the query the arms search (arms_args.py's `--queries`).

- **The agent** (`recording_agent`): the set's `AGENT_FILE`, frozen with it (its instructions
  and languages, no other tool, the set's three groups ticked), built by `compose` as a saved
  agent is, with its search of documents (tool.py) over those it is given (base.py's
  `IndexDocuments` over the set's index, on arm H-local); the run holds its calls at the lab's
  profile (voice_profile.py: gpt-oss-120b at effort high, D-145; the model's own progress line,
  so `line_for_caller` among each read tool's parameters, D-147) and in its Arabic register.
- **A call** (`asked`): the library's `TextCall`, text only and untraced, in the question's
  language (`LANGUAGES`), the question said once the greeting has played and the reply settled
  within `SETTLE_S` of the call's clock; the turn's `search_documents` calls' queries, in the
  order the model made them (none: a no-search question). The fake speech plays at
  `CHARS_PER_SECOND`, since nothing here is timed.
- **A failure** (`recorded`): a call that raised, or a turn with no search whose model request
  failed after every send (the paced model's `failures`), is put again in a new call after each
  of arms_pass.py's `WAITS`, then left out and listed; a run stopped by the cap or the key's day
  stops before its next question. The requests themselves are paced and sent again on a 429 or
  a 5xx by the library's `PacedChat` (arms_record_run.py).
- **Nothing of a question is logged**: progress by counts alone. The file (`recording_file`)
  holds every side's queries, held-out's among them, which the arms' runner alone reads.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from t2_agentic_voice import ProviderError, VoiceAgent, VoiceSettings, get_logger
from t2_agentic_voice.evals import CapReachedError, DailyLimitError, TextCall, TextTurn
from t2_agentic_voice.ports import ChatModel

from agent_lab.checks.agents import CHECK_ID
from agent_lab.checks.play import ClockKind
from agent_lab.compose import Wiring, compose
from agent_lab.definition import Definition
from agent_lab.definition_fields import Tag
from agent_lab.knowledge.arms_pass import WAITS
from agent_lab.knowledge.eval_set import Language, Question
from agent_lab.knowledge.tool import NAME, Documents

__all__ = [
    "AGENT_FILE",
    "CHARS_PER_SECOND",
    "LANGUAGES",
    "SETTLE_S",
    "Recording",
    "asked",
    "recorded",
    "recording_agent",
    "recording_file",
]

log = get_logger(__name__)

# The recording agent, in the set's folder.
AGENT_FILE: Final = "recording.agent.json"
# Each question's call's language, by the question's: the agent's one Arabic for both registers.
LANGUAGES: Final[Mapping[Language, Tag]] = {"saudi": "ar-SA", "msa": "ar-SA", "english": "en"}
CHARS_PER_SECOND: Final = 1000.0
STEP_S: Final = 0.1
SETTLE_S: Final = 60.0
# Progress is logged after this many questions.
_EVERY: Final = 10


@dataclass(frozen=True)
class Recording:
    """What a recording found: each question's searches by its id (empty: no search), the
    questions left out by a failure, and whether the cap or the key's day stopped it."""

    queries: dict[str, tuple[str, ...]]
    failed: tuple[str, ...]
    stopped: bool


def recording_agent(definition: Definition, documents: Documents) -> VoiceAgent:
    """The recording agent of `definition`, its search over `documents`; compose.py's
    ComposeError for one the library refuses."""
    return compose(definition, agent_id=CHECK_ID, revision=0, wiring=Wiring(documents=documents))


def searches_of(turn: TextTurn) -> tuple[str, ...]:
    """The queries of `turn`'s searches of the documents, in order."""
    found = []
    for call in turn.tool_calls:
        query = call.arguments.get("query")
        if call.tool == NAME and isinstance(query, str) and query.strip():
            found.append(query)
    return tuple(found)


async def asked(
    agent: VoiceAgent,
    question: Question,
    *,
    llm: ChatModel,
    settings: VoiceSettings,
    failures: Callable[[], int],
    clock: ClockKind = "system",
) -> tuple[str, ...] | None:
    """The searches the model made for `question` in one call (the module's docstring); None
    when the call failed before any search."""
    before = failures()
    searches: tuple[str, ...] = ()
    raised = False
    try:
        async with TextCall(
            agent,
            llm=llm,
            settings=settings,
            language=LANGUAGES[question.language],
            clock=clock,
            chars_per_second=CHARS_PER_SECOND,
        ) as call:
            turn = await call.user(question.text)
            for _ in range(round(SETTLE_S / STEP_S)):
                if turn.fate != "pending":
                    break
                await call.advance(STEP_S)
            searches = searches_of(turn)
    except (ProviderError, CapReachedError, DailyLimitError, AssertionError, TimeoutError):
        raised = True
    if searches:
        return searches
    return None if raised or failures() > before else ()


async def recorded(
    questions: Sequence[Question],
    agent: VoiceAgent,
    *,
    llm: ChatModel,
    settings: VoiceSettings,
    failures: Callable[[], int],
    stopped: Callable[[], bool],
    sleep: Callable[[float], Awaitable[None]],
    clock: ClockKind = "system",
) -> Recording:
    """Each of `questions` put to `agent` once, in order (the module's docstring)."""
    queries: dict[str, tuple[str, ...]] = {}
    failed: list[str] = []
    for done, question in enumerate(questions, 1):
        if stopped():
            break
        found = await asked(
            agent, question, llm=llm, settings=settings, failures=failures, clock=clock
        )
        waits = iter(WAITS)
        while found is None and not stopped() and (wait := next(waits, None)) is not None:
            log.warning("recording_call_failed", wait_s=wait)
            await sleep(wait)
            found = await asked(
                agent, question, llm=llm, settings=settings, failures=failures, clock=clock
            )
        if stopped() and not found:  # the cap or the day may have cut this question's call
            break
        if found is None:
            failed.append(question.id)
        else:
            queries[question.id] = found
        if done % _EVERY == 0 or done == len(questions):
            log.info(
                "recording_progress",
                questions=done,
                of=len(questions),
                no_search=sum(not each for each in queries.values()),
                failed=len(failed),
            )
    return Recording(queries, tuple(failed), stopped())


def recording_file(recording: Recording, about: Mapping[str, object]) -> bytes:
    """The recording's file, UTF-8 with an LF: `about` (the model, its effort, the commit, the
    requests and the cost), whether it is complete, each question's searches by its id
    (`queries`, as arms_args.py's `Recorded` reads it) and the questions left out (`failed`)."""
    data = {
        **about,
        "complete": not recording.failed and not recording.stopped,
        "queries": {name: list(found) for name, found in recording.queries.items()},
        "failed": list(recording.failed),
    }
    return (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
