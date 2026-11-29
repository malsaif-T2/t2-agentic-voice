"""The name the model sees for a server's tool (agent_lab/mcp/names.py, D-142): a dot and any
other character the library refuses become `_`, a digit first gets `t_`, 70 characters are cut
to 60, a clash within the agent gets `_2` and on, the library's own tools' names and Agent Lab's
`search_documents` included; and
the module's copy of the library's tool-name rule tied to the library's own (GP-20), every name
it makes passing it."""

from __future__ import annotations

import re

import pytest
from agent_lab.definition_fields import LAB_TOOLS, OWN_TOOLS
from agent_lab.mcp import names
from agent_lab.mcp.names import CUT_AT, model_name
from t2_agentic_voice.domain.ports.chat_model import TOOL_NAME


def test_the_copy_of_the_librarys_rule_is_its_own() -> None:
    assert rf"^{names.STARTS}{names.HOLDS}{{0,{names.MOST - 1}}}$" == TOOL_NAME
    assert CUT_AT == 60 and len("_99") <= names.MOST - CUT_AT


@pytest.mark.parametrize(
    ("remote", "seen"),
    [
        ("list_notes", "list_notes"),
        ("get-file", "get-file"),
        ("notes.add", "notes_add"),
        ("github.repos.get", "github_repos_get"),
        ("2fa.check", "t_2fa_check"),
        ("9", "t_9"),
        ("-dash", "t_-dash"),
        ("_private", "_private"),
        ("send mail/now", "send_mail_now"),
        ("قائمة", "_____"),
        ("", "t_"),
    ],
)
def test_each_name_becomes_one_the_library_takes(remote: str, seen: str) -> None:
    made = model_name(remote, ())
    assert made == seen and re.fullmatch(TOOL_NAME, made)


def test_seventy_characters_are_cut_to_sixty() -> None:
    long = "a" * 70
    assert model_name(long, ()) == "a" * 60
    assert model_name("9" + "b" * 69, ()) == "t_9" + "b" * 57


def test_a_clash_within_the_agent_gets_a_number() -> None:
    assert model_name("add_note", ["add_note"]) == "add_note_2"
    assert model_name("add.note", ["add_note", "add_note_2"]) == "add_note_3"
    assert model_name("add_note", ["add_note_2"]) == "add_note"
    long = "c" * 70
    clashed = model_name(long, ["c" * 60])
    assert clashed == "c" * 60 + "_2" and re.fullmatch(TOOL_NAME, clashed)


@pytest.mark.parametrize("own", sorted(OWN_TOOLS | LAB_TOOLS))
def test_the_librarys_and_the_labs_own_tools_names_are_taken(own: str) -> None:
    assert model_name(own, ()) == f"{own}_2"


def test_every_name_made_passes_the_librarys_rule() -> None:
    odd = ["a.b-c_d", "0", ".", "x" * 128, "A" * 128 + ".z", "ok", "ok", "ok"]
    taken: list[str] = []
    for remote in odd:
        made = model_name(remote, taken)
        assert re.fullmatch(TOOL_NAME, made) and made not in taken
        taken.append(made)
    assert taken[-3:] == ["ok", "ok_2", "ok_3"]
