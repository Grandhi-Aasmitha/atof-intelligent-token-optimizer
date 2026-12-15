"""Generate the two IntelliJ custom-repository feeds for ATOF releases."""
import argparse
from pathlib import Path
from urllib.parse import urlparse
import re
import xml.etree.ElementTree as ET

PLUGIN_ID = "dev.atof.intellij.selection"
HOST = "innersource.soprasteria.com"


def create(version: str, package_base: str, output: Path) -> list[Path]:
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", version):
        raise ValueError("Invalid release version")
    parsed = urlparse(package_base)
    if parsed.scheme != "https" or parsed.hostname != HOST or parsed.username or parsed.password:
        raise ValueError("Package base must use the approved HTTPS GitLab host")
    output.mkdir(parents=True, exist_ok=True)
    files = []
    for branch in ("252", "263"):
        root = ET.Element("plugins")
        plugin = ET.SubElement(root, "plugin", {"id": PLUGIN_ID,
            "url": f"{package_base.rstrip('/')}/ATOF-IntelliJ-{branch}.zip", "version": version})
        ET.SubElement(plugin, "idea-version", {"since-build": branch, "until-build": branch + ".*"})
        ET.SubElement(plugin, "name").text = "ATOF Control Center"
        ET.SubElement(plugin, "description").text = "ATOF local controls and managed optimization runtime"
        target = output / f"updatePlugins-{branch}.xml"
        ET.ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)
        ET.parse(target)
        files.append(target)
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("package_base", help="HTTPS base URL for authenticated GitLab generic package assets")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for file in create(args.version, args.package_base, args.output):
        print(file)
