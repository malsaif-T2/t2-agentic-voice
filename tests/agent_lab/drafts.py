"""The drafts Agent Lab's tests check, save and build (plan 012's G13 to G15): a plain draft to
start from (`base`), the maximal Arabic agent, every limit at its most (`maximal_arabic`), the 40
seeded faults, each a draft broken in one field with the path its problem is at and a value no
message may hold (`FAULTS`), the 12 boundary-valid drafts (`BOUNDARY`) and the 10 seeded drafts
whose system prompt the preview must tell exactly (`TOLD`). Each draft is a decoded JSON object,
as a page posts it."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import dataclass
from importlib import resources
from typing import Any, Final

from agent_lab.definition import LIMITS, MockTool, characters_of
from agent_lab.examples import SLUGS
from pydantic import TypeAdapter

type Draft = dict[str, Any]

# A text of Arabic letters and spaces, cut to any length: marhaban bikum fi mukhtabar al-wukala.
ARABIC: Final = "مرحبا بكم في مختبر الوكلاء "
PLANTED: Final = "planted-value-from-a-test"
_TOOL: Final[TypeAdapter[MockTool]] = TypeAdapter(MockTool)


def example_draft(slug: str) -> Draft:
    """The shipped example of `slug`, decoded from its file as the page receives it."""
    folder = resources.files("agent_lab") / "examples"
    decoded: Draft = json.loads((folder / f"{slug}.json").read_text(encoding="utf-8"))
    return decoded


def arabic(length: int) -> str:
    """Arabic text of exactly `length` characters, ending in a letter."""
    text = (ARABIC * (length // len(ARABIC) + 2))[:length]
    return text[:-1] + "م" if text.endswith(" ") else text


def mock(name: str = "find_slots", **fields: Any) -> dict[str, Any]:
    """A mock tool's draft, one parameter, its fields as given."""
    tool: dict[str, Any] = {
        "kind": "mock",
        "name": name,
        "description": "Find the open times at the clinic on the day the caller names.",
        "parameters": [
            {"name": "day", "type": "string", "required": True, "description": "The day wanted."}
        ],
        "reply": '{"open_times": ["09:30", "11:00"]}',
        "delay_s": 1,
    }
    return tool | fields


def base(**fields: Any) -> Draft:
    """A plain draft in Saudi Arabic and English with one mock tool, its fields as given."""
    draft: Draft = {
        "format": 1,
        "title": "Clinic desk",
        "languages": ["ar-SA", "en"],
        "greetings": {"ar-SA": "هلا، معك العيادة.", "en": "Hello, this is the clinic."},
        "instructions": "Help callers find a time at the clinic.",
        "tools": [mock()],
    }
    return draft | fields


def characters(tools: list[dict[str, Any]]) -> int:
    """The characters `tools` add to each request, as the definition counts them."""
    return sum(characters_of(_TOOL.validate_json(json.dumps(each))) for each in tools)


def eight_tools(total: int | None = None) -> list[Any]:
    """8 mock tools of 8 parameters each, in Arabic, their descriptions of 400 characters, their
    replies of 2,000; with `total`, the last parameter's description padded so the tools'
    characters are exactly `total`."""
    tools = []
    for number in range(8):
        parameters = [
            {"name": f"p{each}", "type": "string", "required": True, "description": arabic(140)}
            for each in range(8)
        ]
        tools.append(
            mock(
                f"tool_{number}",
                description=arabic(LIMITS.tool_description_characters),
                parameters=parameters,
                reply=arabic(LIMITS.reply_characters),
                delay_s=LIMITS.delay_s,
            )
        )
    if total is not None:
        last = tools[-1]["parameters"][-1]
        last["description"] = arabic(140 + total - characters(tools))
        assert characters(tools) == total
    return tools


def maximal_arabic() -> Draft:
    """The maximal Arabic agent: every limit at its most, in Arabic."""
    return {
        "format": 1,
        "title": arabic(LIMITS.title_characters),
        "languages": ["ar-SA", "en"],
        "greetings": {
            "ar-SA": arabic(LIMITS.greeting_characters),
            "en": ("Hello there, " * 16)[:199] + ".",
        },
        "instructions": arabic(LIMITS.instructions_characters),
        "tools": eight_tools(LIMITS.tool_characters),
    }


@dataclass(frozen=True)
class Fault:
    """A draft broken in one field: its name, the draft, the path its problem is at, and a value
    sent that no message may hold."""

    name: str
    draft: Draft
    path: str
    planted: str = PLANTED


def _tool(**fields: Any) -> Draft:
    return base(tools=[mock(**fields)])


def _parameters(*parameters: dict[str, Any]) -> Draft:
    return _tool(parameters=list(parameters))


def _parameter(name: str = "day", kind: str = "string") -> dict[str, Any]:
    return {"name": name, "type": kind, "required": True, "description": "A value."}


def _greeting(text: str) -> Draft:
    return base(greetings={"ar-SA": "هلا", "en": text})


