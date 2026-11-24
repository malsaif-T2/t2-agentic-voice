"""The discovery route's body and answer (D-142): `POST /api/mcp/tools` (routes.py), within
`MAX_DISCOVERY_BYTES`, asks the MCP server at an address for its tools, through the pool's own
short session (protocol.py's `Pool.discover`), and saves nothing.

- **The body** (`DiscoveryAsk`), parsed strictly as a save is: the server's `address` (the rule
  an MCP server's address follows, definition_mcp.py's `address_problem`); a `token` typed on
  the page, in the shape a save sends it (`{"set": "..."}`, the same rule; `{"clear": true}`
  asks with no token at all); or, with no token, a saved agent's id and the server's key
  (`agent` and `server`, both or neither), whose saved token the pool uses only when it was saved
  for this same address, never sending it back; and the names the agent's other tools hold
  (`taken`), which the names the model will see keep clear of.
- **The answer**: the server's tools in the order it listed them, each as discover.py's `Found`
  (its remote name, the name the model will see, a plain title, its description cut to 400
  characters, its parameters' names and descriptions, its `readOnlyHint`, its hints, its schema,
  and why it cannot be attached, if so), and whether it listed more (`more`).
- **A discovery that fails** is a 400 naming the field to fix, in the pool's words, never the
  server's: the token for a server that refused it or needs one, the address for the rest (not
  reachable, no answer in time, not an MCP server).
"""

from __future__ import annotations

import json
from typing import Annotated, Final, Self

from pydantic import AfterValidator, Field, ValidationError, model_validator

from agent_lab.answers import RefusedError
from agent_lab.check import FieldProblem, problems
from agent_lab.definition_fields import LIMITS, FieldError, Strict
from agent_lab.definition_mcp import SERVER_KEY, TokenChange, address_problem
from agent_lab.mcp.discover import DiscoveryError
from agent_lab.mcp.protocol import Pool
from agent_lab.store import ID

__all__ = ["MAX_DISCOVERY_BYTES", "DiscoveryAsk", "discovered"]

MAX_DISCOVERY_BYTES: Final = 8 * 1024
_BOTH: Final = "Name the saved agent and its server together, or neither."


def _reachable(address: str) -> str:
    problem = address_problem(address)
    if problem is not None:
        raise FieldError(problem)
    return address


class DiscoveryAsk(Strict):
    """`POST /api/mcp/tools`'s body (the module's docstring)."""

    address: Annotated[
        str,
        Field(min_length=1, max_length=LIMITS.address_characters),
        AfterValidator(_reachable),
    ]
    token: TokenChange | None = Field(default=None, repr=False)
    agent: Annotated[str, Field(pattern=f"^{ID.pattern}$")] | None = None
    server: Annotated[str, Field(pattern=SERVER_KEY)] | None = None
    taken: tuple[Annotated[str, Field(max_length=LIMITS.remote_name_characters)], ...] = Field(
        default=(), max_length=LIMITS.tools
    )

    @model_validator(mode="after")
    def _both(self) -> Self:
        if (self.agent is None) != (self.server is None):
            raise FieldError(_BOTH, "agent" if self.agent is None else "server")
        return self


async def discovered(pool: Pool, raw: object) -> dict[str, object]:
    """The tools `raw` asks for, through `pool` (the module's docstring); a `RefusedError` for a
    body that does not parse or a discovery that fails."""
    try:
        asked = DiscoveryAsk.model_validate_json(json.dumps(raw))
    except ValidationError as error:
        raise RefusedError("invalid_request", problems(error)) from None
    typed = None if asked.token is None or asked.token.value is None else asked.token.value
    saved = None
    if asked.token is None and asked.agent is not None and asked.server is not None:
        saved = (asked.agent, asked.server)
    try:
        found = await pool.discover(
            asked.address,
            token=None if typed is None else typed.get_secret_value(),
            saved=saved,
            taken=asked.taken,
        )
    except DiscoveryError as error:
        at = "token" if error.kind == "needs_token" else "address"
        raise RefusedError(
            "invalid_request", (FieldProblem(path=at, message=str(error)),)
        ) from None
    return found.model_dump(mode="json")
