"""Build the standalone ATOF Windows runtime with PyInstaller."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import os


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "packaging/windows/runtime")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    env = {**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")}
    spec = ROOT / "packaging/windows/atof_runtime.spec"
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--distpath", str(output), str(spec),
    ], cwd=ROOT, env=env, check=True)
    built = output / "ATOF-Runtime.exe"
    if not built.is_file():
        raise RuntimeError("PyInstaller did not produce ATOF-Runtime.exe")
    # These resources are also staged beside the executable because the frozen
    # engine resolves its feature registry and dashboard through package paths.
    for relative in ("catalog/features.json", "ui/browser.html", "ui/browser.js",
                     "ui/dashboard.html"):
        source = ROOT / "src" / "atof" / relative
        destination = output / "atof" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    signature = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         "(Get-AuthenticodeSignature -LiteralPath $args[0]).Status.ToString()",
         str(built)], capture_output=True, text=True, check=False,
    )
    status = signature.stdout.strip() if signature.returncode == 0 else "Unknown"
    publisher = None
    publisher_thumbprint = None
    if status == "Valid":
        subject = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-AuthenticodeSignature -LiteralPath $args[0]).SignerCertificate.Subject",
             str(built)], capture_output=True, text=True, check=False,
        )
        publisher = subject.stdout.strip() or None
        thumb = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-AuthenticodeSignature -LiteralPath $args[0]).SignerCertificate.Thumbprint",
             str(built)], capture_output=True, text=True, check=False,
        )
        publisher_thumbprint = thumb.stdout.strip().replace(" ", "").upper() or None
    approved_thumbprint = os.environ.get("ATOF_APPROVED_RUNTIME_PUBLISHER_THUMBPRINT", "").replace(" ", "").upper()
    production_approved = bool(
        status == "Valid" and publisher_thumbprint and approved_thumbprint
        and publisher_thumbprint == approved_thumbprint
    )
    manifest = {
        "schema": "atof-runtime-distribution/1",
        "runtime_version": __import__("tomllib").loads(
            (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]["version"],
        "operating_system": "windows",
        "architecture": "x64",
        "files": {
            file.relative_to(output).as_posix(): {
                "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                "size": file.stat().st_size,
            }
            for file in sorted(output.rglob("*"))
            if file.is_file() and file.name != "runtime-manifest.json" and not file.is_symlink()
        },
        "authenticode_status": status,
        "publisher": publisher,
        "publisher_thumbprint": publisher_thumbprint,
        "release_class": "approved-production" if production_approved else "signed-unapproved" if status == "Valid" else "unsigned-development",
        "production_status": "APPROVED" if production_approved else "BLOCKED",
    }
    (output / "runtime-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(built)


if __name__ == "__main__":
    main()