FAULTS: Final = (
    Fault("format missing", {k: v for k, v in base().items() if k != "format"}, "format"),
    Fault("format true", base(format=True), "format", "True"),
    Fault("format 0", base(format=0), "format"),
    Fault("format 2", base(format=2), "format"),
    Fault("an id posted", base(id=f"lab-{PLANTED}"), ""),
    Fault("a revision posted", base(revision=987654), "", "987654"),
    Fault("has_token posted", base(has_token=PLANTED), ""),
    Fault("a title empty", base(title=""), "title"),
    Fault("a title of 61 characters", base(title=PLANTED + "x" * (61 - len(PLANTED))), "title"),
    Fault("a title with a newline", base(title=f"{PLANTED}\nmore"), "title"),
    Fault("no language", base(languages=[]), "languages"),
    Fault("four languages", base(languages=["ar-SA", "ar", "en", "en"]), "languages"),
    Fault("a language fr", base(languages=["fr", "en"]), "languages[0]", "'fr'"),
    Fault("en twice", base(languages=["en", "en"], greetings={"en": "Hi"}), "languages"),
    Fault("a greeting missing", base(greetings={"ar-SA": "هلا"}), "greetings.en"),
    Fault(
        "a greeting for fr",
        base(greetings={"ar-SA": "هلا", "en": "Hi", "fr": PLANTED}),
        "greetings",
    ),
    Fault("a greeting of 201 characters", _greeting(PLANTED + "x" * 176), "greetings.en"),
    Fault("a greeting with a newline", _greeting(f"{PLANTED}\nmore"), "greetings.en"),
    Fault("a greeting with a zero-width space", _greeting(f"{PLANTED}​more"), "greetings.en"),
    Fault("a greeting empty", _greeting(""), "greetings.en"),
    Fault("instructions empty", base(instructions=""), "instructions"),
    Fault("instructions of 6,001", base(instructions=PLANTED + "x" * 5976), "instructions"),
    Fault("9 tools", base(tools=[mock(f"tool_{n}") for n in range(9)]), "tools"),
    Fault("two tools of one name", base(tools=[mock(), mock()]), "tools[1].name"),
    Fault(
        "schemas of 16,001",
        base(tools=eight_tools(LIMITS.tool_characters + 1)),
        "tools",
    ),
    Fault("a tool named with a space", _tool(name="find slots"), "tools[0].name", "find slots"),
    Fault("a tool named with a digit first", _tool(name="9lives"), "tools[0].name", "9lives"),
    Fault("a tool name of 65", _tool(name="t" * 65), "tools[0].name", "t" * 65),
    Fault("switch_language", _tool(name="switch_language"), "tools[0].name", "switch_language"),
    Fault("search_knowledge", _tool(name="search_knowledge"), "tools[0].name", "search_knowledge"),
    Fault("a description empty", _tool(description=""), "tools[0].description"),
    Fault(
        "a description of 401",
        _tool(description=PLANTED + "x" * (401 - len(PLANTED))),
        "tools[0].description",
    ),
    Fault(
        "9 parameters",
        _parameters(*(_parameter(f"p{n}") for n in range(9))),
        "tools[0].parameters",
    ),
    Fault(
        "two parameters of one name",
        _parameters(_parameter(), _parameter()),
        "tools[0].parameters[1].name",
    ),
    Fault(
        "a parameter of type date",
        _parameters(_parameter(kind="date")),
        "tools[0].parameters[0].type",
        "'date'",
    ),
    Fault("a reply of 2,001", _tool(reply=PLANTED + "x" * 1976), "tools[0].reply"),
    Fault("a delay of 10.1 s", _tool(delay_s=10.1), "tools[0].delay_s", "10.1"),
    Fault("a delay of -1 s", _tool(delay_s=-1), "tools[0].delay_s", "-1"),
    Fault("an extra key at the top", base(planted_extra_key=1), "", "planted_extra_key"),
    Fault("an extra key in a tool", _tool(planted_extra_key=1), "tools[0]", "planted_extra_key"),
)


def _escaped() -> Draft:
    """The maximal Arabic agent as a file escaped as \\uXXXX holds it, decoded."""
    decoded: Draft = json.loads(json.dumps(maximal_arabic(), ensure_ascii=True))
    return decoded


BOUNDARY: Final[tuple[tuple[str, Callable[[], Draft]], ...]] = (
    *((f"the example {slug}", lambda slug=slug: example_draft(slug)) for slug in SLUGS),
    ("the maximal Arabic agent", maximal_arabic),
    ("the maximal Arabic agent escaped", _escaped),
    ("one language", lambda: base(languages=["en"], greetings={"en": "Hi there."})),
    ("8 tools", lambda: base(tools=[mock(f"tool_{n}") for n in range(8)])),
    ("instructions of exactly 6,000", lambda: base(instructions="x" * 6000)),
    ("schemas of exactly 16,000", lambda: base(tools=eight_tools(LIMITS.tool_characters))),
    ("a greeting of 200", lambda: _greeting("y" * 200)),
    ("8 parameters", lambda: _parameters(*(_parameter(f"p{n}") for n in range(8)))),
    ("a 10 s delay", lambda: _tool(delay_s=10)),
)


def _held_msa() -> Draft:
    return base(
        title="Formal desk",
        languages=["ar", "en"],
        greetings={"ar": "مرحبًا، معك المكتب.", "en": "Hello, this is the desk."},
    )


TOLD: Final[tuple[tuple[str, Callable[[], Draft]], ...]] = (
    ("a mock tool", base),
    ("two tools", lambda: base(tools=[mock(), mock("check_order", reply="Order {day}.")])),
    ("no tool", lambda: base(tools=[])),
    ("English alone", lambda: base(languages=["en"], greetings={"en": "Hi."})),
    ("Saudi Arabic alone", lambda: base(languages=["ar-SA"], greetings={"ar-SA": "هلا."})),
    ("MSA alone", lambda: base(languages=["ar"], greetings={"ar": "مرحبًا."})),
    ("held to MSA, with English", _held_msa),
    ("English first", lambda: base(languages=["en", "ar-SA"])),
    ("a default voice", lambda: base(voice="telnyx-bayan-msa")),
    ("instructions with a phone number", lambda: base(instructions="Call us on 920012345.")),
)


def fresh(draft: Draft) -> Draft:
    """A copy of `draft` a test may change."""
    return copy.deepcopy(draft)
