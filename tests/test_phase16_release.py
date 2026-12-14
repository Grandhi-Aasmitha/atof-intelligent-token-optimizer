import importlib.util
import io
import json
from pathlib import Path
import sys
import zipfile
import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "phase16_release", ROOT / "scripts" / "create_phase16_release.py"
)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def write_zip(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in entries.items():
            archive.writestr(name, value)


def acceptance_report():
    required = (
        "clean_install_no_system_python", "alternate_port_discovery",
        "runtime_health_dashboard_mcp", "private_user_install_manifest",
        "duplicate_start_prevention", "on_off_persistence", "phase13_verification",
        "upgrade_preserves_state", "failed_upgrade_rollback",
        "uninstall_retains_user_data",
    )
    return {
        "schema": "atof-phase16-acceptance/1",
        "overall_status": "PASS",
        "criteria": [{"id": name, "status": "PASS", "title": name, "evidence": "test fixture"}
                     for name in required],
    }


def python_fixture(prefix):
    entries = {"bootstrap.py": b"fixture", "wheelhouse/atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl": b"wheel"}
    manifest = {"schema":"atof-python-bundle/1","runtime_version":"0.18.0","python":"3.11","architecture":"windows-x64",
                "files":{n:{"sha256":__import__("hashlib").sha256(b).hexdigest(),"size":len(b)} for n,b in entries.items()}}
    return {**{prefix+n:b for n,b in entries.items()},prefix+"python-manifest.json":json.dumps(manifest)}


def make_release_input(root):
    runtime = b"synthetic runtime bytes"
    runtime_files = {"ATOF-Runtime.exe": runtime, "atof/catalog/features.json": b"registry",
        "atof/ui/browser.html": b"browser", "atof/ui/browser.js": b"script",
        "atof/ui/dashboard.html": b"dashboard"}
    runtime_manifest = json.dumps({
        "schema": "atof-runtime-distribution/1", "runtime_version": "0.18.0",
        "operating_system": "windows", "architecture": "x64",
        "files": {name: {"sha256": __import__("hashlib").sha256(content).hexdigest(),
                          "size": len(content)} for name, content in runtime_files.items()},
        "authenticode_status": "NotSigned", "publisher": None,
        "release_class": "unsigned-development", "production_status": "BLOCKED",
    })
    installer = root / "installer/ATOF-Windows-Setup.exe"
    installer.parent.mkdir(parents=True)
    image = bytearray(b"MZ" + b"\0" * 2046)
    image[0x3C:0x40] = (0x80).to_bytes(4, "little")
    image[0x80:0x86] = b"PE\0\0\x4c\x01"
    installer.write_bytes(image)
    vsix = root / "vscode/ATOF-VSCode.vsix"
    write_zip(vsix, {
        "extension.vsixmanifest": "manifest",
        "[Content_Types].xml": "types",
        "extension/package.json": json.dumps({
            "name": "atof-selection-optimizer", "publisher": "atof-local",
            "version": "0.18.0", "engines": {"vscode": "^1.106.0"},
        }),
        "extension/extension.js": "code",
        "extension/client.js": "code",
        "extension/owned.js": "code",
        "extension/control-center.js": "code", "extension/quick-controls.js": "code", "extension/quick-webview.js": "code",
        "extension/resources/atof.svg": "icon",
        "extension/runtime/windows-x64/ATOF-Runtime.exe": runtime,
        **{"extension/runtime/windows-x64/"+name: content for name, content in runtime_files.items()
           if name != "ATOF-Runtime.exe"},
        "extension/runtime/windows-x64/runtime-manifest.json": runtime_manifest,
        **python_fixture("extension/runtime/windows-python-x64/"),
    })
    for variant in ("252", "263"):
        jar = io.BytesIO()
        with zipfile.ZipFile(jar, "w") as archive:
            archive.writestr("META-INF/plugin.xml", "<idea-plugin><id>dev.atof.intellij.selection</id></idea-plugin>")
            archive.writestr("dev/atof/AtofToolWindowFactory.class", b"class")
        write_zip(root / f"intellij-{variant}/ATOF-IntelliJ-{variant}.zip",
                  {"atof/lib/plugin.jar": jar.getvalue(),
                   "atof-intellij/runtime/windows-x64/ATOF-Runtime.exe": runtime,
                   **{"atof-intellij/runtime/windows-x64/"+name: content for name, content in runtime_files.items()
                      if name != "ATOF-Runtime.exe"},
                   "atof-intellij/runtime/windows-x64/runtime-manifest.json": runtime_manifest,
                   **python_fixture("atof-intellij/runtime/windows-python-x64/")})
    report = root / "windows/phase16-acceptance.json"
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps(acceptance_report()), encoding="utf-8")
    return report


