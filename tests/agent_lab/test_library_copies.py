"""Each value Agent Lab restates from the library, which no facade exports, tied here to the
library's own, so a change on one side fails until the other follows (GP-20), as Ole5's are in
tests/ole5_voice/evals/test_library_copies.py. A test may read the library's internals; the
app's code may not (ARCH-PUBLIC)."""

from __future__ import annotations

import re
import secrets
import string
from typing import get_args

from agent_lab import compose, definition, store
from agent_lab.check import DRAFT_ID
from agent_lab.starter import STARTER_NAME
from t2_agentic_voice.actions import knowledge, language_tool
from t2_agentic_voice.api import call_agents
from t2_agentic_voice.api.call_options import OfferId
from t2_agentic_voice.core.settings.tts import LanguageTag
from t2_agentic_voice.domain.declaration import AGENT_NAME
from t2_agentic_voice.domain.declared_phrases import MAX_WORDINGS
from t2_agentic_voice.domain.ports.chat_model import TOOL_NAME
from t2_agentic_voice.domain.text.arabic_numbers import Register

from tests.agent_lab import fakes


def _offer_id() -> str:
    (constraints,) = get_args(OfferId)[1:]
    pattern: str = constraints.pattern
    return pattern


def test_the_tool_name_rule_and_the_librarys_own_tools() -> None:
    assert definition.TOOL_NAME == TOOL_NAME
    assert {knowledge.NAME, language_tool.NAME} == definition.OWN_TOOLS


def test_the_offer_id_rule() -> None:
    assert _offer_id() == definition.OFFER_ID


def test_every_id_is_an_agent_name_and_an_offer_id_at_once() -> None:
    """A saved agent's id (`lab-` and 8 lowercase letters and digits) names its agent and is the
    choice's `agent` id, so it fits both of the library's rules, and the fake's rule within them
    (D-141: the agent name rule within an offer id)."""
    assert store.ID.pattern == "lab-[a-z0-9]{8}"
    alphabet = string.ascii_lowercase + string.digits
    made = [
        DRAFT_ID,
        *("lab-" + "".join(secrets.choice(alphabet) for _ in range(8)) for _ in range(200)),
    ]
    for agent_id in made:
        assert store.ID.fullmatch(agent_id)
        assert AGENT_NAME.fullmatch(agent_id) and re.fullmatch(_offer_id(), agent_id)
        assert fakes.NAME.fullmatch(agent_id)
    assert AGENT_NAME.fullmatch(STARTER_NAME) and not store.ID.fullmatch(STARTER_NAME)


def test_the_fakes_name_rule_is_the_agent_name_rule_within_an_offer_id() -> None:
    assert AGENT_NAME.pattern == "[a-z][a-z0-9-]{0,63}"
    assert _offer_id() == r"^[a-z0-9][a-z0-9._-]{0,39}$"
    assert fakes.NAME.pattern == "[a-z][a-z0-9-]{0,39}"
    assert fakes.MOST_AGENTS == call_agents.MOST_AGENTS


def test_the_language_tags_and_the_registers() -> None:
    assert get_args(definition.Tag) == get_args(LanguageTag) == definition.TAGS
    assert set(get_args(compose.Register)) == set(get_args(Register))
    assert set(get_args(fakes.Register)) == set(get_args(Register))


def test_the_working_line_fits_the_librarys_wordings() -> None:
    assert all(len(each) <= MAX_WORDINGS for each in compose.WORKING_WORDINGS.values())
