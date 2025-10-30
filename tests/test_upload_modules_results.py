from __future__ import annotations

from pathlib import Path

import pytest


class _DummyFTPS:
    def __init__(self, fail_names=None):
        self.fail_names = set(fail_names or [])
    def storbinary(self, cmd, fileobj, blocksize=0, callback=None):
        # cmd like "STOR name.mp4"
        name = cmd.split(" ", 1)[1]
        if name in self.fail_names:
            raise RuntimeError("simulated failure")
        # consume
        while True:
            chunk = fileobj.read(8192)
            if not chunk:
                break
            if callback:
                callback(chunk)
    def quit(self):
        pass
    def close(self):
        pass


def test_shutterstock_upload_files_collects_success_and_failure(tmp_path, monkeypatch):
    # Create two files; one will fail
    ok = tmp_path / "ok1.mp4"
    bad = tmp_path / "bad2.mp4"
    ok.write_bytes(b"0" * 1024)
    bad.write_bytes(b"1" * 1024)

    import stockflow.upload.shutterstock_ftps as mod

    # Bypass credential resolution and connect
    monkeypatch.setattr(mod, "resolve_credentials", lambda *a, **k: ("u", "p", "env"))
    monkeypatch.setattr(mod, "_connect", lambda *a, **k: _DummyFTPS(fail_names={bad.name}))

    class _Cfg:
        class sites:
            class shutterstock:
                host = "h"; port = 21

    results = mod.upload_files(_Cfg(), tmp_path)
    assert any(r["file"] == ok.name and r["status"] == "success" for r in results)
    assert any(r["file"] == bad.name and r["status"] == "failure" for r in results)


class _DummySFTP:
    def __init__(self, fail_names=None):
        self.fail_names = set(fail_names or [])
    def put(self, localpath, remotepath, callback=None):
        name = Path(remotepath).name
        if name in self.fail_names:
            raise RuntimeError("simulated failure")
        if callback:
            callback(1, 1)
    def close(self):
        pass


def test_adobe_upload_files_collects_success_and_failure(tmp_path, monkeypatch):
    ok = tmp_path / "ok1.mp4"
    bad = tmp_path / "bad2.mp4"
    ok.write_bytes(b"0" * 1024)
    bad.write_bytes(b"1" * 1024)

    import stockflow.upload.adobe_sftp as mod

    monkeypatch.setattr(mod, "resolve_credentials", lambda *a, **k: ("u", "p", "env"))
    monkeypatch.setattr(mod, "_connect", lambda *a, **k: _DummySFTP(fail_names={bad.name}))

    class _Cfg:
        class sites:
            class adobe:
                host = "h"; port = 22

    results = mod.upload_files(_Cfg(), tmp_path)
    assert any(r["file"] == ok.name and r["status"] == "success" for r in results)
    assert any(r["file"] == bad.name and r["status"] == "failure" for r in results)


