import importlib.util
from pathlib import Path
import sys

import pytest
from atof import runtime


ENTRY = Path(__file__).resolve().parents[1] / "packaging" / "windows" / "atof_runtime_entry.py"
SPEC = importlib.util.spec_from_file_location("atof_frozen_entry", ENTRY)
FROZEN_ENTRY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FROZEN_ENTRY)


@pytest.mark.parametrize("manifest", [None, b"not-json"])
def test_frozen_hook_dispatch_fails_open_without_valid_install(tmp_path, monkeypatch, capsys, manifest):
    executable = tmp_path / "ATOF-Runtime.exe"
    executable.write_bytes(b"fixture")
    if manifest is not None:
        (tmp_path / "runtime.json").write_bytes(manifest)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "argv", [str(executable), "hook", "userPromptSubmitted"])
    monkeypatch.setattr(runtime, "root", lambda: tmp_path)

    assert FROZEN_ENTRY.main() == 0
    assert capsys.readouterr().out.strip() == "{}"


def test_frozen_hook_dispatch_respects_explicit_suspension(tmp_path, monkeypatch, capsys):
    executable = tmp_path / "ATOF-Runtime.exe"
    executable.write_bytes(b"fixture")
    runtime.write(tmp_path, {
        "schema": runtime.SCHEMA, "id": "d" * 32, "port": 8301, "autostart": False,
    })
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "argv", [str(executable), "hook", "userPromptSubmitted"])
    monkeypatch.setattr(runtime, "root", lambda: tmp_path)

    assert FROZEN_ENTRY.main() == 0
    assert capsys.readouterr().out.strip() == "{}"


def test_frozen_onboarding_help_is_available_before_install(tmp_path, monkeypatch, capsys):
    executable = tmp_path / "ATOF-Runtime.exe"
    executable.write_bytes(b"fixture")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "argv", [str(executable), "onboard", "--help"])

    with pytest.raises(SystemExit) as exit_info:
        FROZEN_ENTRY.main()

    assert exit_info.value.code == 0
    assert "--remove" in capsys.readouterr().out


def test_frozen_agent_onboarding_uses_installed_runtime_command(tmp_path, monkeypatch, capsys):
    executable = tmp_path / "ATOF-Runtime.exe"
    executable.write_bytes(b"fixture")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "argv", [str(executable), "agent-onboard", "connect", "--help"])
    monkeypatch.setattr(runtime, "root", lambda: tmp_path)
    monkeypatch.setattr(runtime, "interpreter", lambda directory: executable)

    with pytest.raises(SystemExit) as exit_info:
        FROZEN_ENTRY.main()

    assert exit_info.value.code == 0
    assert "codex_cli" in capsys.readouterr().out
