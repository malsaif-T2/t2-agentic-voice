"""The library's agent built from a definition (agent_lab/compose.py) and the runtime's own
(agent_lab/starter.py): named by the id, `r<revision>`, a general agent whose instructions are
evidence, each language from its preset with its greeting and the three `working` wordings, the
user's instructions then the Najdi line for Saudi Arabic then the tools line, then for an agent
of one language its one-language line, its register from its one Arabic, with no IO; a library
refusal named by its field and never its value; and the starter in all three languages with the
owner's kept line, under which every saved agent is put."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from agent_lab import compose as composing
from agent_lab.compose import (
    NAJDI,
    ONE_LANGUAGE,
    WORKING_WORDINGS,
    ComposeError,
    compose,
    register_of,
    tools_line,
)
from agent_lab.definition import Tag
from agent_lab.definition_format import upgraded
from agent_lab.mock_tools import WORKING
from agent_lab.starter import NOT_CHOSEN, STARTER, STARTER_NAME
from pydantic import BaseModel
from t2_agentic_voice import Tool, render_prompt

from tests.agent_lab.drafts import base, example_draft, mock
from tests.agent_lab.fakes import FakeCallAgents


def test_the_agent_is_named_by_its_id_and_runs_as_a_general_agent(tmp_path: Path) -> None:
    definition = upgraded(example_draft("clinic"))
    agent = compose(definition, agent_id="lab-k3m9x2pq", revision=3)
    assert (agent.name, agent.version) == ("lab-k3m9x2pq", "r3")
    assert agent.framing == "general" and agent.instructions_as_evidence
    assert agent.ask_on_uncertain_overlaps and agent.time_zone == timedelta(hours=3)
    assert [language.tag for language in agent.languages] == ["ar-SA", "en"]
    for language in agent.languages:
        assert language.greeting == definition.greetings[language.tag]
        assert dict(language.progress) == {WORKING: WORKING_WORDINGS[language.tag]}
    (tool,) = agent.tools
    assert isinstance(tool, Tool) and tool.name == "find_slots" and tool.progress == WORKING
    assert list(tmp_path.iterdir()) == []


def test_the_working_wordings_are_the_owners_kept_ones() -> None:
    assert WORKING_WORDINGS == {
        "ar-SA": ("لحظة من فضلك.", "خلني أشوف.", "ثواني بس."),
        "ar": ("لحظة من فضلك.", "دعني أتحقق.", "ثوانٍ فقط."),
        "en": ("One moment.", "Let me check.", "Just a second."),
    }


def test_the_instructions_then_the_najdi_line_then_the_tools_line() -> None:
    definition = upgraded(example_draft("clinic"))
    agent = compose(definition, agent_id="lab-k3m9x2pq", revision=1)
    line = "Your one tool is find_slots; you have no others."
    tags: tuple[Tag, ...] = ("ar-SA", "en")
    told = {tag: render_prompt(agent, tag) for tag in tags}
    assert f"{definition.instructions}\n\n{NAJDI}\n\n{line}" in told["ar-SA"]
    assert f"{definition.instructions}\n\n{line}" in told["en"] and NAJDI not in told["en"]
    assert not any(alone in told[tag] for alone in ONE_LANGUAGE.values() for tag in tags)


@pytest.mark.parametrize(
    ("tag", "name"), [("en", "English"), ("ar-SA", "Arabic"), ("ar", "Arabic")]
)
def test_an_agent_of_one_language_answers_in_it_whatever_the_caller_speaks(
    tag: Tag, name: str
) -> None:
    assert ONE_LANGUAGE[tag] == (
        f"You speak only {name}: answer in {name} in every reply of the call, whatever language "
        "the caller speaks."
    )
    definition = upgraded(base(languages=[tag], greetings={tag: "Hello."}))
    agent = compose(definition, agent_id="lab-k3m9x2pq", revision=1)
    told = render_prompt(agent, tag, register=register_of(definition))
    line = "Your one tool is find_slots; you have no others."
    assert f"{line}\n\n{ONE_LANGUAGE[tag]}\n\n" in told
    assert sum(told.count(alone) for alone in set(ONE_LANGUAGE.values())) == 1


def test_the_tools_line() -> None:
    assert tools_line([]) == "You have no tools."
    assert tools_line(["a"]) == "Your one tool is a; you have no others."
    assert tools_line(["a", "b"]) == "Your tools are a and b; you have no others."
    assert tools_line(["a", "b", "c"]) == "Your tools are a, b and c; you have no others."
    agent = compose(upgraded(base(tools=[])), agent_id="lab-k3m9x2pq", revision=1)
    assert "You have no tools." in render_prompt(agent, "en")


@pytest.mark.parametrize(
    ("languages", "register"),
    [(["ar-SA", "en"], "saudi"), (["ar"], "msa"), (["en", "ar"], "msa"), (["en"], None)],
)
def test_the_register_follows_the_agents_one_arabic(
    languages: list[str], register: str | None
) -> None:
    greetings = dict.fromkeys(languages, "Hello.")
    definition = upgraded(base(languages=languages, greetings=greetings))
    assert register_of(definition) == register


def test_a_tool_the_library_refuses_is_named_by_its_index(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*args: object, **kwargs: object) -> Tool:
        class Planted(BaseModel):
            planted: int

        Planted.model_validate({"planted": "planted-value"})
        raise AssertionError

    monkeypatch.setattr(composing, "mock_tool", refused)
    with pytest.raises(ComposeError) as raised:
        compose(upgraded(base(tools=[mock(), mock("other")])), agent_id="lab-k3m9x2pq", revision=1)
    assert raised.value.field == "tools[0]"
    assert "planted" not in str(raised.value) and raised.value.__cause__ is None
    assert raised.value.__suppress_context__


def test_an_agent_the_library_refuses_is_the_whole_definition() -> None:
    with pytest.raises(ComposeError) as raised:
        compose(upgraded(base()), agent_id="Planted Name", revision=1)
    assert raised.value.field == "" and "Planted" not in raised.value.message
    assert raised.value.__suppress_context__


def test_the_starter_speaks_the_three_languages_with_the_kept_line() -> None:
    assert STARTER.name == STARTER_NAME == "agent-lab"
    assert [language.tag for language in STARTER.languages] == ["ar-SA", "ar", "en"]
    assert {language.tag: language.greeting for language in STARTER.languages} == NOT_CHOSEN
    assert NOT_CHOSEN == {
        "ar-SA": "ما اخترت وكيل لهالمكالمة. اختر وكيل وابدأ المكالمة من جديد.",
        "ar": "لم يُختر وكيل لهذه المكالمة. اختر وكيلًا وابدأ المكالمة من جديد.",
        "en": "No agent was chosen for this call. Pick an agent and start the call again.",
    }
    assert STARTER.framing == "general" and STARTER.tools == () and STARTER.instructed


@pytest.mark.parametrize("languages", [["ar-SA", "en"], ["ar", "en"], ["en"], ["ar"]])
def test_every_saved_agent_is_put_under_the_starter(languages: list[str]) -> None:
    greetings = dict.fromkeys(languages, "Hello.")
    definition = upgraded(base(languages=languages, greetings=greetings))
    agents = FakeCallAgents(STARTER)
    agent = compose(definition, agent_id="lab-k3m9x2pq", revision=1)
    assert agents.put(agent, register=register_of(definition)) == 1
    assert agents.put(agent, register=register_of(definition)) == 2
    assert agents.names() == ("lab-k3m9x2pq",)
