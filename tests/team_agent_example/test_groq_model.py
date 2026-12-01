"""The team-agent example's model (app.py's `groq_model`): LangChain's `ChatGroq` keyed and
addressed by the library's settings, run on the library's groq 1.7.0 although langchain-groq
1.1.3 declares groq below 1.0 (the root's `override-dependencies`). Offline: Groq's chat
completions answered by an httpx mock transport, a streamed answer with a tool call as their
agent reads it, and a whole answer as the approval's judge reads it."""

from __future__ import annotations

import asyncio
import json
from importlib import metadata
from typing import Any

import groq
import httpx
from langchain_core.messages import AIMessageChunk, HumanMessage
from t2_agentic_voice import GroqSettings, VoiceSettings
from team_agent_example.app import EFFORT, JUDGE_TIMEOUT_S, MODEL, groq_model
from team_agent_example.approval import agreed

KEY = "gsk_" + "a" * 40
SETTINGS = VoiceSettings(env="test", groq=GroqSettings.model_validate({"api_key": KEY}))


def _chunk(delta: dict[str, Any], finish: str | None = None) -> dict[str, Any]:
    choice = {"index": 0, "delta": delta, "finish_reason": finish}
    return {"id": "c1", "object": "chat.completion.chunk", "model": MODEL, "choices": [choice]}


STREAMED = [
    _chunk({"role": "assistant", "content": "Let me look "}),
    _chunk({"content": "that up."}),
    _chunk(
        {
            "tool_calls": [
                {
                    "index": 0,
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "search_guides", "arguments": '{"question": "vpn"}'},
                }
            ]
        }
    ),
    _chunk({}, "tool_calls"),
]
WHOLE = {
    "id": "c2",
    "object": "chat.completion",
    "created": 0,
    "model": MODEL,
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "yes"}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


class Groq:
    """Groq's chat completions, answered here: each request's body is kept."""

    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers["authorization"] == f"Bearer {KEY}"
        body = json.loads(request.content)
        self.bodies.append(body)
        if not body.get("stream"):
            return httpx.Response(200, json=WHOLE)
        lines = [f"data: {json.dumps(each)}\n\n" for each in STREAMED]
        sse = "".join([*lines, "data: [DONE]\n\n"]).encode()
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse)


def test_langchain_groq_runs_on_the_librarys_groq() -> None:
    assert metadata.version("groq") == "1.7.0"
    assert metadata.version("langchain-groq") == "1.1.3"


def test_the_agents_model_streams_its_words_and_tool_call_from_groq() -> None:
    model = groq_model(SETTINGS)
    assert model.groq_api_key is not None and model.groq_api_key.get_secret_value() == KEY
    assert (model.model_name, model.groq_api_base) == (MODEL, "https://api.groq.com")
    served = Groq()
    client = httpx.AsyncClient(transport=httpx.MockTransport(served))
    model.async_client = groq.AsyncGroq(
        api_key=KEY, base_url=model.groq_api_base, http_client=client, max_retries=0
    ).chat.completions

    async def scene() -> AIMessageChunk:
        whole: AIMessageChunk | None = None
        async for chunk in model.astream([HumanMessage("The VPN drops")]):
            whole = chunk if whole is None else whole + chunk
        await client.aclose()
        assert whole is not None
        return whole

    said = asyncio.run(scene())
    assert said.text == "Let me look that up."
    assert [(each["name"], each["args"]) for each in said.tool_calls] == [
        ("search_guides", {"question": "vpn"})
    ]
    [body] = served.bodies
    assert (body["model"], body["reasoning_effort"], body["stream"]) == (MODEL, EFFORT, True)


def test_the_judge_asks_groq_once_with_a_short_timeout() -> None:
    judge = groq_model(SETTINGS, timeout_s=JUDGE_TIMEOUT_S, retries=0)
    assert (judge.request_timeout, judge.max_retries) == (5.0, 0)
    served = Groq()
    judge.client = groq.Groq(
        api_key=KEY,
        base_url=judge.groq_api_base,
        http_client=httpx.Client(transport=httpx.MockTransport(served)),
        max_retries=0,
    ).chat.completions
    assert agreed(judge, "Shall I go ahead?", "yes please")
    [body] = served.bodies
    assert [each["role"] for each in body["messages"]] == ["system", "user"]
    assert body["messages"][1]["content"] == "yes please"
