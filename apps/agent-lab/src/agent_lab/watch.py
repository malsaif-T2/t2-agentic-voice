"""Each call's tool lines for the page that claimed the call (D-142): what the lab page's folded
tool rows show (watch_routes.py serves them, web/watch.js reads them), and the lines of the
call's Nearfield paused or stopped and back, which the page flags (D-161).

- **What it observes**: `ToolStarted`, `NearfieldStopped`, `NearfieldResumed` and `CallEnded`
  alone (`WATCHED`), registered in make_app
  beside the rail (`runtime.on(kind)(watch.observed)` for each). `ToolFinished` is a
  `ToolStarted`, and the runtime hands an observer each subclass of the kind it observes, so
  observing both would keep each finish twice: `observed` tells a finish by `isinstance` first.
- **What it keeps**, in memory alone, on an injectable clock: each call's tool events in order,
  at most `MAX_EVENTS` (the later ones dropped and counted), each argument and result text cut
  at `MAX_TEXT` characters with a cut flag; at most `MAX_CALLS` calls, past it the oldest ended
  call dropped first and the oldest running one only when none has ended, so a running call's rows
  outlive the calls that come and go beside it (plan 012's whole-plan review); each call dropped
  `KEPT_S` after its `CallEnded`. Nothing is written to disk.
- **Nearfield paused or stopped** (`NearfieldStopped`, the library's `noise.nearfield` switch):
  its line is `nearfield_stopped` with the event's `reason` (`behind` or `model`), `late_ms` and
  `back_in_s` (when it tries again; none for a stop); **back** (`NearfieldResumed`):
  `nearfield_resumed` with `paused_ms`; each among the call's lines in their order.
- **A search of documents** (`search_documents`, D-149): its finished line also carries
  `titles`, the passages' titles in rank order, each whole, read from its whole result (an empty
  list when nothing came back or it failed), so the page shows what came back beside the cut
  result; no other tool's line carries it.
- **A finish's outcome** is worked out here, never on the page, from writes.py's fixed lines:
  `worked` when the tool succeeded; `not_run` when its error is `NOT_YET`, `NOT_REACHABLE` or
  `STILL_RUNNING` (nothing was sent); `unknown` for `NOT_CONFIRMED` (its end is not known);
  `failed` for anything else.
- **Who reads a call**: the page that claimed it with a watch secret (a call's ID is never a
  credential). A secret is minted with nothing kept: a random nonce and its HMAC under a key
  made for this process (`mint`), so a secret this process did not mint is refused. A claim binds
  the call to the secret's hash, the first claim winning; a claim on a call not seen yet makes
  its entry, counted among the last calls, and its events are kept as they come.
- **Its logs** name a call's ID and counts alone, never a tool's arguments or result.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Final, Literal

from pydantic import JsonValue
from t2_agentic_voice import get_logger
from t2_agentic_voice.events import (
    CallEnded,
    Event,
    NearfieldResumed,
    NearfieldStopped,
    ToolFinished,
    ToolStarted,
)

from agent_lab.definition_fields import DOCUMENTS_TOOL
from agent_lab.writes import NOT_CONFIRMED, NOT_REACHABLE, NOT_YET, STILL_RUNNING

__all__ = [
    "KEPT_S",
    "MAX_CALLS",
    "MAX_EVENTS",
    "MAX_TEXT",
    "WATCHED",
    "Claim",
    "Outcome",
    "Page",
    "Watch",
    "outcome",
    "titles",
]

WATCHED: Final[tuple[type[Event], ...]] = (
    ToolStarted,
    NearfieldStopped,
    NearfieldResumed,
    CallEnded,
)
MAX_EVENTS: Final = 400
MAX_TEXT: Final = 2_000
MAX_CALLS: Final = 20
KEPT_S: Final = 600.0
# The most events one answer carries; the rest come with the next.
PAGE_EVENTS: Final = 50
# The longest secret read, past which it is refused unread.
MAX_SECRET: Final = 128
_NOT_RUN: Final = frozenset({NOT_YET, NOT_REACHABLE, STILL_RUNNING})

Outcome = Literal["worked", "not_run", "unknown", "failed"]
Claim = Literal["claimed", "taken", "refused"]

log = get_logger(__name__)


def outcome(event: ToolFinished) -> Outcome:
    """A finished tool call's outcome (the module's docstring)."""
    if event.ok:
        return "worked"
    try:
        told = json.loads(event.result)
    except (ValueError, RecursionError):
        return "failed"
    error = told.get("error") if isinstance(told, dict) else None
    if error in _NOT_RUN:
        return "not_run"
    return "unknown" if error == NOT_CONFIRMED else "failed"


def _cut(text: str) -> tuple[str, bool]:
    """`text` at most `MAX_TEXT` characters, and whether it was cut."""
    return text[:MAX_TEXT], len(text) > MAX_TEXT


def titles(result: str) -> list[JsonValue]:
    """The titles of a search's passages, in rank order, each whole, from its `result` (JSON
    text); none for a result that holds no passages."""
    try:
        told = json.loads(result)
    except (ValueError, RecursionError):
        return []
    passages = told.get("passages") if isinstance(told, dict) else None
    if not isinstance(passages, list):
        return []
    found = (each.get("title") for each in passages if isinstance(each, dict))
    return [title for title in found if isinstance(title, str)]


def _line(n: int, event: ToolStarted) -> dict[str, JsonValue]:
    """The page's line for `event`, the call's `n`th."""
    arguments, arguments_cut = _cut(event.arguments)
    line: dict[str, JsonValue] = {
        "n": n,
        "kind": "started",
        "tool": event.tool[:MAX_TEXT],
        "tool_call_id": event.tool_call_id[:MAX_TEXT],
        "turn_id": event.turn_id,
        "arguments": arguments,
        "arguments_cut": arguments_cut,
    }
    if isinstance(event, ToolFinished):
        result, result_cut = _cut(event.result)
        line |= {
            "kind": "finished",
            "outcome": outcome(event),
            "ms": round(event.ms),
            "result": result,
            "result_cut": result_cut,
        }
        if event.tool == DOCUMENTS_TOOL:
            line["titles"] = titles(event.result)
    return line


def _nearfield(n: int, event: NearfieldStopped | NearfieldResumed) -> dict[str, JsonValue]:
    """The page's line for the call's Nearfield paused, stopped or back, the call's `n`th."""
    if isinstance(event, NearfieldResumed):
        return {"n": n, "kind": "nearfield_resumed", "paused_ms": event.paused_ms}
    told: dict[str, JsonValue] = {"reason": event.reason, "late_ms": event.late_ms}
    return {"n": n, "kind": "nearfield_stopped", **told, "back_in_s": event.back_in_s}


