# stockflow/qc/specs.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, Optional

import yaml

DEFAULT_SPECS_REL = Path(__file__).with_name("specs.yaml")


def load_specs(path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Load site QC specs from YAML. If not provided/found, fallback to the
    repository-bundled `specs.yaml`.
    """
    p = path or DEFAULT_SPECS_REL
    if not p.exists():
        raise FileNotFoundError(f"specs.yaml not found at {p}")
    return yaml.safe_load(p.read_text())


def dump_specs(specs: Dict[str, Any]) -> str:
    return yaml.safe_dump(specs, sort_keys=False)


def pretty(specs: Dict[str, Any]) -> str:
    return json.dumps(specs, indent=2)
