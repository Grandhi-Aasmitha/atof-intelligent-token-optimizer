"""Assemble and verify actual per-job outputs into a SharePoint release bundle."""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGER_SPEC = importlib.util.spec_from_file_location(
    "atof_package_artifacts", ROOT / "scripts" / "package_artifacts.py"
)
PACKAGER = importlib.util.module_from_spec(PACKAGER_SPEC)
PACKAGER_SPEC.loader.exec_module(PACKAGER)

PACKAGE_FILES = (
    "ATOF-Windows-Setup.exe",
    "ATOF-VSCode.vsix",
    "ATOF-IntelliJ-252.zip",
    "ATOF-IntelliJ-263.zip",
)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def commit_sha():
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        return subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "local-unverified"


def actual_artifact(source, name):
    candidates = sorted(path for path in source.rglob(name) if path.is_file())
    if not candidates:
        raise RuntimeError(f"Required built artifact missing: {name}")
    by_digest = {}
    for candidate in candidates:
        by_digest.setdefault(sha256(candidate), []).append(candidate)
    if len(by_digest) != 1:
        raise RuntimeError(f"Conflicting release artifacts: {name}")
    identical = next(iter(by_digest.values()))
    return identical[0], len(identical)


def validate_artifact(path):
    if path.name == "ATOF-Windows-Setup.exe":
        if path.stat().st_size <= 1024:
            raise RuntimeError("Installer is missing or not a Windows PE executable")
        PACKAGER.verify_windows_installer(path)
    elif path.name == "ATOF-VSCode.vsix":
        PACKAGER.verify_vscode(path)
    elif path.name.startswith("ATOF-IntelliJ-"):
        PACKAGER.verify_intellij(path)


