# stockflow/qc/gate.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

from ..utils import logger


def default_report_path(input_dir: Path) -> Path:
    """Default path where we store per-batch QC results."""
    return Path(input_dir) / "qc_report.json"


def save_report(report: List[dict], report_path: Path) -> None:
    """Write JSON report with pretty indent."""
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2))


def load_report(report_path: Path) -> List[dict]:
    """Load a qc_report.json file."""
    p = Path(report_path)
    return json.loads(p.read_text())


def build_pass_index(report: List[dict]) -> Dict[str, bool]:
    """Map absolute file path -> overall_ok True/False."""
    idx: Dict[str, bool] = {}
    for r in report:
        abs_key = str(Path(r["file"]).resolve())
        idx[abs_key] = bool(r.get("overall_ok", False))
    return idx


def summarize_console(report: List[dict], report_path: Path) -> None:
    """
    Print one line per file:
      <file>: all QC tests PASSED
      <file>: QC test FAIL, see <report_path>
    """
    rp = str(Path(report_path))
    for r in report:
        name = Path(r["file"]).name
        if r.get("overall_ok", False):
            logger.info("%s: all QC tests PASSED", name)
        else:
            logger.error("%s: QC test FAIL, see %s", name, rp)


def check_all_files_pass(files: List[Path], pass_index: Dict[str, bool]) -> Tuple[bool, List[Path]]:
    """Return (all_pass, bad_files). Files missing from the report count as failures."""
    bad: List[Path] = []
    for f in files:
        key = str(Path(f).resolve())
        ok = pass_index.get(key, None)
        if ok is not True:
            bad.append(Path(f))
    return (len(bad) == 0, bad)
