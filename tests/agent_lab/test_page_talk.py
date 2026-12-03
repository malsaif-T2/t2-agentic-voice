"""A saved agent's talk page (apps/agent-lab/web/talk.html, talk.js, orb.js), run in the fake
browser (tests/browser.py) on its markup with the library's client: the agent's title as text,
made ready on its saved voice, Call off with its words until it is, and on again after a
refusal, its press asking again before it calls; the join, the choice (the
agent, and its voice unless it is the server's own or not offered) and the offer, in that order;
the built-in agent's talk page on the voice kept for him and his model; a button for each
language of a two-language agent, the one picked the join's; the orb following
the call's state; the captions in the folded conversation; Mute, then End, and the end said; an
MCP server not connected told in one line naming none, with Call on; an address with no agent,
an unknown agent and one that cannot be called each one sentence and the link back, with no token
asked; and nothing of the builder on the page, no markup written."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from t2_agentic_voice.voice.protocol import Caption, Ended, State, wire

from tests.agent_lab.built_in_support import SAAD, saad_answers
from tests.agent_lab.drafts import Draft
from tests.agent_lab.mcp_drafts import DEMO, with_mcp
from tests.agent_lab.page_support import (
    FIRST,
    LOCATION,
    MARKUP,
    MENU,
    answers,
    at,
    copied,
    detail_of,
    press,
    refused,
    requests,
    stored,
    whole,
)
from tests.agent_lab.talk_support import CALL, CHOSEN, posted, saved, talk
from tests.browser import Shown, receive, text

PREPARE = f"/api/agents/{FIRST}/prepare"
READY = "Ready: press Call to talk."
PREPARING = "Getting {title} ready: the first time can take up to about a minute."
SERVERS_DOWN = (
    "Some of this agent's tools cannot be reached just now: the call still starts, and the agent "
    "says so if it needs them."
)
END = receive(wire(Ended(reason="hangup")))


def _clinic(**fields: Any) -> Draft:
    """The clinic's copy, in Saudi Arabic and English, on Orpheus's second voice."""
    return copied("clinic") | {"voice": "orpheus-f"} | fields


def _button(seen: Shown) -> tuple[str, bool]:
    button = at(seen, "call-button")
    return text(button), "disabled" not in button["attrs"]


def _shown(seen: Shown, name: str) -> bool:
    return "hidden" not in at(seen, name)["attrs"]


def test_the_title_is_text_and_the_agent_is_made_ready_on_its_saved_voice(
    tmp_path: Path,
) -> None:
    shown = talk(tmp_path, [whole()], saved(_clinic(title=MARKUP)))
    (seen,) = shown["snapshots"]
    assert text(at(seen, "agent-title")) == MARKUP
    assert [r["body"] for r in requests(shown, "POST", PREPARE)] == [{"voice": "orpheus-f"}]
    assert _button(seen) == ("Call", True)
    assert text(at(seen, "state")) == READY


def test_call_is_off_with_its_words_until_the_agent_is_ready(tmp_path: Path) -> None:
    title = copied("clinic")["title"]
    held = [202, {"state": "preparing"}]
    for name, answer, asked, on, said in (
        ("held", held, 6, False, PREPARING.format(title=title)),
        ("then ready", {"sequence": [held, [200, {"state": "ready"}]]}, 2, True, READY),
    ):
        (tmp_path / name).mkdir()
        shown = talk(tmp_path / name, [whole()], saved(_clinic(), **{"POST prepare": answer}))
        (seen,) = shown["snapshots"]
        assert _button(seen) == ("Call", on), name
        assert text(at(seen, "state")) == said, name
        assert len(requests(shown, "POST", PREPARE)) == asked, name  # a 202 asked again at once


def test_a_refused_prepare_leaves_call_on_and_its_press_tries_again(tmp_path: Path) -> None:
    sequence = [refused("voice_unavailable"), [200, {"state": "ready"}]]
    shown = talk(
        tmp_path, [whole(), *CALL], saved(_clinic(), **{"POST prepare": {"sequence": sequence}})
    )
    (seen,) = shown["snapshots"]
    assert _button(seen) == ("Call", True)
    said = "Family clinic (copy) could not be made ready just now: press Call to try again."
    assert text(at(seen, "state")) == said
    assert posted(shown) == [
        PREPARE,
        PREPARE,
        "/token",
        "/voice/join",
        "/voice/choices",
        "/voice/offer",
    ]


def test_the_join_the_choice_and_the_offer_go_in_that_order(tmp_path: Path) -> None:
    shown = talk(tmp_path, CALL, saved(_clinic()))
    assert posted(shown) == [PREPARE, "/token", "/voice/join", "/voice/choices", "/voice/offer"]
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": FIRST, "voice": "orpheus-f"}
    (joined,) = requests(shown, "POST", "/voice/join")
    assert joined["body"]["language"] == "ar-SA"


def test_two_languages_give_a_button_each_and_the_one_picked_is_the_joins(
    tmp_path: Path,
) -> None:
    for name in ("two", "one"):
        (tmp_path / name).mkdir()
    steps = [whole(), press("button.language", 1), whole(), *CALL]
    shown = talk(tmp_path / "two", steps, saved(_clinic()))
    first, picked = shown["snapshots"]
    buttons = at(first, "languages")["children"]
    assert [text(b) for b in buttons] == ["Saudi Arabic", "English"]
    assert [b["attrs"]["aria-pressed"] for b in buttons] == ["true", "false"]
    pressed = [b["attrs"]["aria-pressed"] for b in at(picked, "languages")["children"]]
    assert pressed == ["false", "true"]
    assert requests(shown, "POST", "/voice/join")[0]["body"]["language"] == "en"
    english = _clinic(languages=["en"], greetings={"en": "Hello, you've reached the clinic."})
    one = talk(tmp_path / "one", [whole(), *CALL], saved(english))
    (seen,) = one["snapshots"]
    assert not _shown(seen, "languages") and at(seen, "languages")["children"] == []
    assert requests(one, "POST", "/voice/join")[0]["body"]["language"] == "en"


def test_the_orb_follows_the_calls_state(tmp_path: Path) -> None:
    states = [receive(wire(State(state=s))) for s in ("listening", "speaking")]
    steps = [whole(), *CALL, whole(), states[0], whole(), states[1], whole(), END, whole()]
    shown = talk(tmp_path, steps, saved(_clinic()))
    seen = [(at(s, "orb")["attrs"], text(at(s, "state"))) for s in shown["snapshots"]]
    assert [(orb["data-state"], said) for orb, said in seen] == [
        ("", READY),
        ("connecting", "Connecting…"),
        ("listening", "Listening"),
        ("speaking", "Speaking"),
        ("", "The call has ended."),
    ]
    assert seen[-1][0]["data-level"] == "0"


def test_the_captions_fill_the_folded_conversation(tmp_path: Path) -> None:
    heard = Caption(speaker="caller", text="Is Sunday open?", final=True, turn_id=1)
    said = Caption(speaker="agent", text="Let me check.", final=True, reply_id=1, clause=0)
    steps = [*CALL, receive(wire(heard)), receive(wire(said)), whole()]
    (seen,) = talk(tmp_path, steps, saved(_clinic()))["snapshots"]
    fold = at(seen, "fold")
    assert fold["tag"] == "details" and "open" not in fold["attrs"]
    caller, agent = at(seen, "captions")["children"]
    assert [text(part) for part in caller["children"][:2]] == ["You", "Is Sunday open?"]
    said_by = [text(part) for part in agent["children"][:2]]
    assert said_by == ["Family clinic (copy)", "Let me check."]


def test_mute_then_end_and_the_end_is_said(tmp_path: Path) -> None:
    listening = receive(wire(State(state="listening")))
    steps = [*CALL, listening, {"do": "click", "id": "mute"}, {"do": "microphone"}, whole()]
    steps += [{"do": "click", "id": "call-button"}, END, whole()]
    shown = talk(tmp_path, steps, saved(_clinic()))
    muted, ended = shown["snapshots"]
    assert shown["microphone"] == [[False]]
    mute = at(muted, "mute")
    assert (mute["attrs"]["aria-pressed"], mute["attrs"]["aria-label"]) == ("true", "Unmute")
    assert text(at(muted, "state")) == "Listening · Muted"
    assert _button(muted) == ("End", True) and "end" in at(muted, "call-button")["attrs"]["class"]
    assert [m["type"] for m in shown["sent"] if m["type"] == "hangup"] == ["hangup"]
    assert text(at(ended, "state")) == "The call has ended."
    assert not _shown(ended, "mute") and at(ended, "mute")["attrs"]["aria-pressed"] == "false"
    assert _button(ended) == ("Call", True)


@pytest.mark.parametrize("state", ["needs_token", "not_reachable", "connected"])
def test_a_server_not_connected_is_one_line_naming_none_and_call_stays_on(
    tmp_path: Path, state: str
) -> None:
    ready = [200, {"state": "ready", "servers": {"notes": state}}]
    (seen,) = talk(tmp_path, [whole()], saved(with_mcp(), **{"POST prepare": ready}))["snapshots"]
    line = at(seen, "servers")
    assert (_shown(seen, "servers"), text(line)) == (
        (False, "") if state == "connected" else (True, SERVERS_DOWN)
    )
    assert _button(seen) == ("Call", True)


@pytest.mark.parametrize("voice", ["orpheus-f", "orpheus"])
def test_a_voice_not_offered_or_the_servers_own_is_not_sent(tmp_path: Path, voice: str) -> None:
    """orpheus-f taken off the menu; orpheus, the menu's default voice."""
    menu = MENU | {"voices": [v for v in MENU["voices"] if v["id"] != "orpheus-f"]}
    given = saved(_clinic(voice=voice), **{"GET choices": [200, menu]})
    shown = talk(tmp_path, CALL, given)
    assert [r["body"] for r in requests(shown, "POST", PREPARE)] == [{"voice": None}]
    assert requests(shown, "POST", "/voice/choices")[0]["body"] == CHOSEN | {"agent": FIRST}


