from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

import cli as cli_module


runner = CliRunner()


def _write_test_config(tmp_path: Path) -> Path:
    cfg_path = tmp_path / "config_test.yaml"
    cfg_path.write_text(
        """
paths:
  out_root: "{out}"
  csv_root: "{csv}"
  in_root: "{inp}"
""".strip().format(out=str(tmp_path / "out"), csv=str(tmp_path / "csv"), inp=str(tmp_path / "in"))
    )
    return cfg_path


def test_cli_upload_writes_empty_report_for_empty_src(tmp_path, monkeypatch):
    cfg_yaml = _write_test_config(tmp_path)
    monkeypatch.setenv("STOCKFLOW_CONFIG_PATH", str(cfg_yaml))

    empty_src = tmp_path / "src"
    empty_src.mkdir(parents=True, exist_ok=True)

    # Ensure CLI runs with CWD at tmp_path so out_root (./out) lands here
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli_module.app, [
        "upload", "pond5", "--src-dir", str(empty_src)
    ])
    assert result.exit_code == 0, result.output

    report = tmp_path / "out" / "ready-for-upload" / "auto-uploaded" / "pond5_report.json"
    assert report.exists(), "Expected per-site upload report to be created"
    data = json.loads(report.read_text())
    assert data["site"] == "pond5"
    assert isinstance(data.get("results"), list) and len(data["results"]) == 0


def test_cli_upload_writes_report_with_stubbed_results(tmp_path, monkeypatch):
    cfg_yaml = _write_test_config(tmp_path)
    monkeypatch.setenv("STOCKFLOW_CONFIG_PATH", str(cfg_yaml))

    # Monkeypatch the site uploader to avoid network and return a stub
    stub_results = [
        {"file": "ok1.mp4", "status": "success"},
        {"file": "bad2.mp4", "status": "failure", "error": "simulated"},
    ]

    import stockflow.upload.pond5_ftp as pond5_mod
    monkeypatch.setattr(pond5_mod, "upload_files", lambda *a, **k: list(stub_results))

    # Source dir can be empty; results come from stub
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli_module.app, [
        "upload", "pond5", "--src-dir", str(src_dir)
    ])
    assert result.exit_code == 0, result.output

    report = tmp_path / "out" / "ready-for-upload" / "auto-uploaded" / "pond5_report.json"
    assert report.exists(), "Expected per-site upload report to be created"
    data = json.loads(report.read_text())
    assert data["site"] == "pond5"
    assert data.get("results") == stub_results


