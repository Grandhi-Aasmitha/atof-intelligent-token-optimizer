"""Build the standalone ATOF Windows runtime with PyInstaller."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys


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
    for relative in (
        "catalog/features.json",
        "ui/browser.html",
        "ui/browser.js",
        "ui/dashboard.html",
    ):
        source = ROOT / "src" / "atof" / relative
        destination = output / "atof" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    print(built)


if __name__ == "__main__":
    main()
