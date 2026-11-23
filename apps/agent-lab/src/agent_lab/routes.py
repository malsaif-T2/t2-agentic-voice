"""Agent Lab's own routes (D-142), beside the token route and the library's router (server.py),
each answering JSON in the one error shape (answers.py), never cached:

- `GET /api/agents`: the saved agents, `{"agents": [...]}`, each as views.py's `summary`.
- `POST /api/agents` (`MAX_DEFINITION_BYTES`): a new agent from a definition, an imported file
  or a picked example, read as a save reads it (check.py's `read_draft`); 400 with its problems;
  409 `full` past `max_agents`; 201 with the new agent's summary, its id and revision the
  server's. It is then put in the registry and prepared in the background (registry.py).
- `POST /api/agents/check` (`MAX_DEFINITION_BYTES`): the draft checked with no IO and nothing
  saved, check.py's `{ok, problems, hints, counts, told}`, 200 whatever its problems.
- `GET /api/agents/{id}`: one saved agent with its definition (views.py's `detail`).
- `PUT /api/agents/{id}?revision=N` (`MAX_DEFINITION_BYTES`): the definition saved as the next
  revision over revision N, the one the page edited: 409 `edited_meanwhile` when another was
  saved since, 409 `newer` for an agent a newer Agent Lab saved (never rewritten), 404 when
  there is none; 200 with its summary, then put and prepared as a new one is.
- `DELETE /api/agents/{id}`: its row deleted and the agent removed from the registry; 204, or
  404.
- `POST /api/agents/{id}/prepare` (`MAX_PREPARE_BYTES`): `{"voice": <an offer's id, or null for
  the server's own>}`; the agent's fixed phrases made on that voice (registry.py's `prepare`):
  200 `{"state": "ready"}`, or 202 `{"state": "preparing"}` once `PREPARE_ANSWER_S` have passed
  while it goes on, which the page asks again; 409 `needs_fix` for an agent not registered, 400
  for a voice this server cannot use, 503 `voice_unavailable` when its phrases cannot be made.
- `GET /api/examples`, `GET /api/examples/{slug}`: the shipped examples, and one's definition;
  nothing writes, lists as saved, edits or deletes one.
- `GET /api/defaults`: the format number, the default greetings, every limit and each voice's
  note.

An agent's id and an example's slug are matched against their patterns before any lookup (404
otherwise), and every body is read as answers.py's `read_json` reads it: 415 before a byte is
read, 413 before it is parsed. A route that needs the saved agents answers 503 `not_started`
until the app's lifespan has opened them.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Final

from fastapi import APIRouter, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from t2_agentic_voice import ConfigurationError, ProviderError

from agent_lab.answers import NO_STORE, RefusedError, answered, json_answer, read_json
from agent_lab.check import FieldProblem, check, problems, read_draft
from agent_lab.choices import VOICE_IDS
from agent_lab.definition import OFFER_ID, Definition, FieldError
from agent_lab.examples import example
from agent_lab.registry import Registry
from agent_lab.store import ID, AgentsFullError, AgentStore, EditedMeanwhileError, NoSuchAgentError
from agent_lab.views import defaults, detail, example_list, example_view, state_of, summary

__all__ = [
    "MAX_DEFINITION_BYTES",
    "MAX_PREPARE_BYTES",
    "PREPARE_ANSWER_S",
    "Lab",
    "PrepareAsk",
    "lab_router",
]

# A definition's own limits with room: 6,000 + 16,000 + 8 x 2,000 + 3 x 200 characters, about
# 77 KB of UTF-8 in Arabic and up to about 230 KB in a file escaped as \uXXXX.
MAX_DEFINITION_BYTES: Final = 256 * 1024
MAX_PREPARE_BYTES: Final = 256
PREPARE_ANSWER_S: Final = 20.0
_REVISION: Final = re.compile(r"[1-9][0-9]{0,9}")
_NO_REVISION: Final = FieldProblem(
    path="revision",
    message="The revision you edited, a whole number of 1 or more: reload the agent, then save.",
)
_NOT_ON_SERVER: Final = FieldProblem(
    path="voice", message="This server cannot use that voice just now: pick another, or none."
)
_NO_EXAMPLE: Final = "There is no such example."


@dataclass(frozen=True)
class Lab:
    """What the routes read while the app runs: the saved agents and the registry."""

    store: AgentStore
    registry: Registry


def _offered(voice: str) -> str:
    if voice not in VOICE_IDS:
        raise FieldError("Not one of the voices Agent Lab offers: pick another, or none.")
    return voice


class PrepareAsk(BaseModel):
    """`POST /api/agents/{id}/prepare`'s body: the voice to have the agent ready on, None for the
    server's own."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)

    voice: Annotated[str, Field(pattern=OFFER_ID), AfterValidator(_offered)] | None = None


