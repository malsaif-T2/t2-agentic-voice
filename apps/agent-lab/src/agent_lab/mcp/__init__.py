"""MCP tools (D-142): an agent's tools on MCP servers named by address, over streamable HTTP alone
(no local command, the owner's ruling 3; no legacy SSE), on the `mcp` 2.3 SDK's client over
httpx2. Ported from the friend's repository where each module says so, adapted to Python 3.12,
this harness and the library's public API.

- `pool.py`: the links to the servers, one per address and token, shared, held by an owner task
  each, their lifetime, the lost-session rule, and the outcomes of a call (`Pool`, the protocol
  the rest of Agent Lab uses; `Links`, its implementation);
- `discover.py`: a server's tools listed for the page to attach, each with its hints;
- `names.py`: the name the model sees for a server's tool;
- `results.py`: a tool's result as the model reads it, cut, and cleared of the link's token;
- `tools.py`: an attached read tool as a library `Tool`, and the servers a saved agent names.

No module here imports `mcp` at its top: the SDK is imported once in the app's lifespan, off the
loop (`pool.import_sdk`), never at a join or a call, so `--help` stays fast (GP-17); its types are
named for the type checker alone.
"""
