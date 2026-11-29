"""An agent's MCP servers and tools in its definition (agent_lab/definition_mcp.py, D-142): every
new field optional, so `format` stays 1 and every agent file and example saved before parses
unchanged; at most 3 servers an agent; an address `http` or `https`, at most 2,000 characters,
naming a host, with no user name, password, space or control character (ruling 3: no local
command); a server's key unique, a tool's server one of the agent's; a tool's schema an object of
at most 20 properties and 8,192 characters, its references within itself and making at most 100
copies once inlined (a fan-out refused at once); names unique across
mock and MCP tools, and their characters counted together; "changes things" on every tool, a mock
tool's off by default; `has_token` the server's own; a token a save sends kept out of every dump;
each refusal at its field's path in our words, never holding a value; and a round trip through
the file a page exports."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from agent_lab.check import read_draft
from agent_lab.definition import LIMITS, Definition, McpServer, McpTool, MockTool
from agent_lab.definition_format import FORMAT, upgraded
from agent_lab.definition_mcp import address_problem, schema_problem
from pydantic import SecretStr, ValidationError

from tests.agent_lab.drafts import PLANTED, base, example_draft, mock
from tests.agent_lab.mcp_drafts import TOKEN, remote, schema, server, with_mcp
from tests.leaks import holding


def _refused(raw: dict[str, Any], path: str, *given: str) -> str:
    """The one problem `raw` is refused with, checked to be at `path` and to hold none of
    `given`."""
    problems = read_draft(raw).problems
    assert [problem.path for problem in problems] == [path], problems
    (problem,) = problems
    for value in given:
        assert value not in problem.message, (value, problem.message)
    return problem.message


def test_the_mcp_limits_are_the_plans() -> None:
    assert (LIMITS.mcp_servers, LIMITS.address_characters) == (3, 2000)
    assert LIMITS.address_schemes == ("http", "https")
    assert (LIMITS.schema_characters, LIMITS.schema_properties) == (8192, 20)
    assert (LIMITS.server_key_characters, LIMITS.label_characters) == (32, 60)
    assert (LIMITS.remote_name_characters, LIMITS.token_characters) == (128, 4096)


@pytest.mark.parametrize("raw", [base(), *(example_draft(s) for s in ("helper", "order-desk"))])
def test_a_definition_saved_before_parses_and_dumps_unchanged(raw: dict[str, Any]) -> None:
    made = upgraded(raw)
    assert made.format == FORMAT == 1 and made.mcp_servers == ()
    assert all(isinstance(t, MockTool) and not t.changes_things for t in made.tools)
    dumped = made.model_dump(mode="json")  # as it was dumped before: no new key in it
    assert "mcp_servers" not in dumped
    assert all("changes_things" not in tool for tool in dumped["tools"])
    with_flag = upgraded(base(tools=[mock(changes_things=True)])).model_dump(mode="json")
    assert with_flag["tools"][0]["changes_things"] is True


def test_servers_and_their_tools_parse_and_a_mock_tool_may_change_things() -> None:
    raw = with_mcp(tools=[mock(changes_things=True), remote(), remote("list_notes")])
    made = upgraded(raw)
    (notes,) = made.mcp_servers
    assert isinstance(notes, McpServer) and (notes.key, notes.token) == ("notes", None)
    mocked, writes, reads = made.tools
    assert isinstance(mocked, MockTool) and mocked.changes_things
    assert isinstance(writes, McpTool) and writes.changes_things
    assert isinstance(reads, McpTool) and (reads.server, reads.remote_name) == (
        "notes",
        "list_notes",
    )
    assert not read_draft(raw).problems


def test_an_mcp_tool_changes_things_unless_it_says_it_reads() -> None:
    tool = remote()
    del tool["changes_things"]
    (_, made) = upgraded(base(tools=[mock(), tool], mcp_servers=[server()])).tools
    assert isinstance(made, McpTool) and made.changes_things


def test_at_most_3_servers_an_agent() -> None:
    servers = [server(f"s{n}") for n in range(3)]
    assert len(upgraded(base(mcp_servers=servers)).mcp_servers) == 3
    message = _refused(base(mcp_servers=[*servers, server("s3")]), "mcp_servers")
    assert "3" in message


@pytest.mark.parametrize(
    "address",
    [
        "file:///etc/passwd",
        "stdio:npx-notes-server",
        "npx notes-server",
        "localhost:7864/mcp",
        "ftp://127.0.0.1/mcp",
        "http:///mcp",
        "http://user:a-password@127.0.0.1:7864/mcp",
        "https://a-user@example.com/mcp",
        "https://example.com/m cp",
        "https://example.com/mcp\n",
        "http://127.0.0.1:99999/mcp",
        "https://example.com/" + "p" * 1981,
        "",
    ],
)
def test_an_address_is_refused_at_its_field_naming_nothing_sent(address: str) -> None:
    raw = base(mcp_servers=[server(address=address)])
    _refused(raw, "mcp_servers[0].address", *(part for part in (address, "a-password") if part))


@pytest.mark.parametrize(
    "address", ["http://127.0.0.1:7864/mcp", "https://example.com/" + "p" * 1980, "HTTPS://x.io"]
)
def test_an_address_within_the_rules_is_taken(address: str) -> None:
    assert address_problem(address) is None
    assert upgraded(base(mcp_servers=[server(address=address)])).mcp_servers[0].address == address


def test_a_server_needs_its_own_key_and_a_one_line_label() -> None:
    _refused(base(mcp_servers=[server("Notes!")]), "mcp_servers[0].key")
    _refused(base(mcp_servers=[server("k" * 33)]), "mcp_servers[0].key")
    _refused(base(mcp_servers=[server(), server()]), "mcp_servers[1].key")
    _refused(base(mcp_servers=[server(label="   ")]), "mcp_servers[0].label")
    _refused(base(mcp_servers=[server(label="Two\nlines")]), "mcp_servers[0].label")


def test_has_token_is_the_servers_own_and_named_where_a_draft_holds_it() -> None:
    message = _refused(base(mcp_servers=[server(has_token=True)]), "mcp_servers[0]")
    assert "`has_token`" in message


@pytest.mark.parametrize(
    ("tool", "path"),
    [
        (remote(server="elsewhere"), "tools[1].server"),
        (remote(remote_name="add note"), "tools[1].remote_name"),
        (remote(remote_name="n" * 129), "tools[1].remote_name"),
        (remote(name="switch_language"), "tools[1].name"),
        (remote(name="9lives"), "tools[1].name"),
        (remote(description="d" * 401), "tools[1].description"),
        (remote(description="  "), "tools[1].description"),
        (remote(changes_things="yes"), "tools[1].changes_things"),
        (remote(input_schema={"type": "array", "items": {}}), "tools[1].input_schema"),
        (remote(input_schema={"type": "object", "properties": []}), "tools[1].input_schema"),
        (remote(input_schema=schema(**{f"p{n}": {} for n in range(21)})), "tools[1].input_schema"),
        (remote(input_schema=schema(text={"description": "x" * 8200})), "tools[1].input_schema"),
        (remote(input_schema=schema(a={"$ref": "https://example.com/s"})), "tools[1].input_schema"),
        (remote(input_schema=schema(a={"$ref": "#/components/a"})), "tools[1].input_schema"),
        (remote(name="find_slots"), "tools[1].name"),
    ],
)
def test_an_mcp_tool_is_refused_at_its_field(tool: dict[str, Any], path: str) -> None:
    _refused(base(tools=[mock(), tool], mcp_servers=[server()]), path, "https://example.com/s")


def test_a_schema_within_the_rules_is_taken_with_its_own_references() -> None:
    given = schema(a={"$ref": "#/$defs/a"}, b={"$ref": "#/definitions/b"}, **{"$ref": {}})
    given |= {"$defs": {"a": {"type": "string"}}, "definitions": {"b": {"type": "integer"}}}
    assert schema_problem(given) is None
    most = schema(**{f"p{n}": {} for n in range(20)})
    assert schema_problem(most) is None
    made = upgraded(base(tools=[mock(), remote(input_schema=given)], mcp_servers=[server()]))
    attached = made.tools[1]
    assert isinstance(attached, McpTool) and attached.input_schema == given


def _chain(depth: int) -> dict[str, Any]:
    """A schema whose definitions each refer twice to the next, `depth` levels deep: inlined, it
    holds 2 ** (depth + 1) - 1 copies of them."""
    defs: dict[str, Any] = {
        f"d{n}": schema(a={"$ref": f"#/$defs/d{n + 1}"}, b={"$ref": f"#/$defs/d{n + 1}"})
        for n in range(depth)
    }
    defs[f"d{depth}"] = {"type": "string"}
    return schema(x={"$ref": "#/$defs/d0"}) | {"$defs": defs}


def test_a_schema_whose_references_fan_out_is_refused_at_once() -> None:
    """Plan 012's whole-plan review: 40 levels, within the 8,192 characters, never finish
    inlining and froze the server at the agent's first call. Refused at its field at once; 5
    levels (63 copies) are taken and 6 (127) are not; a tree that refers to itself is one copy."""
    fanned = _chain(40)
    assert len(json.dumps(fanned, separators=(",", ":"))) < LIMITS.schema_characters
    started = time.perf_counter()
    tools = [mock(), remote(input_schema=fanned)]
    message = _refused(base(tools=tools, mcp_servers=[server()]), "tools[1].input_schema")
    assert time.perf_counter() - started < 1.0 and "over 100 times" in message
    assert schema_problem(_chain(5)) is None and schema_problem(_chain(6)) is not None
    node = schema(children={"type": "array", "items": {"$ref": "#/$defs/node"}})
    tree = schema(root={"$ref": "#/$defs/node"}) | {"$defs": {"node": node}}
    assert schema_problem(tree) is None


def test_the_tools_characters_count_mcp_schemas_too() -> None:
    padded = remote(input_schema=schema(text={"description": "x" * 7900}))
    tools = [remote(f"t{n}", input_schema=padded["input_schema"]) for n in range(3)]
    message = _refused(base(tools=tools, mcp_servers=[server()]), "tools")
    assert "24,000" in message


@pytest.mark.parametrize(
    "token", ["tok en", "tok\nen", "tok\ten", "tokén", "", "   ", "t" * 4097, "tok\x00en"]
)
def test_a_token_is_visible_ascii_and_refused_at_its_field(token: str) -> None:
    raw = base(mcp_servers=[server(token={"set": token})])
    _refused(raw, "mcp_servers[0].token.set", *([token] if token.strip() else []))


@pytest.mark.parametrize(
    ("change", "path"),
    [({}, "mcp_servers[0].token"), ({"clear": False}, "mcp_servers[0].token")],
)
def test_a_token_change_says_set_or_clear(change: dict[str, Any], path: str) -> None:
    _refused(base(mcp_servers=[server(token=change)]), path)
    both = base(mcp_servers=[server(token={"set": TOKEN, "clear": True})])
    _refused(both, "mcp_servers[0].token", TOKEN)


def test_a_token_a_save_sends_is_trimmed_and_kept_out_of_every_dump() -> None:
    raw = base(mcp_servers=[server(token={"set": f"  {TOKEN}  "})], tools=[mock(), remote()])
    made = upgraded(raw)
    change = made.mcp_servers[0].token
    assert change is not None and isinstance(change.value, SecretStr)
    assert change.value.get_secret_value() == TOKEN and not change.clear
    for clearing in ({"clear": True}, {"set": None, "clear": True}):
        cleared = upgraded(base(mcp_servers=[server(token=clearing)])).mcp_servers[0].token
        assert cleared is not None and cleared.clear and cleared.value is None
    surfaces = {
        "dump": json.dumps(made.model_dump(mode="json")),
        "dump_json": made.model_dump_json(),
        "repr": repr(made),
        "str": str(made),
    }
    assert holding(TOKEN, surfaces) == []
    assert "token" not in made.model_dump()["mcp_servers"][0]


def test_no_refusal_holds_the_value_sent() -> None:
    raw = base(mcp_servers=[server(address=f"stdio:{PLANTED}", token={"set": f"a {PLANTED}"})])
    with pytest.raises(ValidationError) as refused:
        Definition.model_validate_json(json.dumps(raw))
    assert holding(PLANTED, {"str": str(refused.value), "repr": repr(refused.value)}) == []
    for problem in read_draft(raw).problems:
        assert PLANTED not in problem.message


def test_a_round_trip_through_an_exported_file_is_equal() -> None:
    raw = with_mcp(tools=[mock(changes_things=True), remote(), remote("list_notes")])
    made = upgraded(raw | {"mcp_servers": [server(token={"set": TOKEN})]})
    exported = json.dumps(made.model_dump(mode="json"), ensure_ascii=False)
    assert TOKEN not in exported
    back = upgraded(json.loads(exported))
    assert back.model_dump() == made.model_dump()
    assert back.mcp_servers[0].token is None
