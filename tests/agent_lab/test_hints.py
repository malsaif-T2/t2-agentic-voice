"""The tool hints (agent_lab/hints.py; plan 012's G8): over a fixture of 32 tool names, every write
marked as a read is warned and at most one read is, where the friend's first-word reading of
their 23 verbs misses their own `add_note`, `push_files` and `git_commit`; the description, the
parameters and the agent's count of tools each hinted in our words; and a hint never blocks."""

from __future__ import annotations

import re

import pytest
from agent_lab.hints import CHANGING, FEW_WORDS, MANY_TOOLS, ToolText, agent_hints, changes, hints

# Writes a server may mark as reads, the demo server's own among them.
WRITES = (
    "add_note",
    "delete_note",
    "push_files",
    "merge_pull_request",
    "fork_repository",
    "add_issue_comment",
    "git_commit",
    "slack_post_message",
    "create_issue",
    "update_file",
    "sendEmail",
    "cancel_order",
    "book_slot",
    "schedule_meeting",
    "set_reminder",
    "files.upload",
    "approveRequest",
)
# Reads, the demo server's own among them; `get_schedule` is the one a word list cannot tell.
READS = (
    "list_notes",
    "read_note",
    "slow_lookup",
    "get_file_contents",
    "search_issues",
    "read_resource",
    "find_slots",
    "check_order",
    "get_weather",
    "list_repositories",
    "search_code",
    "get_schedule",
    "lookup_customer",
    "getForecast",
    "read.messages",
)
# Their 23 verbs, which they read on a name's first word alone (their `tools/review.py`).
THEIRS = frozenset(
    [
        "send",
        "delete",
        "remove",
        "create",
        "update",
        "modify",
        "manage",
        "write",
        "edit",
        "move",
        "book",
        "cancel",
        "buy",
        "purchase",
        "pay",
        "charge",
        "refund",
        "transfer",
        "block",
        "post",
        "publish",
        "submit",
        "start",
    ]
)
CHANGED = "Marked reads, but its name says it changes things."


def _theirs(name: str) -> bool:
    verb = re.search(r"[A-Za-z]+", name.rpartition("__")[2].replace("_", " "))
    return verb is not None and verb.group().lower() in THEIRS


def test_the_verbs_are_their_23_and_23_of_ours() -> None:
    assert len(THEIRS) == 23 and THEIRS <= CHANGING and len(CHANGING) == 46


def test_every_write_is_warned_and_at_most_one_read(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(WRITES) + len(READS) == 32
    warned = [name for name in WRITES if CHANGED in hints(ToolText(name, "Six words describe it."))]
    false = [name for name in READS if changes(name)]
    theirs = [name for name in WRITES if _theirs(name)]
    with capsys.disabled():
        print(
            f"\nhints: {len(warned)} of {len(WRITES)} writes warned (theirs {len(theirs)}), "
            f"{len(false)} of {len(READS)} reads warned"
        )
    assert warned == list(WRITES)
    assert len(false) <= 1
    assert not any(_theirs(name) for name in ("add_note", "push_files", "git_commit"))


def test_a_name_is_read_on_every_word() -> None:
    assert changes("git_commit") and changes("sendEmail") and changes("files.upload")
    assert changes("HTTPPostRequest") and changes("item-archive")
    assert not changes("bookmarks_list") and not changes("closest_store")


def test_a_tool_marked_as_one_that_changes_things_gets_no_warning() -> None:
    assert hints(ToolText("add_note", "Add a note to the caller's file.", reads=False)) == ()


def test_a_short_description_and_parameters_with_none() -> None:
    (short,) = hints(ToolText("find_slots", "Find slots."))
    assert short.startswith("Its description is 2 words")
    assert hints(ToolText("find_slots", " ".join(["word"] * FEW_WORDS))) == ()
    (bare,) = hints(
        ToolText("find_slots", "Find the open times on a day.", (("day", ""), ("hour", "  ")))
    )
    assert bare.startswith("2 parameters have no description")
    (one,) = hints(ToolText("find_slots", "Find the open times on a day.", (("day", ""),)))
    assert one.startswith("A parameter has no description")


def test_an_agent_is_hinted_past_5_tools() -> None:
    assert agent_hints(MANY_TOOLS) == () and MANY_TOOLS == 5
    (many,) = agent_hints(6)
    assert many.startswith("6 tools")
