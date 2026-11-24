"""The shipped examples (agent_lab/examples.py and agent_lab/examples/): three, in the wordings
the owner kept on 2026-11-23 ("Use the drafts") word for word, each speaking Saudi Arabic and
English, each within every limit and built with no IO; looked up by slug, a slug not of its form
naming none; never saved or registered, so picks with no save leave no agent stored; and none
holds a token or a server's field."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from agent_lab.check import check
from agent_lab.compose import compose, register_of
from agent_lab.definition import MockTool
from agent_lab.examples import SLUGS, example, examples, listed
from agent_lab.mock_tools import mock_tool
from agent_lab.starter import STARTER
from agent_lab.store import AgentStore

from tests.agent_lab.drafts import example_draft
from tests.agent_lab.fakes import FakeCallAgents

GREETINGS = {
    "helper": (
        "هلا، أنا هنا عشان أساعدك. وش تبي تعرف؟",
        "Hi, I'm here to help. What would you like to know?",
    ),
    "clinic": (
        "هلا، معك العيادة. كيف أقدر أخدمك؟",
        "Hello, you've reached the clinic. How can I help?",
    ),
    "order-desk": (
        "هلا، معك خدمة الطلبات. عندك رقم الطلب؟",
        "Hi, this is the order desk. Do you have your order number?",
    ),
}
INSTRUCTIONS = {
    "helper": (
        "You are a friendly helper on a phone call. Answer in one or two short sentences. If you "
        "are not sure, say so."
    ),
    "clinic": (
        "You help callers find an appointment at a family clinic. Ask which day suits them, look "
        "up open times with find_slots, and offer at most two."
    ),
    "order-desk": (
        "You help callers check on an order. Ask for the order number, then use check_order and "
        "tell them the status in one sentence."
    ),
}


def test_the_three_examples_in_the_kept_wordings() -> None:
    assert [each.slug for each in examples()] == list(SLUGS) == ["helper", "clinic", "order-desk"]
    for each in examples():
        definition = each.definition
        assert definition.languages == ("ar-SA", "en")
        assert (definition.greetings["ar-SA"], definition.greetings["en"]) == GREETINGS[each.slug]
        assert definition.instructions == INSTRUCTIONS[each.slug]
        assert definition.voice is None
    assert [(e.slug, e.title, e.tools) for e in listed()] == [
        ("helper", "Helper", 0),
        ("clinic", "Family clinic", 2),
        ("order-desk", "Order desk", 1),
    ]


def test_the_clinics_and_the_order_desks_mock_reads() -> None:
    slots, booking = examples()[1].definition.tools
    assert isinstance(slots, MockTool) and (slots.name, slots.delay_s) == ("find_slots", 1.0)
    assert json.loads(slots.reply) == {"open_times": ["09:30", "11:00", "16:15"]}
    assert not slots.changes_things
    assert isinstance(booking, MockTool) and booking.changes_things
    assert booking.name == "book_slot" and booking.delay_s == 1
    assert [each.name for each in booking.parameters] == ["day", "time"]
    assert booking.reply == "Booked at {time} on {day}."
    (order,) = examples()[2].definition.tools
    assert isinstance(order, MockTool) and order.name == "check_order" and order.delay_s == 0
    assert order.reply == (
        "Order {order_id} left our warehouse yesterday and arrives tomorrow before 6 pm."
    )
    assert [each.name for each in order.parameters] == ["order_id"]

    async def answered() -> object:
        return await mock_tool(order).function(f0="A-1234")

    assert asyncio.run(answered()) == {
        "text": "Order A-1234 left our warehouse yesterday and arrives tomorrow before 6 pm."
    }


@pytest.mark.parametrize("slug", SLUGS)
def test_each_is_within_every_limit_and_built_with_no_io(slug: str) -> None:
    checked = check(example_draft(slug))
    assert checked.ok and checked.hints == ()
    found = example(slug)
    assert found is not None
    agent = compose(found.definition, agent_id="lab-example0", revision=1)
    assert FakeCallAgents(STARTER).put(agent, register=register_of(found.definition)) == 1
    assert register_of(found.definition) == "saudi"


@pytest.mark.parametrize("slug", ["", "Helper", "../helper", "helper.json", "x" * 41, "nothing"])
def test_a_slug_that_names_none(slug: str) -> None:
    assert example(slug) is None


def test_picks_with_no_save_store_no_agent(tmp_path: Path) -> None:
    async def picked() -> int:
        store = await AgentStore.open(tmp_path, most=100)
        for _ in range(10):
            assert example("clinic") is not None
        stored = len(await store.agents())
        await store.close()
        return stored

    assert asyncio.run(picked()) == 0


@pytest.mark.parametrize("slug", SLUGS)
def test_no_example_holds_a_token_or_a_servers_field(slug: str) -> None:
    held = json.dumps(example_draft(slug))
    for field in ("token", "has_token", '"id"', "revision", "saved_at"):
        assert field not in held
