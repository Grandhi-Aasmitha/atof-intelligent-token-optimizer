import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest
from test_phase16_release import make_release_input, write_zip

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from create_sharepoint_bundle import assemble, PACKAGES
finally:
    sys.path.pop(0)


def fixture(source):
    make_release_input(source)
    for artifact, old, name in (
        ("ATOF-VSCode", "vscode", "ATOF-VSCode.vsix"),
        ("ATOF-IntelliJ", "intellij-252", "ATOF-IntelliJ-252.zip"),
        ("ATOF-IntelliJ-263", "intellij-263", "ATOF-IntelliJ-263.zip"),
    ):
        directory = source / artifact
        directory.mkdir()
        (source / old / name).rename(directory / name)
    own = io.BytesIO()
    with zipfile.ZipFile(own, "w") as wheel:
        for name in ("atof/runtime.py", "atof/control.py", "atof/api/__init__.py", "atof/catalog/features.json"):
            wheel.writestr(name, "fixture")
    write_zip(source / "ATOF-Core-Windows/ATOF-Core-Windows.zip", {
        **{name: "fixture" for name in ("install_atof.cmd", "run_atof.cmd", "stop_atof.cmd", "uninstall_atof.cmd", "README.txt", "check_core_upgrade.py")},
        "wheelhouse/atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl": own.getvalue(),
        "wheelhouse/dependency-1-py3-none-any.whl": b"fixture",
    })
    for artifact, name in PACKAGES.items():
        folder = source / artifact
        (folder / "BUILD-INFO.json").write_text(json.dumps({
            "package": name, "commit": "tested-sha",
            "sha256": hashlib.sha256((folder / name).read_bytes()).hexdigest(),
        }), encoding="utf-8")


def test_single_folder_contains_only_requested_packages_and_docs(tmp_path):
    source = tmp_path / "input"
    fixture(source)
    output = tmp_path / "ATOF-SharePoint"
    meta = assemble(source, output, commit="tested-sha", version="0.18.0")
    assert set(p.name for p in output.iterdir()) == set(PACKAGES.values()) | {
        "START-HERE.md", "Console-Validation.md", "Toggle-Troubleshooting.md",
        "Approved-Python-Setup.md", "BUILD-INFO.json", "SHA256SUMS.txt"}
    assert meta["distribution_approval"] == "NOT_VERIFIED"
    assert meta["provider_savings"] == "NOT_TESTED"
    for line in (output / "SHA256SUMS.txt").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((output / name).read_bytes()).hexdigest() == digest


def test_refuses_mixed_commits_and_changed_artifacts(tmp_path):
    source = tmp_path / "input"
    fixture(source)
    output = tmp_path / "ATOF-SharePoint"
    with pytest.raises(ValueError, match="provenance"):
        assemble(source, output, commit="different-sha", version="0.18.0")
    assert not output.exists()
    (source / "ATOF-Core-Windows/ATOF-Core-Windows.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        assemble(source, output, commit="tested-sha", version="0.18.0")
    assert not output.exists()
