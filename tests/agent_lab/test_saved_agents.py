"""The owner's saved agents kept in the repository (apps/agent-lab/saved-agents/, HOSTING.md), each
as the page's Export writes it: every one still reads with no problem, so a new server imports it
as it is, and none holds a token or a field only the server sets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from agent_lab.check import read_draft

SAVED = Path(__file__).resolve().parents[2] / "apps" / "agent-lab" / "saved-agents"
FILES = sorted(SAVED.glob("*.agent.json"))


def _keys(value: Any) -> set[str]:
    """Every key of `value`, at any depth."""
    if isinstance(value, dict):
        return set(value) | {key for held in value.values() for key in _keys(held)}
    if isinstance(value, list):
        return {key for held in value for key in _keys(held)}
    return set()


def test_the_owners_16_agents_are_kept() -> None:
    assert len(FILES) == 16


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_a_saved_agent_imports_as_it_is_and_holds_no_token(path: Path) -> None:
    raw = json.loads(path.read_text(encoding="utf-8"))
    draft = read_draft(raw)
    assert draft.problems == () and draft.definition is not None
    assert not _keys(raw) & {"token", "has_token", "id", "revision"}
