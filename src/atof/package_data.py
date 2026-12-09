"""Read package resources from source installs or adjacent frozen-runtime assets."""
from importlib.resources import files
from pathlib import Path
import sys


def read_text(name):
    if getattr(sys, "frozen", False):
        resource = Path(sys.executable).parent / "atof" / Path(name)
        return resource.read_text(encoding="utf-8")
    return files("atof").joinpath(name).read_text(encoding="utf-8")
