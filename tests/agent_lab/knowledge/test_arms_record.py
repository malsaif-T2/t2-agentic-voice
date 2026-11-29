"""K1's recording of the model's queries (`poe lab-knowledge --record`: agent_lab/knowledge/
arms_record.py and arms_record_run.py, plan 013's K1) on the made-up set, with a fake git, fake
embedders and a fake talker, nothing sent and no var/ read.

End to end, on the system clock through the set's real index: every question put once to the
set's recording agent built by `compose`, at the lab's profile (gpt-oss-120b at effort high, the
model's own line among the search's parameters) and through the lab's search tool over the index
on arm H-local, its searches written to `queries.json` (an empty list for a no-search question),
which the arms then read by `--queries`; held-out's questions never named in the report, the
output or a log line. Refused before anything is sent or loaded: `--record` with an arm, a part or
`--queries`, an estimate past the cap, a recording agent that cannot be read. On the virtual
clock, over documents held in memory: a later search kept beside the first; a call whose model
request failed put again after a wait, then, still failing, left out and listed; and a run
stopped (the cap or the day) before its next question."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.checks.run_args import INPUT_BUDGET, LIMITS, MODEL, PRICES, call_settings
from agent_lab.definition_format import upgraded_text
from agent_lab.knowledge.arms_args import SET_PATH
from agent_lab.knowledge.arms_pass import WAITS
from agent_lab.knowledge.arms_record import AGENT_FILE, recorded, recording_agent
from agent_lab.knowledge.eval_set import Question, load_set
from agent_lab.knowledge.tool import Group
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice.evals import (
    FakeKnowledgeBase,
    FunctionLLM,
    ModelPacer,
    PacedChat,
    ScriptedLLM,
    ScriptStep,
    Spend,
)
from t2_agentic_voice.ports import ChatRequest, KnowledgeBase, Passage

from tests.agent_lab.knowledge.arms_fakes import Talker
from tests.agent_lab.knowledge.arms_support import QUESTIONS, RECORDING, TEXTS, Rig

TEXT: Final = {name: text for name, _, text, *_ in QUESTIONS}
HELD_OUT: Final = [name for name, side, *_ in QUESTIONS if side == "held-out"]
ALL: Final = [name for name, *_ in QUESTIONS]


def _framed(result: str) -> str:
    """A tool result's data, out of the frame the library puts it in."""
    return result.split(">", 1)[1].rsplit("<", 1)[0]


def _refused(caplog: pytest.LogCaptureFixture) -> str:
    (found,) = [r for r in caplog.records if r.getMessage() == "lab_knowledge_refused"]
    return str(getattr(found, "fields", {}).get("message"))


def test_each_question_is_put_once_through_the_lab_agent_and_its_searches_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path, talker=Talker(TEXTS, no_search=[TEXT["english-04"]]))
    env = tmp_path / "made-up.env"  # handed to the chat adapter alone, never read here
    assert rig.run("--record", "--env-file", str(env)) == 0
    kept = json.loads((rig.tree.out() / "queries.json").read_bytes())
    assert list(kept["queries"]) == ALL and kept["failed"] == [] and kept["complete"] is True
    assert kept["queries"]["english-01"] == [f"about {TEXT['english-01']}"]
    assert kept["queries"]["english-04"] == []  # answered with no search
    assert (kept["model"], kept["effort"]) == (MODEL, "high")
    assert rig.talker.built == [(env, MODEL)]
    requests = rig.talker.requests
    assert {request.reasoning_effort for request in requests} == {"high"}
    offered = {tool.name: tool for tool in requests[0].tools}
    assert "line_for_caller" in json.dumps(offered["search_documents"].parameters)
    results = [m.content for r in requests for m in r.messages if m.role == "tool"]
    passages = [p for result in results for p in json.loads(_framed(result))["passages"]]
    assert any(p["title"].startswith("Made-up bags › made-up-bags.md") for p in passages)
    report = (rig.tree.out() / "report.md").read_bytes().decode("utf-8")
    assert "- dev: 4 questions; 3 searched (0 more than once), 1 with no search" in report
    fields = [repr(getattr(r, "fields", {})) for r in caplog.records]
    shown = report + "".join(capsys.readouterr()) + "".join(fields)
    for name in HELD_OUT:
        assert name not in shown and TEXT[name] not in shown
    again = rig.tree.out("lab-2")
    queries = rig.tree.out() / "queries.json"
    assert rig.run("--out", str(again), "--only", "arms", "--queries", str(queries)) == 0
    arms = (again / "report.md").read_bytes().decode("utf-8")
    assert "No-search questions (the model's queries, a miss there): 1 (english-04)." in arms