@dataclass(frozen=True)
class Page:
    """A call's events after the ones the page has, and whether the call ended with no more."""

    events: tuple[dict[str, JsonValue], ...]
    ended: bool


@dataclass
class _Call:
    events: list[dict[str, JsonValue]] = field(default_factory=list)
    dropped: int = 0
    claim: bytes | None = None
    ended_at: float | None = None
    wake: asyncio.Event | None = None

    def woken(self) -> None:
        if self.wake is not None:
            self.wake.set()
            self.wake = None


class Watch:
    """Each call's tool lines and who may read them (the module's docstring), on `clock`."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._calls: OrderedDict[str, _Call] = OrderedDict()

    def __len__(self) -> int:
        self._sweep()
        return len(self._calls)

    async def observed(self, event: Event) -> None:
        """Keep a tool call's start or finish, or the call's Nearfield paused, stopped or back;
        mark an ended call: `runtime.on(kind)(watch.observed)` for each kind of `WATCHED`."""
        self._sweep()
        if isinstance(event, CallEnded):
            ended = self._calls.get(event.call_id)
            if ended is not None and ended.ended_at is None:
                ended.ended_at = self._clock()
                ended.woken()
            return
        if not isinstance(event, ToolStarted | NearfieldStopped | NearfieldResumed):
            return
        held = self._call(event.call_id)
        if len(held.events) >= MAX_EVENTS:
            held.dropped += 1
            if held.dropped == 1:
                log.info("watch_call_full", call_id=event.call_id, kept=MAX_EVENTS)
            return
        n = len(held.events) + 1
        made = _line(n, event) if isinstance(event, ToolStarted) else _nearfield(n, event)
        held.events.append(made)
        held.woken()

    def mint(self) -> str:
        """A new watch secret (the module's docstring): nothing is kept."""
        nonce = secrets.token_urlsafe(16)
        return f"{nonce}.{self._mac(nonce)}"

    def claim(self, call_id: str, secret: str) -> Claim:
        """The call claimed for `secret`: `claimed` (again too), `taken` by another, or
        `refused` for a secret this process did not mint."""
        self._sweep()
        hashed = self._hashed(secret)
        if hashed is None:
            return "refused"
        held = self._call(call_id)
        if held.claim is None:
            held.claim = hashed
            log.debug("watch_claimed", call_id=call_id, events=len(held.events))
            return "claimed"
        return "claimed" if hmac.compare_digest(held.claim, hashed) else "taken"

    def read(self, call_id: str, secret: str, after: int) -> Page | None:
        """The call's events after its `after`th, at most `PAGE_EVENTS`, for the page that
        claimed it; None for a call not known, or claimed by another secret or by none."""
        self._sweep()
        held = self._calls.get(call_id)
        hashed = self._hashed(secret)
        if held is None or held.claim is None or hashed is None:
            return None
        if not hmac.compare_digest(held.claim, hashed):
            return None
        events = held.events[after : after + PAGE_EVENTS]
        ended = held.ended_at is not None and after + len(events) >= len(held.events)
        return Page(tuple(events), ended)

    async def waited(self, call_id: str, secret: str, after: int, *, hold_s: float) -> Page | None:
        """`read`, held up to `hold_s` while the call runs with no event after its `after`th."""
        page = self.read(call_id, secret, after)
        held = self._calls.get(call_id)
        if page is None or page.events or page.ended or held is None:
            return page
        if held.wake is None:
            held.wake = asyncio.Event()
        wake = held.wake
        with suppress(TimeoutError):
            async with asyncio.timeout(hold_s):
                await wake.wait()
        return self.read(call_id, secret, after)

    def _call(self, call_id: str) -> _Call:
        held = self._calls.get(call_id)
        if held is None:
            held = self._calls[call_id] = _Call()
            while len(self._calls) > MAX_CALLS:  # the oldest ended call first, a running one last
                ended = next((k for k, c in self._calls.items() if c.ended_at is not None), None)
                dropped = self._calls.pop(ended) if ended else self._calls.popitem(last=False)[1]
                dropped.woken()
        return held

    def _sweep(self) -> None:
        """Every call ended `KEPT_S` ago or more dropped."""
        now = self._clock()
        for call_id, held in list(self._calls.items()):
            if held.ended_at is not None and now - held.ended_at >= KEPT_S:
                del self._calls[call_id]
                held.woken()

    def _mac(self, nonce: str) -> str:
        return hmac.new(self._key, nonce.encode(), hashlib.sha256).hexdigest()

    def _hashed(self, secret: str) -> bytes | None:
        """The hash a claim keeps of `secret`; None for one this process did not mint."""
        if not secret or len(secret) > MAX_SECRET:
            return None
        nonce, _, mac = secret.partition(".")
        if not hmac.compare_digest(mac.encode(), self._mac(nonce).encode()):
            return None
        return hashlib.sha256(secret.encode()).digest()
