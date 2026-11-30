"""The lab's search of documents (agent_lab/knowledge/tool.py; D-148, D-149): one
`search_documents` over an agent's ticked groups, the library's `knowledge_tool` with the query
alone, its description naming each ticked group the documents hold and what it holds, a missing
one left out; 5 passages of about 2,000 characters, a 3 s timeout and the agent's own working
line after the lab's 1.5 s; a base made for the ticked ids, its passages' titles as the base
made them; `NO_DOCUMENTS`, whose every search says the documents are not reachable, the tool
then naming no group below its words; and, through
`compose`, no search for an agent that ticks no group, the search last and in the tools line for
one that does, the passages framed as data over `TextCall` with a fake model. Every group,
document and passage is made up for the test."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

import pytest
from agent_lab.compose import Wiring, compose
from agent_lab.definition import DocumentGroup
from agent_lab.definition_format import upgraded
from agent_lab.knowledge.tool import (
    NAME,
    NO_DOCUMENTS,
    NOT_REACHABLE,
    TOLD,
    TOLD_NONE_HELD,
    Group,
    documents_tool,
)
from agent_lab.mock_tools import WORKING
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import (
    CallContext,
    Caller,
    Tool,
    ToolError,
    ToolResult,
    VoiceAgent,
    VoiceSettings,
    render_prompt,
)
from t2_agentic_voice.actions.knowledge import MORE
from t2_agentic_voice.evals import FakeKnowledgeBase, KnowledgeSearch, ScriptedLLM, TextCall
from t2_agentic_voice.ports import KnowledgeBase, Passage

from tests.agent_lab.drafts import base

CALLER: Final = Caller(subject="made-up-subject")
CLINIC: Final = Group(
    name="Clinic policies", description="Opening hours,  bookings\nand cancellations."
)
BAGGAGE: Final = Group(name="Baggage rules", description="What a passenger may carry.")
HELD: Final = {"grp-clinic01": CLINIC, "grp-baggage1": BAGGAGE}
# Ticked as the definition holds them: one group the documents do not hold among them.
TICKED: Final = (
    DocumentGroup(id="grp-baggage1", name="Baggage rules"),
    DocumentGroup(id="grp-gone0001", name="A group deleted since"),
    DocumentGroup(id="grp-clinic01", name="Clinic policies"),
)
LIQUIDS: Final = Passage(
    id="doc-k3m9x2pq-3",
    title="Baggage rules › Carry-on guide › Liquids",
    text="Liquids go in bottles of 100 ml at most, in one clear bag.",
    score=0.031,
    source="Baggage rules › Carry-on guide",
)


class FakeDocuments:
    """The lab's documents held in memory (tool.py's `Documents`): `held` by id, and each base
    made kept with the ids it searches, a fake one over `passages`."""

    def __init__(self, held: Mapping[str, Group], passages: Sequence[Passage] = ()) -> None:
        self.held, self.passages = dict(held), tuple(passages)
        self.made: list[tuple[tuple[str, ...], FakeKnowledgeBase]] = []

    def groups(self) -> Mapping[str, Group]:
        return self.held

    def searching(self, ids: Sequence[str]) -> KnowledgeBase:
        made = FakeKnowledgeBase(self.passages)
        self.made.append((tuple(ids), made))
        return made


def _searched(tool: Tool, query: str = "liquids") -> ToolResult:
    """What one search of `tool` gives back, in an English reply."""
    ctx = CallContext(caller=CALLER, call_id="call-1", language="en")
    result: ToolResult = asyncio.run(tool.function(ctx, query))
    return result


def test_the_search_is_the_librarys_named_and_timed_for_the_lab() -> None:
    tool = documents_tool(TICKED, FakeDocuments(HELD))
    assert tool.name == NAME == "search_documents"
    schema: Any = tool.tool_schema().parameters
    assert list(schema["properties"]) == ["query"] and schema["required"] == ["query"]
    assert (tool.timeout_s, tool.progress, tool.progress_after_s) == (3.0, WORKING, 1.5)
    assert tool.model_line and tool.on_interrupt == "cancel"  # its own line; a read


def test_its_description_names_each_ticked_group_held_and_what_it_holds() -> None:
    tool = documents_tool(TICKED, FakeDocuments(HELD))
    assert tool.description == (
        f"{TOLD}\nThe groups:\n"
        "- Baggage rules: What a passenger may carry.\n"
        "- Clinic policies: Opening hours, bookings and cancellations."
    )
    assert "deleted" not in tool.description  # a missing group is left out


def test_it_is_told_to_search_each_new_question_before_saying_it_does_not_know() -> None:
    # The owner's try (2026-11-30): told "once for any question", the model answered a later
    # question "I don't have that" from an earlier search's passages, without searching it.
    assert "once for any question" not in TOLD
    assert "Search for each new question, even when an earlier search did not cover it" in TOLD
    assert "say you do not know only after searching for that question" in TOLD


def test_a_search_is_of_the_ticked_ids_with_the_query_alone() -> None:
    documents = FakeDocuments(HELD, [LIQUIDS])
    result = _searched(documents_tool(TICKED, documents))
    ((ids, made),) = documents.made
    assert ids == ("grp-baggage1", "grp-gone0001", "grp-clinic01")
    assert made.searches == [
        KnowledgeSearch(query="liquids", language="en", caller=CALLER, limit=5)
    ]
    assert result.data == {
        "passages": [{"id": LIQUIDS.id, "title": LIQUIDS.title, "text": LIQUIDS.text}]
    }
    assert LIQUIDS.title in result.evidence and LIQUIDS.text in result.evidence


def test_five_passages_of_2000_characters_are_read_whole() -> None:
    many = [LIQUIDS.model_copy(update={"id": f"p-{n}", "text": "w" * 2000}) for n in range(7)]
    result: Any = _searched(documents_tool(TICKED, FakeDocuments(HELD, many))).data
    assert [p["text"] for p in result["passages"]] == ["w" * 2000] * 5
    longer = LIQUIDS.model_copy(update={"text": "w" * 2001})
    cut: Any = _searched(documents_tool(TICKED, FakeDocuments(HELD, [longer]))).data
    assert cut["passages"][0]["text"] == "w" * 2000 + MORE


def test_no_documents_holds_no_group_and_says_every_search_is_not_reachable() -> None:
    assert NO_DOCUMENTS.groups() == {}
    tool = documents_tool(TICKED, NO_DOCUMENTS)
    assert tool.description == TOLD_NONE_HELD
    assert "below" not in tool.description and "this agent's groups" in tool.description
    assert TOLD_NONE_HELD.replace("this agent's groups", "the groups below") == TOLD
    with pytest.raises(ToolError) as refused:
        _searched(tool)
    assert refused.value.message == NOT_REACHABLE


def _agent(wiring: Wiring | None = None, **fields: Any) -> VoiceAgent:
    return compose(upgraded(base(**fields)), agent_id="lab-k3m9x2pq", revision=1, wiring=wiring)


def test_an_agent_that_ticks_no_group_has_no_search() -> None:
    documents = FakeDocuments(HELD)
    for agent in (_agent(Wiring(documents=documents)), _agent(document_groups=[])):
        assert [tool.name for tool in agent.tools] == ["find_slots"]
        assert "Your one tool is find_slots; you have no others." in render_prompt(agent, "en")
    assert documents.made == []


def test_an_agent_that_ticks_groups_has_the_search_last_and_in_its_tools_line() -> None:
    ticked = [each.model_dump() for each in TICKED]
    agent = _agent(Wiring(documents=FakeDocuments(HELD)), document_groups=ticked)
    assert [tool.name for tool in agent.tools] == ["find_slots", "search_documents"]
    line = "Your tools are find_slots and search_documents; you have no others."
    assert line in render_prompt(agent, "en")
    shown = _agent(document_groups=ticked).tools[-1]  # no documents given: NO_DOCUMENTS
    assert isinstance(shown, Tool) and shown.description == TOLD_NONE_HELD


def test_a_call_reads_the_passages_framed_as_data_with_their_titles() -> None:
    ticked = [each.model_dump() for each in TICKED]
    agent = _agent(Wiring(documents=FakeDocuments(HELD, [LIQUIDS])), document_groups=ticked)
    llm = ScriptedLLM(
        [
            ScriptedLLM.call_tool("search_documents", query="liquids in carry-on"),
            ScriptedLLM.reply("Liquids go in bottles of 100 ml at most."),
        ]
    )

    async def scene() -> None:
        settings = for_the_lab(VoiceSettings(env="test"))
        async with TextCall(agent, llm=llm, settings=settings, language="en") as call:
            turn = await call.user("How much liquid can I take on board?")
            await call.advance(5.0)
            turn.expect.said(contains="100 ml")
            assert call.violations == ()

    asyncio.run(scene())
    (result,) = [m.content for m in llm.requests[1].messages if m.role == "tool"]
    assert 'tool="search_documents"' in result
    data = json.loads(result.split(">", 1)[1].rsplit("<", 1)[0])
    assert data["passages"][0]["title"] == "Baggage rules › Carry-on guide › Liquids"
    offered = {tool.name: tool for tool in llm.requests[0].tools}
    assert "line_for_caller" in json.dumps(offered[NAME].parameters)  # the agent's own line
