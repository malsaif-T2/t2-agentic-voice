"""The call's menu as each page that calls a saved agent reads it (apps/agent-lab/web/choices.js'
`menuOf`, `voiceFor` and `modelFor`), run in the fake browser (tests/browser.py) on a probe module
that imports them: the server's menu read into its three lists, the voices among them whatever
selects a page shows; the voice a call sends, the agent's when offered and not the server's own,
else none, and the model a built-in agent's call sends the same way (D-146); and the page's
names of the offers (texts.js: each one's own, and the short one Options' summary gives), tied to
Agent Lab's offers by their ids (GP-20)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_lab.choices import CALL_OPTIONS
from agent_lab.server import WEB

from tests.agent_lab.page_support import LOCATION, MENU
from tests.browser import browse, text

# A module that shows what `menuOf` and `voiceFor` give, as JSON in one element's text.
PROBE = """import { menuOf, modelFor, voiceFor } from "./choices.js";

const menu = menuOf(%s);
const shown = document.createElement("p");
shown.id = "shown";
shown.textContent = JSON.stringify({
  menu,
  none: [menuOf(null), menuOf("a menu"), voiceFor(null, "orpheus-f")],
  voices: ["orpheus-f", "orpheus", "not-offered", null].map((voice) => voiceFor(menu, voice)),
  models: ["gpt-oss-120b-medium", "gpt-oss-120b", "nope", null].map((m) => modelFor(menu, m)),
  noModel: modelFor(null, "gpt-oss-120b-medium"),
});
document.documentElement.append(shown);
"""
# A module that shows the ids texts.js names, in full and short.
NAMES_PROBE = """import { WORDS } from "./texts.js";

const shown = document.createElement("p");
shown.id = "shown";
shown.textContent = JSON.stringify({ full: WORDS.choiceNames, short: WORDS.shortNames });
document.documentElement.append(shown);
"""


def _probed(folder: Path, body: dict[str, Any], probed: str = PROBE) -> dict[str, Any]:
    """What the probe (`probed`, its menu put in where it takes one) shows for the server's menu
    `body`."""
    probe = folder / "probe.js"
    probe.write_text(probed % json.dumps(body) if "%s" in probed else probed, encoding="utf-8")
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


def test_the_model_sent_is_the_built_in_agents_when_offered_and_not_the_servers_own(
    tmp_path: Path,
) -> None:
    assert MENU["default"]["model"] == "gpt-oss-120b"
    found = _probed(tmp_path, MENU)
    assert found["models"] == ["gpt-oss-120b-medium", None, None, None]
    assert found["noModel"] is None


def test_every_offer_has_its_name_and_a_short_one_and_no_other_id_has(tmp_path: Path) -> None:
    lists = (CALL_OPTIONS.stt, CALL_OPTIONS.models, CALL_OPTIONS.voices)
    offered = [offer.id for offers in lists for offer in offers]
    found = _probed(tmp_path, MENU, NAMES_PROBE)
    assert sorted(found["full"]) == sorted(offered) == sorted(found["short"])
    for offer, short in found["short"].items():
        assert 0 < len(short) <= min(len(found["full"][offer]), 24), offer
