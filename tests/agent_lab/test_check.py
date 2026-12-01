"""A draft checked as it is typed (agent_lab/check.py; plan 012's G13 and G14): each of the 40
seeded faults refused at its field's path, the save's read agreeing, no message holding a value
sent (tests/leaks.py) nor pydantic's own words; each of the 12 boundary-valid drafts accepted and
then saved, built and put on the fake registry; 50 checks of the maximal draft timed; and `told`,
for the 3 examples and 10 seeded drafts in each of their languages, the system message of a
call's first request byte for byte but for its first line."""

from __future__ import annotations

import asyncio
import json
import re
import statistics
import time
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from agent_lab import check as checking
from agent_lab.check import DRAFT_ID, check, problems, read_draft
from agent_lab.compose import TIME_ZONE, ComposeError, Register, compose, register_of
from agent_lab.definition import Tag
from agent_lab.definition_format import upgraded
from agent_lab.examples import SLUGS
from agent_lab.starter import STARTER
from agent_lab.store import AgentStore
from agent_lab.voice_profile import for_the_lab
from pydantic import ValidationError
from t2_agentic_voice import VoiceAgent, VoiceSettings
from t2_agentic_voice.evals import ScriptedLLM, TextCall

from tests.agent_lab.drafts import (
    BOUNDARY,
    FAULTS,
    TOLD,
    Draft,
    Fault,
    example_draft,
    maximal_arabic,
)
from tests.agent_lab.fakes import FakeCallAgents
from tests.leaks import holding

# Words of pydantic's own messages, which a problem never shows.
PYDANTIC: tuple[str, ...] = ("Input should", "Value error", "String should", "Field required")
# A caller's line in each language, and a reply in it.
LINES: dict[Tag, str] = {
    "ar-SA": "وش عندكم اليوم؟",
    "ar": "ماذا لديكم اليوم؟",
    "en": "What do you have today?",
}
REPLIES: dict[Tag, str] = {"ar-SA": "تمام.", "ar": "حسنًا.", "en": "Okay."}
FIRST_LINE = re.compile(r"Request [0-9a-f]{8}\.\n")


def test_there_are_40_faults_and_12_boundary_drafts() -> None:
    assert len(FAULTS) == 40 and len({fault.name for fault in FAULTS}) == 40
    assert len(BOUNDARY) == 12 and len(TOLD) == 10


@pytest.mark.parametrize("fault", FAULTS, ids=lambda fault: fault.name)
def test_each_fault_is_refused_at_its_field_in_our_words(fault: Fault) -> None:
    checked = check(fault.draft)
    assert not checked.ok and checked.told is None
    assert {problem.path for problem in checked.problems} == {fault.path}
    assert read_draft(fault.draft).problems == checked.problems  # the save reads it the same
    shown = {"answer": checked.model_dump_json(), "problems": repr(checked.problems)}
    assert holding(fault.planted, shown) == []
    for problem in checked.problems:
        assert problem.message and not any(words in problem.message for words in PYDANTIC)


def _fault(name: str) -> Fault:
    return next(fault for fault in FAULTS if fault.name == name)


def test_an_unknown_field_is_named_by_its_parent_and_the_servers_by_name() -> None:
    (top,) = check(_fault("an extra key at the top").draft).problems
    assert top.path == "" and "planted_extra_key" not in top.message
    (posted,) = check(_fault("an id posted").draft).problems
    assert posted.path == "" and "`id`" in posted.message


@pytest.mark.parametrize(("name", "make"), BOUNDARY, ids=[name for name, _ in BOUNDARY])
def test_each_boundary_draft_is_checked_saved_built_and_put(
    name: str, make: Callable[[], Draft], tmp_path: Path
) -> None:
    checked = check(make())
    assert checked.ok and checked.problems == (), name
    definition = upgraded(make())
    assert checked.told is not None and set(checked.told) == set(definition.languages)

    async def saved() -> None:
        store = await AgentStore.open(tmp_path, most=100)
        stored = await store.create(definition)
        again = await store.get(stored.id)
        await store.close()
        assert again is not None and again.definition == definition
        agent = compose(definition, agent_id=stored.id, revision=stored.revision)
        agents = FakeCallAgents(STARTER)
        assert agents.put(agent, register=register_of(definition)) == 1
        assert agents.register(stored.id) == register_of(definition)

    asyncio.run(saved())


def test_a_library_refusal_is_at_its_tool_or_the_whole_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for field in ("tools[0]", ""):

        def refused(*args: object, field: str = field, **kwargs: object) -> VoiceAgent:
            raise ComposeError(field)

        monkeypatch.setattr(checking, "compose", refused)
        (problem,) = check(example_draft("clinic")).problems
        assert problem.path == field and problem.message == ComposeError(field).message


