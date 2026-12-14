"""Connecting flights asked for on the real network (find_flights' `connecting`,
flight_voice/lean/find_legs.py): the pool keeps a connection beside a nonstop only when it is
much cheaper, so a caller asking for an indirect flight heard there was none (the owner's live
call of 2026-12-10, Riyadh to Dubai). Asked, a day lists its connecting flights alone, chosen by
their ids; a day with none says so and leaves the trip; the way out listed with connecting
keeps its ids when the way back is asked; connecting asked of the way back narrows the way back
alone; the recorded Riyadh to Dammam day lists the connections its pool dropped, from the same
answer; and the mock's search keeps its schema, as run F reads it."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Final

from flight_voice.flight_data.model import Layover, Offer
from flight_voice.lean.find_return import RETURN_ASKED
from flight_voice.lean.find_schema import REAL_ONLY

from tests.flight_voice.flight_data.fake import (
    FLYADEAL,
    JEDDAH,
    RIYADH,
    SAUDIA,
    FakeFlightData,
    answered,
    nonstop,
    offer,
    query,
    segment,
)
from tests.flight_voice.lean.lean_support import LeanCall
from tests.flight_voice.lean.real_support import real_call
from tests.flight_voice.lean.recorded_support import DAY_OUT, recorded_call
from tests.flight_voice.tools.tool_support import data

OUT: Final = date(2026, 12, 3)
BACK: Final = date(2026, 12, 7)


def _at(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour)


def _by_ula(day: date, route: tuple[str, str], price: int, number: str) -> Offer:
    """A Saudia connection through Al-Ula, its first leg by bus, dearer than the nonstop."""
    start, end = route
    first = segment(SAUDIA, number, (start, "ULH"), _at(day, 9), 60, bus=True)
    second = segment(SAUDIA, str(int(number) + 1), ("ULH", end), _at(day, 11), 60)
    return offer(first, second, price=price, layovers=(Layover(airport="ULH", minutes=60),))


def _source(*, back_connects: bool = True) -> FakeFlightData:
    """Riyadh to Jeddah on OUT, Jeddah to Riyadh on BACK: a flyadeal nonstop each way and a
    dearer Saudia connection by Al-Ula, which the pool drops (none back unless `back_connects`)."""
    source = FakeFlightData()
    out = (nonstop(FLYADEAL, "111", ("RUH", "JED"), _at(OUT, 8), 115, 899),)
    back = (nonstop(FLYADEAL, "112", ("JED", "RUH"), _at(BACK, 18), 115, 950),)
    source.set(
        answered(query(RIYADH, JEDDAH, OUT), (*out, _by_ula(OUT, ("RUH", "JED"), 1142, "3079")))
    )
    via = (_by_ula(BACK, ("JED", "RUH"), 1200, "3081"),) if back_connects else ()
    source.set(answered(query(JEDDAH, RIYADH, BACK), (*back, *via)))
    return source


def _options(answer: dict[str, Any], leg: str = "outbound") -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = answer[leg]["options"]
    return options


def test_connecting_flights_are_listed_when_asked_and_chosen_by_id() -> None:
    call = real_call(_source())
    plain = data(call.find(destination="Jeddah", depart=OUT.isoformat(), one_way=True))
    assert [o["stops"] for o in _options(plain)] == [0]  # the dearer connection dropped
    asked = data(
        call.find(destination="Jeddah", depart=OUT.isoformat(), one_way=True, connecting=True)
    )
    (option,) = _options(asked)
    assert option["stops"] == 1 and option["bus"] is True
    assert option["via"][0]["city"] == "Al-Ula" and asked["outbound"]["count"] == 1
    picked = data(call.choose(outbound_id=option["id"]))
    assert picked["missing"] == [] and picked["total"] == 1142


def test_a_day_with_no_connection_says_so_and_leaves_the_trip() -> None:
    call = real_call(_source(back_connects=False))
    listed = data(call.find(destination="Jeddah", depart=OUT.isoformat(), one_way=True))
    before = call.draft
    answer = data(
        call.find(origin="Jeddah", destination="Riyadh", depart=BACK.isoformat(), connecting=True)
    )
    assert answer == {"status": "no_connecting_flights", "day": BACK.isoformat()}
    assert call.draft == before and _options(listed)


def test_connecting_asked_for_the_way_out_keeps_its_ids_when_the_way_back_is_asked() -> None:
    call = real_call(_source())
    found = data(call.find(destination="Jeddah", depart=OUT.isoformat(), connecting=True))
    connecting = [o["id"] for o in _options(found)]
    answer = data(call.find(origin="Jeddah", destination="Riyadh", depart=BACK.isoformat()))
    assert RETURN_ASKED.format(day=BACK.isoformat()) in answer["note"]
    assert [o["id"] for o in _options(answer)] == connecting  # their ids as before
    assert [o["stops"] for o in _options(answer, "return")] == [0]  # the way back unnarrowed


def test_connecting_asked_for_the_way_back_narrows_the_way_back_alone() -> None:
    call = real_call(_source())
    found = data(call.find(destination="Jeddah", depart=OUT.isoformat()))
    (out_id,) = [o["id"] for o in _options(found)]
    call.choose(outbound_id=out_id)
    answer = data(
        call.find(origin="Jeddah", destination="Riyadh", depart=BACK.isoformat(), connecting=True)
    )
    assert answer["chosen"] == {"outbound": out_id}
    assert [o["stops"] for o in _options(answer, "return")] == [1]
    assert out_id in {o["id"] for o in _options(answer)}  # the outbound left whole


def test_the_recorded_dammam_day_lists_the_connections_its_pool_dropped() -> None:
    call = recorded_call()
    plain = data(call.find(destination="Dammam", depart=DAY_OUT, one_way=True))
    assert [o["stops"] for o in _options(plain)] == [0] and plain["outbound"]["count"] == 1
    asked = data(call.find(destination="Dammam", depart=DAY_OUT, one_way=True, connecting=True))
    day = asked["outbound"]
    assert len(day["options"]) == 6 and day["count"] == 7 and day["more"] == 1
    assert all(o["stops"] >= 1 for o in day["options"])


def test_the_mocks_search_refuses_connecting_as_run_f_reads_it() -> None:
    assert "connecting" in REAL_ONLY
    refused = LeanCall().find(destination="Jeddah", depart="2026-11-19", connecting=True)
    assert not refused.ok