@pytest.mark.parametrize(
    ("extra", "said"),
    [
        (("--held-out", "--arm", "L"), "--record records every question's queries"),
        (("--only", "arms"), "--record records every question's queries"),
        (("--queries", "made-up.json"), "--record records every question's queries"),
        (("--cap-usd", "0.01"), "the estimate is past --cap-usd"),
        (("--agent", "broken"), "the recording agent cannot be read as a definition"),
    ],
)
def test_a_recording_that_cannot_be_made_is_refused_before_anything_is_sent(
    tmp_path: Path, extra: tuple[str, ...], said: str, caplog: pytest.LogCaptureFixture
) -> None:
    rig = Rig(tmp_path)
    if extra[0] == "--agent":
        rig.tree.put(SET_PATH / AGENT_FILE, "{not a definition")
        extra = ()
    assert rig.run("--record", *extra) == 2
    assert said in _refused(caplog)
    assert rig.talker.requests == [] and rig.locals == [] and not rig.tree.out().exists()


class _Documents:
    """The made-up set's groups held in memory, every search a fake base's one passage."""

    def groups(self) -> Mapping[str, Group]:
        return {g["id"]: Group(g["name"], "Made-up.") for g in RECORDING["document_groups"]}

    def searching(self, ids: Sequence[str]) -> KnowledgeBase:
        passage = Passage(id="c-1", title="Made-up bags", text="Up to 7 kg.", score=1.0)
        passage = passage.model_copy(update={"source": "Made-up bags › made-up-bags.md"})
        return FakeKnowledgeBase([passage])


def _record(
    tmp_path: Path, answer: Any, *, stop_after: int | None = None
) -> tuple[Any, list[float]]:
    """`recorded` over the made-up set's questions on the virtual clock, the model's requests
    answered by `answer` through a paced model whose waits are kept; stopped once `stop_after`
    questions were put, when given."""
    rig = Rig(tmp_path)
    questions: tuple[Question, ...] = load_set(rig.tree.top / SET_PATH).questions
    definition = upgraded_text(json.dumps(RECORDING).encode("utf-8"))
    agent = recording_agent(definition, _Documents())
    settings = for_the_lab(call_settings(MODEL, None))
    waited: list[float] = []
    now = [0.0]
    llm = FunctionLLM(answer)

    async def tick(seconds: float) -> None:  # the pacing's waits, on a clock they move
        now[0] += seconds

    async def nap(seconds: float) -> None:  # the recording's own waits, kept
        waited.append(seconds)
        await tick(seconds)

    pacer = ModelPacer(LIMITS[MODEL], used_today=0, clock=lambda: now[0], sleep=tick)
    paced = PacedChat(
        llm,
        pacers={MODEL: pacer},
        spend=Spend(prices=PRICES, cap_usd=10.0),
        input_budget=INPUT_BUDGET,
        attempts=4,
        sleep=tick,
    )

    def stopped() -> bool:
        users = [r for r in llm.requests if not any(m.role == "tool" for m in r.messages)]
        return stop_after is not None and len(users) >= stop_after

    found = asyncio.run(
        recorded(
            questions,
            agent,
            llm=paced,
            settings=settings,
            failures=paced.spend.failures,
            stopped=stopped,
            sleep=nap,
            clock="virtual",
        )
    )
    return found, waited


def test_a_later_search_is_kept_beside_the_first(tmp_path: Path) -> None:
    def twice(request: ChatRequest) -> tuple[ScriptStep, ...]:
        results = sum(m.role == "tool" for m in request.messages)
        if results < 2:
            return ScriptedLLM.call_tool("search_documents", query=f"search {results + 1}")
        return ScriptedLLM.reply("From the documents, yes.")

    found, _ = _record(tmp_path, twice)
    assert set(found.queries.values()) == {("search 1", "search 2")}
    assert len(found.queries) == len(QUESTIONS) and not found.failed and not found.stopped


def test_a_failed_call_is_put_again_after_a_wait_then_left_out_and_listed(tmp_path: Path) -> None:
    once = Talker(TEXTS, failing={TEXT["english-02"]: 1})
    found, waited = _record(tmp_path, once.answer)
    assert found.queries["english-02"] == (f"about {TEXT['english-02']}",)
    assert waited == [WAITS[0]] and not found.failed
    always = Talker(TEXTS, failing={TEXT["english-02"]: 99})
    found, waited = _record(tmp_path / "always", always.answer)
    assert found.failed == ("english-02",) and "english-02" not in found.queries
    assert waited == list(WAITS) and len(found.queries) == len(QUESTIONS) - 1


def test_a_run_stopped_by_the_cap_or_the_day_stops_before_its_next_question(
    tmp_path: Path,
) -> None:
    found, _ = _record(tmp_path, Talker(TEXTS).answer, stop_after=2)
    assert found.stopped and list(found.queries) == ALL[:2] and not found.failed
