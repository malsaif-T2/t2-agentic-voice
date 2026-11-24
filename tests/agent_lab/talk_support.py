"""What the talk page's tests share (test_page_talk.py): a saved agent's talk page
(apps/agent-lab/web/talk.html, its module talk.js) opened at its address, `talk?agent=<id>`, in
the fake browser (tests/browser.py), on the files server.py's FILES serves and the library's
client where the server serves it, the routes answering as the lab page's tests have them
answer (page_support.py's `answers`, made by Agent Lab's own code)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

from agent_lab.server import FILES, VOICE_PREFIX, WEB

from tests.agent_lab.drafts import Draft
from tests.agent_lab.page_support import CLIENT, FIRST, LOCATION, answers, stored
from tests.browser import Shown, Step, browse

# The talk page of the agent saved as FIRST.
AT_FIRST: Final = f"{LOCATION}talk?agent={FIRST}"
# A call started: Call pressed, then the call's data channel open.
CALL: Final[list[Step]] = [{"do": "click", "id": "call-button"}, {"do": "open"}]
# The join's call and secret, as the fake browser's join answers them, which the choice carries.
CHOSEN: Final = {"call_id": "c-1", "offer_secret": "made-up-secret"}


def talk(
    folder: Path,
    steps: list[Step],
    given: dict[str, Any] | None = None,
    location: str = AT_FIRST,
) -> Shown:
    """The talk page at `location` with `steps` taken, the routes answering `given` (none: no
    agent saved)."""
    files = {name: WEB / name for name, _ in FILES.values()}
    files[f"{VOICE_PREFIX[1:]}/client/1/t2v-client.js"] = CLIENT
    return browse(
        folder,
        files,
        entry="talk.js",
        page=WEB / "talk.html",
        location=location,
        steps=steps,
        answers=answers() if given is None else given,
    )


def saved(draft: Draft, **more: Any) -> dict[str, Any]:
    """The routes' answers with `draft` saved as FIRST, and `more` beside them, by "METHOD
    last-segment"."""
    return answers(stored(FIRST, draft)) | more


def posted(shown: Shown) -> list[str]:
    """The paths the page posted to, in order."""
    return [r["path"] for r in shown["requests"] if r["method"] == "POST"]
