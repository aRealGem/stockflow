# stockflow/manifest.py
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List


@dataclass
class ManifestEntry:
    source: str   # absolute path of original input
    output: str   # absolute path of processed output
    qc_passed: bool
    ts: float     # timestamp


def manifest_path_for(out_dir: Path) -> Path:
    return Path(out_dir) / "_stockflow_manifest.json"


def load_manifest(path: Path) -> List[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return json.loads(p.read_text())


def append_entries(path: Path, entries: List[ManifestEntry]) -> None:
    data = load_manifest(path)
    # de-duplicate by output path
    by_output = {d.get("output"): d for d in data if isinstance(d, dict) and "output" in d}
    for e in entries:
        by_output[e.output] = asdict(e)
    out_list = list(by_output.values())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out_list, indent=2))


def build_output_pass_index(path: Path) -> Dict[str, bool]:
    """Map absolute output path -> qc_passed True/False from the manifest."""
    data = load_manifest(path)
    idx: Dict[str, bool] = {}
    for d in data:
        try:
            idx[str(Path(d["output"]).resolve())] = bool(d.get("qc_passed", False))
        except Exception:
            continue
    return idx
