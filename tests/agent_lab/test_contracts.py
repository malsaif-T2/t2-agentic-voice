"""The registry's half of the contract suite (tests/agent_lab/contracts.py; plan 012's G6): each
shared case on the fake registry and on the library's, a case that needs a registry that checks
what it is put skipped on the library's while it is the stub that checks nothing, with that
reason. A case that passes on one and fails on the other is a divergence, fixed in the fake or in
the code, its case kept."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from tests.agent_lab.contracts import CASES, INERT, Case, Subject, fake, library
from tests.t2_agentic_voice.api.runtime_support import patch_stores


@pytest.fixture(params=["fake", "library"])
def subject(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Subject:
    if request.param == "fake":
        return fake()
    patch_stores(monkeypatch)
    return library(tmp_path)


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_the_registry_behaves_as_its_fake(subject: Subject, case: Case) -> None:
    if case.checks and subject.name == "library" and INERT:
        pytest.skip("the library's registry is still the stub that checks nothing (D-141)")
    asyncio.run(case.run(subject))