def test_a_voice_not_offered_is_refused_at_its_field() -> None:
    (problem,) = check({**example_draft("helper"), "voice": "no-such-voice"}).problems
    assert problem.path == "voice" and "no-such-voice" not in problem.message
    assert check({**example_draft("helper"), "voice": "orpheus-f"}).ok


def test_the_counts_and_the_hints() -> None:
    draft = example_draft("clinic")
    checked = check(draft)
    instructions = len(draft["instructions"])
    assert checked.counts.instructions_characters == instructions
    assert checked.counts.instructions_tokens == -(-instructions // 4)
    assert checked.counts.tools == 2 and checked.counts.tool_characters > 100
    assert checked.hints == ()
    many = {**draft, "tools": [{**draft["tools"][0], "name": f"add_note_{n}"} for n in range(6)]}
    hinted = check(many)
    assert hinted.ok  # hints never block
    assert {hint.path for hint in hinted.hints} == {"tools", *(f"tools[{n}]" for n in range(6))}
    broken = {**many, "title": ""}
    assert check(broken).hints == hinted.hints and check(broken).counts == hinted.counts


def test_the_search_of_documents_counts_among_the_tools_a_model_picks() -> None:
    draft = example_draft("clinic")
    five = {**draft, "tools": [{**draft["tools"][0], "name": f"find_{n}"} for n in range(5)]}
    assert [h.path for h in check(five).hints] == []
    ticked = {**five, "document_groups": [{"id": "grp-k3m9x2pq", "name": "Made-up bags"}]}
    (hint,) = check(ticked).hints
    assert hint.path == "tools" and hint.message.startswith("6 tools")
    assert (check(five).counts.tools, check(ticked).counts.tools) == (5, 6)  # it takes a slot


def test_a_bad_group_id_is_refused_in_words_of_its_own() -> None:
    draft = {**example_draft("clinic"), "document_groups": [{"id": "GRP-1", "name": "Bags"}]}
    (problem,) = check(draft).problems
    assert problem.path == "document_groups[0].id"
    assert problem.message == "A document group's id: grp- and 8 lowercase letters or digits."


def test_a_draft_that_is_not_an_object_is_one_problem() -> None:
    (problem,) = check(["not", "a", "draft"]).problems
    assert problem.path == "" and check(["x"]).counts.tools == 0


def test_problems_never_quote_a_tag_the_client_sent() -> None:
    draft = {**example_draft("clinic")}
    draft["tools"] = [{**draft["tools"][0], "kind": "planted-kind"}]
    with pytest.raises(ValidationError) as refused:
        upgraded(draft)
    (problem,) = problems(refused.value)
    assert problem.path == "tools[0]" and "planted-kind" not in problem.message


def test_50_checks_of_the_maximal_draft(capsys: pytest.CaptureFixture[str]) -> None:
    draft = maximal_arabic()
    times = []
    for _ in range(50):
        started = time.perf_counter()
        assert check(draft).ok
        times.append((time.perf_counter() - started) * 1000)
    p50, p95 = statistics.median(times), statistics.quantiles(times, n=20)[-1]
    with capsys.disabled():
        print(f"\ncheck of the maximal draft: p50 {p50:.1f} ms, p95 {p95:.1f} ms over 50")
    assert p95 < 1000


def _drafts() -> list[tuple[str, Draft]]:
    return [(slug, example_draft(slug)) for slug in SLUGS] + [(name, make()) for name, make in TOLD]


def _today() -> date:
    return datetime.now(timezone(TIME_ZONE)).date()


async def _system(agent: VoiceAgent, tag: Tag, register: Register | None) -> str:
    """The system message of the first request a text call of `agent` in `tag` makes, held in
    `register` as a call of the agent put with it is (`words.fixed_register`, D-141)."""
    llm = ScriptedLLM([ScriptedLLM.reply(REPLIES[tag])] * 3)
    settings = for_the_lab(VoiceSettings(env="test"))
    if register is not None:
        words = settings.words.model_copy(update={"fixed_register": register})
        settings = settings.model_copy(update={"words": words})
    async with TextCall(agent, llm=llm, settings=settings, language=tag, today=_today()) as call:
        await call.user(LINES[tag])
    return llm.requests[0].messages[0].content


@pytest.mark.parametrize(("name", "draft"), _drafts(), ids=[name for name, _ in _drafts()])
def test_told_is_the_system_message_but_its_first_line(name: str, draft: Draft) -> None:
    checked = check(draft)
    assert checked.told is not None, name
    definition = upgraded(draft)
    agent = compose(definition, agent_id=DRAFT_ID, revision=1)
    for tag, told in checked.told.items():
        sent = asyncio.run(_system(agent, tag, register_of(definition)))
        first = FIRST_LINE.match(sent)
        assert first is not None, "each request opens with a line of its own"
        assert sent[first.end() :] == told, (name, tag)
        assert json.dumps(told)  # a text the page can show
