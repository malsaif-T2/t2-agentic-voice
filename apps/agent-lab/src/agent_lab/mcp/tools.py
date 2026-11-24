"""An attached MCP tool made a library `Tool` (D-142), and the servers a saved agent names.

- **A read tool** (`read_tool`): its parameters are its snapshot's schema through the bridge
  (agent_lab/bridge.py), so a wrong or missing argument is told to the model by its name; it is
  called on its server by its remote name through the pool (protocol.py's `Pool.call`) within
  `bounds(changes_things=False)`, the runner's own `timeout_s` its `runner_s`; its `working` line
  1.5 s after the caller stopped (mock_tools.py's `WORKING` and `WORKING_AFTER_S`), once a reply;
  a barge-in cancels it, on the server too. A pool outcome is told to the model in our words as a
  `ToolError` by its kind: a timeout as "the tool's server did not answer in time", the rest as
  the tool failing or its server not being reachable. A tool that changes things is built by the
  writes (writes.py), on the same pool and bounds.
- **The servers a saved agent names** (`server_refs`): one `ServerRef` for each of its MCP
  servers, by key, with the remote names of the tools it attached from it, in their order: what
  the pool is told to keep, connect and call.
"""

from __future__ import annotations

from typing import Final

from t2_agentic_voice import Tool

from agent_lab.definition import Definition, McpTool
from agent_lab.mcp.protocol import Pool, ServerRef

__all__ = ["read_tool", "server_refs"]

_UNBUILT: Final = "Not built yet, with Agent Lab's MCP tools (D-142): "


def server_refs(definition: Definition, agent_id: str) -> dict[str, ServerRef]:
    """Each MCP server `definition` names, by its key, as the pool is told of it (the module's
    docstring)."""
    return {
        server.key: ServerRef(
            agent_id=agent_id,
            key=server.key,
            address=server.address,
            tools=tuple(
                tool.remote_name
                for tool in definition.tools
                if isinstance(tool, McpTool) and tool.server == server.key
            ),
        )
        for server in definition.mcp_servers
    }


def read_tool(entry: McpTool, *, server: ServerRef, pool: Pool) -> Tool:
    """`entry`, a tool that reads, as a library `Tool` calling `server` through `pool` (the
    module's docstring)."""
    raise NotImplementedError(_UNBUILT + "read_tool")
