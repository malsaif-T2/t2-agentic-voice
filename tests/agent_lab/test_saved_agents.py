"""The owner's saved agents kept in the repository (apps/agent-lab/saved-agents/, HOSTING.md), each
as the page's Export writes it: every one still reads with no problem, so a new server imports it
as it is, and none holds a token or a field only the server sets; each dumps byte for byte as its
file holds it; and, with no document group ticked, what each tells the model (its system prompt in
each of its languages on a fixed day, held in its Arabic register as its calls are, and each
tool's schema and bounds) reads as before plan 013 (K6). The digests were taken at that plan's
start (e4e39850), before its search of documents; a change here is deliberate, and writes
them again from `told`. Beside them, the demo's Document assistant (`DEMO`, the owner's of
2026-12-01), which ticks a group of the knowledge set's documents
(apps/agent-lab/evals/knowledge/documents/): it imports and dumps as the others do."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.check import read_draft
from agent_lab.compose import compose, register_of
from agent_lab.definition_format import upgraded_text
from t2_agentic_voice import Tool
from t2_agentic_voice.agent.prompt import compose_prompt

SAVED = Path(__file__).resolve().parents[2] / "apps" / "agent-lab" / "saved-agents"
FILES = sorted(SAVED.glob("*.agent.json"))
DAY: Final = date(2026, 11, 23)
# The demo's Document assistant, which ticks document groups (the module's docstring).
DEMO: Final = "lab-1w3oy4lw"
# The SHA-256 of what each saved agent tells the model (`told`), by its id, at e4e39850.
TOLD: Final = {
    "lab-6vl4m7hh": "da62d6f526d162cd3dc6f357dd37b8530d31d9d2d323fb9818c0e0fe8d3ea367",
    "lab-8626h2py": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
    "lab-9mlflpfr": "d70acf0322dda2a228331fd11494697331eba96a31ae6202d4782bd3f01531b7",
    "lab-aiiw7h4w": "660c44f233ed3faa69bcc36240a98f5114f8fb632b5bf5b738ec94d91832c116",
    "lab-cwctwkwv": "c7b9fc44b077f816b1de4cc6120a25f77417cf86da04702aa5c9a11b4b5d6e59",
    "lab-eh1py133": "e34a223d775141dce3bbb870c5ae0f185a666c78dc54e6d503b846b9fba99f51",
    "lab-gc7vz7jj": "e34a223d775141dce3bbb870c5ae0f185a666c78dc54e6d503b846b9fba99f51",
    "lab-h389ugpb": "678c3c82b21df72a3e0b4102f389227de8aa263d56b21ec6c957e6de72b497fc",
    "lab-j7psp994": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
    "lab-kd8h3puo": "a359fc53a5cfde1f2b59558a147c69c6973b7f49ecf5d550b52cdd97f0b7d0f8",
    "lab-nsldzew0": "ddfa4b35829b563578bbb9600ee1c60be4cf3ce02f2dd5446884fa82cfb0f022",
    "lab-qx4hjgzt": "1a9e1cb24dcbc564761955f040e5aa70d55f43d47460a0493ceda4371832b577",
    "lab-th1i1py5": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
    "lab-u72i40jr": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
    "lab-ufmz5rvr": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
    "lab-xdz90v9w": "e9ba299312718ed624c618b4fceb15db185670330b5ec7107fe41f5094e58326",
}


def _keys(value: Any) -> set[str]:
    """Every key of `value`, at any depth."""
    if isinstance(value, dict):
        return set(value) | {key for held in value.values() for key in _keys(held)}
    if isinstance(value, list):
        return {key for held in value for key in _keys(held)}
    return set()


def _id(path: Path) -> str:
    return path.name.removesuffix(".agent.json")


def told(path: Path) -> str:
    """The SHA-256 of what the agent `path` holds tells the model (the module's docstring)."""
    definition = upgraded_text(path.read_bytes())
    agent = compose(definition, agent_id=_id(path), revision=1)
    register = register_of(definition)
    said = [
        compose_prompt(
            agent,
            language=tag,
            today=DAY,
            register=register or "saudi",
            held=register is not None,
        )
        for tag in definition.languages
    ]
    for tool in agent.tools:
        assert isinstance(tool, Tool)
        schema = tool.tool_schema()
        shown = {
            "name": schema.name,
            "description": schema.description,
            "parameters": dict(schema.parameters),
            "timeout_s": tool.timeout_s,
            "progress": tool.progress,
            "progress_after_s": tool.progress_after_s,
            "model_line": tool.model_line,
            "on_interrupt": tool.on_interrupt,
        }
        said.append(json.dumps(shown, ensure_ascii=False))
    return hashlib.sha256("\n\n".join(said).encode("utf-8")).hexdigest()


def test_the_owners_16_agents_and_the_demos_document_assistant_are_kept() -> None:
    assert len(TOLD) == 16
    assert sorted([*TOLD, DEMO]) == [_id(path) for path in FILES]


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_a_saved_agent_imports_as_it_is_and_holds_no_token(path: Path) -> None:
    raw = json.loads(path.read_text(encoding="utf-8"))
    draft = read_draft(raw)
    assert draft.problems == () and draft.definition is not None
    groups = raw.pop("document_groups", [])  # a group's id is the store's, not the agent's
    assert all(set(group) == {"id", "name"} for group in groups)  # never a document
    assert not _keys(raw) & {"token", "has_token", "id", "revision"}


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_a_saved_agent_dumps_byte_for_byte(path: Path) -> None:
    """As the server serves it to the page, indented as the page's Export writes it."""
    definition = upgraded_text(path.read_bytes())
    assert (definition.document_groups != ()) == (_id(path) == DEMO)
    dumped = json.dumps(definition.model_dump(mode="json"), indent=2, ensure_ascii=False)
    assert (dumped + "\n").encode("utf-8") == path.read_bytes()


@pytest.mark.parametrize(
    "path", [path for path in FILES if _id(path) in TOLD], ids=lambda path: path.name
)
def test_a_saved_agent_tells_the_model_what_it_did(path: Path) -> None:
    assert told(path) == TOLD[_id(path)]
