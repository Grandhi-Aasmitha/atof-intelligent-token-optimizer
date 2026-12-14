import hashlib
import json
import pytest
from atof import embedded_runtime as embedded
from atof.runtime import package_version

def fixture(path):
    path.mkdir()
    files={}
    for name in embedded.REQUIRED:
        p=path/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(name.encode())
        files[name]={"size":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    m={"schema":embedded.SCHEMA,"architecture":"windows-x64","python":"3.14.11",
       "runtime_version":package_version(),"files":files}
    manifest=path/"embedded-manifest.json"
    manifest.write_text(json.dumps(m))
    return hashlib.sha256(manifest.read_bytes()).hexdigest()

def test_approved_manifest_exact_inventory_and_tampering(tmp_path):
    root=tmp_path/"payload";digest=fixture(root)
    assert embedded.verify_bundle(root,digest)["schema"]==embedded.SCHEMA
    with pytest.raises(ValueError,match="not approved"):
        embedded.verify_bundle(root,"0"*64)
    extra=root/"venv/extra.py";extra.write_text("fixture")
    with pytest.raises(ValueError,match="Unexpected"):
        embedded.verify_bundle(root,digest)
    extra.unlink()
    (root/"venv/Scripts/python.exe").write_bytes(b"changed")
    with pytest.raises(ValueError,match="integrity"):
        embedded.verify_bundle(root,digest)

def test_existing_runtime_and_approval_marker_are_never_adopted(tmp_path):
    root=tmp_path/"runtime";root.mkdir()
    assert not embedded.occupied(root)
    for name in embedded.MARKERS:
        p=root/name;p.write_text("existing")
        assert embedded.occupied(root)
        p.unlink()
