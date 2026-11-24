"""The call's menu as each page that calls a saved agent reads it (apps/agent-lab/web/choices.js'
`menuOf` and `voiceFor`), run in the fake browser (tests/browser.py) on a probe module that
imports them: the server's menu read into its three lists, the voices among them whatever selects
a page shows; and the voice a call sends, the agent's when offered and not the server's own,
else none."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_lab.server import WEB

from tests.agent_lab.page_support import LOCATION, MENU
from tests.browser import browse, text

# A module that shows what `menuOf` and `voiceFor` give, as JSON in one element's text.
PROBE = """import { menuOf, voiceFor } from "./choices.js";

const menu = menuOf(%s);
const shown = document.createElement("p");
shown.id = "shown";
shown.textContent = JSON.stringify({
  menu,
  none: [menuOf(null), menuOf("a menu"), voiceFor(null, "orpheus-f")],
  voices: ["orpheus-f", "orpheus", "not-offered", null].map((voice) => voiceFor(menu, voice)),
});
document.documentElement.append(shown);
"""


def _probed(folder: Path, body: dict[str, Any]) -> dict[str, Any]:
    """What the probe shows for the server's menu `body`."""
    probe = folder / "probe.js"
    probe.write_text(PROBE % json.dumps(body), encoding="utf-8")
    files = {"probe.js": probe, "choices.js": WEB / "choices.js", "texts.js": WEB / "texts.js"}
    shown = browse(
        folder / "page",
        files,
        entry="probe.js",
        location=LOCATION,
        steps=[{"do": "snapshot", "id": "shown"}],
    )
    (seen,) = shown["snapshots"]
    found: dict[str, Any] = json.loads(text(seen))
    return found


def _ids(offers: list[dict[str, Any]]) -> list[str]:
    return [offer["id"] for offer in offers]


def test_the_menu_holds_its_three_lists_the_voices_among_them(tmp_path: Path) -> None:
    found = _probed(tmp_path, MENU)
    menu = found["menu"]
    assert _ids(menu["voice"]) == _ids(MENU["voices"]) and menu["voice"] != []
    assert _ids(menu["stt"]) == _ids(MENU["stt"])
    assert _ids(menu["model"]) == _ids(MENU["models"])
    assert menu["default"] == MENU["default"]
    assert found["none"] == [None, None, None]


def test_the_voice_sent_is_the_agents_when_offered_and_not_the_servers_own(
    tmp_path: Path,
) -> None:
    assert MENU["default"]["voice"] == "orpheus"
    found = _probed(tmp_path, MENU)
    assert found["voices"] == ["orpheus-f", None, None, None]