def lab_router(
    running: Callable[[], Lab | None], *, prepare_answer_s: float = PREPARE_ANSWER_S
) -> APIRouter:
    """The routes (the module's docstring) over what `running` gives while the app runs."""
    router = APIRouter()

    def lab() -> Lab:
        held = running()
        if held is None:
            raise RefusedError("not_started")
        return held

    async def agents_listed(request: Request) -> Response:
        held = lab()
        stored = await held.store.agents()
        return json_answer({"agents": [summary(each, held.registry) for each in stored]})

    async def agent_created(request: Request) -> Response:
        held = lab()
        definition = _definition(await read_json(request, MAX_DEFINITION_BYTES))
        try:
            stored = await held.store.create(definition)
        except AgentsFullError:
            raise RefusedError("full") from None
        held.registry.saved(stored)
        return json_answer(summary(stored, held.registry), 201)

    async def draft_checked(request: Request) -> Response:
        raw = await read_json(request, MAX_DEFINITION_BYTES)
        return json_answer(check(raw).model_dump(mode="json"))

    async def agent_read(request: Request) -> Response:
        held, agent_id = lab(), _agent_id(request)
        stored = await held.store.get(agent_id)
        if stored is None:
            raise RefusedError("not_found")
        return json_answer(detail(stored, held.registry))

    async def agent_saved(request: Request) -> Response:
        held, agent_id = lab(), _agent_id(request)
        raw = await read_json(request, MAX_DEFINITION_BYTES)
        revision = _REVISION.fullmatch(request.query_params.get("revision", ""))
        draft = read_draft(raw)
        found = (() if revision else (_NO_REVISION,)) + draft.problems
        if found or revision is None or draft.definition is None:
            raise RefusedError("invalid_request", found)
        previous = await held.store.get(agent_id)
        if previous is None:
            raise RefusedError("not_found")
        if previous.state == "newer":
            raise RefusedError("newer")
        try:
            stored = await held.store.save(agent_id, draft.definition, revision=int(revision[0]))
        except EditedMeanwhileError:
            raise RefusedError("edited_meanwhile") from None
        except NoSuchAgentError:
            raise RefusedError("not_found") from None
        held.registry.saved(stored)
        return json_answer(summary(stored, held.registry))

    async def agent_deleted(request: Request) -> Response:
        held, agent_id = lab(), _agent_id(request)
        if not await held.store.delete(agent_id):
            raise RefusedError("not_found")
        held.registry.removed(agent_id)
        return Response(status_code=204, headers=NO_STORE)

    async def agent_prepared(request: Request) -> Response:
        held, agent_id = lab(), _agent_id(request)
        voice = _voice(await read_json(request, MAX_PREPARE_BYTES))
        if not held.registry.registered(agent_id):
            stored = await held.store.get(agent_id)
            if stored is None:
                raise RefusedError("not_found")
            raise RefusedError("needs_fix", state_of(stored, held.registry)[1])
        task = held.registry.prepare(agent_id, voice)
        done, _ = await asyncio.wait({task}, timeout=prepare_answer_s)
        if not done:
            return json_answer({"state": "preparing"}, 202)
        if task.cancelled():
            raise RefusedError("not_started")
        error = task.exception()
        if isinstance(error, ProviderError):
            raise RefusedError("voice_unavailable")
        if isinstance(error, ConfigurationError):
            raise RefusedError("invalid_request", (_NOT_ON_SERVER,))
        if error is not None:
            raise error
        return json_answer({"state": "ready"})

    async def examples_listed(request: Request) -> Response:
        return json_answer(example_list())

    async def example_read(request: Request) -> Response:
        found = example(request.path_params["slug"])
        if found is None:
            raise RefusedError("not_found", message=_NO_EXAMPLE)
        return json_answer(example_view(found))

    async def defaults_read(request: Request) -> Response:
        return json_answer(defaults())

    for path, method, route in (
        ("/api/agents", "GET", agents_listed),
        ("/api/agents", "POST", agent_created),
        ("/api/agents/check", "POST", draft_checked),
        ("/api/agents/{agent_id}", "GET", agent_read),
        ("/api/agents/{agent_id}", "PUT", agent_saved),
        ("/api/agents/{agent_id}", "DELETE", agent_deleted),
        ("/api/agents/{agent_id}/prepare", "POST", agent_prepared),
        ("/api/examples", "GET", examples_listed),
        ("/api/examples/{slug}", "GET", example_read),
        ("/api/defaults", "GET", defaults_read),
    ):
        router.add_api_route(path, answered(route), methods=[method], include_in_schema=False)
    return router


def _agent_id(request: Request) -> str:
    """The path's agent id, matched against its pattern before any lookup (404 otherwise)."""
    agent_id = str(request.path_params["agent_id"])
    if not ID.fullmatch(agent_id):
        raise RefusedError("not_found")
    return agent_id


def _definition(raw: object) -> Definition:
    """`raw` read as a save reads it; 400 with its problems."""
    draft = read_draft(raw)
    if draft.definition is None:
        raise RefusedError("invalid_request", draft.problems)
    return draft.definition


def _voice(raw: object) -> str | None:
    """The voice a prepare asks for; 400 with its problems."""
    try:
        return PrepareAsk.model_validate_json(json.dumps(raw)).voice
    except ValidationError as error:
        raise RefusedError("invalid_request", problems(error)) from None
