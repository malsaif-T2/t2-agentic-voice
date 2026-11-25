"""An [[apps]] entry's `may_import` (D-146): the apps it names are the only others it may import,
the reverse stays refused, and a list naming an unknown app or the app itself is a config error
with its FIX."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_architecture import ROOT, check_repo
from scripts.harness_config import HarnessConfigError, load_config
from tests.harness.support import ARCHITECTURE, SYNTHETIC, config, write


def _apps(may_import: str) -> str:
    """Three apps on the synthetic library; `shop` carries the `may_import` line given."""
    return (
        f'\n[[apps]]\nname = "shop"\nroot = "apps/shop/src"\n{may_import}'
        '\n[[apps]]\nname = "demo"\nroot = "examples/demo/src"\n'
        '\n[[apps]]\nname = "tools"\nroot = "apps/tools/src"\n'
    )


PACKAGES = {
    "src/app/__init__.py": "",
    "apps/shop/src/shop/__init__.py": "",
    "examples/demo/src/demo/__init__.py": "",
    "apps/tools/src/tools/__init__.py": "",
}


def _violations(tmp_path: Path, may_import: str, files: dict[str, str]) -> list[tuple[str, str]]:
    loaded = config(tmp_path, SYNTHETIC + _apps(may_import))
    write(tmp_path, {"ARCHITECTURE.md": ARCHITECTURE, **PACKAGES, **files})
    violations, _ = check_repo(tmp_path, loaded)
    return sorted((v.path, v.problem) for v in violations)


def test_an_app_imports_the_apps_it_names_and_no_other(tmp_path: Path) -> None:
    files = {
        "apps/shop/src/shop/ok.py": "import demo\nfrom demo.calls import run\n",
        "apps/shop/src/shop/bad.py": "from tools import x\n",
        "examples/demo/src/demo/back.py": "import shop.ok\n",
        "apps/tools/src/tools/other.py": "from demo import run\n",
    }
    assert _violations(tmp_path, 'may_import = ["demo"]\n', files) == [
        ("apps/shop/src/shop/bad.py", "app 'shop' imports the app 'tools' (tools)"),
        ("apps/tools/src/tools/other.py", "app 'tools' imports the app 'demo' (demo)"),
        ("examples/demo/src/demo/back.py", "app 'demo' imports the app 'shop' (shop.ok)"),
    ]


def test_without_may_import_no_app_imports_another(tmp_path: Path) -> None:
    files = {"apps/shop/src/shop/ok.py": "import demo\n"}
    assert _violations(tmp_path, "", files) == [
        ("apps/shop/src/shop/ok.py", "app 'shop' imports the app 'demo' (demo)"),
    ]


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        (
            'may_import = ["demo", "billing"]',
            "app 'shop' may_import names 'billing', which is no [[apps]] entry",
        ),
        ('may_import = ["shop"]', "app 'shop' may_import names itself"),
        ("may_import = [1]", "[apps] may_import must be a list of non-empty strings"),
    ],
)
def test_a_wrong_may_import_is_a_config_error(tmp_path: Path, line: str, problem: str) -> None:
    text = SYNTHETIC + _apps(line + "\n")
    with pytest.raises(HarnessConfigError) as raised:
        config(tmp_path, text)
    found = [(v.rule, v.line, v.problem) for v in raised.value.violations]
    assert found == [("HARNESS-CONFIG", text.splitlines().index(line) + 1, problem)]
    assert all(v.fix for v in raised.value.violations)


def test_this_repository_lets_agent_lab_import_the_flight_app_alone() -> None:
    """Agent Lab's entry names the flight app; no other entry names any app (D-146)."""
    apps = {app.name: app.may_import for app in load_config(ROOT).arch.apps}
    assert apps.pop("agent_lab") == {"flight_voice"}
    assert set(apps.values()) == {frozenset()}