def test_the_built_in_agents_page_calls_him_on_the_voice_kept_for_him(tmp_path: Path) -> None:
    _, view = saad_answers()
    given = answers() | {f"GET {SAAD}": [200, view | {"voice": "orpheus-f"}]}
    shown = talk(tmp_path, CALL, given, location=f"{LOCATION}talk?agent={SAAD}")
    prepared = [r["body"] for r in requests(shown, "POST", f"/api/agents/{SAAD}/prepare")]
    assert prepared == [{"voice": "orpheus-f"}]
    (chosen,) = requests(shown, "POST", "/voice/choices")
    assert chosen["body"] == CHOSEN | {"agent": SAAD, "model": view["model"], "voice": "orpheus-f"}


NO_ID = "This address names no agent: open one from Agent Lab's list."
# Each address with no agent to call: the page's address (None: FIRST's), the routes' answers,
# and the sentence said.
NO_AGENT = {
    "no id": (f"{LOCATION}talk", answers(), NO_ID),
    "not an id": (f"{LOCATION}talk?agent=../api", answers(), NO_ID),
    "unknown": (None, answers(), "There is no such agent: someone may have deleted it."),
    "needs a fix": (
        None,
        answers(stored(FIRST, None, state="needs_fix")),
        "This agent needs a fix in Agent Lab before it can be called.",
    ),
    "newer": (
        None,
        answers(stored(FIRST, None, state="newer")),
        "A newer Agent Lab saved this agent: call it there.",
    ),
}


