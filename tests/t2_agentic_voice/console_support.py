"""The test console in the fake browser (tests/browser.py), for its browser-side tests
(test_browser_stt_choice.py, api/test_dev_noise_panel.py): its page, its script, its Noise
panel's module (plan 017) and the client, each where the router serves it, and the console's own
routes a call's start reaches answered as they answer a console call."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from tests.browser import Shown, Step, browse

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "packages" / "t2-agentic-voice" / "src" / "t2_agentic_voice" / "api" / "static"
LOCATION: Final = "http://127.0.0.1:7860/voice/dev/console"
FILES: Final = {
    "voice/dev/console.js": STATIC / "dev-console.js",
    "voice/dev/console-noise.js": STATIC / "dev-console-noise.js",
    "voice/client/1/t2v-client.js": STATIC / "t2v-client.js",
}
# The console's choices before a call's offer, each answered 204 as its route answers one.
ANSWERS: Final = {"POST stt": [204, None], "POST noise": [204, None]}


def browse_console(
    folder: Path,
    steps: list[Step],
    *,
    answers: Mapping[str, Any] | None = None,
    storage: Mapping[str, str] | None = None,
    applied: Mapping[str, object] | None = None,
    web_audio: bool = False,
) -> Shown:
    """The console opened in `folder`, `steps` taken; `answers` beside ANSWERS, the rest as
    tests/browser.py's `browse` takes them."""
    return browse(
        folder,
        FILES,
        entry="voice/dev/console.js",
        location=LOCATION,
        page=STATIC / "dev-console.html",
        steps=steps,
        answers={**ANSWERS, **(answers or {})},
        storage=storage,
        applied=applied,
        web_audio=web_audio,
    )


def requests_to(shown: Shown, method: str, path: str) -> list[Any]:
    """The bodies of the requests the page made to `method` `path`, in order."""
    return [r["body"] for r in shown["requests"] if (r["method"], r["path"]) == (method, path)]
