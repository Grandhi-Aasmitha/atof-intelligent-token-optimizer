"""Collect same-commit, tested IDE and offline Python artifacts for SharePoint."""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path
import tomllib
from create_phase16_release import ROOT, PACKAGER, sha256, commit_sha

PACKAGES = {
    "ATOF-Core-Windows": "ATOF-Core-Windows.zip",
    "ATOF-VSCode": "ATOF-VSCode.vsix",
    "ATOF-IntelliJ": "ATOF-IntelliJ-252.zip",
    "ATOF-IntelliJ-263": "ATOF-IntelliJ-263.zip",
}
DOCS = {
    "START-HERE.md": "SHAREPOINT_QUICK_START.md",
    "Console-Validation.md": "CONSOLE_VALIDATION_RUNBOOK.md",
    "Toggle-Troubleshooting.md": "TOGGLE_VALIDATION.md",
    "Approved-Python-Setup.md": "APPROVED_PYTHON_RUNTIME.md",
}


def verify_core(path, version):
    scripts = {"install_atof.cmd", "run_atof.cmd", "stop_atof.cmd",
               "uninstall_atof.cmd", "README.txt", "check_core_upgrade.py"}
    with zipfile.ZipFile(path) as archive:
        names = PACKAGER.inspect_archive(archive)
        wheels = {n for n in names if n.startswith("wheelhouse/") and n.endswith(".whl")
                  and n.count("/") == 1}
        if names != scripts | wheels or len(wheels) < 2:
            raise ValueError("Unexpected Core Windows archive inventory")
        own = PACKAGER.only(n for n in wheels if n.startswith("wheelhouse/atof_intelligent_token_optimizer-"))
        if not own.startswith(f"wheelhouse/atof_intelligent_token_optimizer-{version}-"):
            raise ValueError("Core runtime version mismatch")
        import io
        with zipfile.ZipFile(io.BytesIO(archive.read(own))) as wheel:
            entries = PACKAGER.inspect_archive(wheel)
            if not {"atof/runtime.py", "atof/control.py", "atof/api/__init__.py",
                    "atof/catalog/features.json"}.issubset(entries):
                raise ValueError("Core engine wheel is incomplete")


def assemble(source, output, *, commit, version):
    if output.exists():
        raise ValueError("SharePoint output already exists")
    checked = {}
    python_digests = set()
    embedded_digests = set()
    for job, name in PACKAGES.items():
        directory = source / job
        path = directory / name
        info = json.loads((directory / "BUILD-INFO.json").read_text(encoding="utf-8"))
        digest = sha256(path)
        if (info.get("package") != name or info.get("commit") != commit
                or info.get("sha256") != digest):
            raise ValueError(f"Artifact provenance or integrity mismatch: {name}")
        if job == "ATOF-Core-Windows":
            verify_core(path, version)
        else:
            if job == "ATOF-VSCode":
                PACKAGER.verify_vscode(path)
                prefix = "extension"
            else:
                PACKAGER.verify_intellij(path)
                prefix = "atof-intellij"
            with zipfile.ZipFile(path) as archive:
                python_digests.add(hashlib.sha256(archive.read(
                    prefix + "/runtime/windows-python-x64/python-manifest.json")).hexdigest())
                embedded_digests.add(PACKAGER.verify_embedded_bundle(archive,PACKAGER.inspect_archive(archive),prefix+"/runtime/"))
        checked[name] = (path, digest)
    if len(python_digests) != 1:
        raise ValueError("IDE packages have inconsistent Python bundle manifests")

    if len(embedded_digests)!=1:
        raise ValueError("IDE packages have inconsistent embedded runtime manifests")
    embedded_digest=next(iter(embedded_digests))
    output.mkdir(parents=True)
    for name, (path, _) in checked.items():
        shutil.copy2(path, output / name)
    for name, doc in DOCS.items():
        shutil.copy2(ROOT / "docs" / doc, output / name)
    metadata = {
        "schema": "atof-sharepoint-release/1", "version": version,
        "git_commit_sha": commit, "package_checksums": {n: d for n, (_, d) in checked.items()},
        "python_bundle_manifest_sha256": next(iter(python_digests)),
        "embedded_bundle_manifest_sha256": embedded_digest,
        "distribution_approval": "NOT_VERIFIED",
        "live_agent_consumption": "NOT_TESTED",
        "provider_savings": "NOT_TESTED",
        "runtime": "Existing authorized Python 3.11 x64 Core Windows or approved bundled runtime",
        "standalone_installer_included": False,
        "dashboard_workbook_included": False,
    }
    (output / "BUILD-INFO.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    (output / "SHA256SUMS.txt").write_text("".join(
        f"{sha256(p)}  {p.name}\n" for p in sorted(output.iterdir()) if p.is_file()), encoding="utf-8")
    print(f"Collected {len(checked)} verified same-commit packages in {output}")
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assemble(args.source, args.output, commit=commit_sha(), version=version)
