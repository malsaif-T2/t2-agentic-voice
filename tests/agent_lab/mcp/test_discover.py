"""A server's tools listed for the page to attach (agent_lab/mcp/discover.py, D-142): each tool
`found` on `Client(server)` in process with its name the model sees (clear of the agent's other
names and of each other), a plain title, its description cut to 400, its parameters, its
`readOnlyHint` and its hints; the tools that cannot be attached, with our reason; at most 50, the
rest said; every text cleared of the token; and over the loopback, `discover` on a session of its
own, the token sent as a bearer header, and its refusals by kind (not reachable, needs a token,
timed out, not an MCP server), each in our words, with nothing of the server's chained."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import pytest
from agent_lab.definition import McpTool
from agent_lab.demo_mcp import PATH
from agent_lab.mcp import discover as discovering
from agent_lab.mcp.discover import Discovered, DiscoveryError, Found, discover, found
from mcp import Client, types

from tests.agent_lab.mcp.loopback import Loopback, StartsAfter, elsewhere, running
from tests.agent_lab.mcp.servers import ECHOED, ODD, Clients, Notebook, listing, serving
from tests.agent_lab.mcp_drafts import TOKEN
from tests.leaks import holding, shown

BOUND_S: Final = 20.0
_REFERS: Final = "Its schema refers outside itself: only #/$defs/ and #/definitions/ are read."


def _found_in_process(
    tools: Sequence[types.Tool], *, taken: Sequence[str] = (), token: str | None = None
) -> list[Found]:
    """`tools` listed by a server in process, each `found` as discovery finds it."""

    async def listed() -> list[types.Tool]:
        async with asyncio.timeout(BOUND_S), Client(listing(tools), cache=None) as client:
            return (await client.list_tools()).tools

    names = [*taken]
    made: list[Found] = []
    for tool in asyncio.run(listed()):
        made.append(found(tool, taken=names, token=token))
        names.append(made[-1].name)
    return made


_SAYS: Final = "Read the thing asked for, by its name."
_NO_TOKEN: Final = "Its name holds the token sent to its server, so it cannot be attached."
_ODD_NAME: Final = (
    "Its name is not one Agent Lab can call: letters, digits, '.', '_' and '-', up to 128."
)


def _tool(name: str, description: str | None = _SAYS, **fields: Any) -> types.Tool:
    schema = fields.pop("input_schema", {"type": "object", "properties": {}})
    return types.Tool(name=name, description=description, input_schema=schema, **fields)


def _object(**properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties}


def test_the_demo_tools_are_found_with_their_marks_and_hints(tmp_path: Path) -> None:
    async def listed() -> list[types.Tool]:
        server = Notebook(tmp_path / "notes.json").server()
        async with asyncio.timeout(BOUND_S), Client(server, cache=None) as client:
            return (await client.list_tools()).tools

    tools = {tool.name: found(tool, taken=(), token=None) for tool in asyncio.run(listed())}
    add, listing_ = tools["add_note"], tools["list_notes"]
    assert (add.name, add.title, add.read_only, add.hints) == ("add_note", "Add note", False, ())
    assert add.parameters == (("text", "The note's text, such as buy milk."),)
    assert (listing_.read_only, listing_.parameters, listing_.unattachable) == (True, (), None)
    assert all(each.unattachable is None for each in tools.values())
    entry: dict[str, Any] = {"kind": "mcp", "server": "notes", "remote_name": add.remote_name}
    entry |= {"name": add.name, "description": add.description, "input_schema": add.input_schema}
    attached = McpTool.model_validate_json(json.dumps(entry))
    assert attached.input_schema == add.input_schema


def test_names_are_clear_of_the_agents_others_and_of_each_other() -> None:
    remote = ["add_note", "add.note", "2fa", "search_knowledge", ODD]
    made = _found_in_process([_tool(name) for name in remote], taken=["add_note"])
    seen = ["add_note_2", "add_note_3", "t_2fa", "search_knowledge_2", "odd_names-tool"]
    assert [each.name for each in made] == seen
    assert [each.remote_name for each in made] == remote


def test_a_title_a_description_and_parameters_as_the_page_shows_them() -> None:
    marks = types.ToolAnnotations(title="From the marks", read_only_hint=True)
    schema = _object(q={"type": "string", "description": "What to look for."}, n={})
    made = _found_in_process(
        [
            _tool("get_file", title="Get a file\nfrom the repository"),
            _tool("search", annotations=marks, input_schema=schema),
            _tool("list-open.issues", description="x " * 300),
            _tool("bare", description=None),
        ]
    )
    titles = ["Get a file from the repository", "From the marks", "List open issues", "Bare"]
    assert [each.title for each in made] == titles
    assert made[1].parameters == (("q", "What to look for."), ("n", ""))
    assert len(made[2].description) == 400 and made[3].description == ""
    assert made[1].read_only is True and made[0].read_only is None


def test_hints_are_read_with_the_tools_mark() -> None:
    reads = types.ToolAnnotations(read_only_hint=True)
    bare = _object(path={"type": "string"})
    made = _found_in_process(
        [
            _tool("push_files", annotations=reads),
            _tool("push_files_again"),
            _tool("look", description="Look it up.", input_schema=bare),
        ]
    )
    assert made[0].hints == ("Marked reads, but its name says it changes things.",)
    assert made[1].hints == ()  # no hint: the page marks it as one that changes things
    assert len(made[2].hints) == 2 and "3 words" in made[2].hints[0]
    assert "no description" in made[2].hints[1]


def test_the_tools_that_cannot_be_attached_say_why() -> None:
    many = {f"p{n}": {"type": "string"} for n in range(21)}
    inside = _object(a={"$ref": "#/$defs/a"}) | {"$defs": {"a": {}}}
    # 2.3's own server refuses to list a schema that is not an object, so that one is found alone.
    arrays = found(_tool("arrays", input_schema={"type": "array"}), taken=(), token=None)
    listed = _found_in_process(
        [
            _tool("outside", input_schema=_object(a={"$ref": "#/components/a"})),
            _tool("inside", input_schema=inside),
            _tool("large", input_schema=_object(a={"description": "d" * 9000})),
            _tool("wide", input_schema=_object(**many)),
            _tool("slash/name"),
        ]
    )
    made = [arrays, *listed]
    assert [each.unattachable for each in made] == [
        "Its parameters are not an object, so it cannot be attached.",
        _REFERS,
        None,
        "Its schema is over 8,192 characters.",
        "It takes over 20 parameters.",
        _ODD_NAME,
    ]
    assert made[5].name == "slash_name"


def test_every_text_a_server_sends_is_cleared_of_the_token() -> None:
    schema = _object(
        **{TOKEN: {"type": "string", "description": f"Send {TOKEN}.", "default": TOKEN}}
    )
    made = _found_in_process(
        [
            _tool(f"get_{TOKEN}"),
            _tool("echo", title=TOKEN, description=f"Says {TOKEN} back.", input_schema=schema),
        ],
        token=TOKEN,
    )
    assert TOKEN not in json.dumps([each.model_dump() for each in made])
    assert made[0].unattachable == _NO_TOKEN
    assert made[1].unattachable is None and made[1].description == "Says  back."


def test_at_most_fifty_tools_are_listed_and_the_rest_said() -> None:
    tools = [_tool(f"tool_{n}") for n in range(60)]

    async def listed(page: int, count: int) -> Discovered:
        loop = Loopback(_app(listing(tools[:count], page=page)))
        with running(loop) as served:
            return await discover(f"{served.url}{PATH}", None, clients=Clients())

    sixty = asyncio.run(asyncio.wait_for(listed(7, 60), BOUND_S))
    fifty = asyncio.run(asyncio.wait_for(listed(25, 50), BOUND_S))
    assert (len(sixty.tools), sixty.more, len(fifty.tools), fifty.more) == (50, True, 50, False)
    assert [each.name for each in fifty.tools] == [f"tool_{n}" for n in range(50)]


def _app(server: Any) -> Any:
    from agent_lab.demo_mcp import app_of

    return app_of(server, token=None)


def test_discovery_sends_the_token_on_a_session_of_its_own(tmp_path: Path) -> None:
    notebook = Notebook(tmp_path / "notes.json")
    clients = Clients()
    with serving(notebook, token=TOKEN.encode()) as (url, _, loop):
        asked = discover(url, TOKEN, taken=["list_notes"], clients=clients)
        got = asyncio.run(asyncio.wait_for(asked, BOUND_S))
    names = [each.name for each in got.tools]
    assert names[:5] == ["list_notes_2", "read_note", "slow_lookup", "add_note", "delete_note"]
    echoed = next(each for each in got.tools if each.remote_name == "echo_header")
    assert echoed.description == ECHOED + "Bearer " and TOKEN not in got.model_dump_json()
    assert {each.headers.get("authorization") for each in loop.received} == {f"Bearer {TOKEN}"}
    rpcs = [each.rpc for each in loop.received if each.rpc]
    assert rpcs == ["initialize", "notifications/initialized", "tools/list"]
    assert len(clients.made) == 1 and clients.made[0].is_closed
    assert len(loop.sessions) == 1 and notebook.ran == []


def _refused(address: str, token: str | None = None) -> DiscoveryError:
    async def asked() -> DiscoveryError:
        try:
            await discover(address, token, clients=Clients())
        except DiscoveryError as error:
            return error
        raise AssertionError("discovered")

    return asyncio.run(asyncio.wait_for(asked(), BOUND_S))


def _plain(error: DiscoveryError) -> bool:
    """Whether `error` holds nothing but our words: no chain, no token."""
    chained = error.__cause__ is None and error.__context__ is None
    return chained and holding(TOKEN, shown(error)) == []


def test_a_server_not_there_is_not_reachable(tmp_path: Path) -> None:
    with serving(Notebook(tmp_path / "notes.json")) as (url, served, _):
        served.stop()
        gone = _refused(url, TOKEN)
    assert gone.kind == "not_reachable" and gone.code is None
    assert str(gone) == "Agent Lab could not reach a server at this address."
    assert _plain(gone)


def test_a_token_missing_or_wrong_needs_a_token(tmp_path: Path) -> None:
    with serving(Notebook(tmp_path / "notes.json"), token=TOKEN.encode()) as (url, _, loop):
        missing, wrong = _refused(url), _refused(url, "not-the-token")
    assert (missing.kind, wrong.kind) == ("needs_token", "needs_token")
    assert str(missing) == "The server refused the token, or needs one." and _plain(wrong)
    assert [each.status for each in loop.received] == [401, 401]


def test_a_server_too_slow_to_list_its_tools_timed_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(discovering, "START_BOUND_S", 0.5)
    with serving(Notebook(tmp_path / "notes.json")) as (url, _, loop):
        loop.arm(StartsAfter(3.0), on="tools/list")
        slow = _refused(url)
    assert (slow.kind, str(slow)) == ("timed_out", "The server did not list its tools in time.")
    assert _plain(slow)


def test_an_address_that_is_no_mcp_server_says_so(tmp_path: Path) -> None:
    with elsewhere() as (other, _), serving(Notebook(tmp_path / "notes.json")) as (_, served, _):
        answered = _refused(f"{other.url}/mcp")
        wrong_path = _refused(f"{served.url}/other")
    assert (answered.kind, answered.code, wrong_path.kind) == ("not_mcp", -32600, "not_mcp")
    assert str(answered) == "The server at this address did not answer as an MCP server."
    assert _plain(answered) and _plain(wrong_path)
