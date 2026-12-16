import socket
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from http.client import BadStatusLine
from pathlib import Path
import pytest
from atof import runtime

def test_windows_private_directory_accepts_noncanonical_path_alias(tmp_path,monkeypatch):
    directory=tmp_path/"runtime"
    monkeypatch.setattr(runtime.os,"name","nt")
    monkeypatch.setattr(
        Path,"resolve",
        lambda *args,**kwargs: pytest.fail("Windows path aliases must not be rejected as links"),
    )
    runtime.private(directory)

def test_frozen_runtime_falls_back_to_embedded_version(monkeypatch):
    from importlib.metadata import PackageNotFoundError

    def missing_metadata(package):
        raise PackageNotFoundError(package)

    monkeypatch.setattr(
        runtime, "version", missing_metadata,
    )
    monkeypatch.setattr(runtime.sys, "frozen", True, raising=False)
    assert runtime.package_version() == "0.18.0"

def test_frozen_package_data_uses_installed_sidecar(tmp_path, monkeypatch):
    from atof import package_data

    monkeypatch.setattr(package_data.sys, "frozen", True, raising=False)
    executable = tmp_path / "runtime" / "ATOF-Runtime.exe"
    monkeypatch.setattr(package_data.sys, "executable", str(executable))
    resource = executable.parent / "atof" / "catalog" / "features.json"
    resource.parent.mkdir(parents=True)
    resource.write_text('{"installed": true}', encoding="utf-8")

    assert package_data.read_text("catalog/features.json") == '{"installed": true}'

def test_register_conflict_and_stable_port(tmp_path):
    directory=tmp_path/"runtime"
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1",0));occupied.listen()
        port=occupied.getsockname()[1]
        with pytest.raises(ValueError,match="Port occupied"):runtime.register(directory,port)
        assert runtime.read(directory) is None
        m=runtime.register(directory,port,allow_alternate=True)
        assert m["port"]!=port and m["autostart"]
    assert runtime.register(directory,m["port"])==m
    with pytest.raises(ValueError,match="fixed"):runtime.register(directory,port)
    runtime.stop(directory)
    assert not runtime.read(directory)["autostart"]
    with pytest.raises(ValueError,match="suspended"):runtime.ensure(directory)
    runtime.stop(directory,unregister=True)
    assert runtime.read(directory) is None

def test_upgrade_preflight_rejects_an_occupied_registered_port(tmp_path):
    directory = tmp_path / "runtime"
    directory.mkdir()
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        port = occupied.getsockname()[1]
        runtime.write(directory, {
            "schema": runtime.SCHEMA, "id": "a" * 32, "port": port, "autostart": False,
        })
        with pytest.raises(ValueError, match="Managed port occupied"):
            runtime.validate_registration(directory)

def test_ensure_reuses_matching_service(tmp_path,monkeypatch):
    d=tmp_path/"runtime"
    with runtime.bound(0) as s:port=s.getsockname()[1]
    m=runtime.register(d,port)
    monkeypatch.setattr(runtime,"probe",lambda config:config==m)
    monkeypatch.setattr(runtime,"launch",lambda *a:pytest.fail("duplicate process launched"))
    assert runtime.ensure(d)==m

def test_foreign_listener_never_launched_or_terminated(tmp_path,monkeypatch):
    d=tmp_path/"runtime"
    with runtime.bound(0) as s:port=s.getsockname()[1]
    runtime.register(d,port)
    monkeypatch.setattr(runtime,"launch",lambda *a:pytest.fail("unexpected process"))
    with socket.socket() as s:
        s.bind(("127.0.0.1",port));s.listen()
        with pytest.raises(ValueError,match="occupied"):runtime.ensure(d)
        runtime.stop(d)
        assert s.getsockname()[1]==port

def test_manifest_cannot_supply_executable(tmp_path):
    d=tmp_path/"runtime"
    with runtime.bound(0) as s:port=s.getsockname()[1]
    m=runtime.register(d,port)
    runtime.write(d,{**m,"python":"unknown.exe"})
    with pytest.raises(ValueError,match="Invalid runtime manifest"):runtime.read(d)


def test_probe_treats_malformed_foreign_http_as_unmanaged(monkeypatch):
    class Broken:
        def open(self, *args, **kwargs):
            raise BadStatusLine("malformed response")
    monkeypatch.setattr(runtime, "opener", lambda: Broken())
    assert runtime.probe({"port": 54321}) is False

