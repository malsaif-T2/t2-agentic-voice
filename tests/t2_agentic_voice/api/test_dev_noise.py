"""The test console's choice of a call's noise switches (api/dev_noise.py, plan 017): kept for a
joined call until its offer takes it, applied to the `noise` group of the settings the call runs
on, refused to another call's secret, after the offer, and off this machine."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from t2_agentic_voice.core.config import VoiceSettings
from t2_agentic_voice.core.settings.groq import GroqSettings
from t2_agentic_voice.core.settings.noise import NoiseSettings
from t2_agentic_voice.core.settings.server import ServerSettings
from t2_agentic_voice.core.settings.stt import SttSettings

from tests.t2_agentic_voice.api.runtime_support import (
    LOOPBACK,
    TOKEN,
    Harness,
    dev_settings,
    offered,
    post,
)

pytestmark = pytest.mark.usefixtures("patched_stores")

GROQ_KEY = "gsk_made-up-key-0123456789abcdefghijklmnop"
LOCAL = "http://127.0.0.1:7860"
GATED: dict[str, Any] = {"gate": True, "cleaner": "detector", "room_rules": True}
TURBO = {"provider": "groq", "model": "whisper-large-v3-turbo", "live_language": "auto"}


def _settings(tmp_path: Path, *, dev_page: bool = True, **groups: Any) -> VoiceSettings:
    groups.setdefault("stt", SttSettings(provider="groq"))
    groups.setdefault("groq", GroqSettings(api_key=SecretStr(GROQ_KEY)))
    return dev_settings(tmp_path, server=ServerSettings(dev_page=dev_page), **groups)


@asynccontextmanager
async def _serving(
    app: FastAPI, *, peer: tuple[str, int] = LOOPBACK, base: str = LOCAL
) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, client=peer)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url=base) as http,
    ):
        yield http


async def _joined(http: httpx.AsyncClient) -> tuple[str, str]:
    answer = await post(http, "/join", {"token": TOKEN, "protocol": 1})
    assert answer.status_code == 200, answer.text
    return answer.json()["call_id"], answer.json()["offer_secret"]


async def _noise(
    http: httpx.AsyncClient, call_id: str, secret: str, switches: dict[str, Any]
) -> httpx.Response:
    return await post(http, "/dev/noise", {"call_id": call_id, "offer_secret": secret, **switches})


def test_nearfield_alone_is_on_by_default_every_other_switch_off() -> None:
    noise = NoiseSettings()  # Nearfield on by a measurement (D-161), the gate off (2026-12-14)
    assert noise.any_on()
    switches = (noise.gate, noise.cleaner, noise.strict_detector, noise.nearfield, noise.room_rules)
    assert switches == (False, "off", False, True, False)
    assert not NoiseSettings(nearfield=False).any_on()
    assert NoiseSettings(gate=True).any_on()
    assert NoiseSettings(nearfield=True).any_on()


def test_a_calls_switches_are_taken_once_on_the_runtimes_own_speech_to_text(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    harness, own = Harness(settings), settings.noise.model_copy()

    async def scene() -> None:
        async with _serving(harness.app()) as http:
            one, secret = await _joined(http)
            other, _ = await _joined(http)
            assert (await _noise(http, one, secret, GATED)).status_code == 204
            assert (await _noise(http, other, secret, GATED)).status_code == 403
            lookup = harness.built[-1]["chosen"]
            assert lookup(other) is None
            taken = lookup(one)
            assert taken is not None and lookup(one) is None  # once
            assert taken.settings.noise == NoiseSettings.model_validate(GATED)
            assert taken.stt is harness.stt and taken.stt_model is None
            assert taken.settings.stt == harness.runtime._settings.stt
            assert harness.runtime._settings.noise == own  # the server's own kept
            assert (await offered(http, one, secret)).status_code == 200
            late = await _noise(http, one, secret, GATED)
            assert (late.status_code, late.json()["code"]) == (409, "already_offered")

    asyncio.run(scene())


def test_the_switches_join_a_calls_speech_to_text_choice(tmp_path: Path) -> None:
    harness = Harness(_settings(tmp_path))

    async def scene() -> None:
        async with _serving(harness.app()) as http:
            call_id, secret = await _joined(http)
            body = {"call_id": call_id, "offer_secret": secret, **TURBO}
            assert (await post(http, "/dev/stt", body)).status_code == 204
            assert (await _noise(http, call_id, secret, {"gate": True})).status_code == 204
            taken = harness.built[-1]["chosen"](call_id)
            assert taken is not None and taken.settings.noise.gate
            assert taken.settings.stt.model == "whisper-large-v3-turbo"
            assert taken.stt is not harness.stt

    asyncio.run(scene())


def test_all_off_is_kept_so_the_console_can_undo_the_servers_own(tmp_path: Path) -> None:
    harness = Harness(_settings(tmp_path, noise=NoiseSettings(gate=True)))

    async def scene() -> None:
        async with _serving(harness.app()) as http:
            call_id, secret = await _joined(http)
            off = {"gate": False, "nearfield": False}
            assert (await _noise(http, call_id, secret, off)).status_code == 204
            taken = harness.built[-1]["chosen"](call_id)
            assert taken is not None and not taken.settings.noise.any_on()

    asyncio.run(scene())


def test_a_bad_body_is_refused_and_no_dev_page_has_no_route(tmp_path: Path) -> None:
    harness = Harness(_settings(tmp_path))
    plain = Harness(_settings(tmp_path / "plain", dev_page=False))

    async def scene() -> None:
        async with _serving(harness.app()) as http:
            call_id, secret = await _joined(http)
            odd = await _noise(http, call_id, secret, {"gate": True, "volume": 3})
            wrong = await _noise(http, call_id, secret, {"cleaner": "everything"})
        assert (odd.status_code, odd.json()["code"]) == (400, "invalid_request")
        assert (wrong.status_code, wrong.json()["code"]) == (400, "invalid_request")
        async with _serving(plain.app()) as http:
            call_id, secret = await _joined(http)
            absent = await _noise(http, call_id, secret, GATED)
        assert absent.status_code == 404

    asyncio.run(scene())


@pytest.mark.parametrize(
    ("peer", "base"),
    [("192.0.2.7", LOCAL), ("127.0.0.1", "http://t2v.test")],  # another machine; a name
)
def test_only_this_machine_by_a_loopback_name_may_choose(
    peer: str, base: str, tmp_path: Path
) -> None:
    harness = Harness(_settings(tmp_path))

    async def scene() -> None:
        async with _serving(harness.app(), peer=(peer, 50000), base=base) as http:
            answer = await post(http, "/join", {"token": TOKEN, "protocol": 1})
            ids = answer.json() if answer.status_code == 200 else {}
            switch = await _noise(
                http, ids.get("call_id", "c"), ids.get("offer_secret", "s"), GATED
            )
        assert switch.status_code == 404

    asyncio.run(scene())
