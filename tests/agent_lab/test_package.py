"""Agent Lab is an app like a teammate's (D-142): registered in harness.toml, it imports the
library only through its public modules, and no other app, Pipecat or aiortc, but the flight app
from the two modules that build its agent in (D-146: settings.py reads its flight settings,
flight_agent.py builds it), which harness.toml's `may_import` lets it; and of the MCP SDK
never `mcp.server.fastmcp`, which raises on import in 2.x, nor `mcp.server.mcpserver`, whose
`MCPServer` calls `logging.basicConfig` on the root logger. The gate's `arch` step checks every
app so; this holds Agent Lab's own registration to it."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

from scripts.harness_config import load_config

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "apps" / "agent-lab" / "src"
FORBIDDEN = (
    "ole5_voice",
    "minimal_example",
    "pipecat",
    "aiortc",
    "mcp.server.fastmcp",
    "mcp.server.mcpserver",
    "mcp.server.MCPServer",
)
# The flight app, and the only modules that import it (D-146).
FLIGHT = "flight_voice"
FLIGHT_IMPORTERS = frozenset({"settings.py", "flight_agent.py"})


def _imports(path: Path) -> tuple[list[str], list[str]]:
    """The modules `path` imports, and each name a `from` import takes, as `module.name`: `from
    mcp.server import mcpserver` imports that module by its name."""
    modules: list[str] = []
    named: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            modules.append(node.module)
            named += [f"{node.module}.{alias.name}" for alias in node.names]
    return modules, named


def _forbidden(name: str, forbidden: tuple[str, ...] = FORBIDDEN) -> bool:
    return any(name == f or name.startswith(f"{f}.") for f in forbidden)


def test_the_app_is_registered_with_the_harness() -> None:
    arch = load_config(ROOT).arch
    apps = {app.name: app.dir for app in arch.apps}
    assert apps["agent_lab"] == "apps/agent-lab/src/agent_lab"
    (lab,) = [app for app in arch.apps if app.name == "agent_lab"]
    assert lab.may_import == {FLIGHT}
    assert "agent_lab" in arch.banned_words
    (ban,) = [ban for ban in arch.bans if "aiortc" in ban.modules]
    assert "agent_lab" in ban.within
    harness = tomllib.loads((ROOT / "harness.toml").read_text(encoding="utf-8"))
    assert "agent_lab" in harness["tool"]["coverage"]["run"]["source"]


def test_the_app_imports_only_the_librarys_public_modules_and_no_other_app() -> None:
    public = load_config(ROOT).arch.public
    paths = sorted(SOURCE.rglob("*.py"))
    assert paths, "the app's package holds no module"
    for path in paths:
        where = path.relative_to(ROOT).as_posix()
        modules, named = _imports(path)
        forbidden = FORBIDDEN if path.name in FLIGHT_IMPORTERS else (*FORBIDDEN, FLIGHT)
        for name in (*modules, *named):
            assert not _forbidden(name, forbidden), f"{where} imports {name}"
        for name in modules:
            if name.split(".")[0] == "t2_agentic_voice":
                assert name in public, f"{where} imports {name}, not a public module"


def test_each_forbidden_form_of_import_is_seen(tmp_path: Path) -> None:
    """`import mcp.server.fastmcp`, `from mcp.server import mcpserver`, `from mcp.server import
    MCPServer` and a `from` import of another app are each caught; `mcp` and `mcp.types`, which
    the app may import, are not."""
    module = tmp_path / "module.py"
    module.write_text(
        "import mcp.server.fastmcp\nfrom mcp.server import mcpserver\n"
        "from mcp.server import MCPServer\n"
        "from ole5_voice.x import y\nimport mcp\nfrom mcp import types\n",
        encoding="utf-8",
    )
    modules, named = _imports(module)
    caught = sorted({name for name in (*modules, *named) if _forbidden(name)})
    assert caught == [
        "mcp.server.MCPServer",
        "mcp.server.fastmcp",
        "mcp.server.mcpserver",
        "ole5_voice.x",
        "ole5_voice.x.y",
    ]
