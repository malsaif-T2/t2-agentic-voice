"""The built-in flight agent's talk page (D-146; apps/agent-lab/web/talk.js, cards.js), run in
the fake browser (tests/browser.py) on its markup with the library's client: `talk?agent=<his
id>` reads him, prepares him on the server's own voice and calls him with his id and his medium
offer; the card a call of his shows (a real one, his search on the recorded flights,
built_in_support.py's `jeddah_turn`, sent as the session sends it) stands under the call in its
segment, its rows' links to book opening a new tab with no opener and its marks in the page's
words, as text; a new call starts with none. And cards.js is the flight page's (TD-167's way),
the same but for its header and its https test written as a pattern."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from agent_lab.server import WEB
from t2_agentic_voice.voice.protocol import Ended, ShowCard, wire

from tests.agent_lab.built_in_support import SAAD, jeddah_turn, saad_answers
from tests.agent_lab.page_support import LOCATION, ROOT, answers, at, requests, whole
from tests.agent_lab.talk_support import CALL, CHOSEN, talk
from tests.browser import Shown, descendants, receive, text

AT_SAAD = f"{LOCATION}talk?agent={SAAD}"
FLIGHT_CARDS = ROOT / "apps" / "flight-voice-agent" / "web" / "cards.js"
MARKS = {"best": "Lowest fare", "chosen": "Your pick", "unavailable": "Not available"}


def _given() -> dict[str, Any]:
    summary, view = saad_answers()
    return answers() | {"GET agents": [200, {"agents": [summary]}], f"GET {SAAD}": [200, view]}


def _hidden(seen: Shown, name: str) -> bool:
    return "hidden" in at(seen, name)["attrs"]


def test_his_talk_page_prepares_him_and_calls_him_at_his_model(tmp_path: Path) -> None:
    shown = talk(tmp_path, [whole(), *CALL], _given(), AT_SAAD)
    (seen,) = shown["snapshots"]
    assert text(at(seen, "agent-title")) == "Saad, the flight assistant"
    assert not _hidden(seen, "languages")  # Saudi Arabic and English, a button each
    (asked,) = requests(shown, "POST", f"/api/agents/{SAAD}/prepare")
    assert asked["body"] == {"voice": None}
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": "gpt-oss-120b-medium"}


def test_a_card_of_his_call_shows_its_flights_and_their_links_then_a_new_call_clears_it(
    tmp_path: Path,
) -> None:
    (card,) = jeddah_turn(tmp_path / "call").cards
    shown_card = receive(wire(ShowCard.of(card)))
    ended = receive(wire(Ended(reason="hangup")))
    steps = [whole(), *CALL, shown_card, whole(), ended, *CALL, whole()]
    before, during, again = talk(tmp_path, steps, _given(), AT_SAAD)["snapshots"]
    assert _hidden(before, "cards-section")
    assert not _hidden(during, "cards-section") and _hidden(again, "cards-section")
    (segment,) = at(during, "cards")["children"]
    assert segment["attrs"]["data-slot"] == "outbound"
    assert text(segment["children"][0]) == card.title
    rows = [e for e in descendants(segment) if e["attrs"].get("class") == "row"]
    assert len(rows) == len(card.rows)
    links = [e for e in descendants(segment) if e["attrs"].get("class") == "row-link"]
    assert links and [link["attrs"]["href"] for link in links] == [
        row.link.url for row in card.rows if row.link
    ]
    for link in links:
        assert link["attrs"]["target"] == "_blank"
        assert link["attrs"]["rel"] == "noopener noreferrer"
    for row, shown in zip(card.rows, rows, strict=True):
        assert row.title in text(shown)
        if row.mark is not None:
            assert MARKS[row.mark] in text(shown)


def test_the_cards_are_the_flight_pages_copied() -> None:
    copied = (WEB / "cards.js").read_text(encoding="utf-8")
    flight = FLIGHT_CARDS.read_text(encoding="utf-8")
    header, body = re.split(r"(?m)^//\n", copied, maxsplit=1)
    assert "apps/flight-voice-agent/web/cards.js" in header and "TD-167" in header
    https = 'text(link.url).startsWith("https://")'
    assert flight.count(https) == 1
    assert body == flight.replace(https, r"/^https:\/\//.test(text(link.url))")
