"""The file format's number of a definition (D-142), ported from the friend's repository
(`src/voice_agent/core/config.py`, its `CURRENT_VERSION`, `MIGRATIONS` and `_migrate`; their
`tests/core/test_config_version.py`): `FORMAT`, the number this Agent Lab writes, and
`UPGRADES`, the step that brings a definition of each older number to the next.

`upgraded` is the one path by which a definition comes in: a store read (never written back), a
save, the check, an import and a shipped example. It refuses, in our words (`FormatError`), a
definition that is not a JSON object, one with no `format`, one whose `format` is not a whole
number of 1 or more (a bool refused first, since JSON's `true` is Python's 1), and one newer than
this Agent Lab; it upgrades a copy, step by step, then parses it strictly. It parses through JSON
(`model_validate_json`), since strict validation of Python objects refuses a list where the model
holds a tuple, as a decoded file holds one. A field added later is optional with a default, so
`FORMAT` stays 1; a change that is not additive raises it and adds its step.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from typing import Any, Final, Literal

from agent_lab.definition import Definition

__all__ = ["FORMAT", "UPGRADES", "FormatError", "upgraded", "upgraded_text"]

FORMAT: Final = 1
# The step that upgrades a definition of the number it is keyed by to the next one.
UPGRADES: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}

# Why a definition was refused before it was parsed.
FormatFault = Literal["not_json", "not_object", "missing", "not_whole", "newer"]
_SAID: Final[dict[FormatFault, str]] = {
    "not_json": "Not JSON.",
    "not_object": "A definition is a JSON object.",
    "missing": 'It says no format: give "format": 1.',
    "not_whole": "The format is a whole number, 1 or more.",
    "newer": "Saved by a newer Agent Lab, whose format this one cannot read.",
}


class FormatError(Exception):
    """A definition refused before it was parsed: its `fault`, and our words for it (`message`),
    which never hold a value; `field` is the field it is at ("" for the whole definition)."""

    def __init__(self, fault: FormatFault) -> None:
        super().__init__(_SAID[fault])
        self.fault: FormatFault = fault
        self.message = _SAID[fault]
        self.field = "format" if fault in ("missing", "not_whole", "newer") else ""


def upgraded(raw: object) -> Definition:
    """`raw`, a decoded definition, upgraded to `FORMAT` and parsed (the module's docstring); a
    FormatError, or pydantic's ValidationError naming the fields at fault."""
    if not isinstance(raw, dict):
        raise FormatError("not_object")
    if "format" not in raw:
        raise FormatError("missing")
    number = raw["format"]
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise FormatError("not_whole")
    if number > FORMAT:
        raise FormatError("newer")
    data: dict[str, Any] = copy.deepcopy(raw)
    while number < FORMAT:
        data = UPGRADES[number](data)
        number += 1
        data["format"] = number
    return Definition.model_validate_json(json.dumps(data))


def upgraded_text(text: str | bytes) -> Definition:
    """A definition from its JSON `text` (a stored row, a file), as `upgraded` reads it; a
    FormatError for a text that is not JSON."""
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError):
        raise FormatError("not_json") from None
    return upgraded(raw)
