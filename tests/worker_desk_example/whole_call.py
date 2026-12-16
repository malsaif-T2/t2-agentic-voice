"""The whole path of the worker-desk example held in text (`DeskCall`): the library's real session,
talker, tools and output guard (`TextCall`), the example's real desk and tools, and its pretend
worker on a script, all on the call's one clock, the desk looking at the time and hearing the
call's events as its server has it do. Only two things are played: the job's moves, and the talker's
model (`Model`), which does what its prompt asks as plainly as code can: it tells what the note
marks as not told, and gives the tool the test names for the caller's words.

`said` is all the caller heard, so a test can say what was told once, and what never was."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterable, Mapping, Sequence
from types import TracebackType
from typing import Any, Self

from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.core.events import Event
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.evals import FunctionLLM, Pause, ScriptedLLM, TextCall, is_consent_check
from t2_agentic_voice.ports import ChatEvent, ChatRequest
from worker_desk_example.agent import notices, talker
from worker_desk_example.desk import OBSERVED, Desk
from worker_desk_example.profile import with_profile
from worker_desk_example.shapes import Snapshot
from worker_desk_example.words import DEFAULT, Words
from worker_desk_example.worker import Move, PretendWorker, ScriptedPlayer

_UNTOLD = re.compile(r"(?:NOT TOLD YET|NEW, [^:]*): (.*)\]$", re.DOTALL)
# What the guard tells the model of a claim it held back, and of the rest of that answer.
HELD = "the output guard held back"
PROGRESS = "Still on it."
DONE = "Okay, I'm on it."
CHOICE = "Paused. Shall I cancel it, or carry on?"
# The tools with no line of the talker's.
SILENT = {"approve_step", "task_status", "switch_language"}
# One tool call of the model's: its name and its arguments.
type Call = tuple[str, dict[str, Any]]
# What it calls for each of the caller's lines: one tool, or several in one answer.
type Orders = Mapping[str, Call | list[Call]]


class CallClock:
    """The call's clock, for the desk and the worker, which are made before it is."""

    def __init__(self) -> None:
        self.call: TextCall | None = None

    def now(self) -> float:
        return 0.0 if self.call is None else self.call._time.now()

    async def sleep(self, seconds: float) -> None:
        assert self.call is not None
        await self.call._time.sleep(seconds)


class Model:
    """The talker's model (the module's docstring): `orders` maps the caller's words to the tool
    it calls for them, each with its arguments, or to several; `says`, the words it says to
    others. `notes` keeps each turn's message. `claims` has it word a piece of news as its own
    doing, until it is told that a sentence of it was held back (`stubborn`: even then), and
    `thinks_s` is how long it takes over each answer."""

    def __init__(
        self,
        orders: Orders,
        says: Mapping[str, str],
    ) -> None:
        self.orders, self.says = orders, says
        self.notes: list[str] = []
        self.claims: dict[str, str] = {}  # news it words as a claim of its own, at first
        self.stubborn = False
        self.thinks_s = 0.0

    def __call__(self, request: ChatRequest) -> Sequence[ChatEvent | Pause]:
        answer = self._answer(request)
        return [Pause(self.thinks_s), *answer] if self.thinks_s else answer

    def _answer(self, request: ChatRequest) -> Sequence[ChatEvent]:
        if is_consent_check(request):  # of an answer to a read-back no list places
            return ScriptedLLM.reply("change")
        now = next(m for m in reversed(request.messages) if m.role == "user").content
        last = request.messages[-2:]  # a tool's result, and the line on the reply's language
        if any(m.role == "tool" for m in last):
            asked = next(m.tool_calls for m in reversed(request.messages) if m.tool_calls)
            result = next(m.content for m in reversed(request.messages) if m.role == "tool")
            return ScriptedLLM.reply(self._after(asked[-1].name, result))
        self.notes.append(now)
        held = any(HELD in m.content for m in request.messages[-2:])  # sent again by the guard
        words = now.split(" [", 1)[0]
        if words in self.orders:
            asked_for = self.orders[words]
            given = asked_for if isinstance(asked_for, list) else [asked_for]
            return ScriptedLLM.call_tools(*(self._worded(*call) for call in given))
        if "Call approve_step" in self._untold(now):
            return ScriptedLLM.call_tool("approve_step")
        told = [self.says.get(words, ""), self._news(now)]
        text = " ".join(each for each in told if each)
        for news, claim in self.claims.items():
            text = claim if news in text and (self.stubborn or not held) else text
        return ScriptedLLM.reply(text) if text else []

    @staticmethod
    def _worded(tool: str, given: dict[str, Any]) -> Call:
        """The call with the line the talker says as it gives it, unless the test gave one."""
        if tool in SILENT:
            return tool, given
        return tool, {"say": CHOICE if tool == "pause_task" else DONE, **given}

    @staticmethod
    def _untold(now: str) -> str:
        found = _UNTOLD.search(now)
        return "" if found is None else found.group(1)

    def _news(self, now: str) -> str:
        """What the note holds that is not told: a question as it is asked, any other as it is."""
        if "QUIET FOR A WHILE" in now:
            return PROGRESS
        untold = self._untold(now)
        asked = re.search(r'question \d+: "([^"]*)"', untold)
        return untold if asked is None else asked.group(1)

    @staticmethod
    def _after(tool: str, result: str) -> str:
        """What it says once `tool` returned `result`: the question a refusal has it ask, the
        choice a pause leaves, else that the work goes on."""
        refused = re.search(r'question \d+: \\"([^"\\]*)\\"', result)
        if refused is not None:
            return refused.group(1)
        return CHOICE if tool == "pause_task" else DONE


