"""Approval-based local Codex and Claude Code MCP onboarding.

Host configuration is changed only through each host's documented CLI. ATOF
keeps only the grant and encrypted/local bridge credential; it never reads host
login state or writes model-provider credentials.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .universal_security import Registry
from .universal_bridge import save_credential, location, service_status

SURFACES = {
    "codex_cli": ("codex", "codex"),
    "codex_ide": ("codex", "codex"),
    "claude_code_cli": ("claude", "claude"),
    "claude_code_ide": ("claude", "claude"),
}


def identity(surface, workspace):
    if surface not in SURFACES:
        raise ValueError("Unsupported local agent surface")
    root = Path(workspace).expanduser().resolve(strict=True)
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:16]
    return root, surface + "-" + digest, "atof-" + surface.replace("_", "-") + "-" + digest[:8]


def host_command(surface, operation, server, executable=None, client_id=None):
    if surface not in SURFACES or operation not in ("add", "remove", "list"):
        raise ValueError("Unsupported agent operation")
    family, binary = SURFACES[surface]
    if operation == "list":
        return [binary, "mcp", "list"]
    if operation == "remove":
        result = [binary, "mcp", "remove", server]
        if family == "claude":
            result.extend(["--scope", "user"])
        return result
    if not executable or not client_id:
        raise ValueError("Managed runtime details are required")
    result = [binary, "mcp", "add"]
    if family == "claude":
        result.extend(["--scope", "user", "--transport", "stdio"])
    bridge_args = (["mcp", "--id", client_id] if Path(executable).name.lower() in ("atof-runtime.exe", "atof-runtime")
                   else ["-I", "-m", "atof.universal_bridge", "--id", client_id])
    result.extend([server, "--", executable, *bridge_args])
    return result


def _run(command, *, timeout=15):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          check=False, shell=False)


def _listed(surface, server, runner=_run):
    result = runner(host_command(surface, "list", server))
    if result.returncode:
        raise RuntimeError("Could not inspect the agent's MCP configuration")
    # Host CLIs vary their table decoration (status glyphs, headers, colons).
    # Match the complete generated server name as a whitespace-delimited token.
    return any(server in {token.strip("*:`") for token in line.split()}
               for line in (result.stdout or "").splitlines())


def connect(surface, workspace, files, port, *, registry=None, executable=None,
            which=shutil.which, runner=_run, status=service_status):
    if surface not in SURFACES:
        raise ValueError("Unsupported local agent surface")
    root, client_id, server = identity(surface, workspace)
    family, binary = SURFACES[surface]
    binary_path = which(binary)
    if not binary_path:
        raise FileNotFoundError("Install the selected local agent first")
    if not isinstance(files, (list, tuple)) or not files or len(files) > 256:
        raise ValueError("Approve between 1 and 256 explicit workspace files")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("Invalid managed runtime port")
    registry = registry or Registry()
    status(port)
    if _listed(surface, server, runner):
        existing = next((client for client in registry.status()["clients"]
                         if client["id"] == client_id and client["surface"] == surface), None)
        if existing and location(registry, client_id).is_file():
            return {"client_id": client_id, "agent": family, "surface": surface,
                    "server": server, "registered": True, "already_configured": True,
                    "tool_discovery": "not_observed", "tool_invocation": "not_observed",
                    "model_consumption_verified": False, "provider_savings_verified": False}
        raise ValueError("An ATOF-named host entry already exists; inspect or disconnect it before connecting")
    if executable is None:
        from .runtime import root as runtime_root, private, interpreter, read, probe
        directory = runtime_root()
        private(directory)
        installed = interpreter(directory)
        configuration = read(directory)
        if (Path(sys.executable).absolute() != installed.absolute() or not configuration
                or not configuration["autostart"] or configuration["port"] != port
                or not probe(configuration)):
            raise ValueError("Connect through the running installed managed runtime")
        executable = str(installed.resolve(strict=True))
    else:
        executable = str(Path(executable).resolve(strict=True))
    token = registry.approve(client_id, surface, root, files)
    try:
        save_credential(registry, client_id, port, token)
        command = host_command(surface, "add", server, executable, client_id)
        result = runner([binary_path, *command[1:]])
        if result.returncode:
            raise RuntimeError("The agent rejected ATOF MCP registration")
        if not _listed(surface, server, runner):
            raise RuntimeError("Agent registration was not visible after setup")
        return {"client_id": client_id, "agent": family, "surface": surface,
                "server": server, "registered": True,
                "tool_discovery": "not_observed", "tool_invocation": "not_observed",
                "model_consumption_verified": False, "provider_savings_verified": False}
    except BaseException:
        # Remove only this generated server name. If host configuration changed
        # concurrently, leave it for review and always revoke our own grant.
        try:
            if _listed(surface, server, runner):
                runner([binary_path, *host_command(surface, "remove", server)[1:]])
        except Exception:
            pass
        registry.revoke(client_id)
        try:
            location(registry, client_id).unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
        raise


def disconnect(surface, workspace, *, registry=None, which=shutil.which,
                runner=_run):
    root, client_id, server = identity(surface, workspace)
    family, binary = SURFACES[surface]
    binary_path = which(binary)
    if not binary_path:
        raise FileNotFoundError("Install the selected local agent to remove its ATOF server")
    registry = registry or Registry()
    if _listed(surface, server, runner):
        result = runner([binary_path, *host_command(surface, "remove", server)[1:]])
        if result.returncode or _listed(surface, server, runner):
            raise RuntimeError("Agent did not confirm removal; authorization was retained")
    registry.revoke(client_id)
    try:
        location(registry, client_id).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
    return {"removed": True, "client_id": client_id, "agent": family,
            "surface": surface, "state": "disconnected"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("connect", "disconnect"):
        command = sub.add_parser(action)
        command.add_argument("--surface", choices=sorted(SURFACES), required=True)
        command.add_argument("--workspace", required=True)
        if action == "connect":
            command.add_argument("--allow", action="append", required=True)
            command.add_argument("--port", type=int, required=True)
            command.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "connect" and not args.confirm:
        parser.error("Review the exact workspace allowlist, then specify --confirm")
    try:
        if args.action == "connect":
            result = connect(args.surface, args.workspace, args.allow, args.port)
        else:
            result = disconnect(args.surface, args.workspace)
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        print(json.dumps({"state": "unavailable", "tool_discovery": "not_observed",
                          "tool_invocation": "not_observed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
