"""The shipped examples (D-142), rebuilt from the friend's "new from an example": three
definitions as JSON in `examples/`, each speaking Saudi Arabic and English with short
instructions written for a voice alone, in the wordings the owner kept on 2026-11-23 ("Use the
drafts"):

- `helper`, a plain helper with no tools;
- `clinic`, a family clinic with the mock read `find_slots`, whose reply gives three open times
  after a second, and the mock write `book_slot`, which books the time the caller chose behind
  the write rail (writes.py), so the agent books through it rather than saying it did;
- `order-desk`, an order desk whose mock read `check_order` answers a text that fills
  `{order_id}` from its argument.

They are read once, with `importlib.resources`, through definition_format.py's `upgraded` like
any definition that comes in (`EXAMPLES`), and they are never saved, never registered, never
counted in `max_agents`, and nothing edits or deletes them: a pick fills an unsaved draft on the
page, so only a save makes an agent of one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Final

from agent_lab.definition import Definition, Tag
from agent_lab.definition_format import upgraded_text

__all__ = ["SLUG", "SLUGS", "Example", "Listed", "example", "examples", "listed"]

# An example's slug: its file's name, matched before any lookup.
SLUG: Final = re.compile(r"[a-z][a-z0-9-]{0,39}")
SLUGS: Final = ("helper", "clinic", "order-desk")


@dataclass(frozen=True)
class Example:
    """A shipped example: its `slug` and its definition."""

    slug: str
    definition: Definition


@dataclass(frozen=True)
class Listed:
    """An example as the list shows it: its slug, title, languages and tool count."""

    slug: str
    title: str
    languages: tuple[Tag, ...]
    tools: int


@cache
def examples() -> tuple[Example, ...]:
    """Every shipped example, in `SLUGS`' order, read once."""
    folder = resources.files("agent_lab") / "examples"
    return tuple(
        Example(slug=slug, definition=upgraded_text((folder / f"{slug}.json").read_bytes()))
        for slug in SLUGS
    )


def example(slug: str) -> Example | None:
    """The example of `slug`; None for a slug that names none, or is not one's form."""
    if not SLUG.fullmatch(slug):
        return None
    return next((each for each in examples() if each.slug == slug), None)


def listed() -> tuple[Listed, ...]:
    """The examples as the list shows them."""
    return tuple(
        Listed(
            slug=each.slug,
            title=each.definition.title,
            languages=each.definition.languages,
            tools=len(each.definition.tools),
        )
        for each in examples()
    )
