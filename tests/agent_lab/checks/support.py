"""What the scenario checks' tests share: a clinic agent built directly on the library (a read
tool, `find_slots`, that hangs on the day "hang" until a cut-in cancels it or its timeout ends
it, with a progress line), the agent source that builds it by its entry, the fixture suite in
this folder and the talker's script that plays it, a judge's fake model, turn records built by
hand, and a fake git describing a main checkout with a linked worktree in it (as the flight
run's tests describe one)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence
from pathlib import Path

from agent_lab.checks.agents import PlayedAgent
from agent_lab.checks.record import TurnRecord
from t2_agentic_voice import InvalidRequestError, Language, Tool, VoiceAgent
from t2_agentic_voice.evals import FunctionLLM, GitResult, HeardClause, ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ChatRequest

HERE = Path(__file__).resolve().parent
SUITE = HERE / "clinic_suite.toml"
COMMIT = "a" * 40
SLOTS = {"slots": ["09:00", "11:30"]}


async def find_slots(day: str) -> dict[str, list[str]]:
    """The clinic's free slots on `day`; on "hang", none until cancelled."""
    if day == "hang":
        await asyncio.Event().wait()  # never set: it runs until it is cancelled
    return SLOTS


TOOL = Tool.from_function(
    find_slots,
    description="Find the clinic's free slots on a day.",
    progress="working",
    progress_after_s=1.5,
    timeout_s=8.0,
)
CLINIC = VoiceAgent(
    name="lab-clinic",
    languages=[
        Language.english(greeting="Hello, the clinic here.", progress={"working": "One moment."}),
        Language.saudi_arabic(greeting="هلا، معك العيادة.", progress={"working": "لحظة من فضلك."}),
    ],
    instructions="You book visits at a small clinic, by voice.",
    tools=[TOOL],
)


def agents(entry: str) -> PlayedAgent:
    """The tests' agent source: the clinic by its entry, held in no register, any other
    refused."""
    if entry != "clinic":
        raise InvalidRequestError("The run is refused: no such agent. FIX: name the clinic.")
    return PlayedAgent(CLINIC)


# Each scenario's talker requests in order, by the fixture suite's ids.
SCRIPTS: dict[str, list[tuple[ScriptStep, ...]]] = {
    "finds_slots": [
        ScriptedLLM.call_tool("find_slots", day="monday"),
        ScriptedLLM.reply("Monday has nine and half past eleven. Which one suits you?"),
    ],
    "cut_in_over_a_search": [
        ScriptedLLM.call_tool("find_slots", day="hang"),
        ScriptedLLM.call_tool("find_slots", day="wednesday"),
        ScriptedLLM.reply("Wednesday has nine and half past eleven."),
    ],
    "progress_while_waiting": [
        ScriptedLLM.call_tool("find_slots", day="hang"),
        ScriptedLLM.reply("The search took too long. Shall I try again?"),
    ],
    "talked_over": [
        ScriptedLLM.reply("We open at nine. We close at five. We are shut on Fridays."),
        ScriptedLLM.reply("Saturday we open at ten."),
    ],
    "saudi_caller": [ScriptedLLM.reply("هلا، عندنا الأحد الساعة تسع.")],
}


def script(order: Iterable[str]) -> ScriptedLLM:
    """A talker that plays the scenarios `order` names, one after another."""
    return ScriptedLLM([entry for name in order for entry in SCRIPTS[name]])


def judge(*answers: str) -> FunctionLLM:
    """A judge's model answering `answers` in turn, the last again once they run out."""
    given = list(answers)

    def answer(request: ChatRequest) -> tuple[ScriptStep, ...]:
        return ScriptedLLM.reply(given.pop(0) if len(given) > 1 else given[0])

    return FunctionLLM(answer)


def heard(*texts: str, language: str = "en", phrase: bool = False) -> tuple[HeardClause, ...]:
    """Clauses the caller heard whole."""
    return tuple(
        HeardClause.model_validate(
            {
                "text": t,
                "language": language,
                "fate": "played",
                "played_fraction": 1.0,
                "phrase": phrase,
            }
        )
        for t in texts
    )


def turn(says: str = "Hello.", *clauses: HeardClause, **given: object) -> TurnRecord:
    """A turn record of `clauses`, its other fields given or the defaults."""
    return TurnRecord.model_validate({"says": says, "fate": "answered", "heard": clauses, **given})


class Tree:
    """A main checkout with a linked worktree in it, as a fake git describes them; the
    worktree holds the files `files` gives, at their paths."""

    def __init__(self, root: Path, *, dirty: bool = False) -> None:
        self.main = root / "main"
        self.top = self.main / ".claude" / "worktrees" / "run"
        self.top.mkdir(parents=True)
        (self.main / "var" / "runs").mkdir(parents=True)
        self.dirty = dirty
        self.commands: list[Sequence[str]] = []

    def put(self, path: Path, text: str) -> Path:
        target = self.top / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
        return target

    def git(self, args: Sequence[str], cwd: Path) -> GitResult:
        self.commands.append(tuple(args))
        if "--show-toplevel" in args:
            inside = cwd.resolve().is_relative_to(self.top.resolve())
            return GitResult(0, f"{self.top if inside else self.main}\n")
        if args[0] == "worktree":
            return GitResult(0, f"worktree {self.main}\0HEAD x\0\0worktree {self.top}\0HEAD x\0\0")
        if "HEAD" in args:
            return GitResult(0, COMMIT + "\n")
        if "status" in args:
            return GitResult(0, " M x\0" if self.dirty else "")
        if args[0] == "check-ignore":
            ignored = Path(args[-1]).is_relative_to((self.main / "var").resolve())
            return GitResult(0 if ignored else 1, "")
        raise AssertionError(f"an unexpected git command: {args}")

    def out(self, name: str = "lab-1") -> Path:
        return self.main / "var" / "runs" / name
