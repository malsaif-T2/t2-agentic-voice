"""What Agent Lab's page tests share (test_page_*.py): the page's own files (apps/agent-lab/web/,
as server.py's FILES serves them) and the library's client where the server serves it, run in
the fake browser (tests/browser.py) on the page's markup; and the routes' answers, made by
Agent Lab's own code so their shapes cannot drift from the routes': the defaults and the
examples (views.py), a saved agent as the list and the builder read it (views.py's `summary` and
`detail` over a store's row), a draft's check (check.py's `check`), every refusal in the one
error shape (answers.py's `ErrorBody`, with its code's own message), the call's menu (the
library's `menu_of` over Agent Lab's offers, every provider's key held), the lab's document
groups, none (documents_shapes.py's `GroupsAnswer`; documents_support.py makes others), and the
watch of a call with no tool line (a secret, the claim, and an ended call's empty lines; `POST
.../watch` names both the secret's route and the claim's, so the first answer is the secret's).

Each of the friend's page tests (their web/e2e/*.spec.ts) and where its counterpart is (plan
012's G16); their layout and barge-in scenarios go to the lead's smoke, which has a layout engine
and the fake microphone:

- builder, "a new agent is given its instructions and greeting, saved, and talked to":
  test_page_call.py, Save and talk saving, preparing and calling with the agent's id;
- builder, "an example is a starting point, not an agent in the list": test_page_agents.py, an
  example filling an unsaved draft, never the list;
- builder, "choosing a provider fills its slot with a model and a voice to pick from":
  test_page_call.py, the menus, the voice on the agent's default voice;
- builder, "a provider whose key is not set says when its models will be listed": none, the
  server's menu lists only what it holds a key for (D-140);
- builder, "a voice is heard before anything is saved": none, a future improvement;
- builder, "a transcription server with an API of its own is described in the form": none, no
  free provider settings (D-140);
- builder, "an agent is deleted only after it is asked again": test_page_agents.py, Delete only
  after "Delete it";
- builder, "a name that is taken is refused where it was typed": test_page_builder.py and
  test_page_refusals.py, a refusal at its field with Save off;
- tools, "a kit of tools is added, one tool turned off, another made to ask first, and saved":
  test_page_builder.py, a mock tool added, its rows posted, its hints beside it; and
  test_page_mcp.py, an MCP server's tools found, some attached and marked, one left Off, then
  saved with the server (D-142);
- tools, "a file of your own in agents/tools is offered, and its tools listed": none, no local
  tools (the owner's ruling 3);
- tools, "an example brings its missing tools while preserving existing permissions":
  test_page_agents.py, an example's tools coming with its draft;
- tools, "a call that asks first says what it will do and with what, in words": none on the
  page, since the agent asks in the call (the write line, D-142): test_page_mcp.py shows a write
  tool's line beside it, and the writes' own tests hold the rail;
- talk, "a turn completes and closing the page ends the session": test_page_call.py, captions
  from the call's events, the call's end unlocking the setup;
- talk, "the microphone chosen is the one heard, and is chosen again next time": none, no device
  pickers (set aside);
- layout, "long instructions scroll within their boxes" at three widths: the lead's smoke (390,
  1024 and 1440 px), test_page_files.py reading the rules;
- layout, "a long conversation stays bounded, follows new replies, and lets the user read older
  turns": the lead's smoke, captions.js keeping the log's last lines;
- barge-in, its three ("talking over the reply", "an uh-huh over the reply", "the stop
  button"): the lead's smoke, the library's own tests holding the rules.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from agent_lab.answers import CODES, Code, ErrorBody
from agent_lab.check import FieldProblem, check
from agent_lab.choices import CALL_OPTIONS
from agent_lab.definition_format import upgraded
from agent_lab.documents_shapes import GroupsAnswer
from agent_lab.examples import example
from agent_lab.registry import Registry
from agent_lab.server import FILES, VOICE_PREFIX, WEB
from agent_lab.starter import STARTER
from agent_lab.store import State, StoredAgent
from agent_lab.views import defaults, detail, example_list, example_view, summary
from agent_lab.voice_profile import for_the_lab
from t2_agentic_voice import VoiceSettings
from t2_agentic_voice.api.choice_menu import menu_of

from tests.agent_lab.drafts import Draft
from tests.agent_lab.fakes import FakeCallAgents
from tests.browser import Shown, Step, browse, descendants

ROOT: Final = Path(__file__).resolve().parents[2]
CLIENT: Final = (
    ROOT / "packages" / "t2-agentic-voice" / "src" / "t2_agentic_voice" / "api" / "static"
) / "t2v-client.js"
LOCATION: Final = "http://127.0.0.1:7863/"
SAVED_AT: Final = "2026-11-23T10:00:00+00:00"
# The agents the tests save: the first an example's copy, the second another.
FIRST: Final = "lab-k3m9x2pq"
SECOND: Final = "lab-7tq2w8zd"
REFERENCE: Final = "made-up-reference-0001"
MARKUP: Final = "<b>bold</b><script>alert(1)</script>"
WATCH_SECRET: Final = "made-up-watch-secret.0123"


def _menu() -> dict[str, Any]:
    keys = {"api_key": "made-up-key-for-a-test"}
    settings = VoiceSettings.model_validate(
        {"env": "test", "elevenlabs": keys, "openai": keys, "telnyx": keys}
    )
    menu: dict[str, Any] = menu_of(for_the_lab(settings), CALL_OPTIONS).model_dump(mode="json")
    return menu


MENU: Final = _menu()


def copied(slug: str) -> Draft:
    """The draft a pick of the example of `slug` fills: its definition titled "<title> (copy)"."""
    found = example(slug)
    assert found is not None
    draft: Draft = found.definition.model_dump(mode="json")
    return draft | {"title": f"{draft['title']} (copy)"}


def stored(
    agent_id: str,
    draft: Draft | None,
    *,
    revision: int = 1,
    state: State = "saved",
    problems: tuple[FieldProblem, ...] = (),
) -> StoredAgent:
    """A store's row of `draft` (None: one that does not read)."""
    definition = None if draft is None else upgraded(copy.deepcopy(draft))
    return StoredAgent(
        id=agent_id,
        revision=revision,
        saved_at=SAVED_AT,
        state=state,
        definition=definition,
        problems=problems,
    )


