"""An agent's document groups in its definition (agent_lab/definition.py, plan 013): optional,
so `format` stays 1 and a definition with none dumps as before; at most 10, each an id of the
store's pattern, once each, and a one-line name of at most 60 characters, the shape the arms'
recording agent is written in; the search's slot counted, 7 other tools at most with a group
ticked; Export and Import carrying the ids and names alone, an agent whose groups are missing
still read and built; and `search_documents` reserved, beside the library's own names, refused
for a mock or an MCP tool (the MCP names' rule moves it aside: mcp/test_names.py). Each refusal
is at its field's path in our words, never holding the value sent."""

from __future__ import annotations

import json
from typing import Any, Final

import pytest
from agent_lab.check import read_draft
from agent_lab.definition import LIMITS
from agent_lab.definition_fields import DOCUMENTS_TOOL, LAB_TOOLS, OWN_TOOLS
from agent_lab.definition_format import FORMAT, upgraded
from agent_lab.knowledge import tool
from t2_agentic_voice import Tool

from tests.agent_lab.drafts import PLANTED, base, mock
from tests.agent_lab.mcp_drafts import remote, server

GROUPS: Final = [
    {"id": "grp-carecafe", "name": "Care clinic and café"},
    {"id": "grp-bag00001", "name": "Baggage rules"},
]


def _refused(raw: dict[str, Any], path: str) -> str:
    """The one problem `raw` is refused with, checked to be at `path` and to hold no planted
    value."""
    problems = read_draft(raw).problems
    assert [problem.path for problem in problems] == [path], problems
    (problem,) = problems
    assert PLANTED not in problem.message
    return problem.message


def test_the_groups_limits_are_the_plans() -> None:
    assert (LIMITS.document_groups, LIMITS.group_name_characters, LIMITS.tools) == (10, 60, 8)


def test_groups_read_in_the_recording_agents_shape_and_dump_as_given() -> None:
    made = upgraded(base(document_groups=GROUPS))
    assert made.format == FORMAT == 1
    assert [(group.id, group.name) for group in made.document_groups] == [
        ("grp-carecafe", "Care clinic and café"),
        ("grp-bag00001", "Baggage rules"),
    ]
    assert made.model_dump(mode="json")["document_groups"] == GROUPS


@pytest.mark.parametrize("raw", [base(), base(document_groups=[])])
def test_a_definition_with_no_group_dumps_as_before(raw: dict[str, Any]) -> None:
    dumped = upgraded(raw).model_dump(mode="json")
    assert "document_groups" not in dumped
    assert dumped == upgraded(base()).model_dump(mode="json")


@pytest.mark.parametrize(
    ("groups", "path"),
    [
        ([{"id": f"grp-{n:08d}", "name": "A group"} for n in range(11)], "document_groups"),
        ([GROUPS[0], {"id": "grp-carecafe", "name": "Another"}], "document_groups[1].id"),
        ([{"id": f"grp-{PLANTED}", "name": "A group"}], "document_groups[0].id"),
        ([{"id": "GRP-CARECAFE", "name": "A group"}], "document_groups[0].id"),
        ([{"id": "grp-care", "name": "A group"}], "document_groups[0].id"),
        ([{"id": "grp-carecafe", "name": f"Two\nlines {PLANTED}"}], "document_groups[0].name"),
        ([{"id": "grp-carecafe", "name": "   "}], "document_groups[0].name"),
        ([{"id": "grp-carecafe", "name": "x" * 61}], "document_groups[0].name"),
        ([{"id": "grp-carecafe"}], "document_groups[0].name"),
        ([{"id": "grp-carecafe", "name": "A group", "text": PLANTED}], "document_groups[0]"),
    ],
)
def test_a_group_is_refused_at_its_field(groups: list[dict[str, Any]], path: str) -> None:
    _refused(base(document_groups=groups), path)


def test_ten_groups_with_names_of_60_characters_are_taken() -> None:
    groups = [{"id": f"grp-{n:08d}", "name": "x" * 60} for n in range(10)]
    assert len(upgraded(base(document_groups=groups)).document_groups) == 10


def test_the_search_takes_a_slot_of_the_tools() -> None:
    seven = [mock(f"tool_{n}") for n in range(7)]
    eight = [*seven, mock("tool_7")]
    assert len(upgraded(base(tools=eight)).tools) == 8  # no group: all 8 for its own
    assert len(upgraded(base(tools=seven, document_groups=GROUPS)).tools) == 7
    message = _refused(base(tools=eight, document_groups=GROUPS), "tools")
    assert "7" in message


def test_import_and_export_carry_the_groups_and_a_missing_group_still_loads() -> None:
    """A file names its groups by id and name alone, never a document; read where no group is
    held (no documents wired: `NO_DOCUMENTS`), the agent is still built, its search there."""
    draft = read_draft(json.loads(json.dumps(base(document_groups=GROUPS))))
    assert draft.problems == () and draft.definition is not None and draft.agent is not None
    exported = json.dumps(draft.definition.model_dump(mode="json"), ensure_ascii=False)
    assert json.loads(exported)["document_groups"] == GROUPS
    assert upgraded(json.loads(exported)) == draft.definition
    search = draft.agent.tools[-1]
    assert isinstance(search, Tool) and search.name == DOCUMENTS_TOOL
    assert search.description == tool.TOLD_NONE_HELD  # no group held to name


def test_the_lab_reserves_its_search_beside_the_librarys_own_names() -> None:
    assert LAB_TOOLS == {DOCUMENTS_TOOL} == {tool.NAME} == {"search_documents"}
    assert not LAB_TOOLS & OWN_TOOLS


@pytest.mark.parametrize(
    ("raw", "path"),
    [
        (base(tools=[mock(DOCUMENTS_TOOL)]), "tools[0].name"),
        (base(tools=[remote(name=DOCUMENTS_TOOL)], mcp_servers=[server()]), "tools[0].name"),
    ],
)
def test_a_tool_named_as_the_search_is_refused(raw: dict[str, Any], path: str) -> None:
    message = _refused(raw, path)
    assert message == "This name is Agent Lab's own search of documents: pick another."
