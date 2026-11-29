"""`.env.example` lists Agent Lab's own settings after the library's and the other apps', each
blank, with its default or "Required." just above it, so one file holds every line a developer's
`.env` needs, under its prefix, or under its alias when it has one (a general name such as
`EMBEDDING_BASE_URL`). `uv run poe settings-ref` writes it (scripts/settings_ref.py)."""

from __future__ import annotations

from pathlib import Path

from agent_lab.settings import PREFIX, AppSettings
from pydantic.fields import FieldInfo

from scripts.settings_ref import app_settings, default_text

ROOT = Path(__file__).resolve().parents[2]


def _rows() -> list[tuple[str, FieldInfo]]:
    (rows,) = [rows for text, rows in app_settings() if "AGENT_LAB_" in text]
    return rows


def _variable(name: str, field: FieldInfo) -> str:
    """The variable that sets a field: its alias when it has one (a general name with no
    prefix), else the app's prefix and its name."""
    alias = field.validation_alias
    return alias if isinstance(alias, str) else PREFIX + name.upper()


def test_every_lab_setting_is_listed_blank_once_under_its_name() -> None:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    rows = _rows()
    fields = AppSettings.model_fields
    assert [name for name, _ in rows] == [_variable(n, f) for n, f in fields.items()]
    assert "EMBEDDING_BASE_URL" in [name for name, _ in rows]
    for name, field in rows:
        assert lines.count(f"{name}=") == 1, f"FIX: run `uv run poe settings-ref` ({name})"
        above = lines[lines.index(f"{name}=") - 1]
        if field.is_required():
            assert above == "# Required.", name
            continue
        default = default_text(field.get_default(call_default_factory=True))
        if default is None:
            assert not above.startswith("# Default:"), name
        else:
            assert above == f"# Default: {default}", name
