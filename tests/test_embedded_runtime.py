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


def test_single_payload_archive_preserves_manifest_files(tmp_path):
    import importlib.util
    import zipfile
    from pathlib import Path
    scripts=Path(__file__).resolve().parents[1]/"scripts"
    def load(name):
        spec=importlib.util.spec_from_file_location(name,scripts/(name+".py"))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
    source=tmp_path/"payload";fixture(source)
    extra=source/"venv/.dependency-metadata";extra.write_bytes(b"fixture")
    manifest=source/"embedded-manifest.json";m=json.loads(manifest.read_text())
    m["files"]["venv/.dependency-metadata"]={"size":7,"sha256":hashlib.sha256(b"fixture").hexdigest()}
    manifest.write_text(json.dumps(m))
    staged=tmp_path/"staged"
    load("stage_embedded_payload").stage(source,staged)
    outer=tmp_path/"plugin.zip";prefix="extension/runtime/"
    with zipfile.ZipFile(outer,"w") as z:
        for file in staged.iterdir():z.write(file,prefix+"windows-embedded-x64/"+file.name)
        z.write(scripts.parent/"packaging/windows/embedded_setup.ps1",prefix+"embedded_setup.ps1")
    pack=load("package_artifacts")
    with zipfile.ZipFile(outer) as z:
        assert pack.verify_embedded_bundle(z,pack.inspect_archive(z),prefix)==hashlib.sha256(manifest.read_bytes()).hexdigest()
