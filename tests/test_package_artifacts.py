import hashlib
import importlib.util
import io
import json
from pathlib import Path
import zipfile
import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("package_artifacts",ROOT/"scripts/package_artifacts.py")
pack=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pack)


def archive(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path,"w") as z:
        for name,data in entries.items():
            z.writestr(name,data)


RUNTIME=b"synthetic runtime bytes"
RUNTIME_FILES={"ATOF-Runtime.exe":RUNTIME,"atof/catalog/features.json":b"registry",
    "atof/ui/browser.html":b"browser","atof/ui/browser.js":b"script",
    "atof/ui/dashboard.html":b"dashboard"}
RUNTIME_MANIFEST=json.dumps({"schema":"atof-runtime-distribution/1","runtime_version":"0.18.0",
    "operating_system":"windows","architecture":"x64",
    "files":{name:{"sha256":hashlib.sha256(data).hexdigest(),"size":len(data)}
             for name,data in RUNTIME_FILES.items()},
    "authenticode_status":"NotSigned","publisher":None,"release_class":"unsigned-development",
    "production_status":"BLOCKED"})


def python_fixture(prefix):
    entries = {"bootstrap.py": b"fixture", "wheelhouse/atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl": b"wheel"}
    manifest = {"schema":"atof-python-bundle/1","runtime_version":"0.18.0","python":"3.11","architecture":"windows-x64",
                "files":{n:{"sha256":hashlib.sha256(b).hexdigest(),"size":len(b)} for n,b in entries.items()}}
    return {**{prefix+n:b for n,b in entries.items()},prefix+"python-manifest.json":json.dumps(manifest)}


def test_browser_build_and_digest(tmp_path,monkeypatch):
    import shutil
    shutil.copytree(ROOT/"ide/browser",tmp_path/"ide/browser")
    monkeypatch.setenv("GITHUB_SHA","test-commit")
    path=pack.stage("browser",tmp_path)
    assert path.name=="ATOF-Browser.zip"
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist())=={"manifest.json","popup.html","popup.js","README.md"}
    info=json.loads((path.parent/"BUILD-INFO.json").read_text())
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    assert info["sha256"]==digest and info["commit"]=="test-commit"
    assert info["runtime_integration_verified"] is False
    assert (path.parent/"SHA256SUMS.txt").read_text().strip()==f"{digest}  {path.name}"
    with pytest.raises(ValueError,match="staging must be empty"):
        pack.stage("browser",tmp_path)


def test_browser_rejects_permission_escalation(tmp_path):
    source=tmp_path/"ide/browser"
    source.mkdir(parents=True)
    (source/"manifest.json").write_text(json.dumps({"manifest_version":3,"host_permissions":["<all_urls>"]}))
    with pytest.raises(ValueError,match="Unexpected browser permissions"):
        pack.stage("browser",tmp_path)


def test_intellij_rejects_source_zip_and_accepts_expected_archive_shape(tmp_path):
    path=tmp_path/"ide/intellij/target/atof-intellij-0.9.1-plugin.zip"
    archive(path,{"src/main/java/Control.java":"source only"})
    with pytest.raises(ValueError,match="plugin JAR not found"):
        pack.stage("intellij",tmp_path)
    jar=io.BytesIO()
    with zipfile.ZipFile(jar,"w") as z:
        z.writestr("META-INF/plugin.xml","<idea-plugin><id>dev.atof.intellij.selection</id></idea-plugin>")
        # This tests archive structure only, not Java compilation.
        z.writestr("dev/atof/AtofToolWindowFactory.class",b"fixture")
    prefix="atof-intellij/runtime/windows-x64/"
    archive(path,{"atof/lib/plugin.jar":jar.getvalue(),
                  prefix:b"",
                  **{prefix+name:data for name,data in RUNTIME_FILES.items()},
                  prefix+"runtime-manifest.json":RUNTIME_MANIFEST,
                  **python_fixture("atof-intellij/runtime/windows-python-x64/")})
    staged=pack.stage("intellij",tmp_path)
    assert staged.name=="ATOF-IntelliJ-252.zip"
    assert staged.read_bytes()==path.read_bytes()


def test_reject_unsafe_paths(tmp_path):
    path=tmp_path/"unsafe.zip"
    archive(path,{"../escape":"bad"})
    with zipfile.ZipFile(path) as z:
        with pytest.raises(ValueError,match="Unsafe archive path"):
            pack.inspect_archive(z)


