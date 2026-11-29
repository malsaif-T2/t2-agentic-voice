"""The fakes the arms' runner's tests run on (arms_support.py's rig): both embedders' sides (the
local one told whether a call is live, and holding the load document's indexing until it is
stopped; T2's failing as asked), a tokenizer of one piece a word, one start of the local model in
a process as arms_load.py writes it, and a talker that searches for each question but those it
is told not to. Nothing is sent."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from agent_lab.knowledge.embed import FakeEmbedder, Matrix, Vector
from t2_agentic_voice import ProviderError
from t2_agentic_voice.evals import FunctionLLM, ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ChatModel, ChatRequest, Usage

__all__ = ["LOAD_MARK", "STARTED", "Failing", "Local", "Pieces", "Talker", "local_embedder"]

# The mark the fake local embedder knows the load document's text by.
LOAD_MARK: Final = "Made-up load"
# One start of the local model in a process, as arms_load.py writes it.
STARTED: Final = {
    "onnxruntime_s": 0.5,
    "imports_s": 1.25,
    "hash_s": 0.75,
    "tokenizer_s": 0.125,
    "session_s": 1.5,
    "first_query_ms": 22.0,
}


def local_embedder() -> FakeEmbedder:
    return FakeEmbedder(name="local", dimension=8)


class Local(FakeEmbedder):
    """The local side, told whether a call is live (`live`, read at each `documents`, kept in
    `lives`); the load document's indexing held until it is stopped."""

    def __init__(self, live: Callable[[], bool]) -> None:
        super().__init__(name="local", dimension=8)
        self.live = live
        self.lives: list[bool] = []

    async def documents(self, texts: Sequence[str]) -> Matrix:
        self.lives.append(self.live())
        if any(LOAD_MARK in text for text in texts):
            await asyncio.Event().wait()  # never set: it runs until it is stopped
        return await super().documents(texts)


class Talker:
    """The recording's chat adapter over the questions' `texts`: each question searched for as
    "about <its text>", with a line for the caller, then answered from the passages; a question
    whose text is in `no_search` answered with no search, and one in `failing` refused that many
    times; each request with a usage; the env files it was built with kept."""

    def __init__(
        self,
        texts: Sequence[str],
        no_search: Sequence[str] = (),
        failing: dict[str, int] | None = None,
    ) -> None:
        self.texts, self.no_search, self.failing = tuple(texts), set(no_search), dict(failing or {})
        self.built: list[tuple[Path | None, str]] = []
        self.requests: list[ChatRequest] = []

    def __call__(self, env_file: Path | None, model: str) -> ChatModel:
        self.built.append((env_file, model))
        return FunctionLLM(self.answer)

    def answer(self, request: ChatRequest) -> tuple[ScriptStep, ...]:
        self.requests.append(request)
        asked = next(m.content for m in reversed(request.messages) if m.role == "user")
        text = next((t for t in self.texts if t in asked), "")
        if self.failing.get(text, 0) > 0:
            self.failing[text] -= 1
            raise ProviderError("server_error", False)
        if any(m.role == "tool" for m in request.messages) or text in self.no_search:
            steps = ScriptedLLM.reply("From the documents, yes.")
        else:
            steps = ScriptedLLM.call_tool(
                "search_documents", query=f"about {text}", line_for_caller="Let me look."
            )
        return (*steps[:-1], Usage(input_tokens=100, output_tokens=10))


class Pieces:
    """A tokenizer of one piece a word."""

    def encode(self, input: list[str], /) -> list[list[int]]:
        return [[1] * len(text.split()) for text in input]


class Failing(FakeEmbedder):
    """T2's side, whose query fails for each text in `failing` `times` times (every time when
    None), and whose `documents` fails `index_failures` times."""

    def __init__(
        self, failing: Sequence[str] = (), *, times: int | None = None, index_failures: int = 0
    ) -> None:
        super().__init__(name="t2", dimension=16)
        self.failing, self.times, self.left = set(failing), times, index_failures
        self.failed: dict[str, int] = {}

    async def query(self, text: str) -> Vector:
        if text in self.failing and (self.times is None or self.failed.get(text, 0) < self.times):
            self.failed[text] = self.failed.get(text, 0) + 1
            raise ProviderError("timeout", True)
        return await super().query(text)

    async def documents(self, texts: Sequence[str]) -> Matrix:
        if self.left:
            self.left -= 1
            raise ProviderError("server_error", True)
        return await super().documents(texts)