def _trusted_bundle(path, thumb="A"*40):
    path.mkdir()
    exe=path/"ATOF-Runtime.exe";exe.write_bytes(b"controlled test executable")
    files={"ATOF-Runtime.exe":{"sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),"size":exe.stat().st_size}}
    (path/"runtime-manifest.json").write_text(json.dumps({"schema":"atof-runtime-distribution/1","runtime_version":"0.18.0","operating_system":"windows","architecture":"x64","files":files,"publisher_thumbprint":thumb,"production_status":"APPROVED"}),encoding="utf-8")
    return path

def test_bundle_validation_checks_platform_checksums_and_enterprise_publisher(tmp_path):
    bundle=_trusted_bundle(tmp_path/"bundle")
    kwargs={"system":("windows","x64"),"policy_reader":lambda:{"A"*40},"signature_reader":lambda _:{"status":"Valid","thumbprint":"A"*40}}
    assert runtime.validate_bundle(bundle,**kwargs)["runtime_version"]=="0.18.0"
    (bundle/"ATOF-Runtime.exe").write_bytes(b"tampered")
    with pytest.raises(ValueError,match="metadata|checksum"):
        runtime.validate_bundle(bundle,**kwargs)
    with pytest.raises(ValueError,match="Windows x64"):
        runtime.validate_bundle(bundle,system=("windows","arm64"),policy_reader=lambda:set(),signature_reader=lambda _:{})

def test_unsigned_or_unapproved_bundle_is_never_executed(tmp_path):
    bundle=_trusted_bundle(tmp_path/"bundle")
    kwargs={"system":("windows","x64"),"policy_reader":lambda:{"B"*40},"signature_reader":lambda _:{"status":"Valid","thumbprint":"A"*40}}
    with pytest.raises(ValueError,match="not approved"):
        runtime.validate_bundle(bundle,**kwargs)

def test_incomplete_runtime_repair_preserves_identity_and_shared_user_data(tmp_path,monkeypatch):
    directory=tmp_path/"runtime";directory.mkdir()
    directory.chmod(0o700)
    existing={"schema":runtime.SCHEMA,"id":"d"*32,"port":8123,"autostart":True}
    runtime.write(directory,existing)
    (directory/"runtime-distribution.json").write_text('{"schema":"atof-runtime-installed/1","runtime_version":"0.17.9"}',encoding="utf-8")
    analytics=directory.parent/"analytics-v1.sqlite3";analytics.write_bytes(b"existing analytics")
    agents=directory.parent/"universal"/"clients.sqlite3";agents.parent.mkdir();agents.write_bytes(b"compatible agent registrations")
    bundle=_trusted_bundle(tmp_path/"bundle")
    monkeypatch.setattr(runtime,"stop",lambda *a,**k:None)
    monkeypatch.setattr(runtime,"ensure",lambda d,**k:runtime.read(d))
    monkeypatch.setattr(runtime,"probe",lambda c:True)
    result=runtime.provision(bundle,directory,validator=lambda b:runtime.validate_bundle(b,system=("windows","x64"),policy_reader=lambda:{"A"*40},signature_reader=lambda _:{"status":"Valid","thumbprint":"A"*40}))
    assert result["running"] and result["config"]["id"]==existing["id"]
    assert result["config"]["port"]==existing["port"]
    assert (directory/"ATOF-Runtime.exe").read_bytes()==b"controlled test executable"
    assert analytics.read_bytes()==b"existing analytics" and agents.read_bytes()==b"compatible agent registrations"

def test_provision_rolls_back_failed_health_check(tmp_path,monkeypatch):
    directory=tmp_path/"runtime";directory.mkdir()
    directory.chmod(0o700)
    old=directory/"ATOF-Runtime.exe";old.write_bytes(b"old approved runtime")
    config={"schema":runtime.SCHEMA,"id":"e"*32,"port":8124,"autostart":True};runtime.write(directory,config)
    (directory/"runtime-distribution.json").write_text('{"schema":"atof-runtime-installed/1","runtime_version":"0.18.0"}')
    bundle=_trusted_bundle(tmp_path/"bundle")
    monkeypatch.setattr(runtime,"stop",lambda *a,**k:None)
    monkeypatch.setattr(runtime,"ensure",lambda d,**k:config)
    monkeypatch.setattr(runtime,"probe",lambda _c:False)
    with pytest.raises(RuntimeError,match="health check"):
        runtime.provision(bundle,directory,validator=lambda b:runtime.validate_bundle(b,system=("windows","x64"),policy_reader=lambda:{"A"*40},signature_reader=lambda _:{"status":"Valid","thumbprint":"A"*40}))
    assert old.read_bytes()==b"old approved runtime"
    assert runtime.read(directory)==config
    assert json.loads((directory/"runtime-distribution.json").read_text())["runtime_version"]=="0.18.0"

def test_concurrent_provisioning_serializes_and_reuses_first_install(tmp_path,monkeypatch):
    directory=tmp_path/"runtime";bundle=_trusted_bundle(tmp_path/"bundle")
    calls=[]
    monkeypatch.setattr(runtime,"ensure",lambda d,**k:runtime.read(d))
    monkeypatch.setattr(runtime,"probe",lambda _c:True)
    monkeypatch.setattr(runtime,"stop",lambda *a,**k:calls.append("stop"))
    validator=lambda b:runtime.validate_bundle(b,system=("windows","x64"),policy_reader=lambda:{"A"*40},signature_reader=lambda _:{"status":"Valid","thumbprint":"A"*40})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:runtime.provision(bundle,directory,validator=validator),range(2)))
    assert len(results)==2 and all(result["running"] for result in results)
    assert len(calls)==0
    assert results[0]["config"]["id"]==results[1]["config"]["id"]

def test_controlled_clean_first_install_registers_without_system_python(tmp_path,monkeypatch):
    import atof.app_paths
    monkeypatch.setattr(atof.app_paths,"migrate_legacy",lambda:[])
    bundle=_trusted_bundle(tmp_path/"bundle");directory=tmp_path/"fresh-localappdata"/"ATOF"/"runtime"
    monkeypatch.setattr(runtime,"ensure",lambda d,**k:runtime.read(d))
    monkeypatch.setattr(runtime,"probe",lambda _c:True)
    validator=lambda b:runtime.validate_bundle(b,system=("windows","x64"),policy_reader=lambda:{"A"*40},signature_reader=lambda _:{"status":"Valid","thumbprint":"A"*40})
    result=runtime.provision(bundle,directory,validator=validator)
    assert result["installed"] and result["running"]
    assert result["config"]["autostart"] is True
    assert (directory/"runtime.json").is_file()
    assert (directory/"ATOF-Runtime.exe").is_file()
