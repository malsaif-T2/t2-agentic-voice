"""The knowledge set's typed reading (agent_lab/knowledge/eval_set.py, plan 013's K1): the
committed set loads with the counts the plan registers, the recording agent ticks its three
groups and loads through the lab's definition, and a set that breaks a rule a runner relies on
is refused, naming the item and never a question's text."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
from agent_lab.check import read_draft
from agent_lab.definition_fields import DOCUMENTS_TOOL
from agent_lab.knowledge.eval_set import SET_FOLDER, SetError, load_set


def test_the_set_loads_with_the_counts_the_plan_registers() -> None:
    loaded = load_set()
    assert [group.id for group in loaded.groups] == ["grp-carecafe", "grp-stafftrv", "grp-products"]
    assert [document.stored for document in loaded.documents] == [
        "clinic.pdf",
        "hr.docx",
        "warranty.md",
        "baggage.pdf",
        "guide.docx",
        "cafe.md",
    ]
    assert all(loaded.path(document).is_file() for document in loaded.documents)
    questions = loaded.questions
    assert Counter(q.language for q in questions) == {"saudi": 50, "msa": 50, "english": 50}
    assert sum(not q.answerable for q in questions) == 10
    assert sum("cross_language" in q.kinds for q in questions) == 30


def test_the_recording_agent_ticks_the_sets_three_groups_in_order_and_no_tool() -> None:
    agent = json.loads((SET_FOLDER / "recording.agent.json").read_bytes())
    groups = [{"id": group.id, "name": group.name} for group in load_set().groups]
    assert agent["document_groups"] == groups
    assert (agent["format"], agent["languages"], agent["tools"]) == (1, ["ar-SA", "en"], [])


def test_the_recording_agent_loads_through_the_labs_definition_with_its_three_groups() -> None:
    """Read as the lab reads an imported file (its `document_groups`, D-149): no tool of its own,
    the set's three groups in order, and the agent built with the search alone."""
    draft = read_draft(json.loads((SET_FOLDER / "recording.agent.json").read_bytes()))
    assert draft.problems == () and draft.definition is not None and draft.agent is not None
    assert draft.definition.tools == ()
    groups = [(group.id, group.name) for group in load_set().groups]
    assert [(group.id, group.name) for group in draft.definition.document_groups] == groups
    assert [tool.name for tool in draft.agent.tools] == [DOCUMENTS_TOOL]


def _copy(folder: Path) -> Path:
    """The committed set's files under `folder`, each document's uploaded file alone."""
    names = [Path("documents") / document.stored for document in load_set().documents]
    (folder / "documents").mkdir()
    for name in (Path("outlines.toml"), Path("questions.toml"), Path("split.json"), *names):
        shutil.copyfile(SET_FOLDER / name, folder / name)
    return folder


def _edit(name: str, old: str, new: str) -> Callable[[Path], None]:
    def edit(folder: Path) -> None:
        text = (folder / name).read_text(encoding="utf-8")
        assert old in text
        (folder / name).write_bytes(text.replace(old, new, 1).encode("utf-8"))

    return edit


SAUDI_01 = "العيادات في مجمع الواحة تفتح يوم الجمعة؟ من الساعة كم لين كم؟"
SPAN_01 = 'span = "تعمل العيادات يوم الجمعة من 4 عصرًا حتى 10 مساءً فقط."\n'


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (_edit("questions.toml", 'document = "clinic"', 'document = "dentist"'), "saudi-01: its"),
        (_edit("questions.toml", SPAN_01, ""), "saudi-01: an answerable question names"),
        (_edit("questions.toml", 'id = "saudi-02"', 'id = "saudi-01"'), "saudi-01: the id is"),
        (
            _edit("questions.toml", '"direct", "number_or_name"', '"direct", "paraphrase"'),
            "saudi-01: an answerable question is direct",
        ),
        (_edit("outlines.toml", 'group = "grp-carecafe"', 'group = "grp-x"'), "clinic: its group"),
        (_edit("split.json", '"english-01": "held-out",\n', ""), "english-01: has no side"),
        (lambda folder: (folder / "documents" / "cafe.md").unlink(), "documents/cafe.md: missing"),
    ],
)
def test_a_set_that_breaks_a_rule_is_refused_naming_the_item_never_a_text(
    tmp_path: Path, change: Callable[[Path], None], said: str
) -> None:
    folder = _copy(tmp_path)
    load_set(folder)
    change(folder)
    with pytest.raises(SetError) as refused:
        load_set(folder)
    assert said in str(refused.value)
    assert SAUDI_01 not in str(refused.value) and "تعمل" not in str(refused.value)
