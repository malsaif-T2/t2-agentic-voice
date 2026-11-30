"""A document parsed in a child process (agent_lab/knowledge/parse_child.py, jobs.py; D-149): the
child's answer, its parse or its fault; a real child of this interpreter, isolated, giving back
the parse the lab's process would make and its refusal by kind, spawned apart from the console's
Ctrl+C, so a stop of the lab leaves its document to the next start; and a parser that hangs, killed
at its limit, its document failed ("It could not be read"), the next document indexed, and the
hung one never queued again at the next start. Real processes: every document is made up."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.knowledge.jobs import COULD_NOT_READ
from agent_lab.knowledge.parse import ParsedDocument, ParseError, parse
from agent_lab.knowledge.parse_child import (
    Answer,
    ParseStoppedError,
    answer,
    in_child,
    main,
)

from tests.agent_lab.knowledge.store_support import (
    BAGS,
    OTHER_TEXT,
    TEXT,
    Counted,
    in_process,
    opened,
    rows,
    uploaded,
)

# A child that never answers: it sleeps far past any limit a test gives.
HANGS: Final = (sys.executable, "-c", "import time; time.sleep(120)")


def test_the_childs_answer_is_its_parse_or_its_fault() -> None:
    parsed = Answer.model_validate_json(answer(TEXT, "md")).read()
    assert parsed == parse(TEXT, name="made-up.md")
    with pytest.raises(ParseError) as refused:
        Answer.model_validate_json(answer(TEXT, "pdf")).read()
    assert refused.value.fault == "unreadable"
    with pytest.raises(ParseStoppedError):
        Answer().read()
    assert main(["md", "more"]) == 2


def test_a_real_child_parses_as_the_labs_process_would(tmp_path: Path) -> None:
    parser = in_child()

    async def run() -> tuple[ParsedDocument, ParseError]:
        parsed = await parser(TEXT, "md")
        with pytest.raises(ParseError) as refused:
            await parser(b"\xff\xfe\xfa made up", "txt")
        return parsed, refused.value

    parsed, refused = asyncio.run(run())
    assert parsed == parse(TEXT, name="made-up.md")
    assert refused.fault == "not_utf8" and refused.message == ParseError("not_utf8").message


def test_the_child_is_spawned_apart_from_the_consoles_ctrl_c(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A Ctrl+C that stops the lab reaches every process of its console (its terminal's group
    # elsewhere): a child it reached would exit with no answer, and its document be failed as
    # unreadable before the lab's stop left it to the next start.
    spawned: list[dict[str, Any]] = []
    real = subprocess.Popen

    def recorded(*args: Any, **kwargs: Any) -> Any:
        spawned.append(kwargs)
        return real(*args, **kwargs)

    async def run() -> ParsedDocument:
        return await in_child()(TEXT, "md")

    monkeypatch.setattr(subprocess, "Popen", recorded)
    assert asyncio.run(run()) == parse(TEXT, name="made-up.md")
    if sys.platform == "win32":
        apart = [
            each.get("creationflags", 0) & subprocess.CREATE_NEW_PROCESS_GROUP for each in spawned
        ]
        assert apart == [subprocess.CREATE_NEW_PROCESS_GROUP]
    else:
        assert [each.get("start_new_session") for each in spawned] == [True]


def test_a_child_past_its_limit_is_killed() -> None:
    parser = in_child(limit_s=0.5, command=HANGS)
    began = time.monotonic()

    async def run() -> ParsedDocument:
        return await parser(TEXT, "md")

    with pytest.raises(ParseStoppedError):
        asyncio.run(run())
    assert time.monotonic() - began < 30


def test_a_hung_parse_fails_its_document_the_next_is_indexed_and_it_is_never_queued_again(
    tmp_path: Path,
) -> None:
    hangs = in_child(limit_s=0.5, command=HANGS)

    async def parser(data: bytes, extension: str) -> ParsedDocument:
        return await (hangs if extension == "pdf" else in_process)(data, extension)

    async def run() -> None:
        store = await opened(tmp_path, parser=parser)
        try:
            group = await store.made(BAGS)
            await uploaded(store, group, "made-up-hangs.pdf", b"%PDF-1.7 made up")
            await uploaded(store, group, "made-up-next.md", OTHER_TEXT)
            await store.jobs.idle()
        finally:
            await store.close()
        counted = Counted()
        store = await opened(tmp_path, parser=counted)
        try:
            await store.jobs.idle()
        finally:
            await store.close()
        assert counted.asked == []

    began = time.monotonic()
    asyncio.run(run())
    assert time.monotonic() - began < 30
    assert [row[1:] for row in rows(tmp_path)] == [("failed", COULD_NOT_READ), ("ready", None)]
