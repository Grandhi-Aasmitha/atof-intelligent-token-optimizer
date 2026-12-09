import socket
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
    assert runtime.package_version() == "0.17.0"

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
