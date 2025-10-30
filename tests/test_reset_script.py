from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def test_reset_clears_last_run_init_passed(tmp_path):
    # Create a fake repo root layout in a temp dir
    repo = tmp_path
    scripts = repo / "scripts"
    scripts.mkdir()

    # reset.sh moves ./out to ./last-run/out first; ensure ./last-run/out exists for the cleanup check
    last_out_init_passed = repo / "last-run" / "out" / "init_qc" / "passed"
    last_out_init_passed.mkdir(parents=True, exist_ok=True)
    # Put a file that should be removed by the end-of-script cleanup
    f = last_out_init_passed / "dummy.mp4"
    f.write_bytes(b"x")

    # Copy the real reset.sh into this temp repo
    src_reset = Path(__file__).resolve().parents[1] / "scripts" / "reset.sh"
    shutil.copy2(src_reset, scripts / "reset.sh")

    # Execute reset.sh from within the temp repo
    cp = subprocess.run(["bash", str(scripts / "reset.sh")], cwd=str(repo))
    assert cp.returncode == 0

    # Directory contents should be cleared; script may remove the directory entirely
    if last_out_init_passed.exists():
        assert not any(last_out_init_passed.iterdir()), "init_qc/passed should be emptied by reset.sh"


