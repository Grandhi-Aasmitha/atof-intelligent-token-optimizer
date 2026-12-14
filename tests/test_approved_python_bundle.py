import hashlib
import importlib.util
import json
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("atof_python_bootstrap",
    Path(__file__).resolve().parents[1] / "packaging/windows/python_bootstrap.py")
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


def fixture(tmp_path):
    (tmp_path / "wheelhouse").mkdir()
    (tmp_path / "bootstrap.py").write_bytes(b"bootstrap")
    wheel = tmp_path / "wheelhouse" / "atof_intelligent_token_optimizer-0.18.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    files = {p.relative_to(tmp_path).as_posix(): {"size": p.stat().st_size, "sha256": bootstrap.digest(p)}
             for p in (tmp_path / "bootstrap.py", wheel)}
    manifest = tmp_path / "python-manifest.json"
    manifest.write_text(json.dumps({"schema":bootstrap.SCHEMA,"runtime_version":bootstrap.VERSION,
        "python":"3.11","architecture":"windows-x64","files":files}), encoding="utf-8")
    return manifest, wheel


def test_exact_wheels_and_tamper(tmp_path):
    manifest, wheel = fixture(tmp_path)
    approved = bootstrap.digest(manifest)
    assert bootstrap.verify_bundle(tmp_path, approved) == [wheel]
    wheel.write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        bootstrap.verify_bundle(tmp_path, approved)


def test_unapproved_manifest_and_extra_wheel(tmp_path):
    manifest, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="not approved"):
        bootstrap.verify_bundle(tmp_path, "0"*64)
    (tmp_path / "wheelhouse" / "unexpected.whl").write_bytes(b"other")
    with pytest.raises(ValueError, match="unexpected"):
        bootstrap.verify_bundle(tmp_path, bootstrap.digest(manifest))


def test_policy_required(tmp_path):
    manifest, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="missing or invalid"):
        bootstrap.check_policy({}, tmp_path / "python.exe", manifest)


def test_legacy_repair_requires_exact_manifest_and_no_deployment_markers(tmp_path):
    root=tmp_path/"current";legacy=tmp_path/"legacy"
    root.mkdir();legacy.mkdir()
    python=legacy/"venv/Scripts/python.exe";python.parent.mkdir(parents=True);python.write_bytes(b"fixture")
    config={"schema":"atof-local-runtime/1","id":"a"*32,"port":8123,"autostart":True}
    for p in (root,legacy):(p/"runtime.json").write_text(json.dumps(config))
    assert bootstrap.legacy_repair_config(root,legacy)==config
    (root/"runtime.json").write_text(json.dumps({**config,"port":8124}))
    with pytest.raises(ValueError,match="not an exact duplicate"):bootstrap.legacy_repair_config(root,legacy)
    (root/"runtime.json").write_text(json.dumps(config))
    marker=root/"python-runtime-approval.json";marker.write_text("{}")
    with pytest.raises(ValueError,match="deployment marker"):bootstrap.legacy_repair_config(root,legacy)
    marker.unlink()
    (root/"venv").mkdir()
    with pytest.raises(ValueError,match="contains a Python environment"):bootstrap.legacy_repair_config(root,legacy)
    assert python.read_bytes()==b"fixture"