def _registry() -> Registry:
    return Registry(FakeCallAgents(STARTER))


def summary_of(row: StoredAgent) -> dict[str, Any]:
    """`row` as the list, a create and a save answer it."""
    return summary(row, _registry())


def detail_of(row: StoredAgent, tokens: Mapping[str, str] | None = None) -> dict[str, Any]:
    """`row` as `GET /api/agents/{id}` answers it, `tokens` the addresses its servers' saved
    tokens were saved for, by key (none: no token saved)."""
    return detail(row, _registry(), tokens)


def listed(*rows: StoredAgent) -> list[Any]:
    """The list's answer of `rows`."""
    return [200, {"agents": [summary_of(row) for row in rows]}]


def checked(draft: Draft) -> list[Any]:
    """The check route's answer for `draft`."""
    return [200, check(copy.deepcopy(draft)).model_dump(mode="json")]


def refused(code: Code, *problems: tuple[str, str]) -> list[Any]:
    """A refusal of `code` with `problems` (path, message), as the routes answer it."""
    status, message = CODES[code]
    body = ErrorBody(
        code=code,
        message=message,
        reference=REFERENCE,
        problems=tuple(FieldProblem(path=path, message=said) for path, said in problems),
    )
    return [status, body.model_dump(mode="json")]


def watched(*lines: list[dict[str, Any]]) -> dict[str, Any]:
    """The watch's answers: a secret, then each claim taken, then each of `lines` in turn as a
    running call's, and last the call ended with no more."""
    polls = [[200, {"events": each, "ended": False}] for each in lines]
    return {
        "POST watch": {"sequence": [[200, {"secret": WATCH_SECRET}], [204, None]]},
        "GET events": {"sequence": [*polls, [200, {"events": [], "ended": True}]]},
    }


def answers(*rows: StoredAgent) -> dict[str, Any]:
    """The routes' answers, by "METHOD last-segment" as the fake browser reads them, with `rows`
    saved, each readable by its id."""
    given: dict[str, Any] = {
        "GET defaults": [200, defaults()],
        "GET examples": [200, example_list()],
        "GET agents": listed(*rows),
        "GET choices": [200, MENU],
        "POST choices": [204, None],
        "POST prepare": [200, {"state": "ready"}],
        "POST check": checked(copied("clinic")),
        "GET groups": [200, GroupsAnswer().model_dump(mode="json")],
        **watched(),
    }
    for slug in ("helper", "clinic", "order-desk"):
        found = example(slug)
        assert found is not None
        given[f"GET {slug}"] = [200, example_view(found)]
    for row in rows:
        given[f"GET {row.id}"] = [200, detail_of(row)]
    return given


def page(folder: Path, steps: list[Step], given: dict[str, Any] | None = None) -> Shown:
    """The page at its address with `steps` taken, the routes answering `given` (none: no agent
    saved)."""
    files = {name: WEB / name for name, _ in FILES.values()}
    files[f"{VOICE_PREFIX[1:]}/client/1/t2v-client.js"] = CLIENT
    return browse(
        folder,
        files,
        entry="app.js",
        page=WEB / "index.html",
        location=LOCATION,
        steps=steps,
        answers=answers() if given is None else given,
    )


def look(name: str) -> Step:
    return {"do": "snapshot", "id": name}


def whole() -> Step:
    """A snapshot of the whole page: one step, whose elements `at` finds (each step of the fake
    browser waits out its timers, so one snapshot of the page beats one of each element)."""
    return {"do": "snapshot", "query": ["html", 0]}


def at(snapshot: Shown, name: str) -> Shown:
    """The element of id `name` in `snapshot`."""
    for element in descendants(snapshot):
        if element["attrs"].get("id") == name:
            return element
    raise AssertionError(f"no element {name}")


def click(name: str) -> Step:
    return {"do": "click", "id": name}


def press(selector: str, n: int = 0) -> Step:
    return {"do": "click", "query": [selector, n]}


def typed(name: str, value: str) -> list[Step]:
    """`value` typed into the field `name`, then left (its change)."""
    return [{"do": "set", "id": name, "value": value}, {"do": "change", "id": name}]


def ticked(name: str, on: bool) -> list[Step]:
    return [{"do": "check", "id": name, "value": on}, {"do": "change", "id": name}]


def picked(name: str, value: str) -> list[Step]:
    """`value` picked in the select `name`."""
    return typed(name, value)


def requests(shown: Shown, method: str, path: str) -> list[dict[str, Any]]:
    """The requests the page made of `method` to `path`, in order."""
    return [r for r in shown["requests"] if r["method"] == method and r["path"] == path]


def example_pick(slug: str) -> list[Step]:
    """New, then the example of `slug` picked: two presses."""
    index = ("helper", "clinic", "order-desk").index(slug)
    return [click("new"), press("button.pick-example", index)]


def first_saved() -> StoredAgent:
    """The clinic's copy, saved as FIRST."""
    return stored(FIRST, copied("clinic"))
