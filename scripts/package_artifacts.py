"""Stage actual build outputs, validate archive shape and write SHA-256 metadata.

No compilation, downloads, provider calls or credentials. Fail instead of
substituting source ZIPs for compiled plugins. Run from any directory.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def only(paths):
    paths = sorted(paths)
    require(len(paths) == 1, f"Expected exactly one build output, got {len(paths)}")
    return paths[0]


def inspect_archive(archive):
    names = archive.namelist()
    require(bool(names) and len(set(names)) == len(names), "Empty or duplicate archive entries")
    for name in names:
        p = PurePosixPath(name)
        require(not p.is_absolute() and ".." not in p.parts and "\\" not in name
                and ":" not in name, "Unsafe archive path")
    require(archive.testzip() is None, "Archive integrity check failed")
    return set(names)


def verify_intellij(path):
    with zipfile.ZipFile(path) as outer:
        names = inspect_archive(outer)
        matches = 0
        for name in sorted(n for n in names if n.endswith(".jar") and "/lib/" in n):
            with zipfile.ZipFile(io.BytesIO(outer.read(name))) as jar:
                if "META-INF/plugin.xml" not in jar.namelist():
                    continue
                root = ET.fromstring(jar.read("META-INF/plugin.xml"))
                if root.findtext("id") == "dev.atof.intellij.selection":
                    require("dev/atof/AtofToolWindowFactory.class" in jar.namelist(), "Compiled IntelliJ view missing")
                    matches += 1
        require(matches == 1, "ATOF IntelliJ plugin JAR not found")
        require({"atof-intellij/runtime/windows-x64/ATOF-Runtime.exe",
                 "atof-intellij/runtime/windows-x64/runtime-manifest.json"}.issubset(names),
                "Self-contained IntelliJ runtime missing")
        prefix = "atof-intellij/runtime/windows-x64/"
        bundle = {name[len(prefix):]: outer.read(name) for name in names
                  if name.startswith(prefix) and not name.endswith("/")
                  and name != prefix + "runtime-manifest.json"}
        verify_bundled_runtime(bundle, outer.read(prefix + "runtime-manifest.json"))
        verify_python_bundle(outer, names, "atof-intellij/runtime/windows-python-x64/")
        verify_embedded_bundle(outer,names,"atof-intellij/runtime/")


def verify_vscode(path):
    with zipfile.ZipFile(path) as z:
        names = inspect_archive(z)
        required = {"extension.vsixmanifest", "[Content_Types].xml",
                    "extension/package.json", "extension/extension.js",
                    "extension/client.js", "extension/owned.js",
                    "extension/control-center.js", "extension/quick-controls.js", "extension/quick-webview.js", "extension/resources/atof.svg"}
        require(required.issubset(names), "VSIX runtime files missing")
        pkg = json.loads(z.read("extension/package.json"))
        require(pkg["name"] == "atof-selection-optimizer" and pkg["publisher"] == "atof-local",
                "Wrong VSIX extension identity")
        require(pkg.get("version") == __import__("tomllib").loads(
            (ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
            "VS Code and packaged runtime versions differ")
        require(pkg.get("engines", {}).get("vscode") == "^1.106.0",
                "Unexpected VS Code engine compatibility declaration")
        require({"extension/runtime/windows-x64/ATOF-Runtime.exe",
                 "extension/runtime/windows-x64/runtime-manifest.json"}.issubset(names),
                "Self-contained VSIX runtime missing")
        prefix = "extension/runtime/windows-x64/"
        bundle = {name[len(prefix):]: z.read(name) for name in names
                  if name.startswith(prefix) and not name.endswith("/")
                  and name != prefix + "runtime-manifest.json"}
        verify_bundled_runtime(bundle, z.read(prefix + "runtime-manifest.json"))
        verify_python_bundle(z, names, "extension/runtime/windows-python-x64/")
        verify_embedded_bundle(z,names,"extension/runtime/")


def verify_embedded_bundle(archive,names,runtime_prefix):
    prefix=runtime_prefix+"windows-embedded-x64/"
    manifest_name=prefix+"embedded-manifest.json"
    if manifest_name not in names:
        require(os.getenv("ATOF_REQUIRE_EMBEDDED")!="1","Embedded runtime missing")
        return None
    raw=archive.read(manifest_name)
    require(len(raw)<=4*1024*1024,"Embedded manifest too large")
    m=json.loads(raw)
    expected=__import__("tomllib").loads((ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    require(m.get("schema")=="atof-embedded-python/1" and m.get("runtime_version")==expected
            and m.get("architecture")=="windows-x64" and m.get("python")=="3.14.11",
            "Embedded runtime compatibility mismatch")
    required={"venv/Scripts/python.exe","venv/Scripts/python314.dll","venv/Scripts/python314.zip",
              "venv/Scripts/python314._pth","venv/Lib/site-packages/atof/runtime.py",
              "venv/Lib/site-packages/atof/embedded_runtime.py"}
    entries=m.get("files")
    payload=prefix+"embedded-payload.zip"
    actual={n for n in names if n.startswith(prefix) and not n.endswith("/")}
    require(actual=={manifest_name,payload},"Embedded IDE archive inventory mismatch")
    require(isinstance(entries,dict) and required.issubset(entries),"Embedded required files missing")
    with zipfile.ZipFile(io.BytesIO(archive.read(payload))) as inner:
        names_inner=inspect_archive(inner)
        require(names_inner==set(entries)|{"embedded-manifest.json"},"Embedded payload inventory mismatch")
        require(inner.read("embedded-manifest.json")==raw,"Embedded manifest differs inside archive")
        total=0
        for name,metadata in entries.items():
            data=inner.read(name);total+=len(data)
            require(total<=512*1024*1024 and metadata.get("size")==len(data)
                    and metadata.get("sha256")==hashlib.sha256(data).hexdigest(),"Embedded runtime checksum failed: "+name)
    setup=runtime_prefix+"embedded_setup.ps1"
    require(setup in names and archive.read(setup)==(ROOT/"packaging/windows/embedded_setup.ps1").read_bytes(),
            "Embedded setup entrypoint missing or changed")
    return hashlib.sha256(raw).hexdigest()


def verify_python_bundle(archive, names, prefix):
    manifest_name = prefix + "python-manifest.json"
    require(manifest_name in names, "Offline Python runtime manifest missing")
    m = json.loads(archive.read(manifest_name))
    expected = __import__("tomllib").loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    require(m.get("schema") == "atof-python-bundle/1" and m.get("runtime_version") == expected
            and m.get("python") == "3.11" and m.get("architecture") == "windows-x64",
            "Offline Python bundle compatibility mismatch")
    entries = m.get("files")
    actual = {n[len(prefix):] for n in names if n.startswith(prefix) and not n.endswith("/") and n != manifest_name}
    require(isinstance(entries, dict) and set(entries) == actual and "bootstrap.py" in actual
            and any(n.startswith("wheelhouse/atof_intelligent_token_optimizer-") and n.endswith(".whl") for n in actual),
            "Offline Python bundle file list mismatch")
    for name, metadata in entries.items():
        data = archive.read(prefix + name)
        require(metadata.get("size") == len(data) and metadata.get("sha256") == hashlib.sha256(data).hexdigest(),
                "Offline Python bundle integrity failed: " + name)


def verify_bundled_runtime(files, raw_manifest):
    try:
        manifest = json.loads(raw_manifest)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid runtime integrity manifest") from exc
    require(manifest.get("schema") == "atof-runtime-distribution/1"
            and manifest.get("operating_system") == "windows"
            and manifest.get("architecture") == "x64", "Unsupported runtime bundle metadata")
    expected_version = __import__("tomllib").loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]
    require(manifest.get("runtime_version") == expected_version,
            "Bundled runtime version does not match the Team Edition")
    entries = manifest.get("files")
    require(isinstance(entries, dict) and set(entries) == set(files)
            and "ATOF-Runtime.exe" in entries, "Runtime bundle file list does not match manifest")
    for name, content in files.items():
        entry = entries[name]
        require(isinstance(entry, dict)
                and entry.get("sha256") == hashlib.sha256(content).hexdigest()
                and entry.get("size") == len(content),
                f"Bundled runtime integrity check failed: {name}")
    require(manifest.get("authenticode_status") in ("Valid", "NotSigned", "Unknown", "HashMismatch", "NotTrusted", "NotSupported", "UnknownError"),
            "Runtime signing status is not an observed Authenticode result")


def verify_windows_installer(path):
    with path.open("rb") as stream:
        header = stream.read(64)
        require(len(header) == 64 and header[:2] == b"MZ", "Installer is not a Windows executable")
        offset = struct.unpack_from("<I", header, 0x3C)[0]
        require(64 <= offset <= 16 * 1024 * 1024, "Invalid Windows executable header offset")
        stream.seek(offset)
        signature = stream.read(6)
    require(len(signature) == 6 and signature[:4] == b"PE\0\0",
            "Installer is not a valid PE image")
    machine = struct.unpack_from("<H", signature, 4)[0]
    require(machine in (0x014C, 0x8664), "Installer PE architecture is unsupported")


def zip_files(target, files):
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for source, name in sorted(files, key=lambda x: x[1]):
            require(source.is_file() and not source.is_symlink(), f"Missing or nonregular input: {source.name}")
            z.write(source, name)
    with zipfile.ZipFile(target) as z:
        inspect_archive(z)


def stage(kind, root=ROOT):
    output = root / "package-out" / ("installer-staged" if kind == "installer" else kind)
    output.mkdir(parents=True, exist_ok=True)
    require(not any(output.iterdir()), "Artifact staging must be empty")
    if kind in ("intellij", "intellij-263"):
        source = only((root / "ide/intellij/target").glob("*-plugin.zip"))
        verify_intellij(source)
        branch = "263" if kind == "intellij-263" else "252"
        target = output / f"ATOF-IntelliJ-{branch}.zip"
        shutil.copyfile(source, target)
    elif kind == "vscode":
        source = root / "ide/vscode/ATOF-VSCode.vsix"
        verify_vscode(source)
        target = output / "ATOF-VSCode.vsix"
        shutil.copyfile(source, target)
    elif kind == "eclipse":
        source = root / "ide/eclipse/dev.atof.eclipse.repository/target/repository"
        require(any((source / n).is_file() for n in ("content.jar", "content.xml", "content.xml.xz")), "Missing p2 content metadata")
        require(any((source / n).is_file() for n in ("artifacts.jar", "artifacts.xml", "artifacts.xml.xz")), "Missing p2 artifact metadata")
        plugin = only((source / "plugins").glob("dev.atof.eclipse_*.jar"))
        with zipfile.ZipFile(plugin) as jar:
            names = inspect_archive(jar)
            require({"META-INF/MANIFEST.MF", "plugin.xml", "dev/atof/eclipse/ControlView.class"}.issubset(names), "Compiled Eclipse plugin missing")
        require(any((source / "features").glob("dev.atof.eclipse.feature_*.jar")), "Eclipse feature missing")
        target = output / "ATOF-Eclipse.zip"
        zip_files(target, [(p, p.relative_to(source).as_posix()) for p in source.rglob("*") if p.is_file()])
    elif kind == "browser":
        source = root / "ide/browser"
        manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
        require(manifest.get("manifest_version") == 3, "Expected Manifest V3")
        require(not any(manifest.get(k) for k in ("permissions","optional_permissions","host_permissions",
                    "optional_host_permissions","content_scripts","background","externally_connectable",
                    "web_accessible_resources")), "Unexpected browser permissions")
        require(manifest.get("action",{}).get("default_popup")=="popup.html", "Unexpected popup")
        target = output / "ATOF-Browser.zip"
        zip_files(target, [(source / n, n) for n in ("manifest.json","popup.html","popup.js","README.md")])
    elif kind == "core":
        source = root / "package-staging/wheelhouse"
        wheels = sorted(source.glob("*.whl"))
        own = only(p for p in wheels if p.name.startswith("atof_intelligent_token_optimizer-"))
        with zipfile.ZipFile(own) as z:
            names = inspect_archive(z)
            require({"atof/api/__init__.py","atof/api/api.py","atof/ui/dashboard.html","atof/ui/browser.js","atof/catalog/features.json","atof/runtime.py","atof/native_hook.py","atof/delivery_receipts.py","atof/intellij_guidance.py","atof/verify_features.py","atof/phase11_acceptance.py","atof/core/service.py"}.issubset(names), "Engine wheel missing runtime files")
        require(len(wheels)>1, "Dependency wheels missing")
        target = output / "ATOF-Core-Windows.zip"
        zip_files(target, [(p, "wheelhouse/"+p.name) for p in wheels]+
                  [(root/"packaging/windows"/n,n) for n in ("install_atof.cmd","run_atof.cmd","stop_atof.cmd","uninstall_atof.cmd","README.txt","check_core_upgrade.py")])
    elif kind == "installer":
        source = root / "package-out/installer/ATOF-Windows-Setup.exe"
        require(source.is_file() and source.stat().st_size > 1024, "Real Windows installer not found")
        verify_windows_installer(source)
        target = output / "ATOF-Windows-Setup.exe"
        if source.resolve()!=target.resolve():
            shutil.copyfile(source, target)
    else:
        raise ValueError("Unknown package")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (output/"SHA256SUMS.txt").write_text(f"{digest}  {target.name}\n",encoding="utf-8")
    (output/"BUILD-INFO.json").write_text(json.dumps({
        "package":target.name, "commit":os.getenv("GITHUB_SHA","local-unverified"),
        "workflow_run":os.getenv("GITHUB_RUN_ID"), "sha256":digest,
        "runtime_integration_verified":False,
    },indent=2)+"\n",encoding="utf-8")
    print(f"Staged {target.name}: {digest}")
    return target


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=["intellij","intellij-263","vscode","eclipse","browser","core","installer"])
    stage(parser.parse_args().kind)
