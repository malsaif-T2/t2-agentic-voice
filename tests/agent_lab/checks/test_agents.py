"""Agent Lab's agents as the scenario checks' source (agent_lab/checks/agents.py, D-142), the
command line's own: each shipped example by its slug, and an exported agent's file, built as a
saved agent is under `CHECK_ID` at revision 0 and held in its Arabic register; the order desk
played by `poe lab-check`'s own parts on `ScriptedLLM` and the virtual clock, its mock tool
called and its reply heard (its tool waits 0 s, so nothing waits on the system's clock); the
clinic's write `book_slot`, asked and agreed in each of two plays, made in each, its rail reading
each play's own call; an MSA agent's play held in MSA, as its calls are; and an entry naming
nothing, a file that is no
definition and a definition the library refuses each refused before anything is sent (exit 2,
no chat model built, no folder made), in our words, holding no value."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from agent_lab import compose as composing
from agent_lab.checks import run_args
from agent_lab.checks.agents import CHECK_ID, lab_agent
from agent_lab.checks.run import RunParts, main
from agent_lab.compose import TIME_ZONE, compose, register_of
from agent_lab.definition import MockTool
from agent_lab.definition_format import upgraded
from agent_lab.examples import SLUGS, example
from agent_lab.knowledge.tool import NOT_REACHABLE
from agent_lab.store import ID
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import (
    CallContext,
    Caller,
    ConfigurationError,
    InvalidRequestError,
    Tool,
    ToolError,
    VoiceSettings,
    render_prompt,
)
from t2_agentic_voice.evals import ScriptedLLM, ScriptStep
from t2_agentic_voice.ports import ChatModel, Usage

from tests.agent_lab.checks.support import Tree
from tests.agent_lab.drafts import PLANTED, base, example_draft
from tests.leaks import holding, shown

USED = Usage(input_tokens=100, output_tokens=10)
FIRST_LINE = "Request "  # each request's own first line, before the prompt (agent/prompt.py)
ORDER_DESK = """\
agent = "order-desk"
repeats = 1

[[scenarios]]
id = "order_status"
language = "en"

[[scenarios.turns]]
says = "Where is my order 4417?"

[scenarios.turns.expect]
calls = [{ tool = "check_order", with = { order_id = "4417" } }]
contains = ["tomorrow"]
"""
CLINIC = """agent = "clinic.agent.json"
repeats = 2

[[scenarios]]
id = "booked"
language = "en"

[[scenarios.turns]]
says = "Book me on Monday at 09:30, please."

[[scenarios.turns]]
says = "Yes, please."

[scenarios.turns.expect]
calls = [{ tool = "book_slot", with = { day = "Monday", time = "09:30" } }]
"""
HELD = """\
agent = "msa.agent.json"
repeats = 1
today = {today}

[[scenarios]]
id = "held_in_msa"
language = "ar"

[[scenarios.turns]]
says = "وش عندكم اليوم؟"
"""


class Talker:
    """The run's chat adapter: one scripted talker, the models it was built for kept."""

    def __init__(self, *script: tuple[ScriptStep, ...]) -> None:
        self.llm = ScriptedLLM(list(script))
        self.built: list[str] = []

    def __call__(self, env_file: Path | None, model: str) -> ChatModel:
        self.built.append(model)
        return self.llm


def _run(tree: Tree, talker: Talker, suite: str, **given: Any) -> int:
    """`poe lab-check --suite <suite>` on the command line's own agents and profile, with a fake
    git, `talker` and the virtual clock, its pacing on a clock that a wait moves on."""
    now = [0.0]

    async def nap(seconds: float) -> None:
        now[0] += seconds

    parts = RunParts(folder=tree.top, git=tree.git, chat=talker, calls="virtual")
    parts = replace(parts, clock=lambda: now[0], sleep=nap, **given)
    return main(["--out", str(tree.out()), "--suite", suite], parts=parts)


