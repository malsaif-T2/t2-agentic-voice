"""The loopback server's recorder and its faults (plan 012's G4; loopback.py serves them), ported
from the friend's repository's fake server (`tests/fakeserver/script.py` and `app.py`: its
recorder, `Received` and `client_left`), put in front of a real `mcp` 2.3 app.

- **`Loopback(app)`** records every request as the server saw it (`Received`: its method, path,
  headers, body, JSON-RPC method, the status answered, the fault it met, and `client_left`, set
  when the client went before its body was read or its reply ended), notes each session the app
  makes, and puts the faults armed (`arm`) in front of `app`, each for the requests whose
  JSON-RPC method it names (`on`, a tool call by default; None for any request), as many times as
  it is armed for.
- **The faults**: `Refuse(status)` answers in the app's place (401; and 202 to a tool call);
  `Redirect(to)` answers 307 to `to`; `Delay(seconds)` lets the app answer at once and sends its
  answer on late; `StartsAfter(seconds)` holds the request before it reaches the app;
  `DropAfter(events)` ends the reply's stream after that many of its events, with no answer in
  it; `SessionGone(form)` answers 404 to a request that carries a session the app made, as after
  a restart, with a -32600 body as 2.3's server answers, no body, or a -32001 body.
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass, field
from typing import Any, Final, Literal

__all__ = [
    "App",
    "Delay",
    "DropAfter",
    "Fault",
    "Loopback",
    "Receive",
    "Received",
    "Redirect",
    "Refuse",
    "Scope",
    "Send",
    "SessionForm",
    "SessionGone",
    "StartsAfter",
]

Message = MutableMapping[str, Any]
Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]


@dataclass(frozen=True)
class Refuse:
    """Answer `status`, and `body` as JSON when one is given, in the app's place."""

    status: int
    body: bytes = b""


@dataclass(frozen=True)
class Redirect:
    """Answer `status` with `to` as its location, in the app's place."""

    to: str
    status: int = 307


@dataclass(frozen=True)
class Delay:
    """Let the app answer at once, and send its answer on `seconds` later."""

    seconds: float


@dataclass(frozen=True)
class StartsAfter:
    """Hold the request `seconds` before it reaches the app."""

    seconds: float


@dataclass(frozen=True)
class DropAfter:
    """End the reply's stream after `events` of its events, with no answer in it."""

    events: int = 0


# How a lost session's 404 reads: a -32600 body (2.3's server's), no body, a -32001 body.
SessionForm = Literal["invalid_request", "empty", "request_timeout"]
_GONE: Final[dict[SessionForm, bytes]] = {
    "invalid_request": b'{"jsonrpc":"2.0","id":null,"error":{"code":-32600,'
    b'"message":"Session not found"}}',
    "empty": b"",
    "request_timeout": b'{"jsonrpc":"2.0","id":null,"error":{"code":-32001,'
    b'"message":"Session not found"}}',
}


@dataclass(frozen=True)
class SessionGone:
    """Answer 404, in `form`, to a request that carries a session the app made."""

    form: SessionForm = "invalid_request"


Fault = Refuse | Redirect | Delay | StartsAfter | DropAfter | SessionGone


@dataclass
class Received:
    """One request as the server saw it: names of headers in lower case; `rpc`, its JSON-RPC
    method (None for a request with no JSON body); `status`, what was answered; `fault`, the one
    it met."""

    method: str
    path: str
    headers: dict[str, str]
    body: bytearray = field(default_factory=bytearray)
    rpc: str | None = None
    status: int | None = None
    fault: Fault | None = None
    client_left: threading.Event = field(default_factory=threading.Event)


@dataclass
class _Armed:
    fault: Fault
    on: str | None
    times: int | None