class DeskCall(TextCall):
    """A call in front of the example's desk, over a job that plays `jobs` (the module's
    docstring)."""

    def __init__(
        self,
        *jobs: Iterable[Move],
        orders: Orders | None = None,
        says: Mapping[str, str] | None = None,
        words: Words = DEFAULT,
        language: LanguageTag = "en",
    ) -> None:
        self.moment = CallClock()
        self.worker = PretendWorker(ScriptedPlayer(*jobs), clock=self.moment)
        self.desk = Desk(self.worker, clock=self.moment, notices=notices())
        self.model = Model(orders or {}, says or {})
        super().__init__(
            talker(self.desk, words),
            llm=FunctionLLM(self.model),
            settings=with_profile(VoiceSettings(env="test")),
            language=language,
        )
        self._heard: asyncio.Queue[Event] = asyncio.Queue()
        self._beside: list[asyncio.Task[None]] = []

    async def __aenter__(self) -> Self:
        await super().__aenter__()
        self.moment.call = self
        self.desk.bell.live = lambda _: self.live
        self._beside = [
            asyncio.create_task(self._observed()),
            asyncio.create_task(self.desk.run()),
        ]
        await self.advance(3.0)  # greeted
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        for task in self._beside:
            task.cancel()
        await asyncio.gather(*self._beside, return_exceptions=True)
        await self.desk.aclose()
        await super().__aexit__(kind, error, traceback)

    def _emit(self, event: Event) -> None:
        super()._emit(event)
        if isinstance(event, OBSERVED):
            self._heard.put_nowait(event)

    async def _observed(self) -> None:
        """The call's events, each handed to the desk in order, as the runtime's observers get
        them."""
        while True:
            await self.desk.observed(await self._heard.get())

    @property
    def job(self) -> Snapshot:
        """The worker's job as it stands."""
        job = self.worker.snapshot()
        assert job is not None
        return job

    @property
    def state(self) -> str:
        """How the job stands."""
        return self.job.state

    def player_heard(self, line: str) -> bool:
        """Whether the worker was told `line`, as its player reads it."""
        return self.worker._job is not None and line in self.worker._job.log

    @property
    def said(self) -> str:
        """Every word of the talker's the caller heard, a clause they heard only the start of
        too; one still playing is not yet among them."""
        clauses = [c for r in self._parts()[1].history.replies() for c in r.clauses]
        return " ".join(c.text for c in clauses if c.fate != "unplayed")

    async def until_saying(self, text: str) -> None:
        """Move the clock on until the talker's newest reply begins to say `text`."""
        for _ in range(400):
            newest = self._parts()[1].history.replies()[-1]
            if any(text in clause.text for clause in newest.clauses):
                return
            await self.advance(0.1)
        raise AssertionError(f"never said: {text}")

    def told(self, text: str) -> int:
        """How often the caller heard `text` begin."""
        return self.said.count(text)