def runtime_metadata(path):
    manifest_path = ("extension/runtime/windows-x64/runtime-manifest.json"
                     if path.name == "ATOF-VSCode.vsix"
                     else "atof-intellij/runtime/windows-x64/runtime-manifest.json")
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read(manifest_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="Directory containing artifacts downloaded from all build jobs")
    parser.add_argument("--output", type=Path, default=ROOT / "package-out/ATOF-Team-Edition")
    parser.add_argument("--version", required=True)
    parser.add_argument("--acceptance", type=Path, required=True,
                        help="Windows installed-runtime acceptance report")
    args = parser.parse_args()
    source, output, acceptance_path = (
        args.source.resolve(), args.output.resolve(), args.acceptance.resolve()
    )
    if output.exists():
        raise RuntimeError("Release staging directory must not already exist")
    if not source.is_dir() or not acceptance_path.is_file():
        raise RuntimeError("Artifact download or acceptance report is missing")

    output.mkdir(parents=True)
    packages, duplicates = {}, {}
    for name in PACKAGE_FILES:
        source_file, identical_copies = actual_artifact(source, name)
        validate_artifact(source_file)
        destination = output / name
        shutil.copy2(source_file, destination)
        packages[name] = sha256(destination)
        duplicates[name] = identical_copies

    acceptance = json.loads(acceptance_path.read_text(encoding="utf-8"))
    if (acceptance.get("schema") != "atof-phase16-acceptance/1"
            or acceptance.get("overall_status") != "PASS"):
        raise RuntimeError("Invalid Windows acceptance report")
    checks = {item["id"]: item for item in acceptance.get("criteria", [])}
    checks["release_artifact_collection"] = {
        "id": "release_artifact_collection",
        "title": "Collect installer, VSIX, IntelliJ 252 and IntelliJ 263 outputs",
        "status": "PASS",
        "evidence": {
            "packages": list(packages),
            "identical_duplicate_copies_collapsed": duplicates,
            "sha256": packages,
        },
    }
    if any(checks.get(name, {}).get("status") != "PASS" for name in (
        "clean_install_no_system_python",
        "alternate_port_discovery",
        "runtime_health_dashboard_mcp",
        "private_user_install_manifest",
        "duplicate_start_prevention",
        "on_off_persistence",
        "phase13_verification",
        "upgrade_preserves_state",
        "failed_upgrade_rollback",
        "uninstall_retains_user_data",
    )):
        raise RuntimeError("Required installed-runtime acceptance criteria did not pass")

    bundled_runtime = {name: runtime_metadata(output / name) for name in
                       ("ATOF-VSCode.vsix", "ATOF-IntelliJ-252.zip", "ATOF-IntelliJ-263.zip")}
    inventories = {tuple(sorted((name, details.get("sha256"))
                                for name, details in value.get("files", {}).items()))
                   for value in bundled_runtime.values()}
    if len(inventories) != 1:
        raise RuntimeError("IDE packages do not contain the same common runtime bundle")
    python_manifests = set()
    for name in ("ATOF-VSCode.vsix", "ATOF-IntelliJ-252.zip", "ATOF-IntelliJ-263.zip"):
        prefix = "extension" if name.endswith(".vsix") else "atof-intellij"
        with zipfile.ZipFile(output / name) as archive:
            python_manifests.add(hashlib.sha256(archive.read(prefix + "/runtime/windows-python-x64/python-manifest.json")).hexdigest())
    if len(python_manifests) != 1:
        raise RuntimeError("IDE packages contain different offline Python bundles")
    python_bundle_sha256 = next(iter(python_manifests))
    runtime_hashes = {value["files"]["ATOF-Runtime.exe"]["sha256"] for value in bundled_runtime.values()}
    authenticode_states = {value.get("authenticode_status") for value in bundled_runtime.values()}
    if not authenticode_states.issubset({"Valid", "NotSigned", "Unknown", "HashMismatch",
            "NotTrusted", "NotSupported", "UnknownError"}):
        raise RuntimeError("Invalid observed signing state")
    signing_status = next(iter(authenticode_states)) if len(authenticode_states) == 1 else "inconsistent"
    release_class = ("unsigned-development" if signing_status == "NotSigned" else
                     "signed-unapproved" if signing_status == "Valid" else "verification-failed")
    production_status = "BLOCKED"

    quick_start = ROOT / "docs" / "TEAM_EDITION_QUICK_START.md"
    if not quick_start.is_file():
        raise RuntimeError("Team Edition quick-start guide is missing")
    shutil.copyfile(quick_start, output / "Quick-Start.md")
    reporting_files = {
        "ATOF-Team-Dashboard.xlsx": ROOT / "packaging" / "ATOF-Team-Dashboard.xlsx",
        "SharePoint-Import-Instructions.md": ROOT / "docs" / "PHASE21_IMPORT_INSTRUCTIONS.md",
        "team-report.schema.json": ROOT / "docs" / "ATOF-team-report.schema.json",
        "sample-report.json": ROOT / "examples" / "team-report-sample.json",
        "Phase-21-Reporting.md": ROOT / "docs" / "UNIVERSAL_PHASE_21_SHAREPOINT_REPORTING.md",
    }
    missing = [name for name, path in reporting_files.items() if not path.is_file()]
    if missing:
        raise RuntimeError("Phase 21 reporting assets are missing: " + ", ".join(missing))
    team_reporting = output / "Team-Reporting"
    team_reporting.mkdir()
    for name, source_file in reporting_files.items():
        shutil.copy2(source_file, team_reporting / name)
    reporting_checksums = {name: sha256(team_reporting / name) for name in reporting_files}
    (output / "Release-Notes.md").write_text(
        f"# ATOF Team Edition {args.version}\n\nIncludes the self-contained "
        "loopback-only runtime. Package signing status is in BUILD-INFO.json.\n",
        encoding="utf-8",
    )
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in packages.items())
        + "".join(f"{digest}  Team-Reporting/{name}\n" for name, digest in reporting_checksums.items()),
        encoding="utf-8",
    )
    version_manifest = {
        "release_version": args.version,
        "build_date": datetime.now(timezone.utc).isoformat(),
        "git_commit_sha": commit_sha(),
        "supported_operating_systems": ["Windows x64"],
        "supported_ide_versions": ["VS Code 1.105+", "IntelliJ 252.*", "IntelliJ 263.*"],
        "package_filenames": list(packages),
        "package_checksums": packages,
        "team_reporting_checksums": reporting_checksums,
        "signing_status": signing_status,
        "release_class": release_class,
        "production_status": production_status,
        "runtime_sha256": next(iter(runtime_hashes)),
        "python_bundle_manifest_sha256": python_bundle_sha256,
        "python_runtime_status": "REQUIRES_SEPARATE_ORGANIZATIONAL_APPROVAL",
        "minimum_compatible_runtime_version": args.version,
    }
    (output / "version.json").write_text(
        json.dumps(version_manifest, indent=2) + "\n", encoding="utf-8"
    )
    build_info = {
        "release_version": args.version,
        "git_commit_sha": version_manifest["git_commit_sha"],
        "workflow_run": os.environ.get("GITHUB_RUN_ID"),
        "signing_status": signing_status,
        "release_class": release_class,
        "production_status": production_status,
        "package_checksums": packages,
        "team_reporting_checksums": reporting_checksums,
        "runtime_acceptance": acceptance.get("overall_status"),
    }
    (output / "BUILD-INFO.json").write_text(
        json.dumps(build_info, indent=2) + "\n", encoding="utf-8"
    )
    consolidated = {
        "schema": "atof-phase16-acceptance/1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS",
        "phase22_production_status": production_status,
        "phase22_signing_status": signing_status,
        "phase22_runtime_bundle_consistency": "PASS",
        "phase22_live_installation_acceptance": "NOT_TESTED",
        "python_runtime_package_integrity": "PASS",
        "python_runtime_organization_approval": "NOT_VERIFIED",
        "python_runtime_live_ide_acceptance": "NOT_TESTED",
        "criteria": list(checks.values()),
        "live_ai_agent_verification": {
            "status": "NOT_TESTED",
            "evidence": "No live agent session was authorized or required by CI.",
        },
        "provider_savings_verification": {
            "status": "NOT_TESTED",
            "evidence": "No paid provider calls or provider usage receipts are used in CI.",
        },
    }
    (output / "Verification-Report.json").write_text(
        json.dumps(consolidated, indent=2) + "\n", encoding="utf-8"
    )

    # SharePoint-ready layout. Keep the historic top-level files as a simple
    # download surface while also publishing an immutable version directory.
    release_root = output / "Releases" / args.version
    release_root.mkdir(parents=True)
    for name in (*PACKAGE_FILES, "Quick-Start.md", "Release-Notes.md", "version.json",
                 "SHA256SUMS.txt", "BUILD-INFO.json", "Verification-Report.json"):
        shutil.copy2(output / name, release_root / name)
    documentation = output / "Documentation"
    documentation.mkdir()
    for name in ("UNIVERSAL_PHASE_22_SELF_CONTAINED_DISTRIBUTION.md",
                 "UNIVERSAL_PHASE_21_SHAREPOINT_REPORTING.md",
                 "PHASE21_IMPORT_INSTRUCTIONS.md", "APPROVED_PYTHON_RUNTIME.md"):
        source_doc = ROOT / "docs" / name
        if source_doc.is_file():
            shutil.copy2(source_doc, documentation / name)
    notes = output / "Release-Notes"
    notes.mkdir()
    shutil.copy2(output / "Release-Notes.md", notes / f"{args.version}.md")
    dashboard = output / "Team-Dashboard"
    dashboard.mkdir()
    for name in ("ATOF-Team-Dashboard.xlsx", "team-report.schema.json", "sample-report.json",
                 "SharePoint-Import-Instructions.md"):
        shutil.copy2(team_reporting / name, dashboard / name)
    latest = output / "Latest"
    latest.mkdir()
    (latest / "version.json").write_text(json.dumps({
        "release_version": args.version,
        "release_manifest": f"../Releases/{args.version}/version.json",
        "production_status": production_status,
        "signing_status": signing_status,
    }, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
