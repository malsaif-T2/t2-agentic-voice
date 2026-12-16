"""The example's server: the page's files with the library's headers; its routes over the one desk,
each body parsed strictly and a refusal said in a sentence; another way of carrying the words put
in use by a runtime made anew, never during a call; and the command, which parses its arguments and
says what stopped it without a value."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice import AppTurnEnd, VoiceRuntime
from worker_desk_example import server
from worker_desk_example.agent import talker
from worker_desk_example.desk import Desk
from worker_desk_example.routes import WordsInUse
from worker_desk_example.server import FILES, WEB, build_app, runtime_of
from worker_desk_example.voices import Voices
from worker_desk_example.words import Words
from worker_desk_example.worker import Ask, Move, NeedsYes, PretendWorker, ScriptedPlayer, Step

from tests.t2_agentic_voice.api.runtime_support import (
    Harness,
    dev_settings,
    joined,
    patch_stores,
    serving,
)
from tests.worker_desk_example.desk_support import in_a_loop, settle


class _Served:
    """The app on the library's fakes, and the runtimes it made, each by its way."""

    def __init__(self, tmp_path: Path, *moves: Move) -> None:
        self.desk = Desk(PretendWorker(ScriptedPlayer(moves)))
        self.made: list[tuple[Words, Harness]] = []

        def make(words: Words) -> VoiceRuntime:
            harness = Harness(dev_settings(tmp_path), agent=talker(self.desk, words))
            self.made.append((words, harness))
            return harness.runtime

        voices = Voices(make)
        self.app = build_app(self.desk, WordsInUse("both", voices.use), voices)


async def _state(http: Any) -> dict[str, Any]:
    found: dict[str, Any] = (await http.get("/api/state")).json()
    return found


def test_the_page_and_its_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    patch_stores(monkeypatch)
    served = _Served(
        tmp_path, Ask("Which city?", ("Jeddah", "Riyadh")), NeedsYes("send it"), Step("Looking", 60)
    )

    @in_a_loop
    async def scene() -> None:
        async with serving(served.app) as http:
            for path, (name, _) in FILES.items():
                page = await http.get(path)
                assert page.content == (WEB / name).read_bytes()
                assert "script-src 'self'" in page.headers["content-security-policy"]
            assert (await http.get("/voice/client/1/t2v-client.js")).status_code == 200
            assert (await _state(http))["job"] is None

            said = await http.post("/api/say", json={"text": " book a hotel ", "question": None})
            assert said.status_code == 204
            await settle()
            shown = await _state(http)
            assert (shown["typed_to"], shown["job"]["open"]["number"]) == ("answer", 1)
            assert shown["lines"] == [{"who": "person", "how": "typed", "text": "book a hotel"}]
            late = {"what": "answer", "number": 9, "text": "Jeddah"}
            refused = await http.post("/api/press", json=late)
            assert refused.status_code == 409 and "no longer open" in refused.json()["detail"]
            for body in (late | {"number": 1}, {"what": "approve", "number": 2}, {"what": "pause"}):
                assert (await http.post("/api/press", json=body)).status_code == 204
                await settle()
            assert (await _state(http))["job"]["state"] == "paused"
            served.desk.jobs.next_up = "the dollar rate"
            assert (await _state(http))["next_up"] == "the dollar rate"
            for code in (204, 409):  # dropped, and then there is none
                dropped = await http.post("/api/press", json={"what": "drop_next"})
                assert dropped.status_code == code
            for what in ("resume", "stop"):
                assert (await http.post("/api/press", json={"what": what})).status_code == 204
            assert (await http.post("/api/reset")).status_code == 204
            assert (await _state(http))["job"] is None
            for bad in ({"text": "  "}, {"text": "x" * 4001}, {"text": "x", "more": 1}):
                assert (await http.post("/api/say", json=bad)).status_code == 422

    scene()


def test_another_way_of_the_words_is_a_runtime_made_anew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_stores(monkeypatch)
    served = _Served(tmp_path)

    @in_a_loop
    async def scene() -> None:
        async with serving(served.app) as http:
            await joined(http)
            assert (await http.post("/api/words", json={"words": "both"})).status_code == 204
            assert [words for words, _ in served.made] == ["both"]
            chosen = await http.post("/api/words", json={"words": "caller"})
            assert chosen.status_code == 204 and (await _state(http))["words"] == "caller"
            await joined(http)  # the new one takes calls, on the same folder
            assert [words for words, _ in served.made] == ["both", "caller"]
            served.desk.bell.call_id = "call-1"
            during = await http.post("/api/words", json={"words": "talker"})
            assert during.status_code == 409 and "call is under way" in during.json()["detail"]
            assert (await http.post("/api/words", json={"words": "none"})).status_code == 422

    scene()


def test_the_runtime_gives_the_desk_its_calls(tmp_path: Path) -> None:
    desk = Desk(PretendWorker(ScriptedPlayer()))
    runtime = runtime_of(desk, dev_settings(tmp_path), "caller")
    assert desk.bell.live == runtime.live_call
    assert desk.bell.live("no-such-call") is None
    assert AppTurnEnd(how="said", played=1.0).text == ""  # what its turns end with


def test_the_command_says_what_stopped_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as done:
        server.main(["--help"])
    assert done.value.code == 0
    assert "--words {caller,talker,both}" in capsys.readouterr().out
    monkeypatch.setenv("T2V_ENV", "dev")
    assert server.main([]) == 2  # no key for the chat model
