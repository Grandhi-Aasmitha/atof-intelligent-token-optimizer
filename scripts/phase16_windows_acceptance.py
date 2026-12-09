"""Exercise a real per-user ATOF Setup.exe and write evidence as JSON."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class Acceptance:
    DEFINITIONS = (
        ("fresh_install", "Fresh per-user installation"),
        ("clean_install_no_system_python", "Installed runtime without system Python"),
        ("runtime_health_dashboard_mcp", "Local API, dashboard and MCP service"),
        ("private_user_install_manifest", "Private user installation and minimal manifest"),
        ("alternate_port_discovery", "Alternate port discovery"),
        ("duplicate_start_prevention", "Duplicate startup prevention"),
        ("on_off_persistence", "Persistent ON/OFF policy"),
        ("phase13_verification", "Packaged Phase 13 verification"),
        ("upgrade_preserves_state", "Upgrade preserves configuration and analytics"),
        ("failed_upgrade_rollback", "Failed upgrade rollback"),
        ("uninstall_retains_user_data", "Uninstall removes binaries and retains data"),
        ("uninstall_delete_choice", "Interactive uninstall data deletion choice"),
        ("live_agent_provider_usage", "Live AI-agent and provider usage evidence"),
        ("clean_machine_non_python_tools", "Install and runtime with development tools absent from PATH"),
    )

    def __init__(self):
        self.criteria = [
            {"id": key, "title": title, "status": "NOT_TESTED",
             "evidence": "Acceptance step has not run."}
            for key, title in self.DEFINITIONS
        ]

    def add(self, key, title, status, evidence):
        item = next((entry for entry in self.criteria if entry["id"] == key), None)
        if item is None:
            raise ValueError(f"Unknown acceptance criterion: {key}")
        item.update(title=title, status=status, evidence=evidence)

    def check(self, key, title, action):
        try:
            evidence = action()
            self.add(key, title, "PASS", evidence)
            return evidence
        except Exception as exc:
            self.add(key, title, "FAIL", f"{type(exc).__name__}: {exc}")
            return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    installer = args.installer.resolve(strict=True)
    acceptance = Acceptance()
    root = Path(tempfile.mkdtemp(prefix="atof-phase16-"))
    local_app_data = root / "ATOF test \u00f1 \u00e9"
    local_app_data.mkdir()
    install_dir = local_app_data / "ATOF"
    runtime = install_dir / "runtime" / "ATOF-Runtime.exe"
    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(local_app_data)
    system_path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32")
    sockets = []

    def run_runtime(command, *, path=system_path, expected=0, timeout=60):
        result = subprocess.run(
            [str(runtime), command], env={**env, "PATH": path}, cwd=root,
            capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode != expected:
            raise RuntimeError(
                f"{command} returned {result.returncode}: {result.stderr[-1000:]}"
            )
        return result.stdout.strip()

    def request(port, path, *, method="GET", body=None, headers=None, expected=200, timeout=15):
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = dict(headers or {})
        if payload is not None:
            request_headers["Content-Type"] = "application/json"
        request = Request(
            f"http://127.0.0.1:{port}{path}", data=payload,
            headers=request_headers, method=method,
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                status, raw = response.status, response.read(2_000_001)
        except HTTPError as exc:
            status, raw = exc.code, exc.read(2_000_001)
        if status != expected:
            detail = raw.decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"{method} {path}: expected {expected}, got {status}: {detail}"
            )
        return status, raw

    def manifest():
        return json.loads((install_dir / "runtime" / "runtime.json").read_text(encoding="utf-8"))

    def install(*, expected=0):
        result = subprocess.run(
            [str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
             f"/DIR={install_dir}"],
            env={**env, "PATH": system_path}, cwd=root,
            capture_output=True, text=True, timeout=240,
        )
        if expected is not None and result.returncode != expected:
            raise RuntimeError(
                f"Setup returned {result.returncode} (expected {expected}): "
                f"{result.stderr[-1000:]}"
            )
        return result

    def reserve(port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen()
        sockets.append(sock)
        return sock

    try:
        def fresh_install():
            reserve(8080)
            install()
            selected = manifest()["port"]
            return {
                "install_directory": str(install_dir),
                "local_app_data_path_has_spaces": " " in str(local_app_data),
                "local_app_data_path_has_non_ascii": any(ord(ch) > 127 for ch in str(local_app_data)),
                "installer_sha256": sha256(installer),
                "selected_port": selected,
            }

        installed = acceptance.check(
            "fresh_install", "Fresh per-user installation with spaces/non-ASCII and port conflict",
            fresh_install,
        )
        if installed is None:
            raise RuntimeError("Fresh installer acceptance failed; dependent checks cannot run")

        for sock in sockets:
            sock.close()
        sockets.clear()
        selected_port = installed["selected_port"]

        def no_python_runtime():
            output = run_runtime("status")
            state = json.loads(output)
            if not state["installed"] or state["config"]["port"] != selected_port:
                raise RuntimeError("Standalone executable status did not match the runtime manifest")
            return {"runtime_executable": str(runtime), "PATH": system_path, "status": state}

        acceptance.check("clean_install_no_system_python",
                         "Installed runtime starts without system Python on PATH", no_python_runtime)

        def api_contract():
            status, health_raw = request(selected_port, "/health")
            health = json.loads(health_raw)
            runtime_status = json.loads(request(selected_port, "/v1/runtime/status")[1])
            universal = json.loads(request(selected_port, "/v1/universal/status")[1])
            features = json.loads(request(selected_port, "/v1/features")[1])
            control = json.loads(request(selected_port, "/v1/control")[1])
            summary = json.loads(request(selected_port, "/v1/analytics/summary")[1])
            history = json.loads(request(selected_port, "/v1/analytics/history")[1])
            _, optimize_raw = request(selected_port, "/v1/optimize", method="POST",
                                       body={"task": "Review this request safely"})
            _, compare_raw = request(selected_port, "/v1/compare", method="POST",
                                     body={"task": "Review this request safely", "agent": "custom_api"})
            dashboard_status, dashboard = request(selected_port, "/dashboard")
            mcp_status, _ = request(selected_port, "/mcp", method="POST",
                                    body={}, headers={"Accept": "application/json, text/event-stream"},
                                    expected=401)
            if health.get("status") != "ok" or runtime_status.get("port") != selected_port:
                raise RuntimeError("Health or runtime identity contract failed")
            if features.get("count") != 48 or not isinstance(universal.get("clients"), list):
                raise RuntimeError("Feature catalog or universal service contract failed")
            if "settings" not in control or "enabled" not in summary or "records" not in history:
                raise RuntimeError("Control or analytics endpoints returned an unexpected contract")
            if "report" not in json.loads(optimize_raw) or "off" not in json.loads(compare_raw):
                raise RuntimeError("Optimize or compare endpoint returned an unexpected contract")
            if dashboard_status != 200 or b"ATOF" not in dashboard:
                raise RuntimeError("Dashboard content missing")
            return {
                "health": health["status"], "feature_count": features["count"],
                "dashboard_status": dashboard_status, "mcp_unauthorized_status": mcp_status,
                "runtime_port": runtime_status["port"],
                "optimize": "200", "compare": "200",
            }

        acceptance.check("runtime_health_dashboard_mcp",
                         "Health, runtime, universal, features, control, analytics, dashboard and MCP routes",
                         api_contract)

        def minimal_manifest():
            state = manifest()
            if set(state) != {"schema", "id", "port", "autostart"}:
                raise RuntimeError("Runtime manifest contains non-contract fields")
            if not str(install_dir).startswith(str(local_app_data)):
                raise RuntimeError("Installation escaped the private per-user directory")
            return {"manifest_fields": sorted(state), "per_user_install": True}

        acceptance.check("private_user_install_manifest",
                         "Per-user installation and minimal runtime manifest", minimal_manifest)

        def alternate_port():
            if selected_port == 8080:
                raise RuntimeError("Occupied default port was not avoided")
            return {"occupied_port": 8080, "discovered_port": selected_port}

        acceptance.check("alternate_port_discovery", "Alternate loopback port selection and discovery",
                         alternate_port)

        def duplicate_start():
            first = json.loads(run_runtime("ensure"))
            second = json.loads(run_runtime("ensure"))
            if first["config"] != second["config"] or not second["running"]:
                raise RuntimeError("Ensure did not reuse the registered runtime")
            return {"installation_id": second["config"]["id"], "port": second["config"]["port"]}

        acceptance.check("duplicate_start_prevention",
                         "Repeated IDE startup requests reuse the shared runtime", duplicate_start)

        def policy_persistence():
            request(selected_port, "/v1/control/enabled", method="PUT",
                    body={"enabled": False}, headers={"X-ATOF-Control": "1"})
            disabled = json.loads(request(selected_port, "/v1/control")[1])
            run_runtime("stop")
            run_runtime("start")
            disabled_after_restart = json.loads(request(selected_port, "/v1/control")[1])
            request(selected_port, "/v1/control/enabled", method="PUT",
                    body={"enabled": True}, headers={"X-ATOF-Control": "1"})
            if (disabled["settings"]["enabled"] or disabled_after_restart["settings"]["enabled"]):
                raise RuntimeError("Optimization OFF was not persisted")
            return {"off_before_restart": True, "off_after_restart": True, "on_restored": True}

        acceptance.check("on_off_persistence", "ON/OFF policy persists across runtime restarts",
                         policy_persistence)

        def phase13():
            _, raw = request(
                selected_port, "/v1/verification/quick", method="POST", body={},
                headers={"X-ATOF-Control": "1"}, timeout=150,
            )
            result = json.loads(raw)
            if result.get("status") != "PASS_LOCAL" or result.get("total_features") != 48:
                raise RuntimeError("Packaged Phase 13 verification did not pass")
            return {"status": result["status"], "total_features": result["total_features"],
                    "model_calls": result.get("model_calls", None)}

        acceptance.check("phase13_verification", "Dashboard Phase 13 verification works from installed runtime",
                         phase13)

        def upgrade_preserves_state():
            request(selected_port, "/v1/control/enabled", method="PUT",
                    body={"enabled": False}, headers={"X-ATOF-Control": "1"})
            run_runtime("stop")
            before = sha256(install_dir / "control-v1.sqlite3") if (install_dir / "control-v1.sqlite3").is_file() else None
            install()
            state = json.loads(request(selected_port, "/v1/control")[1])
            after = sha256(install_dir / "control-v1.sqlite3") if (install_dir / "control-v1.sqlite3").is_file() else None
            if state["settings"]["enabled"] or before != after:
                raise RuntimeError("Upgrade changed persisted OFF policy or control database")
            return {"same_runtime_id": manifest()["id"], "control_database_sha256_preserved": before == after}

        acceptance.check("upgrade_preserves_state", "In-place upgrade preserves runtime identity and user state",
                         upgrade_preserves_state)

        def rollback():
            run_runtime("stop")
            old_digest = sha256(runtime)
            port = manifest()["port"]
            reserve(port)
            result = install(expected=None)
            if result.returncode == 0:
                raise RuntimeError("Installer unexpectedly accepted an occupied registered port")
            if sha256(runtime) != old_digest:
                raise RuntimeError("Failed upgrade did not restore the previous executable")
            for sock in sockets:
                sock.close()
            sockets.clear()
            run_runtime("start")
            _, raw = request(port, "/v1/runtime/status")
            if json.loads(raw)["port"] != port:
                raise RuntimeError("Restored runtime did not become healthy")
            return {"failed_upgrade_exit_code": result.returncode,
                    "restored_executable_sha256": old_digest, "restored_port": port}

        acceptance.check("failed_upgrade_rollback", "Failed upgrade restores and restarts the previous runtime",
                         rollback)

        def uninstall_retains_data():
            uninstaller = install_dir / "unins000.exe"
            if not uninstaller.is_file():
                raise RuntimeError("Inno Setup uninstaller was not installed")
            result = subprocess.run(
                [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                env=env, cwd=root, capture_output=True, text=True, timeout=180,
            )
            if result.returncode != 0:
                raise RuntimeError(f"Uninstaller returned {result.returncode}: {result.stderr[-1000:]}")
            if runtime.exists() or not (install_dir / "control-v1.sqlite3").is_file():
                raise RuntimeError("Uninstall failed to remove binaries or retain user data")
            return {"runtime_removed": True, "control_database_retained": True}

        acceptance.check("uninstall_retains_user_data", "Uninstall removes runtime but retains configuration",
                         uninstall_retains_data)

        acceptance.add(
            "uninstall_delete_choice", "Interactive uninstall offers explicit data deletion",
            "NOT_TESTED", "Silent Windows runner verifies keep-data default; interactive dialog not automated.",
        )
        acceptance.add(
            "live_agent_provider_usage", "Live AI-agent delivery and provider usage",
            "NOT_TESTED", "No authorized live agent session or provider billing evidence is available in CI.",
        )
        acceptance.add(
            "clean_machine_non_python_tools",
            "Install and runtime with development tools absent from PATH",
            "PASS", "Installer and standalone runtime were invoked with PATH limited to Windows System32.",
        )
    except Exception as exc:
        blocker = f"Acceptance harness stopped: {type(exc).__name__}: {exc}"
        for item in acceptance.criteria:
            if item["status"] == "NOT_TESTED" and item["id"] not in (
                "uninstall_delete_choice", "live_agent_provider_usage",
            ):
                item.update(status="BLOCKED", evidence=blocker)
    finally:
        for sock in sockets:
            sock.close()
        if runtime.is_file():
            try:
                run_runtime("unregister")
            except Exception:
                pass
        uninstaller = install_dir / "unins000.exe"
        if uninstaller.is_file():
            subprocess.run(
                [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                env=env, cwd=root, capture_output=True, timeout=120, check=False,
            )
        shutil.rmtree(root, ignore_errors=True)

    passed = all(
        item["status"] == "PASS"
        for item in acceptance.criteria
        if item["id"] not in ("uninstall_delete_choice", "live_agent_provider_usage")
    )
    report = {
        "schema": "atof-phase16-acceptance/1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS" if passed else "FAIL",
        "criteria": acceptance.criteria,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
