"""A day searched alone that SerpApi's quick search finds empty, searched once more deep
(flight_data/port.py's `trip_days` with `deeper`, `OfferQuery.deep`): on 2026-12-10 the quick
search found no economy flight Riyadh to Dubai on 15 December, the deep one 8. The deep answer
stands, empty or not; a deep search that fails leaves the quick answer; a day with flights, a
search not asked `deeper`, or an adapter that already searched deep searches once; the cache
holds the quick and the deep answers apart, never a failure; a span keeps one quick search a
day, under its deadline (the review's probe: a deep search there turned an empty day unknown);
SerpApi's no-results error is no flights, never a failure; a deep search's recording is a file
of its own; and find_flights asks it on the real network alone."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import httpx
from flight_voice.flight_data.cache import CachedFlightData
from flight_voice.flight_data.port import FlightData, FlightDataUnavailableError, trip_days
from flight_voice.flight_data.queries import DayFares, DayOffers, SpanQuery
from flight_voice.flight_data.recorded import fixture_name
from flight_voice.flight_data.serpapi_params import search_params

from tests.flight_voice.flight_data.fake import (
    FLYADEAL,
    JEDDAH,
    RIYADH,
    FakeFlightData,
    answered,
    nonstop,
)
from tests.flight_voice.flight_data.fake import query as fake_query
from tests.flight_voice.flight_data.serpapi_support import (
    DAY,
    Handler,
    adapter,
    answering,
    body,
    query,
)
from tests.flight_voice.flight_data.test_serpapi import Wire
from tests.flight_voice.lean.lean_support import LeanCall, lean_deps
from tests.flight_voice.lean.real_support import OUT, real_call
from tests.flight_voice.tools.tool_support import data

EMPTY: dict[str, Any] = body() | {"best_flights": [], "other_flights": []}
# SerpApi's answer when Google Flights found nothing: status Error, the reason in `error`.
NO_RESULTS: dict[str, Any] = EMPTY | {
    "search_metadata": body()["search_metadata"] | {"status": "Error"},
    "error": "Google Flights hasn't returned any results for this query.",
}


def _searched(source: FlightData, times: int = 1, *, deeper: bool = True) -> DayOffers:
    """The answer to the day `query()` searched alone `times` times, then the source closed."""

    async def run() -> DayOffers:
        try:
            for _ in range(times):
                answer, _back = await trip_days(source, query(), None, deeper=deeper)
        finally:
            await source.aclose()
        return answer

    return asyncio.run(run())


def _deep(wire: Wire) -> list[bool]:
    return [r.url.params.get("deep_search") == "true" for r in wire.requests]


def _raising(error: type[httpx.RequestError]) -> Handler:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise error("made up", request=request)

    return handler


def test_an_empty_day_is_searched_again_deep_and_its_flights_stand() -> None:
    wire = Wire(answering(value=EMPTY), answering())
    answer = _searched(adapter(wire))
    assert answer.status == "ok" and len(answer.offers) == 11 and answer.query.deep
    assert _deep(wire) == [False, True]
    quick, deep = (dict(r.url.params) for r in wire.requests)
    assert deep == quick | {"deep_search": "true"}  # the same search, deep


def test_a_day_empty_both_ways_is_no_flights() -> None:
    wire = Wire(answering(value=EMPTY), answering(value=NO_RESULTS))
    assert _searched(adapter(wire)).status == "no_flights" and _deep(wire) == [False, True]


def test_a_deep_search_that_fails_leaves_the_quick_answer() -> None:
    for failed in (answering(429), _raising(httpx.ReadTimeout)):
        wire = Wire(answering(value=EMPTY), failed)
        answer = _searched(adapter(wire))
        assert answer.status == "no_flights" and not answer.query.deep
        assert _deep(wire) == [False, True]


def test_a_day_with_flights_a_search_not_asked_deeper_or_a_deep_adapter_searches_once() -> None:
    full = Wire(answering())
    assert _searched(adapter(full)).status == "ok" and _deep(full) == [False]
    plain = Wire(answering(value=EMPTY))
    assert _searched(adapter(plain), deeper=False).status == "no_flights"
    assert _deep(plain) == [False]
    deep = Wire(answering(value=EMPTY))
    answer = _searched(adapter(deep, deep_search=True))
    assert answer.status == "no_flights" and answer.query.deep and _deep(deep) == [True]


def test_the_cache_holds_the_quick_and_the_deep_answers_apart_never_a_failure() -> None:
    both = Wire(answering(value=EMPTY), answering(value=NO_RESULTS))
    assert _searched(CachedFlightData(adapter(both)), times=2).status == "no_flights"
    assert _deep(both) == [False, True]  # the second ask is the cache's, both answers
    failed = Wire(answering(value=EMPTY), answering(429), answering(value=NO_RESULTS))
    assert _searched(CachedFlightData(adapter(failed)), times=2).status == "no_flights"
    assert _deep(failed) == [False, True, True]  # the failed deep search asked again


def test_a_span_keeps_one_quick_search_a_day() -> None:
    wire = Wire(answering(value=EMPTY))
    q = SpanQuery(
        origin=query().origin,
        destination=query().destination,
        first=DAY,
        last=DAY + timedelta(days=2),
        each_day=True,
    )

    async def run() -> DayFares:
        source = CachedFlightData(adapter(wire))
        try:
            return await source.days(q)
        finally:
            await source.aclose()

    fares = asyncio.run(run())
    assert fares.status == "no_flights" and all(f.known for f in fares.days)
    assert _deep(wire) == [False, False, False]


def test_serpapis_no_results_error_is_no_flights_never_a_failure() -> None:
    wire = Wire(answering(value=NO_RESULTS))
    assert _searched(adapter(wire), deeper=False).status == "no_flights"


def test_a_deep_searchs_recording_is_a_file_of_its_own() -> None:
    assert fixture_name(search_params(query())) == "RUH_JED_2026-11-19_c1_a1.json"
    deep = search_params(query(), deep_search=True)
    assert fixture_name(deep) == "RUH_JED_2026-11-19_c1_a1_deep.json"


def test_find_flights_asks_the_deep_search_on_the_real_network_alone() -> None:
    source = FakeFlightData()  # the quick search finds the day empty, the deep one a flight
    departs = datetime(OUT.year, OUT.month, OUT.day, 8)
    flight = nonstop(FLYADEAL, "111", ("RUH", "JED"), departs, 115, 899)
    source.set(answered(fake_query(RIYADH, JEDDAH, OUT, deep=True), [flight]))
    answer = data(real_call(source).find(destination="Jeddah", depart=OUT.isoformat()))
    assert [o["id"] for o in answer["outbound"]["options"]] == [flight.id]
    assert source.calls["day"] == 2
    mock = FakeFlightData()  # the mock's search stays as run F reads it: one search a day
    found = LeanCall(deps=replace(lean_deps(), data=mock)).find(
        destination="Jeddah", depart=OUT.isoformat()
    )
    assert data(found)["status"] == "no_flights" and mock.calls["day"] == 1


def test_a_failed_deep_search_is_never_said_as_a_failure() -> None:
    source = FakeFlightData()
    deep = fake_query(RIYADH, JEDDAH, OUT, deep=True)
    source.set(FlightDataUnavailableError("day", "timeout"), deep.key())
    answer = data(real_call(source).find(destination="Jeddah", depart=OUT.isoformat()))
    assert answer["status"] == "no_flights" and source.calls["day"] == 2
