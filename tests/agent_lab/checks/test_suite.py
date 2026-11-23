"""A suite of scenario checks as a TOML file (agent_lab/checks/suite.py): the fixture suite
reads whole; a file that is not TOML, an unknown key, a turn said both during a reply and at a
tool, an operator that is not well formed, two scenarios of one id, a turn's own checks set on
the call and a turn at a tool right after another are each refused naming the file and the
place, never a value; and the language tags a suite takes are the library's three presets'
(GP-20)."""

from __future__ import annotations

from pathlib import Path
from typing import get_args

import pytest
from agent_lab.checks.suite import Scenario, Suite, SuiteError, Tag, load_suite
from pydantic import ValidationError
from t2_agentic_voice import Language

from tests.agent_lab.checks.support import SUITE

HEAD = 'agent = "clinic"\n[[scenarios]]\nid = "one"\nlanguage = "en"\n'


def _suite(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "broken.toml"
    path.write_bytes(text.encode("utf-8"))
    return path


def test_the_fixture_suite_reads_whole() -> None:
    suite = load_suite(SUITE)
    assert suite.agent == "clinic" and suite.repeats == 3
    assert [s.id for s in suite.scenarios] == [
        "finds_slots",
        "cut_in_over_a_search",
        "progress_while_waiting",
        "talked_over",
        "saudi_caller",
    ]
    (first,) = suite.scenarios[0].turns
    (call,) = first.expect.calls
    assert call.with_ == {"day": {"starts_with": "mon"}}
    assert suite.scenarios[1].turns[1].at == "tool_running"
    assert suite.scenarios[3].turns[1].during == "agent_speaking"
    assert suite.scenarios[4].turns[0].advance_s == 1.0
    assert suite.rubrics() == 3  # one rubric, three repeats
    assert not first.expect.blocked and not first.expect.notice  # held to neither


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("agent = [", "cannot be read as UTF-8 TOML"),
        (HEAD + '[[scenarios.turns]]\nsays = "Hi."\nwhen = "now"\n', "scenarios.0.turns.0.when"),
        (
            HEAD + '[[scenarios.turns]]\nsays = "Hi."\nduring = "agent_speaking"\n'
            'at = "tool_running"\n',
            "during the reply or at a tool, not both",
        ),
        (
            HEAD + '[[scenarios.turns]]\nsays = "Hi."\n'
            'expect = { calls = [{ tool = "x", with = { a = { matches = "(" } } }] }\n',
            "a: matches is not a regular expression",
        ),
        (
            HEAD + '[[scenarios.turns]]\nsays = "Hi."\n'
            'expect = { calls = [{ tool = "x", with = { a = { b = { any_of = "y" } } } }] }\n',
            "a.b: any_of is a list of values",
        ),
        (
            HEAD + '[[scenarios.turns]]\nsays = "Hi."\n'
            'expect = { calls = [{ tool = "x", with = { a = { absent = false } } }] }\n',
            "a: absent is true, alone",
        ),
        (
            HEAD + '[[scenarios.turns]]\nsays = "Hi."\n[[scenarios]]\nid = "one"\n'
            'language = "en"\n[[scenarios.turns]]\nsays = "Hi."\n',
            "each scenario's id is its own",
        ),
        (HEAD.replace('"en"', '"fr"') + '[[scenarios.turns]]\nsays = "Hi."\n', "language"),
    ],
)
def test_a_suite_that_breaks_a_rule_is_refused_naming_its_place(
    tmp_path: Path, text: str, said: str
) -> None:
    with pytest.raises(SuiteError, match=r"broken.toml") as refused:
        load_suite(_suite(tmp_path, text))
    assert said in str(refused.value)


@pytest.mark.parametrize("check", ["blocked", "notice"])
def test_a_turns_own_checks_set_on_the_call_are_refused(tmp_path: Path, check: str) -> None:
    text = HEAD + f'expect = {{ {check} = true }}\n[[scenarios.turns]]\nsays = "Hi."\n'
    with pytest.raises(SuiteError, match=r"broken.toml: scenarios\.0: ") as refused:
        load_suite(_suite(tmp_path, text))
    assert "a turn's checks" in str(refused.value)


def test_a_turn_said_at_a_tool_never_follows_another() -> None:
    turns = [
        {"says": "Check next week."},
        {"says": "Wait.", "at": "tool_running"},
        {"says": "Make it Wednesday.", "at": "tool_running"},
    ]
    with pytest.raises(ValidationError, match=r"turns\.2: ") as refused:
        Scenario.model_validate({"id": "one", "language": "en", "turns": turns})
    assert "Wednesday" not in str(refused.value)


def test_a_refusal_never_shows_the_value_it_refused(tmp_path: Path) -> None:
    text = HEAD + "[[scenarios.turns]]\nsays = '" + "Zebra" * 100 + "'\n"
    with pytest.raises(SuiteError, match=r"scenarios\.0\.turns\.0\.says") as refused:
        load_suite(_suite(tmp_path, text))
    assert "Zebra" not in str(refused.value)


def test_the_tags_a_suite_takes_are_the_librarys_presets() -> None:
    presets = [Language.saudi_arabic, Language.arabic, Language.english]
    assert set(get_args(Tag)) == {make(greeting="x").tag for make in presets}


def test_a_suite_with_no_scenario_is_refused() -> None:
    with pytest.raises(ValueError, match="scenarios"):
        Suite.model_validate({"agent": "clinic", "scenarios": []})
