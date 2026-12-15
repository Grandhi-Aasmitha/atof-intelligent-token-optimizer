import xml.etree.ElementTree as ET

import pytest

from scripts.create_intellij_update_repositories import create


def test_generates_per_build_feeds_with_matching_package_urls(tmp_path):
    files = create("0.18.1", "https://innersource.soprasteria.com/api/v4/projects/564909/packages/generic/atof/0.18.1", tmp_path)
    assert [file.name for file in files] == ["updatePlugins-252.xml", "updatePlugins-263.xml"]
    for branch, file in zip(("252", "263"), files):
        plugin = ET.parse(file).getroot().find("plugin")
        assert plugin.attrib == {
            "id": "dev.atof.intellij.selection",
            "url": f"https://innersource.soprasteria.com/api/v4/projects/564909/packages/generic/atof/0.18.1/ATOF-IntelliJ-{branch}.zip",
            "version": "0.18.1",
        }
        assert plugin.find("idea-version").attrib == {"since-build": branch, "until-build": branch + ".*"}


@pytest.mark.parametrize("version,base", [
    ("latest", "https://innersource.soprasteria.com/packages"),
    ("0.18.1", "http://innersource.soprasteria.com/packages"),
    ("0.18.1", "https://evil.example/packages"),
    ("0.18.1", "https://user:secret@innersource.soprasteria.com/packages"),
])
def test_rejects_unsafe_repository_inputs(tmp_path, version, base):
    with pytest.raises(ValueError):
        create(version, base, tmp_path)