class Loopback:
    """`app` behind the recorder and the faults armed (the module's docstring)."""

    def __init__(self, app: App) -> None:
        self.app = app
        self.received: list[Received] = []
        self.sessions: set[str] = set()
        self._armed: list[_Armed] = []
        self._lock = threading.Lock()

    def arm(self, fault: Fault, *, on: str | None = "tools/call", times: int | None = 1) -> None:
        """Put `fault` in front of the next `times` requests (every one: None) of JSON-RPC
        method `on` (any request: None)."""
        with self._lock:
            self._armed.append(_Armed(fault, on, times))

    def of(self, rpc: str) -> list[Received]:
        """The requests of JSON-RPC method `rpc`, in the order they came."""
        return [each for each in self.received if each.rpc == rpc]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        received = Received(method=scope["method"], path=scope["path"], headers=headers)
        self.received.append(received)
        await _read_body(receive, received)
        received.rpc = _rpc_of(bytes(received.body))
        received.fault = fault = self._take(received)
        answer = _Answer(send, received, self.sessions)
        replayed = _replay(receive, received)
        match fault:
            case Refuse(status=status, body=body):
                await answer.whole(status, body)
            case Redirect(to=to, status=status):
                await answer.whole(status, b"", location=to)
            case SessionGone(form=form):
                await answer.whole(404, _GONE[form])
            case StartsAfter(seconds=seconds):
                await asyncio.sleep(seconds)
                await self.app(scope, replayed, answer.send)
            case Delay(seconds=seconds):
                answer.held_s = seconds
                await self.app(scope, replayed, answer.send)
            case DropAfter(events=events):
                answer.cut_after = events
                await self.app(scope, replayed, answer.send)
            case None:
                await self.app(scope, replayed, answer.send)

    def _take(self, received: Received) -> Fault | None:
        """The first armed fault that meets `received`, its count taken down."""
        carried = received.headers.get("mcp-session-id")
        with self._lock:
            for armed in self._armed:
                if armed.on is not None and armed.on != received.rpc:
                    continue
                if isinstance(armed.fault, SessionGone) and carried not in self.sessions:
                    continue
                if armed.times is not None:
                    armed.times -= 1
                    if armed.times == 0:
                        self._armed.remove(armed)
                return armed.fault
        return None


class _Answer:
    """What the app sends, passed on: its status and its sessions noted, held `held_s` before
    it starts, cut after `cut_after` events of its body, and whether it ended."""

    def __init__(self, send: Send, received: Received, sessions: set[str]) -> None:
        self._send, self._received, self._sessions = send, received, sessions
        self.held_s = 0.0
        self.cut_after: int | None = None
        self._events = 0
        self.ended = False

    async def whole(self, status: int, body: bytes, *, location: str | None = None) -> None:
        headers = [(b"content-type", b"application/json")] if body else []
        if location is not None:
            headers.append((b"location", location.encode()))
        await self.send({"type": "http.response.start", "status": status, "headers": headers})
        await self.send({"type": "http.response.body", "body": body})

    async def send(self, message: Message) -> None:
        if self.ended:
            return  # the stream was cut: the rest of the app's answer goes nowhere
        if message["type"] == "http.response.start":
            if self.held_s:
                await asyncio.sleep(self.held_s)
            self._received.status = message["status"]
            for name, value in message.get("headers", []):
                if name.lower() == b"mcp-session-id":
                    self._sessions.add(value.decode("latin-1"))
        elif message["type"] == "http.response.body":
            if self.cut_after is not None and message.get("body"):
                if self._events >= self.cut_after:
                    self.ended = True
                    await self._send({"type": "http.response.body", "body": b""})
                    return
                self._events += 1
            self.ended = not message.get("more_body", False)
        await self._send(message)


async def _read_body(receive: Receive, received: Received) -> None:
    """The request's whole body, into `received`."""
    while True:
        message = await receive()
        if message["type"] != "http.request":
            received.client_left.set()
            return
        received.body.extend(message.get("body", b""))
        if not message.get("more_body", False):
            return


def _replay(receive: Receive, received: Received) -> Receive:
    """A `receive` that gives the body already read once, then the client's own messages, noting
    when the client left."""
    given = False

    async def replayed() -> Message:
        nonlocal given
        if not given:
            given = True
            return {"type": "http.request", "body": bytes(received.body), "more_body": False}
        message = await receive()
        if message["type"] == "http.disconnect":
            received.client_left.set()
        return message

    return replayed


def _rpc_of(body: bytes) -> str | None:
    """The JSON-RPC method of a request's body, None when it holds none."""
    try:
        decoded = json.loads(body)
    except ValueError:
        return None
    method = decoded.get("method") if isinstance(decoded, dict) else None
    return method if isinstance(method, str) else None
