"""The write replay's agent source (plan 012's G9; D-142): `poe lab-check --demo-mcp`'s, which
plays a suite on an agent whose MCP tools are the demo server's (demo_mcp.py), served in
process for the run's life, with each play's notes known and its writes watched.

- **The server** (`DemoServed`, when its source is first asked for an agent): demo_notes.py's
  five tools over one `Notes`, in a folder of its own (a temporary one, removed at the run's
  end), served with no token by uvicorn on 127.0.0.1 at a port the system picks, in a thread of
  its own on a selector loop (D-029), its start and its stop each bounded (`START_S`, `STOP_S`).
- **The agent**: the suite's entry read as `lab_agent` reads it (agents.py's `definition_of`),
  each of its MCP servers at the demo's address (`ADDRESS`) pointed at the server served, built
  as a saved agent is (compose.py) on Agent Lab's own pool (`Links`, no token saved), its write
  tools behind the rail with `caller_agreed` on or off (writes.py's `Writes`), its MCP reads made
  by mcp/tools.py's `read_tool`.
- **Each play** (its hook, play.py's `PlayHook`): the notes set to `STARTING`; a rail of its own
  reading the call's own events (`TextCall.emitted`), since every call held in text has the same
  id, so one rail over the plays would keep the last play's refusals and runs; the SDK imported
  once, off the loop, its loggers silent (pool.py's `import_sdk`); the run's model counted for
  the provider's rejections (`Rejections`); and the record kept with what its write tools did
  (record.py's `WritesSeen`): the rail's refusals, told line (a), and the requests the provider
  rejected, from the call's own events (`ToolFinished`, `ProviderFailed`) and the count, and the
  notes the server held at its end.
- **Its end** (`close`): the pool's links closed, the server stopped, its folder removed.
"""

from __future__ import annotations

import asyncio
import shutil
import socket
import tempfile
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Final

from t2_agentic_voice import ProviderError
from t2_agentic_voice.evals import TextCall, run_refused
from t2_agentic_voice.events import ProviderFailed, ToolFinished
from t2_agentic_voice.ports import ChatEvent, ChatModel, ChatRequest

from agent_lab.checks.agents import CHECK_ID, PlayedAgent, definition_of
from agent_lab.checks.record import PlayRecord, WritesSeen
from agent_lab.compose import ComposeError, Wiring, compose, register_of
from agent_lab.definition import Definition
from agent_lab.demo_mcp import ADDRESS, HOST, PATH, app_of, server_of
from agent_lab.demo_notes import Notes, notes_tools
from agent_lab.mcp.pool import Links, import_sdk
from agent_lab.rail import Rail
from agent_lab.writes import CALLER_AGREED, NOT_YET, Writes

__all__ = ["STARTING", "DemoServed", "Rejections", "Served"]

# The notes each play begins with.
STARTING: Final = ("Call the bank on Sunday.", "Buy bread and eggs.")
START_S: Final = 10.0
STOP_S: Final = 10.0
_SELECTOR_LOOP: Final = "asyncio:SelectorEventLoop"
_FIX: Final = "check the agent on Agent Lab's page, fix it there and export it again"


class Served:
    """An ASGI `app` served on 127.0.0.1 in a thread (the module's docstring), at `url`'s
    endpoint once `start` returned, until `stop`."""

    def __init__(self, app: Any) -> None:
        import uvicorn

        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.bind((HOST, 0))
        port = self._listener.getsockname()[1]
        config = uvicorn.Config(
            app,
            log_level="critical",
            log_config=None,
            access_log=False,
            lifespan="on",
            loop=_SELECTOR_LOOP,
            timeout_graceful_shutdown=1,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run,
            kwargs={"sockets": [self._listener]},
            name="agent-lab demo mcp",
            daemon=True,
        )
        self.url = f"http://{HOST}:{port}{PATH}"

    def start(self) -> None:
        """Serve, within `START_S`; RuntimeError when it did not start."""
        began = time.monotonic()
        self._thread.start()
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() - began > START_S:
                self.stop()
                raise RuntimeError(f"the demo MCP server did not start within {START_S:g} s")
            time.sleep(0.01)

    def stop(self) -> None:
        """Stop serving, within `STOP_S`; a second stop does nothing."""
        self._server.should_exit = True
        if self._thread.is_alive():
            self._thread.join(STOP_S)
        self._listener.close()