def test_runtime_integrity_manifest_rejects_tampered_executable():
    with pytest.raises(ValueError, match="integrity check failed"):
        pack.verify_bundled_runtime({**RUNTIME_FILES,"ATOF-Runtime.exe":RUNTIME+b"changed"}, RUNTIME_MANIFEST)


def test_vscode_archive_structure(tmp_path):
    path=tmp_path/"ide/vscode/ATOF-VSCode.vsix"
    archive(path,{"extension/package.json":"{}"})
    with pytest.raises(ValueError,match="runtime files missing"):
        pack.stage("vscode",tmp_path)
    version=json.loads((ROOT/"ide/vscode/package.json").read_text())["version"]
    prefix="extension/runtime/windows-x64/"
    archive(path,{"extension/package.json":json.dumps({"name":"atof-selection-optimizer","publisher":"atof-local","version":version,"engines":{"vscode":"^1.106.0"}}),
                  "extension.vsixmanifest":"fixture","[Content_Types].xml":"fixture",
                  "extension/extension.js":"fixture","extension/client.js":"fixture","extension/owned.js":"fixture",
                  "extension/control-center.js":"fixture","extension/quick-controls.js":"fixture","extension/quick-webview.js":"fixture","extension/resources/atof.svg":"fixture",
                  **{prefix+name:data for name,data in RUNTIME_FILES.items()},
                  prefix+"runtime-manifest.json":RUNTIME_MANIFEST,
                  **python_fixture("extension/runtime/windows-python-x64/")})
    assert pack.stage("vscode",tmp_path).read_bytes()==path.read_bytes()


def test_core_bundle_requires_phase11_acceptance_module(tmp_path):
    import shutil

    required = {
        "atof/api/__init__.py", "atof/api/api.py", "atof/ui/dashboard.html",
        "atof/ui/browser.js", "atof/catalog/features.json", "atof/runtime.py",
        "atof/native_hook.py", "atof/delivery_receipts.py", "atof/intellij_guidance.py",
        "atof/verify_features.py", "atof/core/service.py",
    }
    wheelhouse = tmp_path / "package-staging/wheelhouse"
    wheelhouse.mkdir(parents=True)
    archive(wheelhouse / "atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl",
            {**{name: "fixture" for name in required},
             "atof/phase11_acceptance.py": "fixture"})
    (wheelhouse / "dependency-1.0-py3-none-any.whl").write_text("fixture")
    windows = tmp_path / "packaging/windows"
    windows.mkdir(parents=True)
    for name in ("install_atof.cmd", "run_atof.cmd", "stop_atof.cmd",
                 "uninstall_atof.cmd", "README.txt", "check_core_upgrade.py"):
        shutil.copy(ROOT / "packaging/windows" / name, windows / name)
    result = pack.stage("core", tmp_path)
    assert result.name == "ATOF-Core-Windows.zip"

    broken = tmp_path / "broken"
    bad_wheelhouse = broken / "package-staging/wheelhouse"
    bad_wheelhouse.mkdir(parents=True)
    archive(bad_wheelhouse / "atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl",
            {name: "fixture" for name in required})
    (bad_wheelhouse / "dependency-1.0-py3-none-any.whl").write_text("fixture")
    bad_windows = broken / "packaging/windows"
    bad_windows.mkdir(parents=True)
    for name in ("install_atof.cmd", "run_atof.cmd", "stop_atof.cmd",
                 "uninstall_atof.cmd", "README.txt", "check_core_upgrade.py"):
        shutil.copy(ROOT / "packaging/windows" / name, bad_windows / name)
    with pytest.raises(ValueError, match="Engine wheel missing runtime files"):
        pack.stage("core", broken)


def test_installer_rejects_missing_or_fake_output(tmp_path):
    with pytest.raises(ValueError, match="Real Windows installer not found"):
        pack.stage("installer", tmp_path)
    source = tmp_path / "package-out/installer/ATOF-Windows-Setup.exe"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"MZ" + b"\0" * 2048)
    with pytest.raises(ValueError, match="Invalid Windows executable header offset"):
        pack.stage("installer", tmp_path)
    image = bytearray(b"MZ" + b"\0" * 2046)
    image[0x3C:0x40] = (0x80).to_bytes(4, "little")
    image[0x80:0x86] = b"PE\0\0\x4c\x01"
    source.write_bytes(image)
    result = pack.stage("installer", tmp_path)
    assert result.name == "ATOF-Windows-Setup.exe"
