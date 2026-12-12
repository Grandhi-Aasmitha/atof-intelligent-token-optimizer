import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from atof.agent_onboard import connect, disconnect, host_command, identity
from atof.universal_security import Registry


@pytest.mark.parametrize("surface,binary,expected", [
    ("codex_cli", "codex", ["codex", "mcp", "add", "atof-codex-cli-demo", "--", "ATOF-Runtime.exe", "mcp", "--id", "codex_cli-demo"]),
    ("claude_code_cli", "claude", ["claude", "mcp", "add", "--scope", "user", "--transport", "stdio", "atof-claude-code-cli-demo", "--", "ATOF-Runtime.exe", "mcp", "--id", "claude_code_cli-demo"]),
])
def test_host_commands_use_documented_stdio_transport(surface, binary, expected):
    actual = host_command(surface, "add", "atof-" + surface.replace("_", "-") + "-demo",
                          "ATOF-Runtime.exe", surface + "-demo")
    assert actual == expected
    assert binary in actual


def test_agent_registration_and_disconnect_are_scoped_and_attributed(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "application.log").write_text("RuntimeError: database unavailable")
    runtime = tmp_path / "ATOF-Runtime.exe"
    runtime.write_bytes(b"fixture")
    registry = Registry(tmp_path / ".atof" / "clients.db")
    configured = set()
    def runner(command):
        if command[1:3] == ["mcp", "list"]:
            return SimpleNamespace(returncode=0, stdout="\n".join(configured), stderr="")
        if command[1:3] == ["mcp", "add"]:
            configured.add(command[3])
        elif command[1:3] == ["mcp", "remove"]:
            configured.discard(command[3])
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    result = connect("codex_cli", root, ["application.log"], 8811,
                     registry=registry, executable=str(runtime),
                     which=lambda _: "C:/Codex/codex.exe", runner=runner,
                     status=lambda port: {"clients": [], "enabled": True})
    assert result["agent"] == "codex"
    assert result["registered"] is True
    assert result["tool_discovery"] == "not_observed"
    assert result["model_consumption_verified"] is False
    repeated = connect("codex_cli", root, ["application.log"], 8811,
                       registry=registry, executable=str(runtime),
                       which=lambda _: "C:/Codex/codex.exe", runner=runner,
                       status=lambda port: {"clients": [], "enabled": True})
    assert repeated["already_configured"] is True
    assert len(configured) == 1
    state = registry.status()
    client = next(c for c in state["clients"] if c["id"] == result["client_id"])
    assert client["agent"] == "codex"
    assert client["surface"] == "codex_cli"
    removed = disconnect("codex_cli", root, registry=registry,
                         which=lambda _: "C:/Codex/codex.exe", runner=runner)
    assert removed["removed"] is True
    assert configured == set()
    assert registry.status()["clients"] == []


def test_agent_setup_does_not_guess_unsupported_surface(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    with pytest.raises(ValueError, match="Unsupported local agent"):
        identity("claude_web", root)


@pytest.mark.parametrize("surface",["codex_cli","codex_ide","claude_code_cli","claude_code_ide"])
def test_python_managed_agent_registration_uses_installed_stdio_bridge(surface):
    command=host_command(surface,"add","atof-demo","python.exe","fixture-id")
    assert command[command.index("--")+1:]==["python.exe","-I","-m","atof.universal_bridge","--id","fixture-id"]
