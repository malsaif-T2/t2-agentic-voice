"""The page (examples/worker-desk/web/) in the fake browser (tests/browser.py), its server's state
made by the example's own code: the conversation from the call's captions, typed lines in their
place once; the text box saying where its words go and carrying the question shown; the job's
steps, its card and its result; the buttons; the way of the words; and Arabic, right to left. No
markup is ever written from a text (the fake browser refuses it)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from t2_agentic_voice.voice.protocol import Caption, Ended, State, wire
from worker_desk_example.routes import WordsInUse, state
from worker_desk_example.server import FILES, WEB
from worker_desk_example.words import WAYS
from worker_desk_example.worker import Ask, Finish, Move, NeedsYes, Step

from tests.browser import Shown, browse, descendants, receive, text
from tests.browser import Step as Do
from tests.worker_desk_example.desk_support import Scene

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "packages/t2-agentic-voice/src/t2_agentic_voice/api/static/t2v-client.js"
WHOLE: Do = {"do": "snapshot", "query": ["html", 0]}
CALL: list[Do] = [{"do": "click", "id": "call"}, {"do": "open"}]


async def _unused(_: object) -> None:
    return None


def _state(*moves: Move, then: Callable[[Scene], Awaitable[None]] | None = None) -> dict[str, Any]:
    """The server's state once the first of `moves` are made (and `then` done)."""

    async def scene() -> dict[str, Any]:
        made = Scene(moves)
        if moves:
            await made.desk.typed("book a <b>hotel</b>")
            await made.clock.advance(4)
        if then is not None:
            await then(made)
        found: dict[str, Any] = state(made.desk, WordsInUse("both", _unused))
        await made.desk.aclose()
        return found

    return asyncio.run(scene())


def _page(folder: Path, steps: list[Do], *states: dict[str, Any]) -> Shown:
    # The page's own poll is off: it reads the next of `states` after what the test presses alone.
    entry = folder / "still.js"
    entry.write_text('globalThis.setInterval = () => 0;\nawait import("./app.js");\n')
    files = {name: WEB / name for name, _ in FILES.values()} | {"still.js": entry}
    files["voice/client/1/t2v-client.js"] = CLIENT
    answers = {
        "GET state": {"sequence": [[200, each] for each in states]},
        "POST say": [204, None],
        "POST press": [204, None],
        "POST words": [204, None],
        "POST reset": [204, None],
    }
    return browse(
        folder,
        files,
        entry="still.js",
        page=WEB / "index.html",
        location="http://127.0.0.1:7874/",
        steps=steps,
        answers=answers,
    )


def _at(shown: Shown, name: str) -> Shown:
    return next(each for each in descendants(shown) if each["attrs"].get("id") == name)


def _posted(shown: Shown, path: str) -> list[Any]:
    return [r["body"] for r in shown["requests"] if r["path"] == f"/api/{path}"]


def _type(words: str) -> list[Do]:
    return [{"do": "set", "id": "text", "value": words}, {"do": "change", "id": "text"}]


SEND: Do = {"do": "click", "id": "send"}


def test_spoken_and_typed_lines_are_one_conversation(tmp_path: Path) -> None:
    heard = Caption(speaker="caller", text="find a lamp", final=True, turn_id=0)
    said = [
        Caption(speaker="agent", text=each, final=True, turn_id=0, reply_id=1, clause=n)
        for n, each in enumerate(("On it.", "Looking now."))
    ]
    typed = Caption(speaker="caller", text="under 200", final=True, turn_id=1)
    cut = Caption(
        speaker="agent", text="On it.", final=True, turn_id=0, reply_id=1, clause=0, cut=True
    )
    shown = _page(
        tmp_path,
        [
            *CALL,
            receive(wire(State(state="speaking"))),
            *(receive(wire(each)) for each in (heard, *said)),
            *_type("under 200"),
            SEND,
            receive(wire(typed)),
            receive(wire(cut)),
            WHOLE,
            receive(wire(Ended(reason="hangup"))),
            WHOLE,
        ],
        _state(),
    )
    during, after = shown["snapshots"]
    assert [text(line) for line in _at(during, "lines")["children"]] == [
        "find a lamp",
        "On it. … Looking now.",
        "under 200typed",
    ]
    assert text(_at(during, "state")) == "Speaking" and text(_at(during, "call")) == "End call"
    assert text(_at(during, "goes")) == "Type here and the assistant answers aloud."
    assert _posted(shown, "say") == [{"text": "under 200", "question": None}]
    assert text(_at(after, "call")) == "Call" and text(_at(after, "state")) == ""


