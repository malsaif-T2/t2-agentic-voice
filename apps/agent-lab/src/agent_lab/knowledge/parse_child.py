"""A document parsed in a child process (D-149), one at a time, with a wall-clock limit: Python
cannot stop a thread, and a crafted PDF can make its parser loop. The child lives only while one
document is parsed: it reads the document's bytes on its standard input and its type's extension
as its one argument (never the document's name), parses them (parse.py), writes the answer as
one JSON object on its standard output and exits. It is no service, listens on nothing and
embeds nothing.

- **The answer** (`answer`): `{"parsed": ...}`, the parse as parse.py's `ParsedDocument`, or
  `{"fault": ...}`, the refusal's kind, parse.py's own or `unreadable` for any other failure;
  read back in the lab's process as `ParsedDocument` or `ParseError` (`Answer`, parsed at this
  boundary).
- **The limit** (`in_child`'s `limit_s`, `LIMIT_S`): past it the child is killed, as it is when
  its parse is cancelled (the lab stopping), and the parse is `ParseStoppedError`; so is a child
  that ends with no answer that reads. Its standard error is never read: a parser's warning may
  quote the document.
- **The stop**: the child is spawned apart from the console's Ctrl+C (its own process group on
  Windows, its own session elsewhere), which reaches every process of the lab's console or
  terminal group; one it ended would give no answer, failing its document as unreadable before
  the lab's stop cancelled the parse and left the document to the next start (jobs.py).
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from collections.abc import Awaitable, Callable, Sequence
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from agent_lab.knowledge.parse import ParsedDocument, ParseError, ParseFault, parse

__all__ = [
    "CHILD",
    "LIMIT_S",
    "Answer",
    "ParseStoppedError",
    "Parser",
    "answer",
    "in_child",
    "main",
]

# The seconds a document's parse may take, and the child's module.
LIMIT_S: Final = 60.0
CHILD: Final = "agent_lab.knowledge.parse_child"
# What parses a document's bytes by its type's extension: its parse, or its ParseError, or
# ParseStoppedError.
Parser = Callable[[bytes, str], Awaitable[ParsedDocument]]
# The child's own process group on Windows (its own session elsewhere, `start_new_session`).
_APART: Final[int] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


class ParseStoppedError(Exception):
    """A parse that passed its limit, was stopped, or ended with no answer."""


class Answer(BaseModel):
    """The child's answer (the module's docstring): its parse, or its fault."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    parsed: ParsedDocument | None = None
    fault: ParseFault | None = None

    def read(self) -> ParsedDocument:
        """The parse; its ParseError for a fault, ParseStoppedError for an answer with neither."""
        if self.fault is not None:
            raise ParseError(self.fault)
        if self.parsed is None:
            raise ParseStoppedError
        return self.parsed


def answer(data: bytes, extension: str) -> bytes:
    """The child's answer for `data` of the type `extension` names (the module's docstring)."""
    try:
        parsed = parse(data, name=f"document.{extension}")
    except ParseError as error:
        return Answer(fault=error.fault).model_dump_json().encode()
    except Exception:  # any other failure of a parser is the document's: unreadable
        return Answer(fault="unreadable").model_dump_json().encode()
    return Answer(parsed=parsed).model_dump_json().encode()


def in_child(*, limit_s: float = LIMIT_S, command: Sequence[str] | None = None) -> Parser:
    """A parser that runs each parse in a child of `command` (this interpreter, isolated, on
    `CHILD`, by default), its type's extension appended, killed past `limit_s`."""
    argv = [sys.executable, "-I", "-m", CHILD] if command is None else list(command)

    async def parsed(data: bytes, extension: str) -> ParsedDocument:
        process = await asyncio.to_thread(_spawned, [*argv, extension])
        try:
            out = await asyncio.to_thread(_answered, process, data, limit_s)
        finally:
            if process.poll() is None:  # past its limit, or the parse cancelled
                process.kill()
                await asyncio.to_thread(process.wait)
        try:
            return Answer.model_validate_json(out).read()
        except ValidationError:
            raise ParseStoppedError from None

    return parsed


def main(argv: Sequence[str] | None = None) -> int:
    """The child (the module's docstring): 0 with its answer written, 2 with no extension."""
    given = sys.argv[1:] if argv is None else list(argv)
    if len(given) != 1:
        return 2
    sys.stdout.buffer.write(answer(sys.stdin.buffer.read(), given[0]))
    sys.stdout.buffer.flush()
    return 0


def _spawned(argv: list[str]) -> subprocess.Popen[bytes]:
    """The child, apart from the console's Ctrl+C (the module's docstring, the stop)."""
    return subprocess.Popen(  # noqa: S603 - this interpreter, with arguments built here
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=_APART,
        start_new_session=True,
    )


def _answered(process: subprocess.Popen[bytes], data: bytes, limit_s: float) -> bytes:
    """The child's output once it has read `data` and exited, within `limit_s`; ParseStoppedError
    past it, or when it exits with no answer."""
    try:
        out, _ = process.communicate(data, timeout=limit_s)
    except subprocess.TimeoutExpired:
        raise ParseStoppedError from None
    except (OSError, ValueError):  # its pipes closed under it: killed meanwhile
        raise ParseStoppedError from None
    if process.returncode != 0:
        raise ParseStoppedError
    return out


if __name__ == "__main__":
    sys.exit(main())