class Rejections:
    """`inner` as a chat model that counts the provider's rejections of its requests (each a
    `ProviderError` of kind `rejected`, raised on as it came), closing nothing of the run's."""

    def __init__(self, inner: ChatModel) -> None:
        self.name, self.data_flow = inner.name, inner.data_flow
        self._inner = inner
        self.count = 0

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        try:
            async for event in self._inner.stream(request):
                yield event
        except ProviderError as error:
            if error.kind == "rejected":
                self.count += 1
            raise

    async def aclose(self) -> None:
        """The run closes its own model."""


class _NoTokens:
    """No token is saved for any server (protocol.py's `Tokens`)."""

    async def token_for(self, agent_id: str, server_key: str, address: str) -> str | None:
        return None


def _pointed(definition: Definition, url: str) -> Definition:
    """`definition` with each MCP server at the demo's address pointed at `url`."""
    servers = tuple(
        server.model_copy(update={"address": url}) if server.address == ADDRESS else server
        for server in definition.mcp_servers
    )
    return definition.model_copy(update={"mcp_servers": servers})


class DemoServed:
    """The write replay's agent source and each play's hook (the module's docstring), its write
    tools taking `caller_agreed` when on."""

    def __init__(self, caller_agreed: bool = CALLER_AGREED) -> None:
        self.caller_agreed = caller_agreed
        self.writes = Writes(caller_agreed=caller_agreed)
        self.links = Links(_NoTokens())
        self.tools: tuple[str, ...] = ()
        self.folder: Path | None = None
        self._notes: Notes | None = None
        self._served: Served | None = None
        self._model: Rejections | None = None
        self._before = 0
        self._imported = False

    def __call__(self, entry: str) -> PlayedAgent:
        definition = definition_of(entry)
        self.folder = Path(tempfile.mkdtemp(prefix="agent-lab-replay-"))
        self._notes = Notes(self.folder / "notes.json")
        self._served = Served(app_of(server_of(notes_tools(self._notes)), token=None))
        self._served.start()
        pointed = _pointed(definition, self._served.url)
        self.tools = tuple(tool.name for tool in pointed.tools if tool.changes_things)
        wiring = Wiring(pool=self.links, writes=self.writes)
        try:
            agent = compose(pointed, agent_id=CHECK_ID, revision=0, wiring=wiring)
        except ComposeError:
            asyncio.run(self.close())
            raise run_refused("the library cannot build the suite's agent", _FIX) from None
        return PlayedAgent(agent, register_of(pointed), hook=self, close=self.close)

    def model(self, llm: ChatModel) -> ChatModel:
        """The run's model, its rejections counted, one counter for the run."""
        if self._model is None:
            self._model = Rejections(llm)
        return self._model

    async def began(self, call: TextCall) -> None:
        """The play's notes and rail made new, the SDK imported once (the module's docstring)."""
        if not self._imported:
            await import_sdk()
            self._imported = True
        if self._notes is not None:
            self._notes.texts[:] = list(STARTING)
            self._notes.save()
        self.writes.rail = Rail()
        self.writes.rail.read_from(lambda: call.emitted)
        self._before = 0 if self._model is None else self._model.count

    def ended(self, record: PlayRecord, call: TextCall) -> PlayRecord:
        """`record` with what the play's write tools did (the module's docstring)."""
        events = call.emitted
        refused = sum(
            isinstance(e, ToolFinished)
            and e.tool in self.tools
            and not e.ok
            and NOT_YET in e.result
            for e in events
        )
        failed = sum(isinstance(e, ProviderFailed) and e.kind == "rejected" for e in events)
        seen = WritesSeen(
            tools=self.tools,
            refused=refused,
            rejected=(0 if self._model is None else self._model.count) - self._before,
            failed=failed,
            notes=() if self._notes is None else tuple(self._notes.texts),
        )
        return record.model_copy(update={"writes": seen})

    async def close(self) -> None:
        """The pool's links closed, the server stopped, its folder removed."""
        await self.links.aclose()
        if self._served is not None:
            await asyncio.to_thread(self._served.stop)
        if self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)