def test_the_job_is_shown_and_its_question_answered(tmp_path: Path) -> None:
    asked = _state(Step("Opening the site", 3), Ask("Which <i>city</i>?", ("Jeddah", "Riyadh")))
    shown = _page(tmp_path, [WHOLE, {"do": "click", "query": ["button", 6]}], asked)
    page = shown["snapshots"][0]
    assert text(_at(page, "goal")) == "book a <b>hotel</b>"
    assert text(_at(page, "job-state")) == "Waiting for you"
    assert [text(step) for step in _at(page, "steps")["children"]] == ["Opening the site"]
    assert text(_at(page, "card")) == "QuestionWhich <i>city</i>?JeddahRiyadh"
    assert text(_at(page, "goes")) == "No call: your text answers the open question."
    assert [text(line) for line in _at(page, "lines")["children"]] == ["book a <b>hotel</b>typed"]
    assert _posted(shown, "press") == [{"what": "answer", "number": 1, "text": "Riyadh"}]


def test_words_carry_the_question_shown_as_they_were_begun(tmp_path: Path) -> None:
    async def answered(scene: Scene) -> None:
        await scene.desk.answer_button(1, "Jeddah")
        await scene.clock.advance(1)

    first = _state(Ask("Which city?"), Ask("What name?"))
    second = _state(Ask("Which city?"), Ask("What name?"), then=answered)
    assert second["job"]["open"]["number"] == 2
    read_again: Do = {"do": "click", "id": "pause"}
    shown = _page(
        tmp_path, [*_type("Jed"), read_again, WHOLE, *_type("Jeddah"), SEND], first, second
    )
    assert "What name?" in text(_at(shown["snapshots"][0], "card"))
    assert _posted(shown, "say") == [{"text": "Jeddah", "question": 1}]


def test_a_step_is_approved_by_its_number_and_says_when_it_spends(tmp_path: Path) -> None:
    waiting = _state(NeedsYes("order the lamp", text_ar="طلب المصباح", pays=True))
    steps: list[Do] = [
        WHOLE,
        {"do": "click", "query": ["button.primary", 1]},
        *({"do": "click", "id": each} for each in ("in-ar", "pause", "stop")),
        WHOLE,
    ]
    shown = _page(tmp_path, steps, waiting)
    english, arabic = shown["snapshots"]
    assert "order the lamp" in text(_at(english, "card"))
    assert "only this button approves it" in text(_at(english, "card"))
    assert "طلب المصباح" in text(_at(arabic, "card"))
    assert (arabic["attrs"]["dir"], arabic["attrs"]["lang"]) == ("rtl", "ar")
    assert [(b["what"], b["number"]) for b in _posted(shown, "press")] == [
        ("approve", 1),
        ("pause", 0),
        ("stop", 0),
    ]


def test_a_result_and_what_was_heard_and_sent(tmp_path: Path) -> None:
    async def ordered(scene: Scene) -> None:
        await scene.connect()
        await scene.desk.change(scene.ctx("lenofo"), "both", "Lenovo only")
        await scene.ended("lenofo")
        await scene.clock.advance(4)

    done = _state(Step("Looking", 6), Finish("The IdeaPad, 2,749 riyals."), then=ordered)
    shown = _page(tmp_path, [WHOLE], done)
    [page] = shown["snapshots"]
    assert text(_at(page, "result")) == "Pretend resultThe IdeaPad, 2,749 riyals."
    assert "hidden" in _at(page, "controls")["attrs"]
    [order] = _at(page, "orders")["children"]
    assert text(order) == ("ChangesentHeardlenofoSentlenofo (The talker understood: Lenovo only)")


def test_the_job_that_waits_is_shown_and_removed(tmp_path: Path) -> None:
    async def waits(scene: Scene) -> None:
        scene.desk.jobs.next_up = "the <b>dollar</b> rate"

    steps: list[Do] = [WHOLE, {"do": "click", "id": "drop-next"}, WHOLE]
    shown = _page(tmp_path, steps, _state(Step("Looking", 60), then=waits), _state())
    before, after = shown["snapshots"]
    assert text(_at(before, "next-up")).strip() == "Next: the <b>dollar</b> rateRemove"
    assert [body["what"] for body in _posted(shown, "press")] == ["drop_next"]
    assert "hidden" in _at(after, "next-up")["attrs"]


def test_the_way_of_the_words_is_chosen_between_calls(tmp_path: Path) -> None:
    steps: list[Do] = [{"do": "click", "id": "words-caller"}, *CALL, WHOLE]
    shown = _page(tmp_path, steps, _state())
    [during] = shown["snapshots"]
    assert _posted(shown, "words") == [{"words": "caller"}]
    assert all("disabled" in _at(during, f"words-{way}")["attrs"] for way in WAYS)


def test_every_text_is_in_both_languages() -> None:
    texts = (WEB / "texts.js").read_text(encoding="utf-8")
    english, arabic = texts.split("  ar: {")
    keys = [line.split(":")[0].strip() for line in english.splitlines() if ":" in line]
    assert len(keys) > 30
    for key in keys:
        if key.isidentifier() and key != "en":
            assert f"{key}:" in arabic, key