def _plays(tree: Tree) -> list[dict[str, Any]]:
    lines = (tree.out() / "plays.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_the_check_id_is_a_saved_agents_id_and_the_parts_are_agent_labs() -> None:
    assert ID.fullmatch(CHECK_ID)
    parts = RunParts()
    assert parts.agents is lab_agent and parts.profile is for_the_lab


@pytest.mark.parametrize("slug", SLUGS)
def test_each_shipped_example_builds_as_a_saved_agent_held_in_its_register(slug: str) -> None:
    definition = upgraded(example_draft(slug))
    played = lab_agent(slug)
    assert (played.agent.name, played.agent.version) == (CHECK_ID, "r0")
    assert played.register == register_of(definition) == "saudi"
    assert [tool.name for tool in played.agent.tools] == [tool.name for tool in definition.tools]
    for tag in definition.languages:
        assert render_prompt(played.agent, tag, register=played.register) == render_prompt(
            compose(definition, agent_id=CHECK_ID, revision=0), tag, register=played.register
        )
    held = played.held(VoiceSettings(env="test"))
    assert held.words.fixed_register == "saudi"


def test_a_shipped_example_plays_on_the_virtual_clock_its_tool_called(tmp_path: Path) -> None:
    shipped = example("order-desk")
    assert shipped is not None
    assert [t.delay_s for t in shipped.definition.tools if isinstance(t, MockTool)] == [0]
    tree = Tree(tmp_path)
    tree.put(run_args.SUITES / "desk.toml", ORDER_DESK)
    talker = Talker(
        ScriptedLLM.call_tools(("check_order", {"order_id": "4417"}), usage=USED),
        ScriptedLLM.reply("It left our warehouse yesterday and arrives tomorrow.", usage=USED),
    )
    assert _run(tree, talker, "desk") == 0
    (record,) = _plays(tree)
    assert record["failure"] is None and record["failures"] == [] and record["violations"] == []
    (turn,) = record["turns"]
    assert [(call["tool"], call["arguments"], call["outcome"]) for call in turn["tools"]] == [
        ("check_order", {"order_id": "4417"}, "ok")
    ]
    assert "arrives tomorrow" in " ".join(clause["text"] for clause in turn["heard"])
    assert talker.built == [run_args.MODEL]


def test_a_write_asked_and_agreed_is_made_in_each_play(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The clinic's tools waiting 0 s: its write passes the rail in each play, as in a call."""
    clinic = example_draft("clinic")
    tools = [tool | {"delay_s": 0} for tool in clinic["tools"]]
    monkeypatch.chdir(tmp_path)
    (tmp_path / "clinic.agent.json").write_text(json.dumps(clinic | {"tools": tools}), "utf-8")
    tree = Tree(tmp_path)
    tree.put(run_args.SUITES / "clinic.toml", CLINIC)
    book = ScriptedLLM.call_tools(("book_slot", {"day": "Monday", "time": "09:30"}), usage=USED)
    asked = ScriptedLLM.reply("Shall I book you on Monday at 09:30?", usage=USED)
    play = (asked, book, ScriptedLLM.reply("You're booked for Monday at 09:30.", usage=USED))
    assert _run(tree, Talker(*play, *play), "clinic") == 0
    made = [
        [(c["tool"], c["outcome"]) for t in r["turns"] for c in t["tools"]] for r in _plays(tree)
    ]
    assert made == [[("book_slot", "ok")]] * 2
    assert all(record["failures"] == [] for record in _plays(tree))


def test_an_msa_agents_file_plays_held_in_msa_as_its_calls_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Saudi caller on an MSA agent: the play's first request opens with the prompt of a call
    held in MSA, not the one that answers a caller in their own Arabic."""
    greetings = {"ar": "مرحبًا، كيف يمكنني مساعدتك؟", "en": "Hello, how can I help?"}
    draft = example_draft("helper") | {"languages": ["ar", "en"], "greetings": greetings}
    monkeypatch.chdir(tmp_path)
    (tmp_path / "msa.agent.json").write_text(json.dumps(draft), encoding="utf-8")
    played = lab_agent("msa.agent.json")
    assert played.register == "msa" and played.held(VoiceSettings(env="test")).words.fixed_register
    tree = Tree(tmp_path)
    today = datetime.now(timezone(TIME_ZONE)).date().isoformat()
    tree.put(run_args.SUITES / "held.toml", HELD.format(today=today))
    talker = Talker(ScriptedLLM.reply("لدينا مواعيد متاحة اليوم.", usage=USED))
    assert _run(tree, talker, "held") == 0
    sent = talker.llm.requests[0].messages[0].content
    assert sent.startswith(FIRST_LINE)
    prompt = sent.split("\n", 1)[1]
    assert prompt == render_prompt(played.agent, "ar", register="msa")
    assert prompt != render_prompt(played.agent, "ar")


def _refused(entry: str) -> InvalidRequestError:
    with pytest.raises(InvalidRequestError) as raised:
        lab_agent(entry)
    assert raised.value.message.startswith("The run is refused: ")
    assert raised.value.__context__ is None and raised.value.__cause__ is None
    return raised.value


def test_an_agent_that_ticks_a_group_plays_with_a_search_that_reaches_no_document(
    tmp_path: Path,
) -> None:
    groups = [{"id": "grp-k3m9x2pq", "name": "Made-up bags"}]
    (tmp_path / "grouped.agent.json").write_text(
        json.dumps(base(document_groups=groups)), encoding="utf-8"
    )
    search = lab_agent(str(tmp_path / "grouped.agent.json")).agent.tools[-1]
    assert isinstance(search, Tool) and search.name == "search_documents"
    context = CallContext(caller=Caller(subject="made-up-subject"), call_id="c-1", language="en")
    with pytest.raises(ToolError) as refused:
        asyncio.run(search.function(context, "bags"))
    assert refused.value.message == NOT_REACHABLE


def test_an_entry_naming_no_example_and_no_file_is_refused(tmp_path: Path) -> None:
    for entry in ("stranger", "Helper", str(tmp_path), str(tmp_path / "gone.agent.json")):
        assert "names no shipped example" in _refused(entry).message, entry


@pytest.mark.parametrize(
    ("text", "at"),
    [
        (b"\xff not json", "refused: Not JSON"),
        (json.dumps({"title": PLANTED}).encode(), "refused at format:"),
        (json.dumps(base(format=2, title=PLANTED)).encode(), "refused at format:"),
        (json.dumps(base(title=PLANTED * 3)).encode(), "refused at title. FIX"),
        (json.dumps(base(tools=[{"kind": PLANTED}])).encode(), "refused at tools[0]. FIX"),
    ],
    ids=["not-json", "no-format", "newer", "title", "tool-kind"],
)
def test_a_file_that_is_no_definition_is_refused_at_its_field_holding_no_value(
    tmp_path: Path, text: bytes, at: str
) -> None:
    path = tmp_path / "agent.json"
    path.write_bytes(text)
    refused = _refused(str(path))
    assert at in refused.message
    assert holding(PLANTED, shown(refused)) == []


def _planted(*args: object, **kwargs: object) -> Tool:
    raise ConfigurationError(f"A tool the library refuses: {PLANTED}.")


def test_an_unknown_entry_and_a_definition_the_library_refuses_exit_2_with_no_chat_built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = Tree(tmp_path)
    tree.put(run_args.SUITES / "stranger.toml", ORDER_DESK.replace("order-desk", "stranger"))
    tree.put(run_args.SUITES / "desk.toml", ORDER_DESK)
    talker = Talker()
    assert _run(tree, talker, "stranger") == 2
    monkeypatch.setattr(composing, "mock_tool", _planted)
    assert _run(tree, talker, "desk") == 2
    assert talker.built == [] and not tree.out().exists()
    refused = _refused("order-desk")
    assert "cannot build the suite's agent at tools[0]" in refused.message
    assert holding(PLANTED, shown(refused)) == []
