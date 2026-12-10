"""The test console's choice of a call's noise switches (plan 017; core/settings/noise.py): one
route after the router's prefix, mounted with the console alone and admitted as its others are
(`env` dev, a loopback client, a loopback `Host`), and the store voice takes each call's choice
from.

- `POST /dev/noise`: one joined call's switches, before its offer: the call's ID and offer secret
  (in the body, never a URL, as `/offer` takes it) and the `noise` group's fields, at most
  `MAX_NOISE_BYTES`. A secret that is missing, wrong or not the call's is 403 `forbidden`; a call
  whose offer was taken is 409 `already_offered`; a body that is not the group's fields is 400
  `invalid_request`. Answered 204; logged as `noise_chosen` with the call's ID and the switches,
  never the secret.
- **The store** (`CallNoises`) keeps a choice for a joined call until its offer takes it
  (`take`, once), all switches off included, so the console can turn off what the server's own
  settings turned on; at most `MOST_PENDING` wait, the oldest going first past it. The call then
  runs on the runtime's settings (or its other choice's) with this `noise` group in place
  (api/choice_parts.py's `chosen_calls`).

`t2v/1` carries no choice: its bodies refuse any field they do not name, so a production join
token or an app's own page cannot choose one.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from typing import Final

from fastapi import APIRouter, Request, Response
from pydantic import SecretStr, ValidationError

from t2_agentic_voice.api.http_errors import Refusal, add_routes, read_body
from t2_agentic_voice.api.offers import CallRecords
from t2_agentic_voice.core.ids import CallId
from t2_agentic_voice.core.logging import get_logger
from t2_agentic_voice.core.settings.noise import NoiseSettings

# The most bytes `POST /dev/noise` reads: a call's ID and offer secret, and a few switches.
MAX_NOISE_BYTES: Final = 1024
# The most choices kept for calls not yet offered.
MOST_PENDING: Final = 100

_log = get_logger(__name__)


class NoiseAsk(NoiseSettings):
    """`POST /dev/noise`'s body: the joined call and its offer secret, and its switches."""

    call_id: CallId
    offer_secret: SecretStr

    def choice(self) -> NoiseSettings:
        """The switches alone."""
        return NoiseSettings.model_validate(self.model_dump(exclude={"call_id", "offer_secret"}))


class CallNoises:
    """The dev console's noise switches, call by call (the module's docstring)."""

    def __init__(self) -> None:
        self._pending: OrderedDict[CallId, NoiseSettings] = OrderedDict()

    def choose(self, call_id: CallId, noise: NoiseSettings) -> None:
        """Keep `noise` for the joined call `call_id`, in place of any it had."""
        self._pending.pop(call_id, None)
        self._pending[call_id] = noise
        while len(self._pending) > MOST_PENDING:
            self._pending.popitem(last=False)

    def take(self, call_id: CallId) -> NoiseSettings | None:
        """The call's switches, once, as voice answers its offer; None for a call with none."""
        return self._pending.pop(call_id, None)


def mount_noise(
    router: APIRouter,
    *,
    noises: CallNoises,
    records: CallRecords,
    admitted: Callable[[Request], None],
) -> None:
    """Add the route to `router` (the module's docstring), first `admitted`."""

    async def choose_route(request: Request, reference: str) -> Response:
        admitted(request)
        body = await read_body(request, MAX_NOISE_BYTES)
        try:
            ask = NoiseAsk.model_validate_json(body)
        except ValidationError:
            raise Refusal(400, "invalid_request") from None
        record = records.find(ask.call_id, ask.offer_secret.get_secret_value())
        if record is None:
            raise Refusal(403, "forbidden")
        if record.offer != "none":
            raise Refusal(409, "already_offered")
        noise = ask.choice()
        noises.choose(record.call_id, noise)
        _log.info("noise_chosen", call_id=record.call_id, **noise.model_dump())
        return Response(status_code=204)

    add_routes(router, ("POST", "/dev/noise", choose_route))
