"""Create a SharePoint-ready bundle from artifacts that actually exist."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commit_sha():
    try:
        return subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "local-unverified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "package-out")
    parser.add_argument("--output", type=Path, default=ROOT / "package-out/ATOF-Team-Edition")
    parser.add_argument("--version", default="0.17.0")
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if output.exists():
        raise RuntimeError("Release staging directory must not already exist")
    output.mkdir(parents=True)
    filenames = []
    for name in (
        "ATOF-Windows-Setup.exe",
        "ATOF-VSCode.vsix",
        "ATOF-IntelliJ-252.zip",
        "ATOF-IntelliJ-263.zip",
    ):
        priorities = (
            output / name,
            source / "ATOF-Team-Edition" / name,
            source / "installer-staged" / name,
            source / "installer" / name,
            source / "vscode" / name,
            source / "intellij" / name,
        )
        candidates = [p for p in priorities if p.is_file()]
        if not candidates:
            candidates = list(source.rglob(name))
        if candidates:
            if len(candidates) != 1:
                raise RuntimeError(f"Ambiguous release artifact: {name}")
            shutil.copy2(candidates[0], output / name)
            filenames.append(name)
    (output / "Quick-Start.md").write_text(
        "# ATOF Team Edition\n\nRun ATOF-Windows-Setup.exe once. "
        "Install the VS Code or IntelliJ package. Open the dashboard at "
        "http://127.0.0.1:8080/dashboard. No system Python or daily terminal "
        "commands are required.\n",
        encoding="utf-8",
    )
    (output / "Release-Notes.md").write_text(
        f"# ATOF Team Edition {args.version}\n\n"
        "Includes the managed loopback-only ATOF runtime. "
        "Signing status is recorded in BUILD-INFO.json.\n",
        encoding="utf-8",
    )
    checksums = [(sha256(output / name), name) for name in filenames]
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{digest}  {name}\n" for digest, name in checksums),
        encoding="utf-8",
    )
    signing = os.environ.get("ATOF_SIGNING_STATUS", "unsigned")
    commit = os.environ.get("GITHUB_SHA") or commit_sha()
    manifest = {
        "release_version": args.version,
        "build_date": datetime.now(timezone.utc).isoformat(),
        "git_commit_sha": commit,
        "supported_operating_systems": ["Windows x64"],
        "supported_ide_versions": ["VS Code 1.95+", "IntelliJ 252.*", "IntelliJ 263.*"],
        "package_filenames": filenames,
        "package_checksums": {name: sha256(output / name) for name in filenames},
        "signing_status": signing,
        "minimum_compatible_runtime_version": "0.17.0",
    }
    (output / "BUILD-INFO.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    verification = {
        "status": "pending",
        "installed_runtime_verified": False,
        "live_ai_agent_verified": False,
        "provider_savings_verified": False,
        "note": "Source and automation success do not prove clean-machine installation or provider savings.",
    }
    (output / "Verification-Report.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