@pytest.mark.parametrize("case", list(NO_AGENT))
def test_no_agent_to_call_is_one_sentence_and_the_link_back(tmp_path: Path, case: str) -> None:
    location, given, sentence = NO_AGENT[case]
    shown = talk(tmp_path, [whole()], given, *([] if location is None else [location]))
    (seen,) = shown["snapshots"]
    assert _shown(seen, "gone") and text(at(seen, "gone-why")) == sentence
    link = at(seen, "gone")["children"][-1]
    assert (link["tag"], link["attrs"]["href"]) == ("a", "./")
    assert not _shown(seen, "callable") and not _shown(seen, "fold")
    assert posted(shown) == []  # no token asked, nothing prepared
    asked = [r["path"] for r in shown["requests"]]
    assert asked == ([] if location else [f"/api/agents/{FIRST}", "/voice/choices"])


def test_nothing_of_the_builder_is_on_the_page_and_no_markup_written(tmp_path: Path) -> None:
    draft = with_mcp(title=MARKUP)
    row = stored(FIRST, draft)
    given = answers(row) | {
        f"GET {FIRST}": [200, detail_of(row, {"notes": DEMO})],
        "POST prepare": [200, {"state": "ready", "servers": {"notes": "not_reachable"}}],
    }
    said = Caption(speaker="agent", text=MARKUP, final=True, reply_id=1, clause=0)
    shown = talk(tmp_path, [whole(), *CALL, receive(wire(said)), whole()], given)
    page = json.dumps(shown["snapshots"], ensure_ascii=False)
    tools = [tool["name"] for tool in draft["tools"]]
    builder = [draft["instructions"], DEMO, "Demo notes", "has_token", "notes", *tools]
    builder += [tool["reply"] for tool in draft["tools"] if "reply" in tool]
    assert [found for found in builder if found in page] == []
    assert text(at(shown["snapshots"][-1], "agent-title")) == MARKUP  # as text, never markup
    assert {(r["method"], r["path"].split("/")[1]) for r in shown["requests"]} <= {
        ("GET", "api"),
        ("GET", "voice"),
        ("POST", "api"),
        ("POST", "token"),
        ("POST", "voice"),
    }
    assert requests(shown, "POST", PREPARE) != []