def test_release_bundle_collects_actual_outputs_and_writes_manifests(tmp_path, monkeypatch):
    source = tmp_path / "downloaded"
    report = make_release_input(source)
    duplicate = source / "installer-copy/ATOF-Windows-Setup.exe"
    duplicate.parent.mkdir()
    duplicate.write_bytes((source / "installer/ATOF-Windows-Setup.exe").read_bytes())
    output = tmp_path / "release"
    monkeypatch.setenv("GITHUB_SHA", "test-sha")
    monkeypatch.setattr(sys, "argv", [
        "create_phase16_release.py", "--source", str(source), "--output", str(output),
        "--acceptance", str(report), "--version", "0.18.0",
    ])
    release.main()
    manifest = json.loads((output / "version.json").read_text())
    assert set(manifest["package_filenames"]) == set(release.PACKAGE_FILES)
    assert manifest["git_commit_sha"] == "test-sha"
    assert manifest["production_status"] == "BLOCKED"
    assert len(manifest["python_bundle_manifest_sha256"]) == 64
    assert manifest["python_runtime_status"] == "REQUIRES_SEPARATE_ORGANIZATIONAL_APPROVAL"
    assert manifest["signing_status"] == "NotSigned"
    assert manifest["release_class"] == "unsigned-development"
    assert (output / "SHA256SUMS.txt").is_file()
    team_reporting = output / "Team-Reporting"
    assert {"ATOF-Team-Dashboard.xlsx", "SharePoint-Import-Instructions.md",
            "team-report.schema.json", "sample-report.json", "Phase-21-Reporting.md"} == {
                path.name for path in team_reporting.iterdir()
            }
    assert (team_reporting / "ATOF-Team-Dashboard.xlsx").stat().st_size > 10_000
    assert (output / "Latest/version.json").is_file()
    assert (output / "Releases/0.18.0/ATOF-VSCode.vsix").is_file()
    assert (output / "Documentation/UNIVERSAL_PHASE_22_SELF_CONTAINED_DISTRIBUTION.md").is_file()
    assert "Team-Reporting/ATOF-Team-Dashboard.xlsx" in (output / "SHA256SUMS.txt").read_text()
    verification = json.loads((output / "Verification-Report.json").read_text())
    assert verification["overall_status"] == "PASS"
    assert verification["phase22_production_status"] == "BLOCKED"
    assert verification["live_ai_agent_verification"]["status"] == "NOT_TESTED"
    assert next(item for item in verification["criteria"]
                if item["id"] == "release_artifact_collection")["evidence"]["identical_duplicate_copies_collapsed"]["ATOF-Windows-Setup.exe"] == 2


def test_release_rejects_conflicting_same_name_artifacts(tmp_path):
    source = tmp_path / "source"
    report = make_release_input(source)
    conflict = source / "duplicate/ATOF-Windows-Setup.exe"
    conflict.parent.mkdir()
    image = bytearray(b"MZ" + b"\1" * 2046)
    image[0x3C:0x40] = (0x80).to_bytes(4, "little")
    image[0x80:0x86] = b"PE\0\0\x4c\x01"
    conflict.write_bytes(image)
    with pytest.raises(RuntimeError, match="Conflicting release artifacts"):
        release.actual_artifact(source, "ATOF-Windows-Setup.exe")
