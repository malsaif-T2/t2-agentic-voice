"""Agent Lab's documents' search settings (agent_lab/settings.py, D-149): the embedder, `none`,
`local` or `t2`, `t2` unless set; and T2's embedding service's base under its general name,
`EMBEDDING_BASE_URL`, an https:// address with a host, unset by default, which no test reads from
the developer's shell. A value refused is named by its variable, the general one with no prefix,
and never shown."""

from __future__ import annotations

from typing import Final, get_args

import pytest
from agent_lab import settings as lab_settings
from agent_lab.settings import PREFIX, UNPREFIXED, AppSettings, EmbedderName, load
from t2_agentic_voice import ConfigurationError

from tests.isolation import LAB_PREFIX, dropped
from tests.leaks import holding, shown

KEY: Final = "a-made-up-join-key-of-forty-bytes-0123456"
BASE: Final = "https://made-up.example/text_embed/v1"


@pytest.fixture
def dev(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """`env` dev and a made-up join key named as the one tokens are signed with, the settings
    `load` needs; Saad left out, whose flights' settings these tests do not read."""
    monkeypatch.setenv("T2V_ENV", "dev")
    monkeypatch.setenv("T2V_JOIN__KEYS", f'{{"k1": "{KEY}"}}')
    monkeypatch.setenv("T2V_JOIN__CURRENT_KID", "k1")
    monkeypatch.setenv("AGENT_LAB_FLIGHT_AGENT", "false")
    return monkeypatch


def test_the_general_names_are_the_aliased_fields_and_the_suite_drops_them() -> None:
    """Only T2's embedding service's base is read with no prefix; the suite drops it from the
    shell, so no test reads the developer's value."""
    assert PREFIX == LAB_PREFIX == "AGENT_LAB_"
    aliases = {
        name: field.validation_alias
        for name, field in AppSettings.model_fields.items()
        if field.validation_alias is not None
    }
    assert aliases == {"embedding_base_url": "EMBEDDING_BASE_URL"}
    assert set(lab_settings.UNPREFIXED) == set(aliases.values())
    assert all(dropped(name) for name in UNPREFIXED)  # never from a test's shell


def test_the_embedder_is_t2_and_the_base_unset_unless_set(dev: pytest.MonkeyPatch) -> None:
    app = load().app
    assert (app.embedder, app.embedding_base_url) == ("t2", None)


@pytest.mark.parametrize("embedder", get_args(EmbedderName))
def test_each_embedder_loads(dev: pytest.MonkeyPatch, embedder: str) -> None:
    dev.setenv("AGENT_LAB_EMBEDDER", embedder)
    assert load().app.embedder == embedder


def test_an_embedder_not_offered_is_named_never_shown(
    dev: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    dev.setenv("AGENT_LAB_EMBEDDER", "made-up-embedder")
    with pytest.raises(ConfigurationError, match="AGENT_LAB_EMBEDDER ") as refused:
        load()
    assert refused.value.details == {"settings": ["AGENT_LAB_EMBEDDER"]}
    assert holding("made-up-embedder", shown(refused.value, caplog=caplog)) == []
    assert refused.value.__cause__ is None and refused.value.__context__ is None


def test_the_base_loads_under_its_general_name_alone(dev: pytest.MonkeyPatch) -> None:
    dev.setenv("EMBEDDING_BASE_URL", BASE)
    assert load().app.embedding_base_url == BASE
    dev.delenv("EMBEDDING_BASE_URL")
    dev.setenv("AGENT_LAB_EMBEDDING_BASE_URL", BASE)  # the prefixed name is not read
    dev.setenv("EMBEDDING_URL", BASE)  # nor the Ole5 app's
    assert load().app.embedding_base_url is None


@pytest.mark.parametrize(
    "value",
    [
        "http://made-up.example/text_embed/v1",  # every passage would travel in clear text
        "https://user:made-up@made-up.example/text_embed/v1",
        "https://made-up.example:0/text_embed/v1",
        "https://made-up.example:notaport/text_embed/v1",
        "made-up.example/text_embed/v1",
        "https:///text_embed/v1",
    ],
)
def test_a_wrong_base_is_named_by_its_general_name_never_shown(
    dev: pytest.MonkeyPatch, value: str, caplog: pytest.LogCaptureFixture
) -> None:
    dev.setenv("EMBEDDING_BASE_URL", value)
    with pytest.raises(ConfigurationError, match="EMBEDDING_BASE_URL ") as refused:
        load()
    assert refused.value.details == {"settings": ["EMBEDDING_BASE_URL"]}
    assert "AGENT_LAB_EMBEDDING_BASE_URL" not in refused.value.message
    assert holding(value, shown(refused.value, caplog=caplog)) == []
