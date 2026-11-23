"""A tool's JSON schema made the parameters of a library `Tool` (D-142), through its public API
alone: a mock tool's schema (definition.py's `schema_of`) and, later, an MCP server's.

`parameters(schema)` is a pydantic model made at runtime: one field for each of the schema's
properties, `f0` to `fN`, each any JSON value (`JsonValue`) aliased to the property's own name,
so a name that is not a Python identifier (`user-id`) and one pydantic keeps for itself as a
field name (`_private`, `model_config`) pass as aliases; required as the schema says, the rest
left out when the model leaves them out; any other field refused. Its `model_json_schema` is the
schema given, so the model is shown exactly that (the library then strips titles and inlines the
`#/$defs/` and `#/definitions/` references, as for its own tools). Values are only checked to be
present: the tool's own code, or its server, checks their types and answers an error the model
reads. A wrong or missing argument is told to the model by its name, as for any tool.

The library's runner calls the tool's function with each field by its field name; `arguments`
gives them back under their own names, an optional one the model left out not given.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any, ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, create_model

__all__ = ["Bridged", "arguments", "parameters"]


class _Unsent:
    """The value of an optional argument the model left out."""

    def __repr__(self) -> str:
        return "UNSENT"


UNSENT: Final = _Unsent()


class Bridged(BaseModel):
    """The base of each bridged parameters model: the schema it was made from (`given`), and each
    field's property name (`names`)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    given: ClassVar[dict[str, Any]] = {}
    names: ClassVar[dict[str, str]] = {}

    @classmethod
    def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """The schema the model was made from, as it was given."""
        return copy.deepcopy(cls.given)


def parameters(schema: Mapping[str, Any]) -> type[Bridged]:
    """The parameters model of a tool whose arguments `schema` describes (the module's
    docstring): its `properties`, the names its `required` lists."""
    properties: Mapping[str, Any] = schema.get("properties") or {}
    required = set(schema.get("required") or ())
    fields: dict[str, Any] = {}
    names: dict[str, str] = {}
    for index, name in enumerate(properties):
        field = f"f{index}"
        names[field] = name
        default: Any = ... if name in required else UNSENT
        fields[field] = (JsonValue, Field(default=default, alias=name))
    model: type[Bridged] = create_model("Arguments", __base__=Bridged, **fields)
    model.given = copy.deepcopy(dict(schema))
    model.names = names
    return model


def arguments(model: type[Bridged], given: Mapping[str, Any]) -> dict[str, JsonValue]:
    """The arguments the runner gave a function of `model`'s fields (`given`, by field name),
    under their own names, an optional one the model left out not given."""
    return {
        model.names[field]: value
        for field, value in given.items()
        if field in model.names and value is not UNSENT
    }
